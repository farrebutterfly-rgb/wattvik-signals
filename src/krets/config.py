"""Konfiguration via miljövariabler. Inga hemligheter i kod — se .env.example."""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    """Läs .env i repo-roten om den finns (enkel parser, inga beroenden)."""
    env_file = REPO_ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def pg_dsn() -> str:
    dsn = os.environ.get("KRETS_PG_DSN")
    if dsn:
        return dsn
    user = os.environ.get("KRETS_PG_USER", "krets")
    password = os.environ.get("KRETS_PG_PASSWORD", "")
    db = os.environ.get("KRETS_PG_DB", "krets")
    port = os.environ.get("KRETS_PG_PORT", "5433")
    return f"postgresql://{user}:{password}@127.0.0.1:{port}/{db}"


def log_dir() -> Path:
    d = REPO_ROOT / os.environ.get("KRETS_LOG_DIR", "logs")
    d.mkdir(parents=True, exist_ok=True)
    return d


def archive_dir() -> Path:
    d = REPO_ROOT / os.environ.get("KRETS_ARCHIVE_DIR", "data/pcn_archive")
    d.mkdir(parents=True, exist_ok=True)
    return d


def r2_configured() -> bool:
    return all(
        os.environ.get(k)
        for k in (
            "KRETS_R2_ENDPOINT",
            "KRETS_R2_BUCKET",
            "KRETS_R2_ACCESS_KEY_ID",
            "KRETS_R2_SECRET_ACCESS_KEY",
        )
    )
