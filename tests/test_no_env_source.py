"""Säkerhetskoll: inget skript får source:a .env som skalkod."""
from __future__ import annotations

import subprocess
from pathlib import Path


def test_no_shell_script_sources_dotenv():
    """Alla .sh-filer i repot skannas efter 'source .env' eller '. .env'."""
    repo = Path(__file__).resolve().parents[1]
    bad = []
    for path in repo.rglob("*.sh"):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("source ") and ".env" in stripped:
                bad.append((path.relative_to(repo), line.strip()))
            if stripped.startswith(". ") and ".env" in stripped:
                bad.append((path.relative_to(repo), line.strip()))
    assert not bad, f"Förbjudna .env-source-rader hittade: {bad}"
