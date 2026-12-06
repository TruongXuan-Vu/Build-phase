import logging
import secrets
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

_MIN_PROD_SECRET_LEN = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "P-069 Absence Agent"
    app_env: Literal["development", "production", "test"] = "development"
    app_port: int = Field(default=8000, ge=1, le=65535)
    app_host: str = "0.0.0.0"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    cors_origins: str = "http://localhost:3000"

    pack_path: str = "packs/truong-thcs.yaml"

    openai_api_key: str = ""
    model_name: str = "gpt-4o"
    model_classify: str = "gpt-4o-mini"
    model_generate: str = "gpt-4o"
    model_judge: str = "gpt-4o-mini"
    model_fallback: str = ""
    llm_temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    openai_base_url: str = ""
    llm_reasoning_effort: Literal["", "none", "minimal", "low", "medium", "high", "xhigh", "max"] = ""
    # Cách ép schema đầu ra (with_structured_output). Endpoint chỉ hỗ trợ tools thì dùng function_calling.
    llm_structured_method: Literal["json_schema", "function_calling", "json_mode"] = "json_schema"
    # Giới hạn chờ mỗi request LLM và số lần thử lại: request treo không giữ cả lượt (thư viện mặc định chờ 600 giây).
    llm_timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    llm_max_retries: int = Field(default=1, ge=0, le=5)

    agent_max_iterations: int = Field(default=8, ge=1, le=50)

    assistant_history_max_messages: int = Field(default=40, ge=4, le=1000)
    assistant_history_keep_recent: int = Field(default=10, ge=0, le=500)
    assistant_history_max_age_days: int = Field(default=7, ge=1, le=365)
    assistant_memory_max_items: int = Field(default=30, ge=1, le=200)

    database_url: str = "postgresql+psycopg://p069:p069@localhost:5432/p069"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = ""
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_expire_minutes: int = Field(default=60, ge=1, le=60 * 24 * 7)
    refresh_expire_hours: int = Field(default=12, ge=1, le=24 * 30)
    refresh_max_days: int = Field(default=7, ge=1, le=90)
    auth_cookie_persistent: bool = False
    # lax: giao diện và API cùng site (localhost:3000 với localhost:8000, hoặc cùng tên miền). none: khác site (bắt buộc HTTPS).
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    auth_cookie_secure: bool | None = None

    # Biến môi trường cùng tên thắng giá trị trong .env.
    chroma_persist_dir: str = "./data/chroma"
    policy_search: Literal["auto", "vector", "keyword"] = "auto"
    embedding_backend: Literal["fastembed", "hash", "off"] = "fastembed"
    embedding_cache_dir: str = "./data/models"

    bell_morning_start_winter: str = "06:45"
    bell_morning_start_summer: str = "07:00"
    bell_afternoon_start: str = "14:00"
    bell_period_minutes: int = Field(default=45, ge=10, le=120)
    bell_break_minutes: int = Field(default=5, ge=0, le=60)
    bell_morning_periods: int = Field(default=5, ge=1, le=8)
    bell_afternoon_periods: int = Field(default=5, ge=0, le=8)
    bell_winter_from: str = "11-01"
    bell_winter_to: str = "03-31"
    cover_decline_hours: float = Field(default=24.0, ge=0, le=24 * 14)
    cover_sweep_minutes: float = Field(default=5.0, ge=0, le=24 * 60)

    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "ai20k-agent"
    langchain_endpoint: str = ""

    @field_validator("auth_cookie_secure", mode="before")
    @classmethod
    def _blank_means_auto(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("database_url")
    @classmethod
    def _use_psycopg_driver(cls, url: str) -> str:
        """Nền tảng quản lý DB (Altare, Heroku, Cloud SQL...) thường cấp `postgres://` hoặc `postgresql://`. SQLAlchemy 2
        không nhận `postgres://` và mặc định `postgresql://` sang psycopg2 (không cài); repo dùng psycopg 3."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url

    @model_validator(mode="after")
    def _check_jwt_secret(self) -> "Settings":
        if self.app_env == "production":
            if len(self.jwt_secret) < _MIN_PROD_SECRET_LEN:
                raise ValueError(f"JWT_SECRET bắt buộc khi APP_ENV=production (tối thiểu {_MIN_PROD_SECRET_LEN} ký tự)")
        elif not self.jwt_secret:
            self.jwt_secret = secrets.token_urlsafe(48)
            logger.warning("JWT_SECRET trống: dùng khóa ngẫu nhiên theo tiến trình (chỉ cho dev/test)")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
