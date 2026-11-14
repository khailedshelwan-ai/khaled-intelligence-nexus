"""Environment-based configuration. Secrets are read from env only and never logged."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT / ".env"), extra="ignore")

    database_url: str = ""
    supabase_url: str = ""
    supabase_jwt_secret: str = ""
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    sec_edgar_user_agent: str = ""
    kin_require_publish_approval: bool = False
    kin_agent_workers: int = 4

    kosint_data_dir: Path = Field(default=ROOT / "data")
    kosint_api_keys: str = ""
    kosint_rate_limit_per_min: int = 120
    kosint_user_agent: str = "KhaledOSINT/0.1 (OSINT research tool; local deployment; respects robots.txt)"
    kosint_contact: str = ""  # URL or email appended to User-Agent (required by Wikimedia UA policy)
    kosint_http_timeout: float = 15.0
    kosint_respect_robots: bool = True
    kosint_max_doc_bytes: int = 8_000_000
    kosint_allow_private_urls: bool = False  # SSRF guard; only for tests/local use
    # Some sandboxes/corporate egress proxies use fake-IP DNS (e.g. 198.18.0.0/15).
    # List such CIDRs here so the SSRF guard accepts them; loopback/link-local stay blocked.
    kosint_egress_allow_cidrs: str = ""

    kosint_llm_provider: str = "auto"
    kosint_llm_model: str = ""
    xai_api_key: str = ""
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    anthropic_api_key: str = ""

    kosint_enable_gdelt: bool = True
    brave_api_key: str = ""
    kosint_searxng_url: str = ""

    @property
    def user_agent(self) -> str:
        return f"{self.kosint_user_agent}; contact: {self.kosint_contact}" if self.kosint_contact else self.kosint_user_agent

    @property
    def resolved_database_url(self) -> str:
        if self.database_url.strip():
            return self.database_url.strip()
        return f"sqlite:///{self.db_path}"

    @property
    def db_path(self) -> Path:
        return Path(self.kosint_data_dir) / "kosint.db"

    @property
    def reports_dir(self) -> Path:
        return Path(self.kosint_data_dir) / "reports"

    @property
    def uploads_dir(self) -> Path:
        return Path(self.kosint_data_dir) / "uploads"

    def public_view(self) -> dict:
        """Configuration safe to show in the UI (no secret values, only presence flags)."""
        return {
            "data_dir": str(self.kosint_data_dir),
            "rate_limit_per_min": self.kosint_rate_limit_per_min,
            "respect_robots": self.kosint_respect_robots,
            "llm_provider_setting": self.kosint_llm_provider,
            "llm_model": self.kosint_llm_model or None,
            "database": "postgres" if self.resolved_database_url.startswith("postgres") else "sqlite",
            "auth_mode": "supabase_jwt" if self.supabase_jwt_secret else "local_tokens",
            "publish_requires_approval": self.kin_require_publish_approval,
            "keys_present": {
                "XAI_API_KEY": bool(self.xai_api_key),
                "OPENAI_API_KEY": bool(self.openai_api_key),
                "ANTHROPIC_API_KEY": bool(self.anthropic_api_key),
                "BRAVE_API_KEY": bool(self.brave_api_key),
                "SUPABASE_JWT_SECRET": bool(self.supabase_jwt_secret),
                "SEC_EDGAR_USER_AGENT": bool(self.sec_edgar_user_agent),
            },
            "gdelt_enabled": self.kosint_enable_gdelt,
        }


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    for d in (s.kosint_data_dir, s.reports_dir, s.uploads_dir):
        Path(d).mkdir(parents=True, exist_ok=True)
    return s


def reset_settings_cache() -> None:
    get_settings.cache_clear()
    os.environ.pop("_KOSINT_DUMMY", None)
