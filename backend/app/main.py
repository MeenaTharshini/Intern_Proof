from time import monotonic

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
    Request,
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
    AcceptIn,
)
from .security import (
    hash_password,
    verify_password,
    make_token,
    current_user,
    require_roles,
)
from .utils import now, safe_doc, safe_user, oid, ensure_open
from .analysis import inspect_repo, analyse, ai_assess, resolve_commit
from .reports import build_report
from .workflow import router as workflow_router

from .assessment import router as assessment_router
from .quality_analysis import (
    analyze_python_complexity,
    analyze_maintainability,
)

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


app.include_router(workflow_router)
app.include_router(assessment_router)

# In-process throttles are a lightweight fallback. For multi-worker or
# multi-instance production deployments, move these counters to Redis or a
# shared rate-limit service.
failed_logins: dict = {}
submission_attempts: dict = {}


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


async def archive_work(doc):
    if doc.get("student_answers") or doc.get("viva"):
        await db.submissions.update_one({"_id": doc["_id"]}, {"$push": {"work_history": {
            "answers": doc.get("student_answers"), "viva": doc.get("viva"), "archived_at": now()}}})


def review_complete(analysis):
    evidence = analysis.get("evidence", [])
    return bool(evidence) and all(
        item.get("evaluator_status") in ALLOWED_REVIEW_STATUSES
        for item in evidence
    )


def analysis_documentation(document):
    """Build labelled analysis input without overwriting student documentation."""
    sections = []

    student_text = document.get(
        "student_documentation_text",
        document.get("documentation_text", ""),
    )
    if student_text:
        sections.append(
            "STUDENT-SUBMITTED DOCUMENTATION\n" + str(student_text)
        )

    supplementary = document.get("evaluator_supplementary_documents", [])
    if not isinstance(supplementary, list):
        supplementary = []

    for item in supplementary:
        if not isinstance(item, dict):
            continue
        text = item.get("extracted_text", "")
        if text:
            sections.append(
                "EVALUATOR-SUPPLIED SUPPLEMENTARY DOCUMENTATION\n"
                + str(text)
            )

    return "\n\n".join(sections)

def analyze_repository_quality(snapshot):
    """
    Run static Python code-quality checks on inspected repository files.
    Submitted source code is parsed, never executed.
    """

    MAX_PYTHON_FILES = 50
    MAX_TOTAL_SOURCE_BYTES = 2 * 1024 * 1024
    MAX_ITEMS_PER_RESULT = 100

    files = snapshot.get("files", [])
    quality_files = []
    warnings = []

    scanned = 0
    skipped = 0
    total_bytes = 0

    for item in files:
        if not isinstance(item, dict):
            continue

        path = item.get("path", "")
        content = item.get("content", "")

        if not isinstance(path, str) or not path.lower().endswith(".py"):
            continue

        if not isinstance(content, str):
            skipped += 1
            continue

        source_size = len(content.encode("utf-8"))

        if scanned >= MAX_PYTHON_FILES:
            skipped += 1
            continue

        if total_bytes + source_size > MAX_TOTAL_SOURCE_BYTES:
            skipped += 1
            continue

        total_bytes += source_size
        scanned += 1

        try:
            complexity = analyze_python_complexity(content)
            maintainability = analyze_maintainability(content)

            complexity_functions = complexity.get("functions", [])
            maintainability_metrics = maintainability.get("metrics", {})
            maintainability_findings = maintainability.get("findings", [])

            quality_files.append({
                "path": path,
                "complexity": {
                    **complexity,
                    "functions": complexity_functions[:MAX_ITEMS_PER_RESULT],
                    "truncated": (
                        len(complexity_functions) > MAX_ITEMS_PER_RESULT
                    ),
                },
                "maintainability": {
                    **maintainability,
                    "metrics": {
                        "functions": maintainability_metrics.get(
                            "functions", []
                        )[:MAX_ITEMS_PER_RESULT],
                        "classes": maintainability_metrics.get(
                            "classes", []
                        )[:MAX_ITEMS_PER_RESULT],
                    },
                    "findings": maintainability_findings[
                        :MAX_ITEMS_PER_RESULT
                    ],
                    "truncated": (
                        len(maintainability_findings) > MAX_ITEMS_PER_RESULT
                        or len(maintainability_metrics.get("functions", []))
                        > MAX_ITEMS_PER_RESULT
                        or len(maintainability_metrics.get("classes", []))
                        > MAX_ITEMS_PER_RESULT
                    ),
                },
            })

        except Exception:
            logger.exception("Code quality analysis failed for %s", path)
            warnings.append({
                "path": path,
                "message": "Code quality analysis failed for this file.",
            })

    return {
        "status": "success",
        "scanned_python_files": scanned,
        "skipped_python_files": skipped,
        "total_source_bytes": total_bytes,
        "files": quality_files,
        "warnings": warnings,
    }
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
    except Exception:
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

    if settings.jwt_secret == "CHANGE_ME_BEFORE_DEPLOYMENT":
        raise HTTPException(503, "Set JWT_SECRET in backend/.env, then restart.")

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


async def checked_login(data: LoginIn):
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



@app.post("/api/auth/login")
async def login(data: LoginIn, request: Request):
    email = str(data.email).strip().lower()
    ip = request.client.host if request.client else "unknown"
    t = monotonic()
    limits = (((ip, email), 5), (email, 50))

    for key, limit in limits:
        recent = [x for x in failed_logins.get(key, []) if t - x < 900]
        failed_logins[key] = recent
        if len(recent) >= limit:
            raise HTTPException(
                429,
                "Too many failed attempts. Try again in 15 minutes.",
            )

    try:
        result = await checked_login(data)
    except HTTPException as exc:
        if exc.status_code == 401:
            for key, _ in limits:
                failed_logins.setdefault(key, []).append(t)
        raise

    # A successful login clears only the IP/email bucket. The email-wide
    # bucket is also cleared so legitimate users are not penalised later.
    for key, _ in limits:
        failed_logins.pop(key, None)
    return result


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

    # Detect hybrid configuration from fields explicitly supplied
    # by the client, not from Pydantic's default values.
    hybrid_fields = {
        "project_type",
        "assessment_tracks",
        "project_specific_criteria",
    }

    is_hybrid = bool(
        data.model_fields_set.intersection(hybrid_fields)
    )

    if is_hybrid:
        project_type = payload["project_type"]
        custom_criteria = payload.get(
            "project_specific_criteria",
            [],
        )

        try:
            rubric_snapshot = build_rubric_snapshot(
                project_type,
                custom_criteria if custom_criteria else None,
            )
        except (ValueError, TypeError) as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid hybrid rubric configuration: {exc}",
            ) from None

        rubric_version = RUBRIC_VERSION

        # Preserve the exact tracks and rubric selected at creation.
        rubric_snapshot["assessment_tracks"] = payload[
            "assessment_tracks"
        ]

        rubric_snapshot["project_type"] = project_type

    else:
        # Legacy v4.1 cohorts must not silently become hybrid cohorts.
        rubric_version = "legacy-v1"

        rubric_snapshot = {
            "version": rubric_version,
            "legacy_criteria": payload.get("criteria", []),
        }

    cohort = {
        **payload,
        "rubric_version": rubric_version,
        "rubric_snapshot": rubric_snapshot,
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

    await audit(
        user,
        "cohort.created",
        result.inserted_id,
        {
            "rubric_version": rubric_version,
            "project_type": payload.get("project_type")
            if is_hybrid else "legacy",
        },
    )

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
async def submit(data: SubmissionIn, request: Request):
    cohort = await db.cohorts.find_one({
        "public_token": data.cohort_token,
        "status": "active",
    })

    if not cohort:
        raise HTTPException(404, "Submission link is invalid or inactive.")

    ensure_deadline_active(cohort.get("deadline"))

    if await db.submissions.find_one({"org_id": cohort["org_id"], "cohort_id": str(cohort["_id"]),
                                      "email": str(data.email).strip().lower()}):
        raise HTTPException(409, "A submission already exists for this email in this cohort.")
    key, t = ("submit", request.client.host if request.client else "unknown"), monotonic()
    recent_submissions = [
        x for x in submission_attempts.get(key, []) if t - x < 3600
    ]
    submission_attempts[key] = recent_submissions
    if len(recent_submissions) >= 60:
        raise HTTPException(
            429,
            "Too many submissions from this network. Try again later.",
        )

    try:
        commit_sha = await resolve_commit(str(data.github_url))
    except Exception:
        raise HTTPException(422, "Could not read the repository. Check it is public and not empty, or retry later.") from None

    submission = {
        "commit_sha": commit_sha,
        "repository_commit_sha": commit_sha,
        "submission_version": 1,
        "claims": [
            claim.model_dump(mode="json")
            if hasattr(claim, "model_dump")
            else claim
            for claim in getattr(data, "claims", [])
        ],
        "intern_name": data.intern_name.strip(),
        "email": str(data.email).strip().lower(),
        "title": data.title.strip(),
        "description": data.description.strip(),
        "github_url": str(data.github_url),
        "github_username": data.github_username.strip().lstrip("@"),
        "technologies": data.technologies,
        "responsibilities": data.responsibilities.strip(),
        # Keep the student's original documentation immutable and distinct
        # from documents later supplied by an evaluator.
        "student_documentation_text": data.documentation_text.strip(),
        "documentation_text": data.documentation_text.strip(),  # legacy compatibility
        "evaluator_supplementary_documents": [],
        "cohort_rubric_version": cohort.get("rubric_version", "legacy-v1"),
        "cohort_rubric_snapshot": cohort.get("rubric_snapshot", {}),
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

    submission_attempts.setdefault(key, []).append(t)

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
    cohort = await db.cohorts.find_one({"_id": oid(document["cohort_id"])}) or {}
    return {
        **safe_doc(document),
        "cohort_criteria": cohort.get("criteria") or [],
        "cohort_rubric_version": document.get("cohort_rubric_version", "legacy-v1"),
        "cohort_rubric_snapshot": document.get(
            "cohort_rubric_snapshot",
            cohort.get("rubric_snapshot", {}),
        ),
    }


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
    ensure_open(document)
    if document.get("status") == "analysing":
        raise HTTPException(409, "Wait for the analysis to finish.")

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
    await archive_work(document)

    supplementary_document = {
        "document_id": token_urlsafe(18),
        "document_name": filename,
        "sha256": digest,
        "extracted_text": extracted,
        "uploaded_by": str(user["_id"]),
        "uploaded_by_name": user.get("name", ""),
        "uploaded_at": now(),
        "source": "evaluator_supplementary",
    }

    await db.submissions.update_one(
        {
            "_id": document["_id"],
            "org_id": user["org_id"],
        },
        {
            "$push": {
                "evaluator_supplementary_documents": supplementary_document,
            },
            "$set": {
                "updated_at": now(),
                "status": "submitted",
            },
            "$inc": {"submission_version": 1},
            "$unset": {
                "analysis": "",
                "assessment": "",
                "student_answers": "",
                "viva": "",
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
        "message": "Evaluator supplementary document added successfully. Student-submitted documentation was preserved.",
        "characters": len(extracted),
        "filename": filename,
        "sha256": digest,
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
    ensure_open(document)

    # Claim the analysis operation so two evaluators cannot start it
    # simultaneously for the same submission.
    claimed = await db.submissions.find_one_and_update(
        {
            "_id": document["_id"],
            "org_id": user["org_id"],
            "$or": [{"status": {"$ne": "analysing"}},
                    {"updated_at": {"$lt": now() - timedelta(minutes=10)}}],
        },
        {"$set": {"status": "analysing", "updated_at": now()}},
        return_document=ReturnDocument.AFTER,
    )

    if not claimed:
        raise HTTPException(409, "Analysis is already running.")

    try:
        snapshot = await inspect_repo(document["github_url"], document.get("commit_sha"))

        result = analyse(
            snapshot,
            analysis_documentation(document),
            document.get("responsibilities", ""),
        )
        result["code_quality"] = analyze_repository_quality(snapshot)

        try:
            result["ai_assessment"] = await ai_assess(
                snapshot,
                result["evidence"],
                analysis_documentation(document),
                document.get("responsibilities", ""),
            )
        except Exception:
            logger.exception("AI assessment failed")
            result["ai_assessment"] = {
                "enabled": True,
                "status": "error",
                "message": "AI provider request failed. Deterministic findings remain available.",
            }

        result["repository"] = {
            key: value
            for key, value in snapshot.items()
            if key != "files"
        }
        result["analysed_at"] = now().isoformat()

        await archive_work(await get_organisation_submission(sid, user["org_id"]))
        old_analysis = document.get("analysis")
        update = {
            "$set": {
                "analysis": result,
                "assessment": None,
                "student_answers": [],
                "viva": None,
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
        if not saved.matched_count:
            raise HTTPException(409, "The submission changed during analysis. Run it again.")

        await audit(user, "submission.analysed", sid, {
            "files": snapshot.get("file_count", 0),
            "commit_sha": snapshot.get("commit_sha"),
            "inspection_complete": result["summary"].get("inspection_complete"),
        })

        return result

    except HTTPException:
        await db.submissions.update_one(
            {"_id": document["_id"], "org_id": user["org_id"], "status": "analysing"},
            {"$set": {"status": "submitted", "updated_at": now()}},
        )
        raise

    except Exception:
        logger.exception("Repository analysis failed for %s", sid)
        await db.submissions.update_one(
            {"_id": document["_id"], "org_id": user["org_id"], "status": "analysing"},
            {"$set": {"status": "submitted", "updated_at": now()}},
        )
        raise HTTPException(
            422,
            "Repository analysis failed. Check repository access and try again.",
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
    ensure_open(document)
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
                "assessment": None,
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
    ensure_open(document)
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
        {"$set": {"analysis.questions": questions, "assessment": None, "updated_at": now(),
                  **({"status": "reviewed"} if document.get("assessment") else {})}},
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

    await audit(user, "report.generated", sid, {
        "report_status": "final" if review_complete(analysis) else "provisional",
    })

    return StreamingResponse(
        BytesIO(pdf),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="internproof-{sid}.pdf"',
            "Cache-Control": "no-store",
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
        "status": {"$in": ["reviewed", "answers_submitted", "finalized"]},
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
    data: AcceptIn,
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


@app.patch("/api/team/{uid}/deactivate")
async def deactivate(uid: str, user=Depends(require_roles("admin"))):
    result = await db.users.update_one(
        {"_id": oid(uid), "org_id": user["org_id"], "role": "evaluator"},
        {"$set": {"active": False}},
    )
    if not result.matched_count:
        raise HTTPException(404, "Evaluator not found.")
    await audit(user, "team.deactivated", uid)
    return {"message": "Evaluator deactivated."}


@app.get("/api/team")
async def team(user=Depends(require_roles("admin"))):
    rows = await db.users.find({"org_id": user["org_id"], "role": "evaluator", "active": True}).to_list(100)
    return [safe_user(row) for row in rows]
