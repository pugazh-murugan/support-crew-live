from __future__ import annotations

import threading
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings):
        # backend/.env wins over OS environment variables, so a stale system-level
        # OPENAI_API_KEY / SERPAPI_API_KEY can never silently override the file you edit.
        return (init_settings, dotenv_settings, env_settings, file_secret_settings)

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"

    portal_base_url: str = "https://support.example.com"
    portal_search_url: str = "https://support.example.com/search?q={query}"
    max_pages: int = 30
    max_depth: int = 2

    # Live web search via SerpAPI (https://serpapi.com). Empty key -> Playwright portal search.
    serpapi_api_key: str = ""
    serpapi_engine: str = "google"
    # true: prefix the query with site:<portal domain> so only the support portal is searched
    serpapi_site_restrict: bool = False
    serpapi_num_results: int = 5

    # Append live-search text to a confident knowledge-base answer?  "auto" = only when web search is
    # limited to the support portal (or the browser-based portal search is used). Unrestricted web results
    # can describe other companies and contradict the KB, so they are then used only as a fallback.
    append_web_context: str = "auto"  # auto | true | false

    rag_min_score: float = 0.35
    confidence_threshold: float = 0.5

    google_service_account_json: str = ""
    google_sheet_id: str = ""
    google_sheet_tab: str = "Support Log"

    cors_origins: str = "http://localhost:5173"

    # --- production hardening ---
    app_env: str = "development"  # "production" hides API docs and locks write endpoints without a key
    admin_api_key: str = ""  # required (header X-API-Key) for /api/upload and /api/scrape
    rate_limit_per_minute: int = 10  # /api/ask per client IP; 0 disables
    max_concurrent_runs: int = 3  # simultaneous crew runs; extra requests get HTTP 429
    log_level: str = "INFO"

    max_upload_bytes: int = 10 * 1024 * 1024

    @property
    def should_append_web_context(self) -> bool:
        mode = self.append_web_context.strip().lower()
        if mode in ("true", "1", "yes", "on"):
            return True
        if mode in ("false", "0", "no", "off"):
            return False
        return (not self.serpapi_api_key) or self.serpapi_site_restrict

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def lancedb_dir(self) -> Path:
        return BASE_DIR / "data" / "lancedb"

    @property
    def uploads_dir(self) -> Path:
        return BASE_DIR / "data" / "uploads"

    @property
    def log_file(self) -> Path:
        return BASE_DIR / "logs" / "support_log.txt"


_lock = threading.Lock()
_cache: dict = {"stamp": object(), "settings": None}


def _env_stamp() -> tuple[int, int] | None:
    try:
        st = ENV_FILE.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def get_settings() -> Settings:
    """Settings read straight from backend/.env. The file is re-read automatically whenever it
    changes (saved/edited), so no server restart is needed for new keys or values.
    (CORS origins are applied once at startup, so changing those still needs a restart.)"""
    stamp = _env_stamp()
    with _lock:
        if _cache["settings"] is None or stamp != _cache["stamp"]:
            s = Settings(_env_file=ENV_FILE)
            s.uploads_dir.mkdir(parents=True, exist_ok=True)
            s.lancedb_dir.mkdir(parents=True, exist_ok=True)
            s.log_file.parent.mkdir(parents=True, exist_ok=True)
            _cache["settings"], _cache["stamp"] = s, stamp
        return _cache["settings"]
