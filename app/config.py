"""Application settings, loaded from environment variables (or a .env file)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="AEGIS_", extra="ignore")

    # --- Infrastructure -----------------------------------------------------
    database_url: str = "postgresql+psycopg://aegis:aegis@localhost:5432/aegis"
    redis_url: str = "redis://localhost:6379/0"

    # --- LLM ----------------------------------------------------------------
    # "anthropic" or "openai" for real runs, "fake" for local dev/tests without an API key.
    llm_provider: str = "anthropic"
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    # Model for the Initiation Agent (does the actual first-step work).
    agent_model: str = "claude-sonnet-5-5"   # used when llm_provider=anthropic
    openai_model: str = "gpt-5.5"            # used when llm_provider=openai
    agent_max_tokens: int = 8000
    # Hard caps so one task can never run away with cost.
    agent_max_web_searches: int = 5
    agent_max_iterations: int = 6

    # Timezone used when showing dates to the agent (and later, to the user).
    # Becomes a per-user setting once auth lands.
    default_timezone: str = "Africa/Johannesburg"

    # --- Worker behaviour ---------------------------------------------------
    # Celery eager mode runs jobs in the API process (single-process dev, no Redis).
    celery_eager: bool = False
    # With eager mode: run each job in a background thread so POST /tasks returns
    # immediately (like a real worker). Tests turn this off to run jobs inline.
    background_thread: bool = True
    # Browser origins allowed to call the API (the Expo web preview runs on :8081).
    cors_origins: str = "http://localhost:8081,http://127.0.0.1:8081"
    # A task stuck in "initializing" this long (broker was down, etc.) is re-queued.
    stale_initializing_minutes: int = 5
    # A task stuck in "generating" this long (worker crashed) is reset and re-queued.
    stale_generating_minutes: int = 15
    max_generation_attempts: int = 3


@lru_cache
def get_settings() -> Settings:
    return Settings()
