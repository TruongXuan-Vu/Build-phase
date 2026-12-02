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

    # App
    app_name: str = "P-069 Absence Agent"
    app_env: Literal["development", "production", "test"] = "development"
    app_port: int = Field(default=8000, ge=1, le=65535)
    app_host: str = "0.0.0.0"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    cors_origins: str = "http://localhost:3000"

    # Domain pack (YAML cấu hình miền: quy trình duyệt, ràng buộc dạy thay...). Đường dẫn tương đối tính từ thư mục
    # gốc của repo; đổi pack bằng PACK_PATH, không sửa code (XD-01).
    pack_path: str = "packs/truong-thcs.yaml"

    # LLM — cascade router: mỗi task type một model (bài học cost-management:
    # không đốt model mạnh cho việc classify). Judge PHẢI khác model generator
    # để tránh self-preference bias (bài học team 002 — eval judge riêng).
    openai_api_key: str = ""
    model_name: str = "gpt-4o"  # legacy alias cho model_generate
    model_classify: str = "gpt-4o-mini"  # cheap: classify / route / quyết định tool
    model_generate: str = "gpt-4o"  # strong: sinh câu trả lời cuối
    model_judge: str = "gpt-4o-mini"  # judge: khác model_generate mặc định
    llm_temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    # Endpoint tương thích OpenAI (proxy hoặc model local, vd http://127.0.0.1:3425/v1). Trống = API OpenAI.
    openai_base_url: str = ""
    # Mức suy luận gửi kèm request (reasoning_effort) cho model có suy luận; trống = không gửi.
    llm_reasoning_effort: Literal["", "none", "minimal", "low", "medium", "high", "xhigh", "max"] = ""
    # Cách ép schema đầu ra (with_structured_output). Endpoint chỉ hỗ trợ tools thì dùng function_calling.
    llm_structured_method: Literal["json_schema", "function_calling", "json_mode"] = "json_schema"
    # Giới hạn chờ mỗi request LLM và số lần thử lại: request treo không giữ cả lượt (thư viện mặc định chờ 600 giây).
    llm_timeout_seconds: float = Field(default=60.0, gt=0, le=600)
    llm_max_retries: int = Field(default=1, ge=0, le=5)

    # Agent loop — escape hatch chống loop vô hạn (bài học team 011:
    # luôn phải có một đường tới END dù LLM cứ đòi gọi tool mãi)
    agent_max_iterations: int = Field(default=8, ge=1, le=50)

    # Trợ lý: một cuộc trò chuyện liên tục mỗi người (src/services/assistant_memory.py). Quá N tin hoặc tin cũ hơn X ngày
    # thì tóm tắt vào trí nhớ, giữ lại `keep_recent` tin mới nhất. Trí nhớ tối đa `memory_max_items` điều (bỏ điều cũ).
    assistant_history_max_messages: int = Field(default=40, ge=4, le=1000)
    assistant_history_keep_recent: int = Field(default=10, ge=0, le=500)
    assistant_history_max_age_days: int = Field(default=7, ge=1, le=365)
    assistant_memory_max_items: int = Field(default=30, ge=1, le=200)

    # Database — PostgreSQL (pgvector cho Policy RAG) + Redis (job nền, nhắc lại S-06)
    database_url: str = "postgresql+psycopg://p069:p069@localhost:5432/p069"
    redis_url: str = "redis://localhost:6379/0"

    # Auth (JWT) — khóa KHÔNG có giá trị mặc định cố định.
    # Dev/test để trống: mỗi tiến trình tự sinh khóa ngẫu nhiên (token mất hiệu lực khi restart).
    # Production bắt buộc đặt JWT_SECRET (>= 32 ký tự) nếu không thì từ chối khởi động.
    jwt_secret: str = ""
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"  # chỉ HMAC; không cho phép "none"
    jwt_expire_minutes: int = Field(default=60, ge=1, le=60 * 24 * 7)
    # Giữ đăng nhập qua tải lại trang: token làm mới nằm trong cookie httpOnly (JavaScript không đọc được), chỉ gửi tới
    # /api/v1/auth. Mỗi lần làm mới gia hạn thêm REFRESH_EXPIRE_HOURS, nhưng không quá REFRESH_MAX_DAYS kể từ lúc đăng nhập.
    refresh_expire_hours: int = Field(default=12, ge=1, le=24 * 30)
    refresh_max_days: int = Field(default=7, ge=1, le=90)
    # false (mặc định): cookie phiên, đóng trình duyệt là hết (an toàn hơn cho máy dùng chung ở phòng giáo viên).
    # true: cookie sống qua lần mở lại trình duyệt, tới khi token làm mới hết hạn (hợp với thiết bị cá nhân).
    auth_cookie_persistent: bool = False
    # lax: giao diện và API cùng site (localhost:3000 với localhost:8000, hoặc cùng tên miền). none: khác site (bắt buộc HTTPS).
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    # Để trống = tự chọn: bật khi production hoặc SameSite=none. Chỉ gửi cookie qua HTTPS khi bật.
    auth_cookie_secure: bool | None = None

    # Vector Store + RAG quy chế (src/services/policy_index.py). Biến môi trường cùng tên thắng giá trị trong .env.
    chroma_persist_dir: str = "./data/chroma"
    policy_search: Literal["auto", "vector", "keyword"] = "auto"
    embedding_backend: Literal["fastembed", "hash", "off"] = "fastembed"
    embedding_cache_dir: str = "./data/models"

    # Giờ chuông của trường (src/core/bell.py), theo mùa: mỗi tiết 45 phút, nghỉ 5 phút giữa hai tiết, không có ra chơi
    # dài. Sáng tiết 1..5 vào 06:45 (mùa đông) hoặc 07:00 (mùa hè); chiều tiết 6..10 vào 14:00. Mùa đông tính theo ngày
    # tháng "MM-DD", gồm cả hai đầu (mặc định 01/11 tới 31/03).
    bell_morning_start_winter: str = "06:45"
    bell_morning_start_summer: str = "07:00"
    bell_afternoon_start: str = "14:00"
    bell_period_minutes: int = Field(default=45, ge=10, le=120)
    bell_break_minutes: int = Field(default=5, ge=0, le=60)
    bell_morning_periods: int = Field(default=5, ge=1, le=8)
    bell_afternoon_periods: int = Field(default=5, ge=0, le=8)
    bell_winter_from: str = "11-01"
    bell_winter_to: str = "03-31"
    # Phân công dạy thay tiết ngày khác: người được phân công xác nhận hoặc từ chối (kèm lý do) chậm nhất N giờ trước giờ
    # vào tiết; không trả lời thì coi như nhận (src/services/cover.py).
    cover_decline_hours: float = Field(default=24.0, ge=0, le=24 * 14)
    # Chu kỳ (phút) việc nền tự ghi "đã dạy" / "đã dạy bù" khi hết giờ (src/main.py). 0 = tắt (khi đó cần cron gọi
    # POST /api/v1/cover/sweep). Không chạy khi APP_ENV=test.
    cover_sweep_minutes: float = Field(default=5.0, ge=0, le=24 * 60)

    # LangSmith: bật mà key là chuỗi mẫu thì chỉ sinh lỗi trong log (app cảnh báo lúc khởi động)
    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""

    @field_validator("auth_cookie_secure", mode="before")
    @classmethod
    def _blank_means_auto(cls, value: object) -> object:
        """`AUTH_COOKIE_SECURE=` (để trống như trong .env.example) nghĩa là tự chọn, không phải lỗi cấu hình."""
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
