
"""
InternProof - Hybrid Assessment API
Rubric version: 2.0

Maintains independent company and academic assessments.

Does not overwrite the legacy v4.1 submission.assessment field.
Does not combine company and academic scores.
Does not treat repository static analysis as proof of competence.
"""

from copy import deepcopy
from typing import Optional, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .db import db
from .security import (
    current_user,
    require_roles,
    require_assessment_track,
)
from .utils import now, oid, safe_doc

from .assessment_rubric import (
    RUBRIC_VERSION,
    ASSESSMENT_TRACKS,
    CORE_PROJECT_CRITERIA,
    build_rubric_snapshot,
    validate_assessment_section,
    calculate_project_quality_score,
    calculate_weighted_score,
    validate_project_type,
)


router = APIRouter(
    prefix="/api",
    tags=["Hybrid Assessments"],
)


# ============================================================
# CONSTANTS
# ============================================================

VALID_TRACKS = {"company", "academic"}

VALID_RECOMMENDATIONS = {
    "Meets expectations",
    "Partially meets expectations",
    "Does not yet meet expectations",
}

VALID_EVIDENCE_TYPES = {
    "student_explanation",
    "practical_task",
    "viva_response",
    "repository_reference",
    "documentation",
    "external_corroboration",
    "other",
}

VALID_CLAIM_STATUSES = {
    "Supported",
    "Partially supported",
    "Not supported",
    "Unverifiable",
    "Conflicting",
}

VALID_ACTIVITY_TYPES = {
    "implementation_walkthrough",
    "debugging_task",
    "practical_modification",
    "testing_task",
    "design_explanation",
}

VALID_ACTIVITY_STATUSES = {
    "Observed",
    "Partially observed",
    "Not demonstrated",
}


# ============================================================
# REQUEST MODELS
# ============================================================

class CriterionAssessment(BaseModel):
    criterion_id: str = Field(
        min_length=2,
        max_length=20,
    )

    applicability: Literal[
        "applicable",
        "not_applicable",
    ] = "applicable"

    rating: Optional[int] = Field(
        default=None,
        ge=1,
        le=4,
    )

    rationale: str = Field(
        min_length=10,
        max_length=3000,
    )

    evidence_ids: list[str] = Field(
        default_factory=list,
    )

    evidence_strength: Literal[
        "E0",
        "E1",
        "E2",
        "E3",
        "E4",
    ] = "E0"


class ProjectQualityDraft(BaseModel):
    core_assessments: Optional[
        list[CriterionAssessment]
    ] = None

    specific_assessments: Optional[
        list[CriterionAssessment]
    ] = None


class EvidenceItem(BaseModel):
    evidence_id: str = Field(
        min_length=2,
        max_length=80,
    )

    source_type: Literal[
        "student_explanation",
        "practical_task",
        "viva_response",
        "repository_reference",
        "documentation",
        "external_corroboration",
        "other",
    ]

    description: str = Field(
        min_length=10,
        max_length=2000,
    )

    reference: Optional[str] = Field(
        default=None,
        max_length=500,
    )


class ClaimReview(BaseModel):
    claim_id: str = Field(
        min_length=2,
        max_length=80,
    )

    claim_text: str = Field(
        min_length=5,
        max_length=2000,
    )

    status: Literal[
        "Supported",
        "Partially supported",
        "Not supported",
        "Unverifiable",
        "Conflicting",
    ]

    rationale: str = Field(
        min_length=10,
        max_length=2000,
    )

    evidence_ids: list[str] = Field(
        default_factory=list,
    )


class CompetencyActivity(BaseModel):
    activity_id: str = Field(
        min_length=2,
        max_length=80,
    )

    activity_type: Literal[
        "implementation_walkthrough",
        "debugging_task",
        "practical_modification",
        "testing_task",
        "design_explanation",
    ]

    status: Literal[
        "Observed",
        "Partially observed",
        "Not demonstrated",
    ]

    description: str = Field(
        min_length=10,
        max_length=2000,
    )

    reviewer_notes: str = Field(
        min_length=5,
        max_length=2000,
    )

    evidence_ids: list[str] = Field(
        default_factory=list,
    )


class AssessmentDraftIn(BaseModel):
    project_quality: Optional[
        ProjectQualityDraft
    ] = None

    individual_contribution: Optional[
        list[CriterionAssessment]
    ] = None

    demonstrated_competency: Optional[
        list[CriterionAssessment]
    ] = None

    evidence_register: Optional[
        list[EvidenceItem]
    ] = None

    claim_reviews: Optional[
        list[ClaimReview]
    ] = None

    competency_activities: Optional[
        list[CompetencyActivity]
    ] = None

    recommendation: Optional[str] = Field(
        default=None,
        max_length=100,
    )

    conclusion: Optional[str] = Field(
        default=None,
        max_length=5000,
    )


# ============================================================
# GENERAL HELPERS
# ============================================================

def validate_track(track: str):
    if track not in VALID_TRACKS:
        raise HTTPException(
            status_code=422,
            detail="Track must be company or academic.",
        )


def validate_submission_id(sid: str):
    try:
        return oid(sid)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=404,
            detail="Submission not found.",
        ) from None


async def get_submission(sid: str, user):
    submission_id = validate_submission_id(sid)

    submission = await db.submissions.find_one({
        "_id": submission_id,
        "org_id": user["org_id"],
    })

    if not submission:
        raise HTTPException(
            status_code=404,
            detail="Submission not found.",
        )

    return submission


async def get_cohort(submission):
    try:
        cohort_id = oid(submission.get("cohort_id"))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=409,
            detail="Submission has no valid cohort reference.",
        ) from None

    cohort = await db.cohorts.find_one({
        "_id": cohort_id,
        "org_id": submission["org_id"],
    })

    if not cohort:
        raise HTTPException(
            status_code=409,
            detail="Associated cohort was not found.",
        )

    return cohort


def normalize_rubric_snapshot(snapshot):
    """
    Accept the version field used by the rubric builder or
    the explicit rubric_version field used by assessment records.

    A snapshot without a verifiable version is rejected.
    """

    if not isinstance(snapshot, dict):
        raise HTTPException(
            status_code=409,
            detail="The saved rubric snapshot is invalid.",
        )

    result = deepcopy(snapshot)

    snapshot_version = (
        result.get("rubric_version")
        or result.get("version")
    )

    if snapshot_version != RUBRIC_VERSION:
        raise HTTPException(
            status_code=409,
            detail=(
                "This cohort uses a different or unsupported "
                "rubric version. Create an explicit migration "
                "before assessing it."
            ),
        )

    result["rubric_version"] = RUBRIC_VERSION

    return result


async def get_rubric_snapshot(submission):
    """
    Prefer the immutable snapshot saved with the submission.

    Fall back to a cohort snapshot for records where the
    submission does not contain one.

    Build a new snapshot only for an explicitly configured
    project type. Never silently migrate a legacy cohort.
    """

    cohort = await get_cohort(submission)

    saved_snapshot = (
        submission.get("cohort_rubric_snapshot")
        or submission.get("rubric_snapshot")
        or cohort.get("cohort_rubric_snapshot")
        or cohort.get("rubric_snapshot")
    )

    if saved_snapshot is not None:
        return normalize_rubric_snapshot(saved_snapshot)

    project_type = cohort.get("project_type")

    if (
        not project_type
        or not validate_project_type(project_type)
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "This cohort has no supported project type. "
                "Configure its project type and rubric before "
                "starting a hybrid assessment."
            ),
        )

    try:
        snapshot = build_rubric_snapshot(
            project_type=project_type,
            project_specific_criteria=cohort.get(
                "project_specific_criteria"
            ),
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from None

    return normalize_rubric_snapshot(snapshot)


def get_submission_version(submission):
    return submission.get(
        "submission_version",
        submission.get("version", 1),
    )


def get_repository_commit(submission):
    return (
        submission.get("commit_sha")
        or submission.get("repository_commit_sha")
    )


def get_assessment_key(sid: str, track: str):
    return {
        "submission_id": sid,
        "track": track,
    }


async def audit(
    user,
    action: str,
    sid: str,
    track: str,
    details=None,
):
    """
    Record assessment activity without storing the full
    assessment content in the audit event.
    """

    await db.audit.insert_one({
        "org_id": user["org_id"],
        "user_id": str(user["_id"]),
        "action": action,
        "submission_id": sid,
        "track": track,
        "details": details or {},
        "created_at": now(),
    })


def merge_dict(original: dict, updates: dict):
    """
    Merge provided draft fields without replacing sections
    that were not included in the request.
    """

    result = deepcopy(original or {})

    for key, value in updates.items():
        if (
            isinstance(value, dict)
            and isinstance(result.get(key), dict)
        ):
            result[key] = merge_dict(
                result[key],
                value,
            )
        else:
            result[key] = value

    return result


# ============================================================
# EVIDENCE VALIDATION
# ============================================================

def validate_evidence_register(items):
    if not isinstance(items, list):
        raise ValueError(
            "Evidence register must be a list."
        )

    ids = []

    for item in items:
        if not isinstance(item, dict):
            raise ValueError(
                "Evidence register contains an invalid item."
            )

        evidence_id = item.get("evidence_id")
        source_type = item.get("source_type")

        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ValueError(
                "Every evidence item requires an evidence ID."
            )

        if source_type not in VALID_EVIDENCE_TYPES:
            raise ValueError(
                f"Invalid evidence source type for {evidence_id}."
            )

        ids.append(evidence_id)

    if len(ids) != len(set(ids)):
        raise ValueError(
            "Duplicate evidence IDs found."
        )


def validate_evidence_references(
    assessment_sections,
    evidence_register,
    claim_reviews,
    activities,
):
    """
    Ensure every referenced evidence ID exists in the
    assessment's evidence register.
    """

    valid_ids = {
        item["evidence_id"]
        for item in evidence_register
    }

    for section in assessment_sections:
        for item in section or []:
            for evidence_id in item.get(
                "evidence_ids",
                [],
            ):
                if evidence_id not in valid_ids:
                    raise ValueError(
                        f"Unknown evidence ID: {evidence_id}"
                    )

    for claim in claim_reviews:
        for evidence_id in claim.get(
            "evidence_ids",
            [],
        ):
            if evidence_id not in valid_ids:
                raise ValueError(
                    f"Unknown evidence ID: {evidence_id}"
                )

    for activity in activities:
        for evidence_id in activity.get(
            "evidence_ids",
            [],
        ):
            if evidence_id not in valid_ids:
                raise ValueError(
                    f"Unknown evidence ID: {evidence_id}"
                )


def validate_high_ratings(
    sections,
    evidence_register,
):
    """
    Rating 4 requires:
    - E3 or E4 evidence strength.
    - At least two distinct evidence references.
    - At least two different evidence source types.

    This prevents a high rating from being supported only
    by repeated references to the same kind of evidence.
    """

    evidence_by_id = {
        item["evidence_id"]: item
        for item in evidence_register
    }

    for section in sections:
        for assessment in section or []:
            if (
                assessment.get("applicability") != "applicable"
                or assessment.get("rating") != 4
            ):
                continue

            if assessment.get("evidence_strength") not in {
                "E3",
                "E4",
            }:
                raise ValueError(
                    "Rating 4 requires E3 or E4 evidence strength."
                )

            evidence_ids = set(
                assessment.get("evidence_ids", [])
            )

            if len(evidence_ids) < 2:
                raise ValueError(
                    "Rating 4 requires at least two distinct "
                    "evidence references."
                )

            source_types = {
                evidence_by_id[evidence_id]["source_type"]
                for evidence_id in evidence_ids
                if evidence_id in evidence_by_id
            }

            if len(source_types) < 2:
                raise ValueError(
                    "Rating 4 requires complementary evidence "
                    "from at least two different source types."
                )


# ============================================================
# CLAIM REVIEW VALIDATION
# ============================================================

def normalize_claim_text(value):
    if not isinstance(value, str):
        return ""

    return " ".join(value.casefold().split())


def get_student_claim_texts(submission):
    """
    Extract the student's submitted contribution claims.

    The current SubmissionIn schema uses claim objects with
    title and description fields. String claims are also
    handled for compatibility with older submissions.
    """

    claims = submission.get("claims") or []

    if not isinstance(claims, list):
        raise ValueError(
            "The submission's claims field is invalid."
        )

    extracted = []

    for claim in claims:
        if isinstance(claim, str):
            text = claim.strip()

        elif isinstance(claim, dict):
            title = claim.get("title")
            description = claim.get("description")

            if isinstance(title, str) and title.strip():
                text = title.strip()
            elif (
                isinstance(description, str)
                and description.strip()
            ):
                text = description.strip()
            else:
                raise ValueError(
                    "A submitted claim has no title or description."
                )

        else:
            raise ValueError(
                "The submission contains an invalid claim."
            )

        if text:
            extracted.append(text)

    return extracted


def validate_claim_reviews(
    submission,
    claim_reviews,
):
    """
    Every student-submitted claim must have a corresponding
    evaluator review.

    Matching uses the submitted claim title or text, rather
    than assuming that the student supplied a database ID.
    """

    submitted_claims = get_student_claim_texts(
        submission
    )

    if not isinstance(claim_reviews, list):
        raise ValueError(
            "Claim reviews must be a list."
        )

    review_ids = set()
    reviewed_texts = set()

    for review in claim_reviews:
        claim_id = review.get("claim_id")
        claim_text = review.get("claim_text")

        if not isinstance(claim_id, str) or not claim_id.strip():
            raise ValueError(
                "Every claim review requires a claim ID."
            )

        if claim_id in review_ids:
            raise ValueError(
                f"Duplicate claim review ID: {claim_id}"
            )

        review_ids.add(claim_id)

        normalized_text = normalize_claim_text(
            claim_text
        )

        if not normalized_text:
            raise ValueError(
                "Every claim review requires claim text."
            )

        if normalized_text in reviewed_texts:
            raise ValueError(
                "A submitted claim has been reviewed more than once."
            )

        reviewed_texts.add(normalized_text)

        if review.get("status") not in VALID_CLAIM_STATUSES:
            raise ValueError(
                f"Invalid review status for claim {claim_id}."
            )

    for submitted_claim in submitted_claims:
        normalized_claim = normalize_claim_text(
            submitted_claim
        )

        if normalized_claim not in reviewed_texts:
            raise ValueError(
                "Every student-submitted contribution claim "
                "must have a corresponding evaluator review. "
                f"Missing review for: {submitted_claim}"
            )


# ============================================================
# ACTIVITY VALIDATION
# ============================================================

def validate_competency_activities(activities):
    if not isinstance(activities, list):
        raise ValueError(
            "Competency activities must be a list."
        )

    activity_ids = set()

    for activity in activities:
        activity_id = activity.get("activity_id")

        if not isinstance(activity_id, str) or not activity_id.strip():
            raise ValueError(
                "Every competency activity requires an activity ID."
            )

        if activity_id in activity_ids:
            raise ValueError(
                f"Duplicate competency activity ID: {activity_id}"
            )

        activity_ids.add(activity_id)

        if activity.get("activity_type") not in VALID_ACTIVITY_TYPES:
            raise ValueError(
                f"Invalid activity type: {activity_id}"
            )

        if activity.get("status") not in VALID_ACTIVITY_STATUSES:
            raise ValueError(
                f"Invalid activity status: {activity_id}"
            )


def has_verified_practical_modification(activities):
    """
    A practical modification counts only when it was directly
    observed and has supporting evidence and reviewer notes.

    Partially observed work does not independently satisfy
    the practical demonstration requirement.
    """

    return any(
        item.get("activity_type") == "practical_modification"
        and item.get("status") == "Observed"
        and bool(item.get("evidence_ids"))
        and isinstance(item.get("reviewer_notes"), str)
        and bool(item["reviewer_notes"].strip())
        for item in activities
    )


# ============================================================
# SCORE CALCULATION
# ============================================================

def calculate_complete_scores(
    snapshot,
    project_quality,
    contribution,
    competency,
):
    project_result = calculate_project_quality_score(
        project_type=snapshot["project_type"],
        core_assessments=project_quality[
            "core_assessments"
        ],
        specific_assessments=project_quality[
            "specific_assessments"
        ],
        project_specific_criteria=snapshot[
            "project_quality"
        ]["project_specific_criteria"],
    )

    contribution_result = calculate_weighted_score(
        snapshot["individual_contribution"]["criteria"],
        contribution,
    )

    competency_result = calculate_weighted_score(
        snapshot["demonstrated_competency"]["criteria"],
        competency,
    )

    return {
        "project_quality": project_result,
        "individual_contribution": contribution_result,
        "demonstrated_competency": competency_result,
    }


# ============================================================
# ACCESS: LIST ASSESSMENTS
# ============================================================

@router.get("/submissions/{sid}/assessments")
async def list_assessments(
    sid: str,
    user=Depends(
        require_roles("admin", "evaluator")
    ),
):
    await get_submission(sid, user)

    if user.get("role") == "admin":
        allowed_tracks = sorted(VALID_TRACKS)

    else:
        assigned_tracks = user.get(
            "assessment_tracks",
            [],
        )

        if not isinstance(assigned_tracks, list):
            assigned_tracks = []

        allowed_tracks = sorted({
            track
            for track in assigned_tracks
            if (
                isinstance(track, str)
                and track in VALID_TRACKS
            )
        })

    if not allowed_tracks:
        return []

    records = await db.assessments.find({
        "org_id": user["org_id"],
        "submission_id": sid,
        "track": {
            "$in": allowed_tracks,
        },
    }).sort(
        "created_at",
        -1,
    ).to_list(10)

    return [
        safe_doc(record)
        for record in records
    ]


# ============================================================
# ACCESS: GET ONE TRACK
# ============================================================

@router.get(
    "/submissions/{sid}/assessments/{track}"
)
async def get_assessment(
    sid: str,
    track: str,
    user=Depends(
        require_assessment_track()
    ),
):
    validate_track(track)

    await get_submission(sid, user)

    record = await db.assessments.find_one({
        "org_id": user["org_id"],
        "submission_id": sid,
        "track": track,
    })

    if not record:
        return {
            "submission_id": sid,
            "track": track,
            "rubric_version": RUBRIC_VERSION,
            "status": "not_started",
        }

    return safe_doc(record)


# ============================================================
# CREATE OR UPDATE DRAFT
# ============================================================

@router.put(
    "/submissions/{sid}/assessments/{track}/draft"
)
async def save_assessment_draft(
    sid: str,
    track: str,
    data: AssessmentDraftIn,
    user=Depends(
        require_assessment_track()
    ),
):
    validate_track(track)

    submission = await get_submission(
        sid,
        user,
    )

    snapshot = await get_rubric_snapshot(
        submission
    )

    key = get_assessment_key(
        sid,
        track,
    )

    existing = await db.assessments.find_one({
        **key,
        "org_id": user["org_id"],
    })

    if existing and existing.get("status") == "finalized":
        raise HTTPException(
            status_code=409,
            detail=(
                "This assessment is finalized. "
                "An administrator must reopen it before editing."
            ),
        )

    current_version = get_submission_version(
        submission
    )

    current_commit = get_repository_commit(
        submission
    )

    if existing:
        if (
            existing.get("submission_version") != current_version
            or existing.get("repository_commit_sha") != current_commit
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "The submission or repository commit changed. "
                    "An administrator must reopen the assessment "
                    "against the current submission."
                ),
            )

    updates = data.model_dump(
        exclude_unset=True
    )

    if (
        "project_quality" in updates
        and updates["project_quality"] is None
    ):
        updates["project_quality"] = {}

    old_content = (
        existing.get("content", {})
        if existing
        else {}
    )

    merged_content = merge_dict(
        old_content,
        updates,
    )

    evidence_register = merged_content.get(
        "evidence_register",
        [],
    )

    claim_reviews = merged_content.get(
        "claim_reviews",
        [],
    )

    activities = merged_content.get(
        "competency_activities",
        [],
    )

    project_quality = (
        merged_content.get("project_quality") or {}
    )

    try:
        validate_evidence_register(
            evidence_register
        )

        validate_evidence_references(
            [
                merged_content.get(
                    "individual_contribution",
                    [],
                ),
                merged_content.get(
                    "demonstrated_competency",
                    [],
                ),
                project_quality.get(
                    "core_assessments",
                    [],
                ),
                project_quality.get(
                    "specific_assessments",
                    [],
                ),
            ],
            evidence_register,
            claim_reviews,
            activities,
        )

        validate_competency_activities(
            activities
        )

    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from None

    timestamp = now()

    document = {
        "org_id": user["org_id"],
        "submission_id": sid,
        "track": track,
        "track_label": ASSESSMENT_TRACKS[track]["label"],
        "rubric_version": RUBRIC_VERSION,
        "rubric_snapshot": snapshot,
        "submission_version": current_version,
        "repository_commit_sha": current_commit,
        "content": merged_content,
        "status": "draft",
        "updated_by": str(user["_id"]),
        "updated_at": timestamp,
    }

    if not existing:
        document["created_by"] = str(
            user["_id"]
        )

        document["created_at"] = timestamp
        document["version"] = 1

        try:
            await db.assessments.insert_one(
                document
            )

        except Exception:
            # The unique index on (org_id, submission_id, track)
            # prevents two records for the same assessment track.
            existing = await db.assessments.find_one({
                **key,
                "org_id": user["org_id"],
            })

            if not existing:
                raise

            raise HTTPException(
                status_code=409,
                detail=(
                    "Assessment was created concurrently. "
                    "Reload it and try again."
                ),
            ) from None

    else:
        result = await db.assessments.update_one(
            {
                "_id": existing["_id"],
                "org_id": user["org_id"],
                "version": existing.get("version", 1),
                "status": "draft",
                "submission_version": current_version,
                "repository_commit_sha": current_commit,
            },
            {
                "$set": document,
                "$inc": {
                    "version": 1,
                },
            },
        )

        if result.modified_count == 0:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Assessment changed during editing. "
                    "Reload and try again."
                ),
            )

    await audit(
        user,
        "assessment.draft_saved",
        sid,
        track,
    )

    saved = await db.assessments.find_one({
        **key,
        "org_id": user["org_id"],
    })

    return safe_doc(saved)


# ============================================================
# FINALIZE ASSESSMENT
# ============================================================

@router.post(
    "/submissions/{sid}/assessments/{track}/finalize"
)
async def finalize_assessment(
    sid: str,
    track: str,
    user=Depends(
        require_assessment_track()
    ),
):
    validate_track(track)

    submission = await get_submission(
        sid,
        user,
    )

    snapshot = await get_rubric_snapshot(
        submission
    )

    key = get_assessment_key(
        sid,
        track,
    )

    record = await db.assessments.find_one({
        **key,
        "org_id": user["org_id"],
    })

    if not record:
        raise HTTPException(
            status_code=404,
            detail="Save an assessment draft before finalizing.",
        )

    if record.get("status") == "finalized":
        raise HTTPException(
            status_code=409,
            detail="This assessment is already finalized.",
        )

    current_version = get_submission_version(
        submission
    )

    current_commit = get_repository_commit(
        submission
    )

    if (
        record.get("submission_version") != current_version
        or record.get("repository_commit_sha") != current_commit
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "Submission version or repository commit changed. "
                "The assessment cannot be finalized against stale data."
            ),
        )

    content = record.get("content", {})

    project_quality = (
        content.get("project_quality") or {}
    )

    contribution = content.get(
        "individual_contribution"
    )

    competency = content.get(
        "demonstrated_competency"
    )

    evidence_register = content.get(
        "evidence_register",
        [],
    )

    claim_reviews = content.get(
        "claim_reviews",
        [],
    )

    activities = content.get(
        "competency_activities",
        [],
    )

    recommendation = content.get(
        "recommendation"
    )

    conclusion = content.get(
        "conclusion"
    )

    # --------------------------------------------------------
    # Validate all three assessment dimensions
    # --------------------------------------------------------

    try:
        validate_assessment_section(
            CORE_PROJECT_CRITERIA,
            project_quality.get(
                "core_assessments",
                [],
            ),
        )

        validate_assessment_section(
            snapshot["project_quality"][
                "project_specific_criteria"
            ],
            project_quality.get(
                "specific_assessments",
                [],
            ),
        )

        validate_assessment_section(
            snapshot["individual_contribution"][
                "criteria"
            ],
            contribution or [],
        )

        validate_assessment_section(
            snapshot["demonstrated_competency"][
                "criteria"
            ],
            competency or [],
        )

        validate_evidence_register(
            evidence_register
        )

        validate_evidence_references(
            [
                contribution,
                competency,
                project_quality.get(
                    "core_assessments",
                    [],
                ),
                project_quality.get(
                    "specific_assessments",
                    [],
                ),
            ],
            evidence_register,
            claim_reviews,
            activities,
        )

        validate_high_ratings(
            [
                contribution,
                competency,
                project_quality.get(
                    "core_assessments",
                    [],
                ),
                project_quality.get(
                    "specific_assessments",
                    [],
                ),
            ],
            evidence_register,
        )

        validate_claim_reviews(
            submission,
            claim_reviews,
        )

        validate_competency_activities(
            activities
        )

    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from None

    # --------------------------------------------------------
    # Require directly observed practical modification
    # --------------------------------------------------------

    if not has_verified_practical_modification(
        activities
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "At least one directly observed practical "
                "modification activity with supporting evidence "
                "and reviewer notes is required before finalization."
            ),
        )

    # --------------------------------------------------------
    # Require recommendation and conclusion
    # --------------------------------------------------------

    if recommendation not in VALID_RECOMMENDATIONS:
        raise HTTPException(
            status_code=422,
            detail="A valid recommendation is required.",
        )

    if (
        not isinstance(conclusion, str)
        or len(conclusion.strip()) < 20
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Provide a meaningful assessment conclusion "
                "of at least 20 characters."
            ),
        )

    # --------------------------------------------------------
    # Calculate independent scores
    # --------------------------------------------------------

    try:
        scores = calculate_complete_scores(
            snapshot,
            project_quality,
            contribution,
            competency,
        )

    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from None

    # --------------------------------------------------------
    # Finalize only this assessment track
    # --------------------------------------------------------

    timestamp = now()

    current_assessment_version = record.get(
        "version",
        1,
    )

    result = await db.assessments.update_one(
        {
            "_id": record["_id"],
            "org_id": user["org_id"],
            "status": "draft",
            "version": current_assessment_version,
            "submission_version": current_version,
            "repository_commit_sha": current_commit,
        },
        {
            "$set": {
                "scores": scores,
                "recommendation": recommendation,
                "conclusion": conclusion.strip(),
                "status": "finalized",
                "finalized_by": str(user["_id"]),
                "finalized_at": timestamp,
                "updated_at": timestamp,
            },
            "$inc": {
                "version": 1,
            },
        },
    )

    if result.modified_count == 0:
        raise HTTPException(
            status_code=409,
            detail=(
                "Assessment changed during finalization. "
                "Reload and try again."
            ),
        )

    await audit(
        user,
        "assessment.finalized",
        sid,
        track,
        {
            "rubric_version": RUBRIC_VERSION,
            "assessment_version": (
                current_assessment_version + 1
            ),
        },
    )

    finalized = await db.assessments.find_one({
        "_id": record["_id"],
        "org_id": user["org_id"],
    })

    return safe_doc(finalized)


# ============================================================
# ADMIN REOPEN
# ============================================================

@router.post(
    "/submissions/{sid}/assessments/{track}/reopen"
)
async def reopen_assessment(
    sid: str,
    track: str,
    user=Depends(
        require_roles("admin")
    ),
):
    validate_track(track)

    submission = await get_submission(
        sid,
        user,
    )

    key = get_assessment_key(
        sid,
        track,
    )

    record = await db.assessments.find_one({
        **key,
        "org_id": user["org_id"],
    })

    if not record:
        raise HTTPException(
            status_code=404,
            detail="Assessment not found.",
        )

    if record.get("status") != "finalized":
        raise HTTPException(
            status_code=409,
            detail="Only finalized assessments can be reopened.",
        )

    timestamp = now()

    archive_entry = {
        "scores": deepcopy(
            record.get("scores")
        ),
        "recommendation": record.get(
            "recommendation"
        ),
        "conclusion": record.get(
            "conclusion"
        ),
        "finalized_by": record.get(
            "finalized_by"
        ),
        "finalized_at": record.get(
            "finalized_at"
        ),
        "archived_at": timestamp,
        "archived_by": str(user["_id"]),
    }

    current_version = get_submission_version(
        submission
    )

    current_commit = get_repository_commit(
        submission
    )

    result = await db.assessments.update_one(
        {
            "_id": record["_id"],
            "org_id": user["org_id"],
            "status": "finalized",
            "version": record.get("version", 1),
        },
        {
            "$push": {
                "history": archive_entry,
            },
            "$set": {
                "status": "draft",
                "scores": None,
                "recommendation": None,
                "conclusion": None,
                "finalized_by": None,
                "finalized_at": None,
                "reopened_by": str(user["_id"]),
                "reopened_at": timestamp,
                "submission_version": current_version,
                "repository_commit_sha": current_commit,
                "updated_at": timestamp,
            },
            "$inc": {
                "version": 1,
            },
        },
    )

    if result.modified_count == 0:
        raise HTTPException(
            status_code=409,
            detail="Assessment changed. Reload and try again.",
        )

    await audit(
        user,
        "assessment.reopened",
        sid,
        track,
    )

    reopened = await db.assessments.find_one({
        "_id": record["_id"],
        "org_id": user["org_id"],
    })

    return safe_doc(reopened)
