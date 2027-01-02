
from datetime import date
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)


# --------------------------------------------------
# BASE MODEL
# --------------------------------------------------

class StrictModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


# --------------------------------------------------
# HYBRID ASSESSMENT TYPES
# --------------------------------------------------

ProjectType = Literal[
    "web_full_stack",
    "ai_ml",
    "data_science",
    "embedded_iot",
    "mobile",
    "cybersecurity",
    "research_algorithmic",
    "other",
]

AssessmentTrack = Literal["company", "academic"]


class ProjectCriterionIn(StrictModel):
    id: str = Field(
        min_length=3,
        max_length=30,
        pattern=r"^[A-Z0-9_-]+$",
    )

    name: str = Field(
        min_length=2,
        max_length=100,
    )

    weight: int = Field(
        ge=1,
        le=30,
    )

    description: str = Field(
        default="",
        max_length=1000,
    )

    evidence_requirements: list[str] = Field(
        default_factory=list,
        max_length=20,
    )

    @field_validator("id")
    @classmethod
    def validate_project_criterion_id(cls, value):
        if not value.startswith("PS"):
            raise ValueError(
                "Project-specific criterion IDs must start with PS"
            )
        return value


class ContributionClaimIn(StrictModel):
    title: str = Field(
        min_length=3,
        max_length=120,
    )

    description: str = Field(
        min_length=20,
        max_length=2000,
    )

    category: str = Field(
        min_length=2,
        max_length=80,
    )

    technologies: list[str] = Field(
        default_factory=list,
        max_length=30,
    )

    related_files: list[str] = Field(
        default_factory=list,
        max_length=50,
    )

    @field_validator("technologies", "related_files")
    @classmethod
    def clean_claim_lists(cls, values):
        cleaned = []

        for value in values:
            item = value.strip()

            if not item:
                raise ValueError(
                    "List items cannot be empty"
                )

            cleaned.append(item)

        return list(dict.fromkeys(cleaned))


# --------------------------------------------------
# AUTHENTICATION
# --------------------------------------------------

class RegisterIn(StrictModel):
    name: str = Field(
        min_length=2,
        max_length=100,
    )

    email: EmailStr

    password: str = Field(
        min_length=10,
        max_length=128,
    )

    organisation: str = Field(
        min_length=2,
        max_length=120,
    )

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError(
                "Password must not exceed 72 UTF-8 bytes"
            )
        return value


class LoginIn(StrictModel):
    email: EmailStr

    password: str = Field(
        min_length=1,
        max_length=128,
    )

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError(
                "Invalid email or password"
            )
        return value


# --------------------------------------------------
# LEGACY COHORT CRITERIA
# Retained for v4.1 compatibility.
# --------------------------------------------------

class Criterion(StrictModel):
    name: str = Field(
        min_length=2,
        max_length=80,
        pattern=r"^[^$]+$",
    )

    weight: int = Field(
        ge=1,
        le=100,
    )

    description: str = Field(
        default="",
        max_length=500,
    )


# --------------------------------------------------
# COHORT CREATION
# --------------------------------------------------

class CohortIn(StrictModel):
    name: str = Field(
        min_length=2,
        max_length=120,
    )

    description: str = Field(
        default="",
        max_length=3000,
    )

    start_date: date | None = None
    end_date: date | None = None
    deadline: date | None = None

    # Legacy v4.1 criteria.
    criteria: list[Criterion] = Field(
        default_factory=list,
        max_length=30,
    )

    # Hybrid assessment configuration.
    project_type: ProjectType = "other"

    assessment_tracks: list[AssessmentTrack] = Field(
        default_factory=lambda: [
            "company",
            "academic",
        ],
        min_length=1,
        max_length=2,
    )

    # Empty means use the built-in template for the
    # selected project type.
    #
    # For project_type="other", custom criteria are required.
    project_specific_criteria: list[ProjectCriterionIn] = Field(
        default_factory=list,
        max_length=10,
    )

    @field_validator("project_type", mode="before")
    @classmethod
    def normalize_project_type(cls, value):
        """
        Backward-compatible normalization.

        Older schema spelling:
            web_fullstack

        Canonical rubric spelling:
            web_full_stack
        """

        if value == "web_fullstack":
            return "web_full_stack"

        return value

    @model_validator(mode="after")
    def validate_cohort(self):

        # ----------------------------------------------
        # Legacy criteria validation
        # ----------------------------------------------

        criterion_names = [
            criterion.name.casefold()
            for criterion in self.criteria
        ]

        if len(set(criterion_names)) != len(criterion_names):
            raise ValueError(
                "Legacy criterion names must be unique"
            )

        # ----------------------------------------------
        # Date validation
        # ----------------------------------------------

        if self.start_date and self.end_date:
            if self.end_date < self.start_date:
                raise ValueError(
                    "End date cannot be before cohort start date"
                )

        if self.start_date and self.deadline:
            if self.deadline < self.start_date:
                raise ValueError(
                    "Deadline cannot be before cohort start date"
                )

        if self.end_date and self.deadline:
            if self.deadline > self.end_date:
                raise ValueError(
                    "Deadline cannot be after cohort end date"
                )

        # ----------------------------------------------
        # Assessment track validation
        # ----------------------------------------------

        if len(set(self.assessment_tracks)) != len(
            self.assessment_tracks
        ):
            raise ValueError(
                "Assessment tracks must be unique"
            )

        # ----------------------------------------------
        # Project-specific criteria validation
        # ----------------------------------------------

        criteria_ids = [
            criterion.id
            for criterion in self.project_specific_criteria
        ]

        if len(set(criteria_ids)) != len(criteria_ids):
            raise ValueError(
                "Project-specific criterion IDs must be unique"
            )

        criteria_names = [
            criterion.name.casefold()
            for criterion in self.project_specific_criteria
        ]

        if len(set(criteria_names)) != len(criteria_names):
            raise ValueError(
                "Project-specific criterion names must be unique"
            )

        if self.project_specific_criteria:
            total_weight = sum(
                criterion.weight
                for criterion in self.project_specific_criteria
            )

            if total_weight != 30:
                raise ValueError(
                    "Project-specific criterion weights "
                    "must total exactly 30"
                )

        # ----------------------------------------------
        # Hybrid configuration validation
        # ----------------------------------------------

        hybrid_fields = {
            "project_type",
            "assessment_tracks",
            "project_specific_criteria",
        }

        hybrid_requested = bool(
            self.model_fields_set.intersection(hybrid_fields)
        )

        if (
            hybrid_requested
            and self.project_type == "other"
            and not self.project_specific_criteria
        ):
            raise ValueError(
                "Custom project-specific criteria are required "
                "when project_type is other"
            )

        return self


# --------------------------------------------------
# STUDENT SUBMISSION
# --------------------------------------------------

class SubmissionIn(StrictModel):
    cohort_token: str = Field(
        min_length=20,
        max_length=200,
    )

    intern_name: str = Field(
        min_length=2,
        max_length=100,
    )

    email: EmailStr

    title: str = Field(
        min_length=3,
        max_length=160,
    )

    description: str = Field(
        min_length=20,
        max_length=5000,
    )

    github_url: HttpUrl

    github_username: str = Field(
        default="",
        max_length=39,
    )

    technologies: list[str] = Field(
        default_factory=list,
        max_length=30,
    )

    # Legacy field retained during migration.
    responsibilities: str = Field(
        min_length=10,
        max_length=3000,
    )

    # Structured contribution claims.
    claims: list[ContributionClaimIn] = Field(
        default_factory=list,
        max_length=30,
    )

    # Student-provided documentation.
    documentation_text: str = Field(
        default="",
        max_length=100000,
    )

    @field_validator("github_url")
    @classmethod
    def validate_github_url(cls, value: HttpUrl) -> HttpUrl:

        if value.host not in {
            "github.com",
            "www.github.com",
        }:
            raise ValueError(
                "Repository URL must be hosted on github.com"
            )

        if value.username or value.password:
            raise ValueError(
                "Repository URL must not contain credentials"
            )

        return value

    @field_validator("technologies")
    @classmethod
    def validate_technologies(
        cls,
        values: list[str],
    ) -> list[str]:

        cleaned = []

        for value in values:
            item = value.strip()

            if not item or len(item) > 50:
                raise ValueError(
                    "Each technology must contain 1–50 characters"
                )

            cleaned.append(item)

        return list(dict.fromkeys(cleaned))


# --------------------------------------------------
# EVIDENCE REVIEW
# --------------------------------------------------

EvidenceStatus = Literal[
    "Supported",
    "Partially supported",
    "Insufficient evidence",
    "Unavailable",
    "Conflicting",
]


class ReviewIn(StrictModel):
    criterion_id: str = Field(
        min_length=1,
        max_length=50,
    )

    status: EvidenceStatus

    evaluator_note: str = Field(
        default="",
        max_length=3000,
    )


# --------------------------------------------------
# QUESTION REVIEW
# --------------------------------------------------

class QuestionReviewIn(StrictModel):
    question_id: str = Field(
        min_length=1,
        max_length=50,
    )

    approved: bool

    edited_question: str | None = Field(
        default=None,
        max_length=2000,
    )

    @field_validator("edited_question")
    @classmethod
    def validate_edited_question(cls, value):

        if value is not None and not value.strip():
            raise ValueError(
                "Edited question cannot be empty"
            )

        return value.strip() if value is not None else None


# --------------------------------------------------
# INVITATIONS
# --------------------------------------------------

class InvitationCreateIn(StrictModel):
    email: EmailStr


class AcceptIn(RegisterIn):
    organisation: str = ""
