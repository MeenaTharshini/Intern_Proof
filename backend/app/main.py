
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
from secrets import token_urlsafe
from pathlib import PurePath
from zipfile import ZipFile, BadZipFile
import logging
import re

from bson import ObjectId
from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    UploadFile,
    File,
    Query,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from .config import settings
from .db import db, ensure_indexes, check_database, close_database
from .schemas import (
    RegisterIn,
    LoginIn,
    CohortIn,
    SubmissionIn,
    ReviewIn,
    QuestionReviewIn,
    InvitationCreateIn,
)
from .security import (
    hash_password,
    verify_password,
    make_token,
    current_user,
    require_roles,
)
from .utils import now, safe_doc, safe_user, oid
from .analysis import (
    inspect_repo,
    inspect_uploaded_archive,
    RepositoryAccessError,
    analyse,
    ai_assess,
)
from .reports import build_report


logger = logging.getLogger("internproof")

ALLOWED_REVIEW_STATUSES = {
    "Supported",
    "Partially supported",
    "Insufficient evidence",
    "Unavailable",
    "Conflicting",
}

MAX_AUDIT_DETAIL_KEYS = 20
MAX_AUDIT_VALUE_LENGTH = 500


@asynccontextmanager
async def lifespan(application: FastAPI):
    await ensure_indexes()
    await check_database()
    logger.info("InternProof database is ready.")
    yield
    await close_database()


app = FastAPI(
    title="InternProof API",
    version="3.0.0",
    description="Evidence-driven cohort-based software project evaluation platform.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


# ============================================================
# HELPERS
# ============================================================

def utc_now():
    return datetime.now(timezone.utc)


def parse_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=422,
            detail="Invalid date. Use YYYY-MM-DD format.",
        ) from None


def ensure_deadline_active(value):
    deadline = parse_date(value)
    if deadline and deadline < utc_now().date():
        raise HTTPException(
            status_code=410,
            detail="Submission deadline has passed.",
        )


def clean_audit_details(details):
    if not isinstance(details, dict):
        return {}

    cleaned = {}
    for key, value in list(details.items())[:MAX_AUDIT_DETAIL_KEYS]:
        safe_key = re.sub(r"[^a-zA-Z0-9_.-]", "_", str(key))[:80]

        if isinstance(value, (str, int, float, bool)) or value is None:
            cleaned[safe_key] = (
                value[:MAX_AUDIT_VALUE_LENGTH]
                if isinstance(value, str)
                else value
            )
        else:
            cleaned[safe_key] = str(type(value).__name__)

    return cleaned


async def audit(user, action, target, details=None):
    await db.audit.insert_one({
        "org_id": user["org_id"],
        "actor_id": str(user["_id"]),
        "actor": user.get("name", "Unknown"),
        "action": action[:100],
        "target": str(target)[:200],
        "details": clean_audit_details(details or {}),
        "created_at": now(),
    })


async def get_organisation_submission(sid, org_id):
    document = await db.submissions.find_one({
        "_id": oid(sid),
        "org_id": org_id,
    })

    if not document:
        raise HTTPException(404, "Submission not found.")

    return document


def review_complete(analysis):
    evidence = analysis.get("evidence", [])
    return bool(evidence) and all(
        item.get("evaluator_status") in ALLOWED_REVIEW_STATUSES
        for item in evidence
    )


def public_user_response(user):
    return safe_user(user)


def make_auth_response(user):
    return {
        "access_token": make_token(user),
        "token_type": "bearer",
        "user": public_user_response(user),
    }


def hash_invitation_token(raw_token):
    return sha256(raw_token.encode("utf-8")).hexdigest()


def safe_filename(filename):
    name = PurePath(filename or "document").name
    name = re.sub(r"[^a-zA-Z0-9._-]", "_", name)
    return name[:120] or "document"


async def read_bounded_upload(file: UploadFile):
    max_bytes = settings.max_upload_mb * 1024 * 1024
    try:
        raw = await file.read(max_bytes + 1)
    finally:
        await file.close()

    if not raw:
        raise HTTPException(400, "Uploaded document is empty.")

    if len(raw) > max_bytes:
        raise HTTPException(413, "Document exceeds the upload limit.")

    return raw


def extract_pdf(raw):
    from pypdf import PdfReader

    try:
        reader = PdfReader(BytesIO(raw), strict=True)
        if len(reader.pages) > 80:
            raise HTTPException(413, "PDF exceeds the 80-page limit.")

        output = []
        for page in reader.pages:
            output.append(page.extract_text() or "")
        return "\n".join(output)

    except HTTPException:
        raise
    except Exception:
        logger.exception("PDF extraction failed")
        raise HTTPException(422, "Could not extract PDF text.") from None


def extract_docx(raw):
    from docx import Document

    try:
        with ZipFile(BytesIO(raw)) as archive:
            entries = archive.infolist()

            if len(entries) > 300:
                raise HTTPException(413, "DOCX contains too many archive entries.")

            expanded_size = sum(item.file_size for item in entries)
            if expanded_size > 30 * 1024 * 1024:
                raise HTTPException(413, "DOCX expands beyond the permitted size.")

            names = {item.filename for item in entries}
            if "word/document.xml" not in names:
                raise HTTPException(422, "Invalid DOCX document.")

            if any(name.lower().endswith("vbaproject.bin") for name in names):
                raise HTTPException(415, "Macro-enabled documents are not supported.")

        document = Document(BytesIO(raw))
        parts = [paragraph.text for paragraph in document.paragraphs]

        # Include table text, which often contains project documentation.
        for table in document.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))

        return "\n".join(parts)

    except HTTPException:
        raise
    except (BadZipFile, Exception):
        logger.exception("DOCX extraction failed")
        raise HTTPException(422, "Could not extract DOCX text.") from None


# ============================================================
# HEALTH
# ============================================================

@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": "InternProof",
        "version": "3.0.0",
    }


@app.get("/api/ready")
async def readiness():
    try:
        await check_database()
        return {"status": "ready", "database": "connected"}
    except Exception:
        logger.exception("Readiness check failed")
        raise HTTPException(
            status_code=503,
            detail="Database is unavailable",
        ) from None


# ============================================================
# AUTHENTICATION
# ============================================================

@app.post("/api/auth/register")
async def register(data: RegisterIn):
    if not settings.allow_first_admin_registration:
        raise HTTPException(
            403,
            "Public first-administrator registration is disabled.",
        )

    email = str(data.email).strip().lower()

    # A unique bootstrap marker serialises first-admin creation.
    try:
        await db.bootstrap.insert_one({
            "_id": "first_admin_claim",
            "created_at": now(),
        })
    except DuplicateKeyError:
        raise HTTPException(
            403,
            "Public registration is closed. Ask your administrator for an invitation.",
        ) from None

    user = {
        "name": data.name.strip(),
        "email": email,
        "password_hash": hash_password(data.password),
        "organisation": data.organisation.strip(),
        "org_id": token_urlsafe(18),
        "role": "admin",
        "active": True,
        "token_version": 0,
        "created_at": now(),
    }

    try:
        result = await db.users.insert_one(user)
        user["_id"] = result.inserted_id
    except DuplicateKeyError:
        await db.bootstrap.delete_one({"_id": "first_admin_claim"})
        raise HTTPException(409, "Email already registered.") from None
    except Exception:
        await db.bootstrap.delete_one({"_id": "first_admin_claim"})
        logger.exception("Administrator registration failed")
        raise HTTPException(500, "Registration could not be completed.") from None

    return make_auth_response(user)


@app.post("/api/auth/login")
async def login(data: LoginIn):
    email = str(data.email).strip().lower()

    user = await db.users.find_one({
        "email": email,
        "active": True,
    })

    if not user or not verify_password(
        data.password,
        user.get("password_hash", ""),
    ):
        raise HTTPException(
            401,
            "Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return make_auth_response(user)


@app.get("/api/auth/me")
async def me(user=Depends(current_user)):
    return public_user_response(user)


# ============================================================
# COHORTS
# ============================================================

@app.post("/api/cohorts")
async def create_cohort(
    data: CohortIn,
    user=Depends(require_roles("admin", "evaluator")),
):
    payload = data.model_dump(mode="json")

    cohort = {
        **payload,
        "name": data.name.strip(),
        "description": data.description.strip(),
        "organisation": user.get("organisation", ""),
        "org_id": user["org_id"],
        "created_by": str(user["_id"]),
        "public_token": token_urlsafe(32),
        "status": "active",
        "created_at": now(),
    }

    result = await db.cohorts.insert_one(cohort)

    await audit(user, "cohort.created", result.inserted_id)

    return {
        "id": str(result.inserted_id),
        **{
            key: value
            for key, value in cohort.items()
            if key != "_id"
        },
    }


@app.get("/api/cohorts")
async def cohorts(user=Depends(current_user)):
    items = await db.cohorts.find({
        "org_id": user["org_id"],
    }).sort("created_at", -1).to_list(200)

    return [safe_doc(item) for item in items]


@app.get("/api/public/cohorts/{token}")
async def public_cohort(token: str):
    if len(token) < 20 or len(token) > 200:
        raise HTTPException(404, "Submission link is invalid or inactive.")

    cohort = await db.cohorts.find_one({
        "public_token": token,
        "status": "active",
    })

    if not cohort:
        raise HTTPException(404, "Submission link is invalid or inactive.")

    ensure_deadline_active(cohort.get("deadline"))

    return {
        "name": cohort.get("name", ""),
        "description": cohort.get("description", ""),
        "deadline": cohort.get("deadline"),
        "organisation": cohort.get("organisation", ""),
    }


# ============================================================
# SUBMISSIONS
# ============================================================

@app.post("/api/submissions")
async def submit(data: SubmissionIn):
    cohort = await db.cohorts.find_one({
        "public_token": data.cohort_token,
        "status": "active",
    })

    if not cohort:
        raise HTTPException(404, "Submission link is invalid or inactive.")

    ensure_deadline_active(cohort.get("deadline"))

    submission = {
        "intern_name": data.intern_name.strip(),
        "email": str(data.email).strip().lower(),
        "title": data.title.strip(),
        "description": data.description.strip(),
        "github_url": str(data.github_url),
        "technologies": data.technologies,
        "responsibilities": data.responsibilities.strip(),
        "documentation_text": data.documentation_text.strip(),
        "cohort_id": str(cohort["_id"]),
        "org_id": cohort["org_id"],
        "status": "submitted",
        "analysis": None,
        "analysis_history": [],
        "created_at": now(),
        "updated_at": now(),
    }

    try:
        result = await db.submissions.insert_one(submission)
    except DuplicateKeyError:
        raise HTTPException(
            409,
            "A submission already exists for this email in this cohort.",
        ) from None

    return {
        "id": str(result.inserted_id),
        "message": "Submission received successfully.",
    }


@app.get("/api/submissions")
async def submissions(user=Depends(current_user)):
    items = await db.submissions.find({
        "org_id": user["org_id"],
    }).sort("created_at", -1).to_list(500)

    return [safe_doc(item) for item in items]


@app.get("/api/submissions/{sid}")
async def get_submission(sid: str, user=Depends(current_user)):
    document = await get_organisation_submission(sid, user["org_id"])
    return safe_doc(document)


# ============================================================
# DOCUMENT EXTRACTION
# ============================================================

@app.post("/api/submissions/{sid}/documents")
async def upload_document(
    sid: str,
    file: UploadFile = File(...),
    user=Depends(require_roles("admin", "evaluator")),
):
    document = await get_organisation_submission(sid, user["org_id"])

    filename = safe_filename(file.filename)
    extension = PurePath(filename).suffix.lower()

    if extension not in {".pdf", ".docx"}:
        raise HTTPException(415, "Only PDF and DOCX files are supported.")

    raw = await read_bounded_upload(file)

    if extension == ".pdf":
        if not raw.startswith(b"%PDF-"):
            raise HTTPException(415, "File content does not match PDF format.")
        extracted = extract_pdf(raw)
    else:
        if not raw.startswith(b"PK"):
            raise HTTPException(415, "File content does not match DOCX format.")
        extracted = extract_docx(raw)

    extracted = extracted[:settings.max_document_chars]

    if not extracted.strip():
        raise HTTPException(
            422,
            "No extractable text found. Scanned PDFs require OCR.",
        )

    digest = sha256(raw).hexdigest()

    await db.submissions.update_one(
        {
            "_id": document["_id"],
            "org_id": user["org_id"],
        },
        {
            "$set": {
                "documentation_text": extracted,
                "document_name": filename,
                "document_sha256": digest,
                "document_uploaded_at": now(),
                "updated_at": now(),
                "status": "submitted",
            },
            "$unset": {
                "analysis": "",
            },
        },
    )

    # A new document changes the evidence basis. Keep the old analysis
    # in history but do not treat its reviews as current.
    if document.get("analysis"):
        await db.submissions.update_one(
            {"_id": document["_id"], "org_id": user["org_id"]},
            {"$push": {
                "analysis_history": {
                    "$each": [{
                        "analysis": document["analysis"],
                        "archived_at": now(),
                        "reason": "Documentation changed",
                    }],
                    "$slice": -5,
                }
            }},
        )

    await audit(user, "document.uploaded", sid, {
        "filename": filename,
        "characters": len(extracted),
        "sha256": digest,
    })

    return {
        "message": "Document text extracted successfully.",
        "characters": len(extracted),
        "filename": filename,
        "sha256": digest,
    }




# ============================================================
# REPOSITORY ARCHIVE UPLOAD (MANUAL FALLBACK)
# ============================================================

@app.post("/api/submissions/{sid}/repository-archive")
async def upload_repository_archive(
    sid: str,
    file: UploadFile = File(...),
    user=Depends(require_roles("admin", "evaluator")),
):
    """
    Accept a ZIP export when automatic GitHub retrieval is unavailable.

    The ZIP is inspected without executing project code. Extracted files are
    stored as separate MongoDB documents to avoid placing a large ZIP or a
    complete repository snapshot inside the submission document.
    """
    document = await get_organisation_submission(sid, user["org_id"])

    if document.get("status") == "analysing":
        await file.close()
        raise HTTPException(409, "Analysis is currently running. Try again after it finishes.")

    filename = safe_filename(file.filename)
    if PurePath(filename).suffix.lower() != ".zip":
        await file.close()
        raise HTTPException(415, "Upload a repository ZIP archive.")

    raw = await read_bounded_upload(file)
    if not raw.startswith(b"PK"):
        raise HTTPException(415, "The uploaded file is not a valid ZIP archive.")

    try:
        snapshot = inspect_uploaded_archive(raw, document["github_url"])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None

    files = snapshot.pop("files", [])
    if not files:
        raise HTTPException(422, "The archive contains no inspectable source files.")

    snapshot_id = token_urlsafe(24)
    common_fields = {
        "snapshot_id": snapshot_id,
        "submission_id": str(document["_id"]),
        "org_id": user["org_id"],
        "created_at": now(),
    }

    file_documents = [
        {
            **common_fields,
            "path": item["path"],
            "content": item["content"],
            "blob_sha": item.get("blob_sha"),
            "size_bytes": item.get("size_bytes", 0),
            "content_sha256": item.get("content_sha256"),
        }
        for item in files
    ]

    try:
        await db.repository_snapshot_files.insert_many(
            file_documents,
            ordered=True,
        )
        await db.repository_snapshots.insert_one({
            **common_fields,
            **snapshot,
            "file_count": len(files),
            "archive_name": filename,
        })

        old_snapshot_id = document.get("repository_snapshot_id")
        update_fields = {
            "repository_snapshot_id": snapshot_id,
            "repository_source": "uploaded_zip",
            "repository_archive_name": filename,
            "status": "submitted",
            "updated_at": now(),
        }

        update = {"$set": update_fields}
        if document.get("analysis"):
            update["$push"] = {
                "analysis_history": {
                    "$each": [{
                        "analysis": document["analysis"],
                        "archived_at": now(),
                        "reason": "Repository ZIP archive replaced the previous analysis basis",
                    }],
                    "$slice": -5,
                }
            }
            update["$unset"] = {"analysis": ""}

        await db.submissions.update_one(
            {"_id": document["_id"], "org_id": user["org_id"]},
            update,
        )

        if old_snapshot_id and old_snapshot_id != snapshot_id:
            await db.repository_snapshot_files.delete_many({
                "snapshot_id": old_snapshot_id,
                "org_id": user["org_id"],
            })
            await db.repository_snapshots.delete_many({
                "snapshot_id": old_snapshot_id,
                "org_id": user["org_id"],
            })

    except Exception:
        logger.exception("Repository archive storage failed for %s", sid)
        await db.repository_snapshot_files.delete_many({
            "snapshot_id": snapshot_id,
            "org_id": user["org_id"],
        })
        await db.repository_snapshots.delete_many({
            "snapshot_id": snapshot_id,
            "org_id": user["org_id"],
        })
        raise HTTPException(500, "Repository archive could not be saved.") from None

    await audit(user, "repository.archive_uploaded", sid, {
        "filename": filename,
        "files": len(files),
        "snapshot_id": snapshot_id,
        "commit_sha": snapshot.get("commit_sha"),
        "inspection_complete": (
            snapshot.get("inspection", {}).get("retrieval_complete") is True
            and snapshot.get("inspection", {}).get("selection_complete") is True
            and not snapshot.get("inspection", {}).get("warnings")
        ),
    })

    return {
        "message": "Repository ZIP uploaded and safely inspected.",
        "snapshot_id": snapshot_id,
        "files_inspected": len(files),
        "repository_source": "uploaded_zip",
        "inspection": snapshot.get("inspection", {}),
    }


# ============================================================
# REPOSITORY ANALYSIS
# ============================================================

@app.post("/api/submissions/{sid}/analyse")
async def run_analysis(
    sid: str,
    user=Depends(require_roles("admin", "evaluator")),
):
    document = await get_organisation_submission(sid, user["org_id"])
    previous_status = document.get("status", "submitted")

    # Claim the analysis operation so two evaluators cannot start it
    # simultaneously for the same submission.
    claimed = await db.submissions.find_one_and_update(
        {
            "_id": document["_id"],
            "org_id": user["org_id"],
            "status": {"$ne": "analysing"},
        },
        {"$set": {"status": "analysing", "updated_at": now()}},
        return_document=ReturnDocument.AFTER,
    )

    if not claimed:
        raise HTTPException(409, "Analysis is already running.")

    try:
        snapshot_id = document.get("repository_snapshot_id")

        if snapshot_id:
            snapshot_record = await db.repository_snapshots.find_one({
                "snapshot_id": snapshot_id,
                "submission_id": str(document["_id"]),
                "org_id": user["org_id"],
            })
            if not snapshot_record:
                raise HTTPException(
                    409,
                    "The uploaded repository archive is no longer available. Upload it again or retry GitHub retrieval.",
                )

            stored_files = await db.repository_snapshot_files.find({
                "snapshot_id": snapshot_id,
                "submission_id": str(document["_id"]),
                "org_id": user["org_id"],
            }).sort("path", 1).to_list(1000)

            snapshot = {
                key: value
                for key, value in snapshot_record.items()
                if key not in {"_id", "snapshot_id", "submission_id", "org_id", "created_at"}
            }
            snapshot["files"] = [
                {
                    "path": item["path"],
                    "content": item["content"],
                    "blob_sha": item.get("blob_sha"),
                    "size_bytes": item.get("size_bytes", 0),
                    "content_sha256": item.get("content_sha256"),
                }
                for item in stored_files
            ]
            snapshot["file_count"] = len(snapshot["files"])
            snapshot["repository_source"] = "uploaded_zip"

            if not snapshot["files"]:
                raise HTTPException(
                    409,
                    "The uploaded repository archive contains no stored source files. Upload it again.",
                )
        else:
            snapshot = await inspect_repo(document["github_url"])

        documentation_text = document.get("documentation_text", "") or ""
        documentation_source = (
            "student_upload" if document.get("document_name") else
            "submission_text" if documentation_text.strip() else
            "none"
        )

        result = analyse(
            snapshot,
            documentation_text,
            document.get("responsibilities", ""),
            documentation_source=documentation_source,
        )

        try:
            result["ai_assessment"] = await ai_assess(
                snapshot,
                result["evidence"],
                documentation_text,
                document.get("responsibilities", ""),
            )
        except Exception:
            logger.exception("AI assessment failed")
            result["ai_assessment"] = {
                "enabled": True,
                "status": "error",
                "message": (
                    "AI provider request failed. Deterministic findings "
                    "remain available."
                ),
            }

        result["assessment_sources"]["ai_assessment"] = {
            "status": result.get("ai_assessment", {}).get("status", "error"),
            "is_ai_generated": True,
            "advisory_only": True,
        }

        result["repository"] = {
            key: value
            for key, value in snapshot.items()
            if key != "files"
        }
        result["analysed_at"] = now().isoformat()

        old_analysis = document.get("analysis")
        update = {
            "$set": {
                "analysis": result,
                "status": "analysed",
                "updated_at": now(),
            }
        }

        if old_analysis:
            update["$push"] = {
                "analysis_history": {
                    "$each": [{
                        "analysis": old_analysis,
                        "archived_at": now(),
                        "reason": "Repository re-analysed",
                    }],
                    "$slice": -5,
                }
            }

        saved = await db.submissions.update_one(
            {
                "_id": document["_id"],
                "org_id": user["org_id"],
                "status": "analysing",
            },
            update,
        )
        if saved.modified_count == 0:
            raise HTTPException(
                409,
                "Submission changed while analysis was running. Reload and retry.",
            )

        await audit(user, "submission.analysed", sid, {
            "files": snapshot.get("file_count", 0),
            "commit_sha": snapshot.get("commit_sha"),
            "repository_source": snapshot.get("repository_source", "github_api"),
            "inspection_complete": result["summary"].get("inspection_complete"),
            "ai_status": result.get("ai_assessment", {}).get("status"),
        })

        return result

    except HTTPException:
        await db.submissions.update_one(
            {
                "_id": document["_id"],
                "org_id": user["org_id"],
                "status": "analysing",
            },
            {"$set": {"status": previous_status, "updated_at": now()}},
        )
        raise

    except RepositoryAccessError as exc:
        logger.warning("Repository retrieval unavailable for %s: %s", sid, exc)
        await db.submissions.update_one(
            {
                "_id": document["_id"],
                "org_id": user["org_id"],
                "status": "analysing",
            },
            {"$set": {"status": previous_status, "updated_at": now()}},
        )
        raise HTTPException(
            status_code=503,
            detail=(
                "Automatic GitHub retrieval is temporarily unavailable. "
                "Try again later or upload a repository ZIP archive. "
                f"Details: {str(exc)[:300]}"
            ),
        ) from None

    except ValueError as exc:
        logger.info("Invalid repository submission %s: %s", sid, exc)
        await db.submissions.update_one(
            {
                "_id": document["_id"],
                "org_id": user["org_id"],
                "status": "analysing",
            },
            {"$set": {"status": previous_status, "updated_at": now()}},
        )
        raise HTTPException(
            status_code=422,
            detail=str(exc)[:400],
        ) from None

    except Exception:
        logger.exception("Repository analysis failed for %s", sid)
        await db.submissions.update_one(
            {
                "_id": document["_id"],
                "org_id": user["org_id"],
                "status": "analysing",
            },
            {"$set": {"status": previous_status, "updated_at": now()}},
        )
        raise HTTPException(
            status_code=500,
            detail="Repository analysis encountered an internal error. Existing submission data was preserved.",
        ) from None


# ============================================================
# EVIDENCE REVIEW
# ============================================================

@app.patch("/api/submissions/{sid}/review")
async def review(
    sid: str,
    data: ReviewIn,
    user=Depends(require_roles("admin", "evaluator")),
):
    document = await get_organisation_submission(sid, user["org_id"])
    analysis = document.get("analysis")

    if not analysis:
        raise HTTPException(404, "Run analysis before reviewing evidence.")

    evidence = analysis.get("evidence", [])
    selected = next(
        (item for item in evidence if item.get("criterion_id") == data.criterion_id),
        None,
    )

    if selected is None:
        raise HTTPException(404, "Criterion not found.")

    # Update the specific evidence item; the evaluator decision is separate
    # from the system's deterministic status.
    selected["evaluator_status"] = data.status
    selected["evaluator_note"] = data.evaluator_note.strip()
    selected["reviewed_by"] = str(user["_id"])
    selected["reviewer_name"] = user.get("name", "")
    selected["reviewed_at"] = now().isoformat()

    all_reviewed = review_complete(analysis)
    new_status = "reviewed" if all_reviewed else "analysed"

    result = await db.submissions.update_one(
        {
            "_id": document["_id"],
            "org_id": user["org_id"],
            "analysis.analysed_at": analysis.get("analysed_at"),
        },
        {
            "$set": {
                "analysis.evidence": evidence,
                "status": new_status,
                "updated_at": now(),
            }
        },
    )

    if result.modified_count == 0:
        raise HTTPException(
            409,
            "The analysis changed during review. Reload and try again.",
        )

    await audit(user, "evidence.reviewed", sid, {
        "criterion_id": data.criterion_id,
        "status": data.status,
    })

    return {
        "message": "Review saved successfully.",
        "analysis": analysis,
        "review_status": new_status,
    }


# ============================================================
# QUESTION REVIEW
# ============================================================

@app.patch("/api/submissions/{sid}/questions")
async def review_question(
    sid: str,
    data: QuestionReviewIn,
    user=Depends(require_roles("admin", "evaluator")),
):
    document = await get_organisation_submission(sid, user["org_id"])
    analysis = document.get("analysis")

    if not analysis:
        raise HTTPException(404, "Submission analysis not found.")

    questions = analysis.get("questions", [])
    selected = next(
        (item for item in questions if item.get("id") == data.question_id),
        None,
    )

    if selected is None:
        raise HTTPException(404, "Question not found.")

    if data.edited_question is not None:
        selected["question"] = data.edited_question

    selected["approved"] = data.approved
    selected["reviewed_by"] = str(user["_id"])
    selected["reviewer_name"] = user.get("name", "")
    selected["reviewed_at"] = now().isoformat()

    result = await db.submissions.update_one(
        {
            "_id": document["_id"],
            "org_id": user["org_id"],
            "analysis.analysed_at": analysis.get("analysed_at"),
        },
        {"$set": {"analysis.questions": questions, "updated_at": now()}},
    )

    if result.modified_count == 0:
        raise HTTPException(409, "Analysis changed. Reload and try again.")

    await audit(user, "question.reviewed", sid, {
        "question_id": data.question_id,
        "approved": data.approved,
    })

    return {"questions": questions}


# ============================================================
# REPORT
# ============================================================

@app.get("/api/submissions/{sid}/report")
async def report(
    sid: str,
    user=Depends(require_roles("admin", "evaluator")),
):
    document = await get_organisation_submission(sid, user["org_id"])
    analysis = document.get("analysis")

    if not analysis:
        raise HTTPException(404, "Run analysis before generating a report.")

    try:
        pdf = build_report(document, analysis)
    except Exception:
        logger.exception("PDF report generation failed")
        raise HTTPException(500, "Could not generate evaluation report.") from None

    report_status = "final" if review_complete(analysis) else "provisional"
    await audit(user, "report.generated", sid, {
        "report_status": report_status,
    })

    return StreamingResponse(
        BytesIO(pdf),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="internproof-{sid}.pdf"',
            "Cache-Control": "no-store",
            "X-InternProof-Report-Status": report_status,
        },
    )


# ============================================================
# DASHBOARD
# ============================================================

@app.get("/api/dashboard")
async def dashboard(user=Depends(current_user)):
    org_id = user["org_id"]

    cohorts_count = await db.cohorts.count_documents({"org_id": org_id})
    submissions_count = await db.submissions.count_documents({"org_id": org_id})
    analysed_count = await db.submissions.count_documents({
        "org_id": org_id,
        "analysis": {"$ne": None},
    })
    reviewed_count = await db.submissions.count_documents({
        "org_id": org_id,
        "status": "reviewed",
    })

    return {
        "cohorts": cohorts_count,
        "submissions": submissions_count,
        "analysed": analysed_count,
        "reviewed": reviewed_count,
    }


# ============================================================
# AUDIT
# ============================================================

@app.get("/api/audit")
async def audit_log(user=Depends(require_roles("admin", "evaluator"))):
    rows = await db.audit.find({
        "org_id": user["org_id"],
    }).sort("created_at", -1).to_list(200)

    return [safe_doc(row) for row in rows]


# ============================================================
# TEAM INVITATIONS
# ============================================================

@app.post("/api/team/invitations")
async def invite_evaluator(
    data: InvitationCreateIn,
    user=Depends(require_roles("admin")),
):
    email = str(data.email).strip().lower()

    if await db.users.find_one({"email": email}):
        raise HTTPException(409, "This email already has an account.")

    raw_token = token_urlsafe(32)
    token_hash = hash_invitation_token(raw_token)
    expiry = utc_now() + timedelta(days=7)

    try:
        await db.invitations.insert_one({
            "email": email,
            "org_id": user["org_id"],
            "organisation": user.get("organisation", ""),
            "token_hash": token_hash,
            "role": "evaluator",
            "created_by": str(user["_id"]),
            "expires_at": expiry,
            "created_at": now(),
        })
    except DuplicateKeyError:
        raise HTTPException(409, "An invitation already exists.") from None

    await audit(user, "team.invitation.created", email)

    return {
        "invitation_token": raw_token,
        "email": email,
        "expires_at": expiry.isoformat(),
        "note": "Share this one-time token securely. Email delivery is not configured.",
    }


@app.post("/api/team/accept")
async def accept_invitation(
    data: RegisterIn,
    token: str = Query(min_length=20, max_length=200),
):
    email = str(data.email).strip().lower()
    token_hash = hash_invitation_token(token)

    # Atomic one-time consumption: only one request can claim this token.
    invitation = await db.invitations.find_one_and_delete({
        "token_hash": token_hash,
        "email": email,
        "expires_at": {"$gt": utc_now()},
    })

    if not invitation:
        raise HTTPException(
            404,
            "Invitation is invalid, expired or does not match this email.",
        )

    user = {
        "name": data.name.strip(),
        "email": email,
        "password_hash": hash_password(data.password),
        "organisation": invitation.get("organisation", ""),
        "org_id": invitation["org_id"],
        "role": "evaluator",
        "active": True,
        "token_version": 0,
        "created_at": now(),
    }

    try:
        result = await db.users.insert_one(user)
        user["_id"] = result.inserted_id
    except DuplicateKeyError:
        raise HTTPException(409, "This email already has an account.") from None
    except Exception:
        logger.exception("Evaluator account creation failed")
        raise HTTPException(
            500,
            "Could not create evaluator account. Ask the administrator for a new invitation.",
        ) from None

    return make_auth_response(user)
