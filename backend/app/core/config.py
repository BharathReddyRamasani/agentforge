"""Central configuration. All runtime settings come from environment variables with safe defaults."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    app_name: str = "AgentForge"
    app_env: str = "development"
    seed_demo_user: bool = True
    secret_key: str = "agentforge-dev-secret-key-change-in-production"
    access_token_expire_minutes: int = 60 * 24 * 7

    database_url: str = f"sqlite:///{(BASE_DIR.parent / 'data' / 'agentforge.db').as_posix()}"
    redis_password: str = ""
    redis_url: str = "redis://localhost:6379/0"

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    llm_free_only: bool = False
    llm_local_only: bool = False
    free_nvidia_build: bool = False
    sandbase_api_key: str = ""
    free_sandbase: bool = False
    free_sandbase_rpm: int = Field(4, ge=1, le=30)
    free_sandbase_daily: int = Field(20, ge=1, le=1000)
    free_cloudflare: bool = False
    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    ollama_repair: bool = False
    ollama_hybrid: bool = False
    ollama_queue_seconds: float = Field(2, ge=0, le=10)
    ollama_small_timeout: int = Field(25, ge=5, le=60)
    ollama_large_timeout: int = Field(45, ge=5, le=90)
    free_groq: bool = False
    free_gemini: bool = False
    groq_api_key: str = ""
    free_groq_rpm: int = Field(4, ge=1, le=60)
    free_groq_daily: int = Field(80, ge=1, le=1000)
    free_gemini_rpm: int = Field(4, ge=1, le=60)
    free_gemini_daily: int = Field(20, ge=1, le=1000)
    free_model_rpm: int = Field(5, ge=1, le=60)
    free_router_rpm: int = Field(15, ge=1, le=20)
    free_router_daily: int = Field(32, ge=1, le=50)
    free_nvidia_rpm: int = Field(8, ge=1, le=60)
    free_nvidia_daily: int = Field(120, ge=1, le=1000)
    llm_provider: str = "openrouter"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""
    llm_temperature: float = 0.2
    llm_max_tokens: int = 4096
    llm_codegen_max_tokens: int = 16384
    llm_plan_max_tokens: int = 8192
    llm_structured_max_tokens: int = Field(8192, ge=1)
    llm_timeout: float = 180.0
    local_repair_gguf: str = ""
    local_repair_gpu_layers: int = Field(default=0, ge=-1, le=256)
    free_job_initial_requests: int = Field(60, ge=1, le=500)
    free_repair_initial_requests: int = Field(15, ge=1, le=100)
    free_job_max_requests: int = Field(120, ge=1, le=500)
    free_repair_max_requests: int = Field(30, ge=1, le=100)
    free_pool_budget_seconds: int = Field(360, ge=10, le=600)
    free_timeout_cooldown_seconds: int = Field(180, ge=30, le=3600)
    llm_max_retries: int = Field(2, ge=0, le=6)
    provider_cooldown_seconds: int = Field(30, ge=1, le=600)
    provider_recovery_seconds: int = Field(30, ge=1, le=300)
    provider_recovery_attempts: int = Field(3, ge=0, le=6)

    # Provider-specific credentials (never exposed, never stored — env only)
    opencode_zen_api_key: str = ""
    opencode_zen_base_url: str = "https://opencode.ai/zen/v1"
    gemini_api_key: str = ""
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_referer: str = "http://localhost:8000"
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"

    # Explicit multi-provider fallback (empty = fail clearly, never silently switch)
    llm_primary_provider: str = ""
    llm_fallback_provider: str = ""
    llm_fallback_model: str = ""

    log_level: str = "INFO"
    db_pool_size: int = 5
    db_max_overflow: int = 10

    embedding_provider: str = "tfidf"
    embedding_model: str = "text-embedding-3-small"
    rag_top_k: int = 8

    worker_poll_interval: float = 2.0
    worker_mode: str = "thread"
    sandbox_timeout: int = 300
    sandbox_image: str = "agentforge-runtime:5"
    opencode_enabled: bool = False
    opencode_image: str = "agentforge-opencode:2.5.1"
    opencode_timeout: int = Field(300, ge=10, le=1800)
    opencode_job_max_requests: int = Field(64, ge=1, le=1024)
    opencode_max_calls: int = Field(16, ge=2, le=64)
    # Explicit operator opt-in per streaming, tool-capable provider/model.
    # Values are the verified context and output token limits.
    opencode_models: dict[str, tuple[int, int]] = {}
    max_debug_iterations: int = 3
    max_agent_retries: int = 2

    workspace_dir: str = str(BASE_DIR.parent / "workspace")
    rag_dir: str = str(BASE_DIR.parent / "data" / "rag")

    @model_validator(mode="after")
    def validate_runtime(self):
        if self.llm_local_only and (self.embedding_provider != "tfidf" or self.opencode_enabled):
            raise ValueError("Local-only mode requires TF-IDF and OPENCODE_ENABLED=false")
        if self.llm_free_only and self.embedding_provider != "tfidf":
            raise ValueError("Free-only policy requires local TF-IDF embeddings")
        if self.app_env == "production":
            if self.llm_free_only and not self.llm_local_only and not self.openrouter_api_key:
                raise ValueError("Production free-only routing requires OPENROUTER_API_KEY")
            if self.worker_mode == "external" and self.is_sqlite:
                raise ValueError("External production workers require PostgreSQL")
            secret = self.secret_key.strip()
            if len(secret.encode()) < 32 or secret in {
                "change-me-to-a-long-random-string",
                "agentforge-dev-secret-key-change-in-production",
            }:
                raise ValueError("Production requires a generated SECRET_KEY of at least 32 bytes")
            if "mock" in {(self.llm_primary_provider or self.llm_provider).lower(), self.llm_fallback_provider.lower()}:
                raise ValueError("Production requires a real LLM provider")
        if self.redis_url.startswith("fakeredis") and (self.app_env == "production" or self.worker_mode == "external"):
            raise ValueError("A shared Redis service is required for this worker configuration")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def sqlalchemy_connect_args(self) -> dict:
        if self.is_sqlite:
            return {"check_same_thread": False}
        return {}


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
