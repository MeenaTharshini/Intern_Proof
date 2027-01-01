
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    mongodb_url: str = "mongodb://127.0.0.1:27017"
    mongodb_db: str = "internproof"

    jwt_secret: str = "CHANGE_ME_BEFORE_DEPLOYMENT"
    jwt_expire_minutes: int = Field(default=1440, ge=5, le=10080)

    environment: str = "development"
    cors_origins: str = "http://localhost:5173"

    github_token: str = ""
    github_max_files: int = Field(default=250, ge=1, le=1000)
    github_max_file_bytes: int = Field(default=250000, ge=1024, le=5_000_000)

    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"

    max_upload_mb: int = Field(default=10, ge=1, le=25)
    max_document_chars: int = Field(default=100000, ge=1000, le=500000)
    allow_first_admin_registration: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @field_validator("environment")
    @classmethod
    def validate_environment(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"development", "test", "production"}:
            raise ValueError("ENVIRONMENT must be development, test or production")
        return value

    @field_validator("mongodb_db")
    @classmethod
    def validate_database_name(cls, value: str) -> str:
        value = value.strip()
        if not value or len(value) > 63:
            raise ValueError("MONGODB_DB must contain 1–63 characters")
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        origins = [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        if not origins:
            raise ValueError("At least one CORS origin must be configured")
        if "*" in origins:
            raise ValueError("Wildcard CORS origins are not permitted")
        return ",".join(origins)

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.environment == "production":
            if self.jwt_secret == "CHANGE_ME_BEFORE_DEPLOYMENT":
                raise ValueError("Set a strong JWT_SECRET in production")
            if len(self.jwt_secret.encode("utf-8")) < 32:
                raise ValueError("Production JWT_SECRET must be at least 32 bytes")
            if "localhost" in self.cors_origins or "127.0.0.1" in self.cors_origins:
                raise ValueError("Remove local origins from production CORS_ORIGINS")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


settings = Settings()
