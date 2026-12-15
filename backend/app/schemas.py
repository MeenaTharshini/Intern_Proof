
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


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RegisterIn(StrictModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    organisation: str = Field(min_length=2, max_length=120)

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must not exceed 72 UTF-8 bytes")
        return value


class LoginIn(StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Invalid email or password")
        return value


class CohortIn(StrictModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=3000)
    start_date: date | None = None
    end_date: date | None = None
    deadline: date | None = None
    criteria: list[dict] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("End date cannot be before start date")
        if self.start_date and self.deadline and self.deadline < self.start_date:
            raise ValueError("Deadline cannot be before cohort start date")
        if self.end_date and self.deadline and self.deadline > self.end_date:
            raise ValueError("Deadline cannot be after cohort end date")
        return self


class SubmissionIn(StrictModel):
    cohort_token: str = Field(min_length=20, max_length=200)
    intern_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    title: str = Field(min_length=3, max_length=160)
    description: str = Field(min_length=20, max_length=5000)
    github_url: HttpUrl
    technologies: list[str] = Field(default_factory=list, max_length=30)
    responsibilities: str = Field(min_length=10, max_length=3000)
    documentation_text: str = Field(default="", max_length=100000)

    @field_validator("github_url")
    @classmethod
    def validate_github_url(cls, value: HttpUrl) -> HttpUrl:
        if value.host not in {"github.com", "www.github.com"}:
            raise ValueError("Repository URL must be hosted on github.com")
        if value.username or value.password:
            raise ValueError("Repository URL must not contain credentials")
        return value

    @field_validator("technologies")
    @classmethod
    def validate_technologies(cls, values: list[str]) -> list[str]:
        cleaned = []
        for value in values:
            item = value.strip()
            if not item or len(item) > 50:
                raise ValueError("Each technology must contain 1–50 characters")
            cleaned.append(item)
        return list(dict.fromkeys(cleaned))


EvidenceStatus = Literal[
    "Supported",
    "Partially supported",
    "Insufficient evidence",
    "Unavailable",
    "Conflicting",
]


class ReviewIn(StrictModel):
    criterion_id: str = Field(min_length=1, max_length=50)
    status: EvidenceStatus
    evaluator_note: str = Field(default="", max_length=3000)


class QuestionReviewIn(StrictModel):
    question_id: str = Field(min_length=1, max_length=50)
    approved: bool
    edited_question: str | None = Field(default=None, max_length=2000)

    @field_validator("edited_question")
    @classmethod
    def validate_edited_question(cls, value: str | None):
        if value is not None and not value.strip():
            raise ValueError("Edited question cannot be empty")
        return value.strip() if value is not None else None


class InvitationCreateIn(StrictModel):
    email: EmailStr
