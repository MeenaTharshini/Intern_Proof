"""
InternProof Hybrid Assessment Rubric
Version: 2.0

Assessment dimensions:
1. Project quality: 70 common points + 30 project-specific points.
2. Individual contribution: 100 points.
3. Demonstrated competency: 100 points.

Important:
- A rating measures demonstrated performance, not evidence strength.
- N/A is an applicability decision, not a rating.
- N/A requires a reason.
- Original criterion weights are never redistributed.
- Company and academic tracks use the same rubric but retain
  independent assessments.
"""

from copy import deepcopy
from typing import Any


RUBRIC_VERSION = "2.0"


# ---------------------------------------------------------
# 1. COMMON PROJECT QUALITY CRITERIA (70 POINTS)
# ---------------------------------------------------------

CORE_PROJECT_CRITERIA = [
    {
        "id": "PQ01",
        "name": "Problem understanding and requirements",
        "weight": 8,
    },
    {
        "id": "PQ02",
        "name": "Functionality and implementation",
        "weight": 14,
    },
    {
        "id": "PQ03",
        "name": "Architecture and maintainability",
        "weight": 10,
    },
    {
        "id": "PQ04",
        "name": "Testing and reliability",
        "weight": 10,
    },
    {
        "id": "PQ05",
        "name": "Security and privacy",
        "weight": 8,
    },
    {
        "id": "PQ06",
        "name": "Performance and scalability",
        "weight": 5,
    },
    {
        "id": "PQ07",
        "name": "User experience and accessibility",
        "weight": 5,
    },
    {
        "id": "PQ08",
        "name": "Documentation and deployment",
        "weight": 5,
    },
    {
        "id": "PQ09",
        "name": "Innovation and practical impact",
        "weight": 5,
    },
]


# ---------------------------------------------------------
# 2. INDIVIDUAL CONTRIBUTION CRITERIA (100 POINTS)
# ---------------------------------------------------------

CONTRIBUTION_CRITERIA = [
    {
        "id": "IC01",
        "name": "Responsibility alignment",
        "weight": 20,
    },
    {
        "id": "IC02",
        "name": "Feature ownership",
        "weight": 25,
    },
    {
        "id": "IC03",
        "name": "Implementation evidence",
        "weight": 20,
    },
    {
        "id": "IC04",
        "name": "Collaboration and corroboration",
        "weight": 15,
    },
    {
        "id": "IC05",
        "name": "Personal implementation explanation",
        "weight": 20,
    },
]


# ---------------------------------------------------------
# 3. DEMONSTRATED COMPETENCY CRITERIA (100 POINTS)
# ---------------------------------------------------------

COMPETENCY_CRITERIA = [
    {
        "id": "DC01",
        "name": "Implementation understanding",
        "weight": 25,
    },
    {
        "id": "DC02",
        "name": "Technical reasoning",
        "weight": 20,
    },
    {
        "id": "DC03",
        "name": "Problem-solving and debugging",
        "weight": 20,
    },
    {
        "id": "DC04",
        "name": "Practical modification",
        "weight": 20,
    },
    {
        "id": "DC05",
        "name": "Testing and validation",
        "weight": 10,
    },
    {
        "id": "DC06",
        "name": "Technical communication",
        "weight": 5,
    },
]


# ---------------------------------------------------------
# 4. PROJECT-SPECIFIC CRITERIA (30 POINTS)
# ---------------------------------------------------------

PROJECT_TYPE_TEMPLATES = {
    "web_full_stack": [
        {
            "id": "PS01",
            "name": "Frontend and interface implementation",
            "weight": 6,
        },
        {
            "id": "PS02",
            "name": "Backend and API implementation",
            "weight": 8,
        },
        {
            "id": "PS03",
            "name": "Database and data integration",
            "weight": 6,
        },
        {
            "id": "PS04",
            "name": "End-to-end application integration",
            "weight": 5,
        },
        {
            "id": "PS05",
            "name": "Application-specific deployment",
            "weight": 5,
        },
    ],

    "ai_ml": [
        {
            "id": "PS01",
            "name": "Dataset suitability and preparation",
            "weight": 7,
        },
        {
            "id": "PS02",
            "name": "Model selection and implementation",
            "weight": 6,
        },
        {
            "id": "PS03",
            "name": "Model evaluation and validation",
            "weight": 7,
        },
        {
            "id": "PS04",
            "name": "Reproducibility and experiment tracking",
            "weight": 5,
        },
        {
            "id": "PS05",
            "name": "Model integration and application",
            "weight": 5,
        },
    ],

    "data_science": [
        {
            "id": "PS01",
            "name": "Data acquisition and suitability",
            "weight": 6,
        },
        {
            "id": "PS02",
            "name": "Data cleaning and preparation",
            "weight": 6,
        },
        {
            "id": "PS03",
            "name": "Exploratory and statistical analysis",
            "weight": 7,
        },
        {
            "id": "PS04",
            "name": "Analytical validation",
            "weight": 6,
        },
        {
            "id": "PS05",
            "name": "Reproducibility of analysis",
            "weight": 5,
        },
    ],

    "embedded_iot": [
        {
            "id": "PS01",
            "name": "Hardware integration",
            "weight": 8,
        },
        {
            "id": "PS02",
            "name": "Firmware implementation",
            "weight": 7,
        },
        {
            "id": "PS03",
            "name": "Device communication and connectivity",
            "weight": 5,
        },
        {
            "id": "PS04",
            "name": "Resource and power management",
            "weight": 5,
        },
        {
            "id": "PS05",
            "name": "Hardware safety and operating constraints",
            "weight": 5,
        },
    ],

    "mobile": [
        {
            "id": "PS01",
            "name": "Platform-specific implementation",
            "weight": 7,
        },
        {
            "id": "PS02",
            "name": "Application lifecycle management",
            "weight": 5,
        },
        {
            "id": "PS03",
            "name": "Application state and offline handling",
            "weight": 6,
        },
        {
            "id": "PS04",
            "name": "Device and screen compatibility",
            "weight": 6,
        },
        {
            "id": "PS05",
            "name": "Application packaging and distribution",
            "weight": 6,
        },
    ],

    "cybersecurity": [
        {
            "id": "PS01",
            "name": "Threat modelling and attack-surface analysis",
            "weight": 6,
        },
        {
            "id": "PS02",
            "name": "Security design and implementation",
            "weight": 7,
        },
        {
            "id": "PS03",
            "name": "Security assessment methodology",
            "weight": 6,
        },
        {
            "id": "PS04",
            "name": "Detection and incident handling",
            "weight": 6,
        },
        {
            "id": "PS05",
            "name": "Remediation and security validation",
            "weight": 5,
        },
    ],

    "research_algorithmic": [
        {
            "id": "PS01",
            "name": "Research question and problem formulation",
            "weight": 6,
        },
        {
            "id": "PS02",
            "name": "Methodology and theoretical foundation",
            "weight": 7,
        },
        {
            "id": "PS03",
            "name": "Algorithm or proposed approach",
            "weight": 7,
        },
        {
            "id": "PS04",
            "name": "Experimental evaluation",
            "weight": 6,
        },
        {
            "id": "PS05",
            "name": "Reproducibility and research documentation",
            "weight": 4,
        },
    ],
}


# ---------------------------------------------------------
# 5. RATING SCALE
# ---------------------------------------------------------

RATING_SCALE = {
    1: {
        "label": "Not demonstrated",
        "description": (
            "The expected outcome is not demonstrated, "
            "or the explanation is substantially incorrect."
        ),
    },
    2: {
        "label": "Partially demonstrated",
        "description": (
            "The student demonstrates partial understanding "
            "but requires significant guidance or correction."
        ),
    },
    3: {
        "label": "Demonstrated",
        "description": (
            "The student demonstrates the expected outcome "
            "with reasonable independence and accuracy."
        ),
    },
    4: {
        "label": "Strongly demonstrated",
        "description": (
            "The student demonstrates strong understanding, "
            "independent reasoning, and reliable application."
        ),
    },
}


# ---------------------------------------------------------
# 6. EVIDENCE STRENGTH SCALE
# ---------------------------------------------------------

EVIDENCE_STRENGTH = {
    "E0": "No supporting evidence available.",
    "E1": "Weak or indirect evidence.",
    "E2": "Relevant evidence with limited verification.",
    "E3": "Strong evidence supported by multiple indicators.",
    "E4": (
        "Strong, independently corroborated evidence "
        "with direct verification where appropriate."
    ),
}


# ---------------------------------------------------------
# 7. ASSESSMENT TRACKS
# ---------------------------------------------------------

ASSESSMENT_TRACKS = {
    "company": {
        "label": "Company assessment",
        "focus": [
            "Business and user value",
            "Delivery and implementation",
            "Maintainability",
            "Reliability",
            "Workplace readiness",
        ],
    },
    "academic": {
        "label": "Academic assessment",
        "focus": [
            "Problem definition",
            "Technical depth",
            "Engineering principles",
            "Methodology",
            "Learning outcomes",
        ],
    },
}


# ---------------------------------------------------------
# 8. GENERAL HELPERS
# ---------------------------------------------------------

VALID_PROJECT_TYPES = set(PROJECT_TYPE_TEMPLATES.keys())

VALID_TRACKS = set(ASSESSMENT_TRACKS.keys())


def get_project_types() -> list[str]:
    """Return supported project types."""
    return sorted(VALID_PROJECT_TYPES)


def get_project_specific_criteria(
    project_type: str,
) -> list[dict[str, Any]]:
    """Return a copy of the selected project's criteria."""

    if project_type not in PROJECT_TYPE_TEMPLATES:
        raise ValueError(
            f"Unsupported project type: {project_type}"
        )

    return deepcopy(PROJECT_TYPE_TEMPLATES[project_type])


def validate_project_type(project_type: str) -> bool:
    return project_type in VALID_PROJECT_TYPES


def validate_track(track: str) -> bool:
    return track in VALID_TRACKS


def get_criterion_by_id(
    criteria: list[dict[str, Any]],
    criterion_id: str,
) -> dict[str, Any] | None:

    for criterion in criteria:
        if criterion["id"] == criterion_id:
            return criterion

    return None


# ---------------------------------------------------------
# 9. RUBRIC SNAPSHOT
# ---------------------------------------------------------

def build_rubric_snapshot(
    project_type: str,
    project_specific_criteria: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Build an immutable-style rubric snapshot for a cohort.

    A snapshot should be stored with the cohort/submission so
    later rubric edits do not silently change old assessments.

    Custom project-specific criteria are allowed, but must
    total exactly 30 points.
    """

    if not validate_project_type(project_type):
        raise ValueError("Invalid project type.")

    specific = (
        deepcopy(project_specific_criteria)
        if project_specific_criteria is not None
        else get_project_specific_criteria(project_type)
    )

    validate_criteria_definition(
        specific,
        expected_total=30,
        required_prefix="PS",
    )

    snapshot = {
        "rubric_version": RUBRIC_VERSION,
        "project_type": project_type,
        "project_quality": {
            "core_criteria": deepcopy(CORE_PROJECT_CRITERIA),
            "project_specific_criteria": specific,
            "core_total": 70,
            "project_specific_total": 30,
            "total": 100,
        },
        "individual_contribution": {
            "criteria": deepcopy(CONTRIBUTION_CRITERIA),
            "total": 100,
        },
        "demonstrated_competency": {
            "criteria": deepcopy(COMPETENCY_CRITERIA),
            "total": 100,
        },
        "rating_scale": deepcopy(RATING_SCALE),
        "evidence_strength": deepcopy(EVIDENCE_STRENGTH),
        "assessment_tracks": deepcopy(ASSESSMENT_TRACKS),
    }

    return snapshot


# ---------------------------------------------------------
# 10. CRITERIA DEFINITION VALIDATION
# ---------------------------------------------------------

def validate_criteria_definition(
    criteria: list[dict[str, Any]],
    expected_total: int,
    required_prefix: str | None = None,
) -> None:
    """
    Validate a rubric definition.

    Every criterion must have:
    - Unique ID
    - Non-empty name
    - Positive integer weight

    The sum must match the expected total.
    """

    if not isinstance(criteria, list) or not criteria:
        raise ValueError("Criteria must be a non-empty list.")

    seen_ids = set()
    total = 0

    for criterion in criteria:

        if not isinstance(criterion, dict):
            raise ValueError("Each criterion must be an object.")

        criterion_id = criterion.get("id")
        name = criterion.get("name")
        weight = criterion.get("weight")

        if not isinstance(criterion_id, str) or not criterion_id:
            raise ValueError("Every criterion requires an ID.")

        if criterion_id in seen_ids:
            raise ValueError(
                f"Duplicate criterion ID: {criterion_id}"
            )

        seen_ids.add(criterion_id)

        if required_prefix and not criterion_id.startswith(
            required_prefix
        ):
            raise ValueError(
                f"Criterion ID {criterion_id} must start "
                f"with {required_prefix}."
            )

        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                f"Criterion {criterion_id} requires a name."
            )

        if (
            isinstance(weight, bool)
            or not isinstance(weight, int)
            or weight <= 0
        ):
            raise ValueError(
                f"Criterion {criterion_id} must have "
                "a positive integer weight."
            )

        total += weight

    if total != expected_total:
        raise ValueError(
            f"Criteria weights must total {expected_total}; "
            f"received {total}."
        )


# ---------------------------------------------------------
# 11. ASSESSMENT ENTRY VALIDATION
# ---------------------------------------------------------

def validate_criterion_assessment(
    assessment: dict[str, Any],
) -> None:
    """
    Validate one criterion assessment.

    Expected structure:

    {
        "criterion_id": "PQ01",
        "applicability": "applicable",
        "rating": 3,
        "rationale": "...",
        "evidence_ids": ["EV001"],
        "evidence_strength": "E3"
    }

    For N/A:

    {
        "criterion_id": "PS05",
        "applicability": "not_applicable",
        "rating": None,
        "rationale": "Reason why this criterion does not apply",
        "evidence_ids": [],
        "evidence_strength": "E0"
    }
    """

    if not isinstance(assessment, dict):
        raise ValueError("Assessment must be an object.")

    criterion_id = assessment.get("criterion_id")

    if not isinstance(criterion_id, str) or not criterion_id:
        raise ValueError("criterion_id is required.")

    applicability = assessment.get("applicability")

    if applicability not in {
        "applicable",
        "not_applicable",
    }:
        raise ValueError(
            "Applicability must be applicable or not_applicable."
        )

    rationale = assessment.get("rationale")

    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError(
            f"{criterion_id}: an assessment rationale is required."
        )

    rating = assessment.get("rating")

    if applicability == "not_applicable":

        if rating is not None:
            raise ValueError(
                f"{criterion_id}: N/A criteria cannot have a rating."
            )

        if len(rationale.strip()) < 10:
            raise ValueError(
                f"{criterion_id}: provide a meaningful N/A reason."
            )

    else:

        if (
            isinstance(rating, bool)
            or not isinstance(rating, int)
            or rating not in RATING_SCALE
        ):
            raise ValueError(
                f"{criterion_id}: rating must be an integer from 1 to 4."
            )

    evidence_ids = assessment.get("evidence_ids", [])

    if not isinstance(evidence_ids, list):
        raise ValueError(
            f"{criterion_id}: evidence_ids must be a list."
        )

    if not all(
        isinstance(item, str) and item.strip()
        for item in evidence_ids
    ):
        raise ValueError(
            f"{criterion_id}: evidence IDs must be non-empty strings."
        )

    evidence_strength = assessment.get("evidence_strength")

    if evidence_strength not in EVIDENCE_STRENGTH:
        raise ValueError(
            f"{criterion_id}: invalid evidence strength."
        )


# ---------------------------------------------------------
# 12. COMPLETE SECTION VALIDATION
# ---------------------------------------------------------

def validate_assessment_section(
    criteria: list[dict[str, Any]],
    assessments: list[dict[str, Any]],
) -> None:
    """
    Ensure every rubric criterion has exactly one assessment.
    """

    if not isinstance(assessments, list):
        raise ValueError("Assessments must be a list.")

    expected_ids = {
        criterion["id"]
        for criterion in criteria
    }

    received_ids = []

    for assessment in assessments:
        validate_criterion_assessment(assessment)
        received_ids.append(assessment["criterion_id"])

    if len(received_ids) != len(set(received_ids)):
        raise ValueError("Duplicate criterion assessments found.")

    received_set = set(received_ids)

    missing = expected_ids - received_set
    unexpected = received_set - expected_ids

    if missing:
        raise ValueError(
            f"Missing assessments for: {sorted(missing)}"
        )

    if unexpected:
        raise ValueError(
            f"Unexpected criterion IDs: {sorted(unexpected)}"
        )


# ---------------------------------------------------------
# 13. WEIGHTED SCORE CALCULATION
# ---------------------------------------------------------

def calculate_weighted_score(
    criteria: list[dict[str, Any]],
    assessments: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Calculate a weighted score.

    Rating conversion:
        rating 1 = 25% of criterion weight
        rating 2 = 50% of criterion weight
        rating 3 = 75% of criterion weight
        rating 4 = 100% of criterion weight

    N/A:
        - Excluded from earned points.
        - Excluded from the applicable maximum.
        - Original weights are not changed or redistributed.

    The returned percentage is:
        earned points / applicable maximum * 100

    Raw earned points and applicable maximum are also returned
    so the evaluator can see the effect of N/A decisions.
    """

    validate_assessment_section(criteria, assessments)

    assessment_map = {
        item["criterion_id"]: item
        for item in assessments
    }

    earned_points = 0.0
    applicable_maximum = 0
    excluded_weight = 0

    for criterion in criteria:

        criterion_id = criterion["id"]
        weight = criterion["weight"]

        assessment = assessment_map[criterion_id]

        if assessment["applicability"] == "not_applicable":
            excluded_weight += weight
            continue

        rating = assessment["rating"]

        applicable_maximum += weight

        earned_points += weight * (rating / 4)

    if applicable_maximum == 0:
        percentage = None
    else:
        percentage = round(
            (earned_points / applicable_maximum) * 100,
            2,
        )

    return {
        "earned_points": round(earned_points, 2),
        "applicable_maximum": applicable_maximum,
        "excluded_weight": excluded_weight,
        "percentage": percentage,
        "scored_criteria": len(criteria) - sum(
            1
            for item in assessments
            if item["applicability"] == "not_applicable"
        ),
        "total_criteria": len(criteria),
    }


# ---------------------------------------------------------
# 14. PROJECT QUALITY SCORE
# ---------------------------------------------------------

def calculate_project_quality_score(
    project_type: str,
    core_assessments: list[dict[str, Any]],
    specific_assessments: list[dict[str, Any]],
    project_specific_criteria: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Calculate project quality using:
    - Common criteria: 70 original points.
    - Project-specific criteria: 30 original points.

    The two sections are retained separately in the result.
    """

    if not validate_project_type(project_type):
        raise ValueError("Invalid project type.")

    specific_criteria = (
        deepcopy(project_specific_criteria)
        if project_specific_criteria is not None
        else get_project_specific_criteria(project_type)
    )

    validate_criteria_definition(
        specific_criteria,
        expected_total=30,
        required_prefix="PS",
    )

    core_result = calculate_weighted_score(
        CORE_PROJECT_CRITERIA,
        core_assessments,
    )

    specific_result = calculate_weighted_score(
        specific_criteria,
        specific_assessments,
    )

    earned = (
        core_result["earned_points"]
        + specific_result["earned_points"]
    )

    applicable_maximum = (
        core_result["applicable_maximum"]
        + specific_result["applicable_maximum"]
    )

    excluded_weight = (
        core_result["excluded_weight"]
        + specific_result["excluded_weight"]
    )

    percentage = (
        round((earned / applicable_maximum) * 100, 2)
        if applicable_maximum
        else None
    )

    return {
        "project_type": project_type,
        "earned_points": round(earned, 2),
        "applicable_maximum": applicable_maximum,
        "excluded_weight": excluded_weight,
        "percentage": percentage,
        "core": core_result,
        "project_specific": specific_result,
    }


# ---------------------------------------------------------
# 15. COMPLETE RUBRIC VALIDATION
# ---------------------------------------------------------

def validate_rubric_definitions() -> None:
    """Validate all built-in rubric definitions."""

    validate_criteria_definition(
        CORE_PROJECT_CRITERIA,
        expected_total=70,
        required_prefix="PQ",
    )

    validate_criteria_definition(
        CONTRIBUTION_CRITERIA,
        expected_total=100,
        required_prefix="IC",
    )

    validate_criteria_definition(
        COMPETENCY_CRITERIA,
        expected_total=100,
        required_prefix="DC",
    )

    for project_type, criteria in PROJECT_TYPE_TEMPLATES.items():
        validate_criteria_definition(
            criteria,
            expected_total=30,
            required_prefix="PS",
        )


# Validate built-in rubric definitions when this module loads.
validate_rubric_definitions()