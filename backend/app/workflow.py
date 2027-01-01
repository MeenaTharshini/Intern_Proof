"""Student answers, final assessment and admin corrections.

Legacy v4.1 workflow:
- Student response links and written answers
- Evaluator answer reviews
- Five-dimension competency rubric
- Cohort-specific weighted criteria
- Contribution inspection
- Live code viva
- Admin reopening and deletion

The separate hybrid company/academic assessment workflow belongs
in assessments.py and must not overwrite this legacy assessment.
"""

from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .analysis import inspect_repo, commit_history, _redact
from .db import db
from .viva import pick
from .security import require_roles
from .utils import now, oid, ensure_open


router = APIRouter(prefix="/api")

staff = require_roles("admin", "evaluator")
admin = require_roles("admin")


# ---------------------------------------------------------------------
# Legacy v4.1 competency rubric
# ---------------------------------------------------------------------

DIMENSIONS = {
    "implementation_understanding",
    "technical_reasoning",
    "problem_solving",
    "individual_contribution",
    "documentation_evidence",
}

RECOMMENDATIONS = {
    "Meets expectations",
    "Partially meets expectations",
    "Does not yet meet expectations",
}


# ---------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------

class Answers(BaseModel):
    answers: dict[str, str] = Field(min_length=1)


class AnswerReview(BaseModel):
    decision: Literal[
        "Demonstrates understanding",
        "Partially demonstrates understanding",
        "Insufficient explanation",
    ]

    note: str = Field(min_length=8, max_length=2000)


class Rating(BaseModel):
    rating: int = Field(ge=1, le=4)
    rationale: str = Field(min_length=10, max_length=2000)


class Final(BaseModel):
    answer_reviews: dict[str, AnswerReview]
    rubric: dict[str, Rating]

    recommendation: Literal[
        "Meets expectations",
        "Partially meets expectations",
        "Does not yet meet expectations",
    ]

    conclusion: str = Field(min_length=30, max_length=4000)

    criteria: dict[str, Rating] = Field(default_factory=dict)


class VivaResult(BaseModel):
    rating: int = Field(ge=1, le=4)
    note: str = Field(min_length=10, max_length=2000)


# ---------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------

def approved(doc):
    """Return evaluator-approved questions indexed by question ID."""

    analysis = doc.get("analysis") or {}
    questions = analysis.get("questions") or []

    result = {}

    for question in questions:
        if not isinstance(question, dict):
            continue

        question_id = question.get("id")
        question_text = question.get("question")

        if (
            question.get("approved") is True
            and isinstance(question_id, str)
            and question_id.strip()
            and isinstance(question_text, str)
            and question_text.strip()
        ):
            result[question_id] = question_text

    return result


def response_token_hash(token: str) -> str:
    """Hash a response token before using it in a database query."""

    return sha256(token.encode("utf-8")).hexdigest()


def valid_rating_map(ratings: dict, expected: set, label: str):
    """Validate that every expected criterion has a rating."""

    if set(ratings) != expected:
        raise HTTPException(
            status_code=422,
            detail=f"Review every {label}.",
        )


def evidence_review_complete(evidence: list) -> bool:
    """Check whether every deterministic evidence finding was reviewed."""

    if not evidence:
        return False

    for finding in evidence:
        if not isinstance(finding, dict):
            return False

        status = finding.get("evaluator_status")

        if status in (None, "", "Pending"):
            return False

    return True


def validate_cohort_weights(criteria: list) -> dict:
    """Validate legacy cohort criteria and return their weights."""

    weights = {}

    for criterion in criteria:
        if not isinstance(criterion, dict):
            raise HTTPException(
                status_code=409,
                detail="The cohort rubric contains an invalid criterion.",
            )

        name = criterion.get("name")
        weight = criterion.get("weight")

        if not isinstance(name, str) or not name.strip():
            raise HTTPException(
                status_code=409,
                detail="A cohort criterion has no valid name.",
            )

        if name in weights:
            raise HTTPException(
                status_code=409,
                detail="The cohort rubric contains duplicate criterion names.",
            )

        if (
            isinstance(weight, bool)
            or not isinstance(weight, (int, float))
            or weight <= 0
        ):
            raise HTTPException(
                status_code=409,
                detail=f"The weight for '{name}' must be positive.",
            )

        weights[name] = weight

    return weights


async def mine(sid, user):
    """Fetch a submission belonging to the evaluator's organisation."""

    try:
        submission_id = oid(sid)
    except (ValueError, TypeError):
        raise HTTPException(404, "Submission not found.")

    doc = await db.submissions.find_one({
        "_id": submission_id,
        "org_id": user["org_id"],
    })

    if not doc:
        raise HTTPException(404, "Submission not found.")

    return doc


async def log(user, action, sid):
    """Write an organisation-scoped audit entry."""

    await db.audit.insert_one({
        "org_id": user["org_id"],
        "actor_id": str(user["_id"]),
        "actor": user.get("name", ""),
        "action": action,
        "target": sid,
        "details": {},
        "created_at": now(),
    })


async def by_token(token):
    """Resolve and validate a student's response token."""

    if not isinstance(token, str) or not 20 <= len(token) <= 200:
        raise HTTPException(
            404,
            "This response link is invalid or was replaced.",
        )

    doc = await db.submissions.find_one({
        "response_token_hash": response_token_hash(token)
    })

    if not doc:
        raise HTTPException(
            404,
            "This response link is invalid or was replaced.",
        )

    if doc.get("assessment"):
        raise HTTPException(
            409,
            "This assessment is finalised.",
        )

    if doc.get("status") == "analysing":
        raise HTTPException(
            409,
            "Your project is being analysed. Try again in a few minutes.",
        )

    if doc.get("student_answers"):
        raise HTTPException(
            409,
            "You have already submitted your answers.",
        )

    if not approved(doc):
        raise HTTPException(
            409,
            "No approved questions are available yet.",
        )

    return doc


# ---------------------------------------------------------------------
# Student response link
# ---------------------------------------------------------------------

@router.post("/submissions/{sid}/response-link")
async def response_link(sid: str, user=Depends(staff)):
    doc = await mine(sid, user)
    ensure_open(doc)

    if doc.get("assessment"):
        raise HTTPException(
            409,
            "This assessment has already been finalised.",
        )

    if not approved(doc):
        raise HTTPException(
            409,
            "Approve at least one question before creating a response link.",
        )

    token = token_urlsafe(32)
    token_hash = response_token_hash(token)

    # Replace any previous token atomically.
    saved = await db.submissions.update_one(
        {
            "_id": doc["_id"],
            "org_id": user["org_id"],
            "assessment": None,
            "status": {"$ne": "analysing"},
        },
        {
            "$set": {
                "response_token_hash": token_hash,
                "response_token_created_at": now(),
            }
        },
    )

    if not saved.modified_count:
        raise HTTPException(
            409,
            "The submission changed. Reload and try again.",
        )

    await log(user, "response_link.created", sid)

    return {
        "path": f"/respond/{token}",
    }


# ---------------------------------------------------------------------
# Public student response endpoints
# ---------------------------------------------------------------------

@router.get("/public/responses/{token}")
async def questions(token: str):
    doc = await by_token(token)

    return {
        "title": doc.get("title", ""),
        "questions": [
            {
                "id": question_id,
                "question": question,
            }
            for question_id, question in approved(doc).items()
        ],
    }


@router.post("/public/responses/{token}")
async def answer(token: str, data: Answers):
    doc = await by_token(token)

    wanted = approved(doc)

    # The student must answer exactly the approved questions.
    if set(data.answers) != set(wanted):
        raise HTTPException(
            422,
            "Answer every approved question.",
        )

    for answer_text in data.answers.values():
        if (
            not isinstance(answer_text, str)
            or not 30 <= len(answer_text.strip()) <= 5000
        ):
            raise HTTPException(
                422,
                "Every answer must contain 30 to 5000 characters.",
            )

    rows = [
        {
            "question_id": question_id,
            "question": wanted[question_id],
            "answer": data.answers[question_id].strip(),
        }
        for question_id in wanted
    ]

    # Conditional update prevents duplicate submissions if two requests
    # arrive at approximately the same time.
    saved = await db.submissions.update_one(
        {
            "_id": doc["_id"],
            "response_token_hash": response_token_hash(token),
            "assessment": None,
            "status": {"$ne": "analysing"},
            "$or": [
                {"student_answers": None},
                {"student_answers": {"$exists": False}},
                {"student_answers": []},
            ],
        },
        {
            "$set": {
                "student_answers": rows,
                "status": "answers_submitted",
                "answers_submitted_at": now(),
            }
        },
    )

    if not saved.modified_count:
        raise HTTPException(
            409,
            "Answers were already submitted or this response link was replaced.",
        )

    return {
        "message": "Answers submitted.",
    }


# ---------------------------------------------------------------------
# Evaluator final assessment
# ---------------------------------------------------------------------

@router.post("/submissions/{sid}/finalize")
async def finalize(sid: str, data: Final, user=Depends(staff)):
    doc = await mine(sid, user)
    ensure_open(doc)

    if doc.get("assessment"):
        raise HTTPException(
            409,
            "This assessment has already been finalised.",
        )

    analysis = doc.get("analysis") or {}

    if not isinstance(analysis, dict):
        raise HTTPException(
            409,
            "Repository analysis is unavailable.",
        )

    evidence = analysis.get("evidence") or []
    wanted = approved(doc)

    if not evidence_review_complete(evidence):
        raise HTTPException(
            409,
            "Review every evidence finding first.",
        )

    # Ensure that all approved questions have corresponding answers.
    answered = {
        item.get("question_id"): item.get("question")
        for item in (doc.get("student_answers") or [])
        if isinstance(item, dict)
    }

    if (
        not wanted
        or any(answered.get(question_id) != question for question_id, question in wanted.items())
    ):
        raise HTTPException(
            409,
            "Approve questions and collect answers to all of them first.",
        )

    # Every student answer must have an evaluator review.
    valid_rating_map(
        data.answer_reviews,
        set(wanted),
        "student answers",
    )

    # Preserve the five legacy competency dimensions.
    valid_rating_map(
        data.rubric,
        DIMENSIONS,
        "five rubric dimensions",
    )

    cohort_id = doc.get("cohort_id")

    if not cohort_id:
        raise HTTPException(
            409,
            "The submission has no associated cohort.",
        )

    try:
        cohort_object_id = oid(cohort_id)
    except (ValueError, TypeError):
        raise HTTPException(
            409,
            "The submission's cohort reference is invalid.",
        )

    cohort = await db.cohorts.find_one({
        "_id": cohort_object_id,
        "org_id": user["org_id"],
    })

    if not cohort:
        raise HTTPException(
            409,
            "The associated cohort could not be found.",
        )

    weights = validate_cohort_weights(
        cohort.get("criteria") or []
    )

    valid_rating_map(
        data.criteria,
        set(weights),
        "cohort criteria",
    )

    total_weight = sum(weights.values())

    if weights and total_weight <= 0:
        raise HTTPException(
            409,
            "The cohort rubric has invalid total weight.",
        )

    weighted_score = (
        round(
            sum(
                data.criteria[name].rating * weight
                for name, weight in weights.items()
            ) / total_weight,
            2,
        )
        if weights
        else None
    )

    finalized_at = now()

    assessment = {
        "weighted_score": weighted_score,
        **data.model_dump(),
        "finalized_by": user.get("name", ""),
        "finalized_by_id": str(user["_id"]),
        "finalized_at": finalized_at.isoformat(),
        "assessment_version": "legacy-v1",
    }

    # Compare the analysis timestamp and answer snapshot before saving.
    # This prevents finalising against stale data if the submission
    # changes while the evaluator is working.
    query = {
        "_id": doc["_id"],
        "org_id": user["org_id"],
        "status": {"$ne": "analysing"},
        "assessment": None,
        "student_answers": doc.get("student_answers"),
        "commit_sha": doc.get("commit_sha"),
        "analysis.analysed_at": analysis.get("analysed_at"),
    }

    saved = await db.submissions.update_one(
        query,
        {
            "$set": {
                "assessment": assessment,
                "status": "finalized",
            },
            "$unset": {
                "response_token_hash": "",
                "response_token_created_at": "",
            },
        },
    )

    if not saved.modified_count:
        raise HTTPException(
            409,
            "The submission changed or was already finalised. Reload and try again.",
        )

    await log(user, "assessment.finalized", sid)

    return assessment


# ---------------------------------------------------------------------
# Request student resubmission
# ---------------------------------------------------------------------

@router.post("/submissions/{sid}/resubmit")
async def resubmit(sid: str, user=Depends(staff)):
    doc = await mine(sid, user)
    ensure_open(doc)

    if doc.get("assessment"):
        raise HTTPException(
            409,
            "A finalised assessment must be reopened by an administrator.",
        )

    answers = doc.get("student_answers") or []

    update = {
        "$set": {
            "student_answers": [],
            "status": "reviewed",
        },
        "$unset": {
            "response_token_hash": "",
            "response_token_created_at": "",
        },
    }

    if answers:
        update["$push"] = {
            "answer_history": {
                "answers": answers,
                "archived_at": now(),
                "archived_by": str(user["_id"]),
                "reason": "resubmission_requested",
            }
        }

    saved = await db.submissions.update_one(
        {
            "_id": doc["_id"],
            "org_id": user["org_id"],
            "assessment": None,
            "student_answers": answers,
        },
        update,
    )

    if not saved.modified_count:
        raise HTTPException(
            409,
            "The submission changed. Reload and try again.",
        )

    await log(user, "answers.resubmission_requested", sid)

    return {
        "message": "The student can answer again. Generate a new response link.",
    }


# ---------------------------------------------------------------------
# Individual contribution and commit inspection
# ---------------------------------------------------------------------

@router.post("/submissions/{sid}/contributions")
async def contributions(sid: str, user=Depends(staff)):
    doc = await mine(sid, user)
    ensure_open(doc)

    if doc.get("assessment"):
        raise HTTPException(
            409,
            "Reopen the assessment before changing contribution evidence.",
        )

    github_url = doc.get("github_url")
    github_username = doc.get("github_username")

    if not github_url or not github_username:
        raise HTTPException(
            409,
            "This submission has no GitHub URL or GitHub username.",
        )

    try:
        found = await commit_history(
            github_url,
            doc.get("commit_sha"),
            github_username,
        )
    except Exception:
        raise HTTPException(
            502,
            "Could not read commit history. Try again later.",
        )

    if not isinstance(found, dict):
        raise HTTPException(
            502,
            "The commit history response was invalid.",
        )

    recent = found.get("recent") or []

    if not isinstance(recent, list):
        recent = []

    # Retain existing non-commit questions.
    analysis = doc.get("analysis") or {}
    existing_questions = analysis.get("questions") or []

    kept_questions = [
        question
        for question in existing_questions
        if (
            isinstance(question, dict)
            and not str(question.get("id", "")).startswith("C-")
        )
    ]

    commit_questions = []

    for commit in recent[:2]:
        if not isinstance(commit, dict):
            continue

        commit_sha = commit.get("sha")
        message = commit.get("message", "")

        if not isinstance(commit_sha, str) or not commit_sha:
            continue

        if not isinstance(message, str):
            message = ""

        # Keep generated questions bounded.
        message = message[:300]

        commit_questions.append({
            "id": f"C-{commit_sha}",
            "type": "Commit",
            "approved": False,
            "question": (
                f'In commit {commit_sha} ("{message}"), '
                "what did you change and why?"
            ),
        })

    update = {
        "$set": {
            "contributions": found,
        }
    }

    if isinstance(analysis, dict) and analysis:
        update["$set"]["analysis.questions"] = (
            kept_questions + commit_questions
        )

        # The approved question set may have changed. Archive existing
        # answers and require a fresh response to the updated questions.
        old_answers = doc.get("student_answers") or []

        if old_answers:
            update["$push"] = {
                "answer_history": {
                    "answers": old_answers,
                    "archived_at": now(),
                    "archived_by": str(user["_id"]),
                    "reason": "contribution_questions_updated",
                }
            }

            update["$set"]["student_answers"] = []
            update["$set"]["status"] = "reviewed"

            update["$unset"] = {
                "response_token_hash": "",
                "response_token_created_at": "",
            }

    saved = await db.submissions.update_one(
        {
            "_id": doc["_id"],
            "org_id": user["org_id"],
            "assessment": None,
        },
        update,
    )

    if not saved.modified_count:
        raise HTTPException(
            409,
            "The submission changed. Reload and try again.",
        )

    await log(user, "contributions.inspected", sid)

    return found


# ---------------------------------------------------------------------
# Admin assessment reopening
# ---------------------------------------------------------------------

@router.post("/submissions/{sid}/reopen")
async def reopen(sid: str, user=Depends(admin)):
    doc = await mine(sid, user)

    assessment = doc.get("assessment")

    if not assessment:
        raise HTTPException(
            409,
            "There is no finalised assessment to reopen.",
        )

    saved = await db.submissions.update_one(
        {
            "_id": doc["_id"],
            "org_id": user["org_id"],
            "assessment": assessment,
        },
        {
            "$set": {
                "assessment": None,
                "status": "reviewed",
                "assessment_reopened_at": now(),
                "assessment_reopened_by": str(user["_id"]),
            },
            "$push": {
                "assessment_history": assessment,
            },
            "$unset": {
                "response_token_hash": "",
                "response_token_created_at": "",
            },
        },
    )

    if not saved.modified_count:
        raise HTTPException(
            409,
            "The assessment changed. Reload and try again.",
        )

    await log(user, "assessment.reopened", sid)

    return {
        "message": "Reopened.",
    }


# ---------------------------------------------------------------------
# Admin submission deletion
# ---------------------------------------------------------------------

@router.delete("/submissions/{sid}")
async def delete(sid: str, user=Depends(admin)):
    doc = await mine(sid, user)

    deleted = await db.submissions.delete_one({
        "_id": doc["_id"],
        "org_id": user["org_id"],
    })

    if not deleted.deleted_count:
        raise HTTPException(
            409,
            "The submission could not be deleted.",
        )

    await log(user, "submission.deleted", sid)

    return {
        "message": "Deleted.",
    }


# ---------------------------------------------------------------------
# Live code viva
# ---------------------------------------------------------------------

@router.post("/submissions/{sid}/viva")
async def new_viva(sid: str, user=Depends(staff)):
    doc = await mine(sid, user)
    ensure_open(doc)

    if doc.get("assessment"):
        raise HTTPException(
            409,
            "Reopen the assessment before creating another viva.",
        )

    github_url = doc.get("github_url")

    if not github_url:
        raise HTTPException(
            409,
            "This submission has no GitHub repository URL.",
        )

    analysis = doc.get("analysis") or {}
    summary = analysis.get("summary") or {}

    commit_sha = (
        doc.get("commit_sha")
        or doc.get("repository_commit_sha")
        or summary.get("commit_sha")
    )

    try:
        snapshot = await inspect_repo(
            github_url,
            commit_sha,
        )
    except Exception:
        raise HTTPException(
            502,
            "Could not read the repository. Check the link or try again later.",
        )

    if not isinstance(snapshot, dict):
        raise HTTPException(
            502,
            "The repository inspection response was invalid.",
        )

    files = snapshot.get("files") or []

    if not isinstance(files, list):
        files = []

    # Use files associated with inspected commits where available.
    own_files = set(
        (doc.get("contributions") or {}).get("files") or []
    )

    inspectable_files = [
        file
        for file in files
        if (
            isinstance(file, dict)
            and isinstance(file.get("path"), str)
            and isinstance(file.get("code"), str)
        )
    ]

    own_candidates = [
        file
        for file in inspectable_files
        if file["path"] in own_files
    ]

    chosen = pick(own_candidates)
    from_own_commits = bool(chosen)

    if not chosen:
        chosen = pick(inspectable_files)

    if not chosen:
        raise HTTPException(
            409,
            "No suitable Python or JavaScript function was found.",
        )

    if not isinstance(chosen, dict):
        raise HTTPException(
            502,
            "The viva question could not be prepared.",
        )

    path = chosen.get("path")
    code = chosen.get("code")

    if not isinstance(path, str) or not isinstance(code, str):
        raise HTTPException(
            502,
            "The selected viva code was invalid.",
        )

    # Redact potential secrets before displaying code to the evaluator.
    chosen["code"] = _redact(path, code)
    chosen["from_own_commits"] = from_own_commits
    chosen["commit_sha"] = snapshot.get("commit_sha")

    saved = await db.submissions.update_one(
        {
            "_id": doc["_id"],
            "org_id": user["org_id"],
            "assessment": None,
            "status": {"$ne": "analysing"},
        },
        {
            "$set": {
                "viva": chosen,
                "status": "reviewed",
            }
        },
    )

    if not saved.modified_count:
        raise HTTPException(
            409,
            "The submission changed. Reload and try again.",
        )

    await log(user, "viva.question_picked", sid)

    return chosen


# ---------------------------------------------------------------------
# Record viva result
# ---------------------------------------------------------------------

@router.patch("/submissions/{sid}/viva")
async def viva_result(
    sid: str,
    data: VivaResult,
    user=Depends(staff),
):
    doc = await mine(sid, user)
    ensure_open(doc)

    if doc.get("assessment"):
        raise HTTPException(
            409,
            "Reopen the assessment before changing the viva result.",
        )

    if not doc.get("viva"):
        raise HTTPException(
            409,
            "Pick a viva question first.",
        )

    saved = await db.submissions.update_one(
        {
            "_id": doc["_id"],
            "org_id": user["org_id"],
            "assessment": None,
            "viva": doc["viva"],
        },
        {
            "$set": {
                "viva.rating": data.rating,
                "viva.note": data.note.strip(),
                "viva.by": user.get("name", ""),
                "viva.reviewer_id": str(user["_id"]),
                "viva.reviewed_at": now(),
                "status": "reviewed",
            }
        },
    )

    if not saved.modified_count:
        raise HTTPException(
            409,
            "The viva record changed. Reload and try again.",
        )

    await log(user, "viva.recorded", sid)

    return {
        "message": "Saved.",
    }