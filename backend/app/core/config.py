from typing import Literal

from pydantic import Field, field_validator

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "LexAudit-BFSI"
    APP_ENV: str = "development"
    DEBUG: bool = True
    @field_validator('DEBUG', mode='before')
    def parse_debug(cls, v: str | bool) -> bool:
        if isinstance(v, bool):
            return v
        # Accept only explicit true strings
        return str(v).lower() in {'true', '1', 'yes', 'on'}

    DATABASE_URL: str
    LOG_LEVEL: str = "INFO"
    AUTH_JWT_SECRET: str | None = None
    AUTH_JWT_SECRET_FILE: str | None = None
    AUTH_COOKIE_SECURE: bool = False
    AUTH_TOKEN_TTL_MINUTES: int = Field(default=30, gt=0, le=1440)
    REGULATORY_LLM_PROVIDER: Literal["local", "openai"] = "local"
    LOCAL_LLM_BASE_URL: str = "http://127.0.0.1:11434/v1"
    LOCAL_LLM_MODEL: str = "qwen2.5:3b"
    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str = "gpt-4.1-mini"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )


settings = Settings()
