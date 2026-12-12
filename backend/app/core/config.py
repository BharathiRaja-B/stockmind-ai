from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "StockMind AI"
    environment: str = "development"
    api_v1_prefix: str = "/api"
    database_url: str = "postgresql+psycopg://stockmind:stockmind@localhost:5432/stockmind"
    artifact_dir: str = Field(default="artifacts", validation_alias="STOCKMIND_ARTIFACT_DIR")
    cors_origins: str = "http://localhost:5173"
    sentiment_model: str = Field(default="lexicon", validation_alias="STOCKMIND_SENTIMENT_MODEL")
    llm_provider: str = Field(default="none", validation_alias="LLM_PROVIDER")
    llm_base_url: str = Field(default="https://api.openai.com/v1", validation_alias="LLM_BASE_URL")
    llm_api_key: str = Field(default="", validation_alias="LLM_API_KEY")
    llm_model: str = Field(default="gpt-4o-mini", validation_alias="LLM_MODEL")
    llm_timeout_seconds: float = Field(default=45.0, ge=5.0, le=180.0, validation_alias="LLM_TIMEOUT_SECONDS")
    jwt_secret_key: str = Field(default="dev-only-change-this-secret-before-deployment", validation_alias="JWT_SECRET_KEY")
    access_token_minutes: int = Field(default=60, ge=5, le=1440, validation_alias="ACCESS_TOKEN_MINUTES")
    automation_enabled: bool = Field(default=False, validation_alias="STOCKMIND_AUTOMATION_ENABLED")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_url(cls, value):
        """Render supplies postgres:// or postgresql:// URLs; use psycopg 3 explicitly."""
        if not isinstance(value, str):
            return value
        if value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg://", 1)
        if value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.environment.lower() == "production":
            if len(self.jwt_secret_key) < 32 or self.jwt_secret_key.startswith("dev-only") or "replace-with" in self.jwt_secret_key:
                raise ValueError("JWT_SECRET_KEY must be a unique secret of at least 32 characters in production")
            if "*" in {origin.strip() for origin in self.cors_origins.split(",")}:
                raise ValueError("Wildcard CORS is not permitted in production")
        return self

    model_config = SettingsConfigDict(env_file="../.env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
