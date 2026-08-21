"""Larm — STUBBAT enligt WO-001: skriver till logg, skickar ALDRIG mejl.

Ingen manuell eskalering före 2026-10-13. Jobb som faller >3 dygn loggas
och körningen fortsätter vid nästa schemalagda tillfälle.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .config import log_dir


def alert_stub(message: str) -> None:
    line = f"{datetime.now(timezone.utc).isoformat()} ALARM-STUB (ej skickat): {message}\n"
    with (log_dir() / "alerts.log").open("a", encoding="utf-8") as fh:
        fh.write(line)
