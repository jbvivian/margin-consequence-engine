"""Environment configuration. Loads and validates .env at the repo root.

Fails fast on import if a variable required for the CURRENT build phase is
missing — see field descriptions for which phase each variable is needed by
(.env.example carries the same phase annotations).
"""

from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Database (required from Phase 1 onward) ---
    database_url: str = Field(alias="DATABASE_URL")
    supabase_url: str = Field(alias="SUPABASE_URL")
    supabase_anon_key: str = Field(alias="SUPABASE_ANON_KEY")
    supabase_service_role_key: str = Field(alias="SUPABASE_SERVICE_ROLE_KEY")

    # --- LLM narrative layer (Phase 8 onward — not required before then) ---
    anthropic_api_key: Optional[str] = Field(default=None, alias="ANTHROPIC_API_KEY")

    # --- Ingestion sources (Phase 6 onward — not required before then) ---
    eia_api_key: Optional[str] = Field(default=None, alias="EIA_API_KEY")
    usda_nass_quickstats_api_key: Optional[str] = Field(default=None, alias="USDA_NASS_QUICKSTATS_API_KEY")
    fred_api_key: Optional[str] = Field(default=None, alias="FRED_API_KEY")
    # SOURCE_REGISTRY.md originally listed USDA AMS Market News as auth "None"
    # — corrected once Phase 6 made a live call: the MARS API 403s on every
    # endpoint without a key (Basic Auth, key as username, blank password).
    usda_ams_api_key: Optional[str] = Field(default=None, alias="USDA_AMS_API_KEY")

    # --- App ---
    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="info", alias="LOG_LEVEL")


settings = Settings()
