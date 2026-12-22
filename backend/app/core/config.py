"""Application settings, read from environment variables (see .env.example)."""
from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent

# Safety invariant: this platform never routes orders to a real broker.
# It is a constant, not a setting, so no environment variable can turn it on.
REAL_TRADING_ENABLED: bool = False


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (no extra dependency). Existing env vars win."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(PROJECT_DIR / ".env")


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def _flag(name: str) -> bool:
    return os.getenv(name, "false").strip().lower() == "true"


def _database_url() -> str:
    if _flag("DEMO_MODE"):
        # Always a new throwaway database: a public demo must never open a real one, whatever DATABASE_URL says.
        return f"sqlite:///{(Path(tempfile.mkdtemp(prefix='nepse-alpha-demo-')) / 'demo.db').as_posix()}"
    return os.getenv("DATABASE_URL") or f"sqlite:///{(BACKEND_DIR / 'hub.db').as_posix()}"


@dataclass(frozen=True)
class Settings:
    app_name: str = "NEPSE Alpha"
    environment: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    # Public view-only demo with simulated data (see app/demo.py).
    demo_mode: bool = field(default_factory=lambda: _flag("DEMO_MODE"))
    # Anyone may create an account; the server then uses practice prices only (see app/open_signup.py).
    allow_signup: bool = field(default_factory=lambda: _flag("ALLOW_SIGNUP") and not _flag("DEMO_MODE"))
    # Folder with the built dashboard, to serve it from this process. Empty = API only.
    static_dir: str = field(default_factory=lambda: os.getenv("STATIC_DIR", ""))
    database_url: str = field(default_factory=_database_url)
    cors_origins: list[str] = field(
        default_factory=lambda: _csv(os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"))
    )
    alpha_vantage_api_key: str = field(default_factory=lambda: os.getenv("ALPHA_VANTAGE_API_KEY", ""))
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "none"))
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    stale_after_days: int = field(default_factory=lambda: int(os.getenv("STALE_AFTER_DAYS", "5")))
    paper_initial_capital: float = field(
        default_factory=lambda: float(os.getenv("PAPER_INITIAL_CAPITAL", "1000000"))
    )

    session_hours: int = field(default_factory=lambda: int(os.getenv("SESSION_HOURS", "12")))
    # Set COOKIE_SECURE=true when served over HTTPS.
    cookie_secure: bool = field(default_factory=lambda: os.getenv("COOKIE_SECURE", "false").lower() == "true")

    @property
    def real_trading_enabled(self) -> bool:
        return REAL_TRADING_ENABLED


settings = Settings()
