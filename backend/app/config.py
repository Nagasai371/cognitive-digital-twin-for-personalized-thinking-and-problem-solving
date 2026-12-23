import os
import sys
from pathlib import Path
from typing import List


class Settings:
    """Application configuration settings.

    Cross-platform: works on Windows, macOS, and Linux. Uses pathlib for
    path handling so SQLite URLs are correct on every OS.
    """

    SECRET_KEY: str = os.getenv(
        "SECRET_KEY",
        "cognitive-digital-twin-secret-key-change-in-production-2024",
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # Use absolute path for SQLite to avoid relative path issues.
    # On Windows, the path uses backslashes which SQLite accepts in the
    # sqlite:/// URL scheme — pathlib handles the conversion automatically.
    _BASE_DIR = Path(__file__).resolve().parent.parent
    _DB_PATH = _BASE_DIR / "cognitive_twin.db"

    # Build the SQLite URL cross-platform:
    # - Windows:  sqlite:///C:/Users/.../cognitive_twin.db
    # - Unix:     sqlite:////absolute/path/cognitive_twin.db
    # pathlib's as_posix() gives us forward slashes which work everywhere.
    if sys.platform == "win32":
        _DEFAULT_DB = f"sqlite:///{_DB_PATH.as_posix()}"
    else:
        _DEFAULT_DB = f"sqlite:///{_DB_PATH.as_posix()}"

    DATABASE_URL: str = os.getenv("COGNITIVE_TWIN_DB_URL", _DEFAULT_DB)

    # CORS origins - includes the Next.js dev server (3000) and the
    # Caddy gateway (81). On Windows, localhost works the same as 127.0.0.1.
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:8080",
        "http://localhost:81",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:81",
        # Allow all origins by default in dev so the gateway doesn't need enumeration.
        "*",
    ]

    @property
    def cors_origins(self) -> List[str]:
        origins = os.getenv("CORS_ORIGINS")
        if origins:
            return [o.strip() for o in origins.split(",")]
        return self.CORS_ORIGINS


settings = Settings()
