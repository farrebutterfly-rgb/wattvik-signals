"""Daglig ingest-körning. Idempotent och återkörbar.

Per källa: hämta → parsa → infoga (ON CONFLICT DO NOTHING) → logga.
Ett källfel stoppar aldrig körningen — det loggas och larm-stubbas.
Efter ingest: tagga alla signaler, kolla larmregler.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date

from .alerts import check_and_fire
from .db import get_conn, insert_signals
from .signal_tag import tag_all_signals
from .sources.base import fetch
from .sources.parsers import PARSERS
from .sources.registry import active_sources

log = logging.getLogger("krets.ingest")


@dataclass
class SourceResult:
    source: str
    fetched: int = 0
    inserted: int = 0
    error: str | None = None


@dataclass
class IngestResult:
    run_date: date
    results: list[SourceResult] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(r.error is None for r in self.results)

    @property
    def total_inserted(self) -> int:
        return sum(r.inserted for r in self.results)


def run_ingest(only: list[str] | None = None, today: date | None = None) -> IngestResult:
    today = today or date.today()
    result = IngestResult(run_date=today)
    conn = get_conn()
    try:
        for src in active_sources(only):
            res = SourceResult(source=src.name)
            result.results.append(res)
            try:
                text = fetch(src.url)
                signals = PARSERS[src.parser](text, src.name, src.kind_default, today)
                res.fetched = len(signals)
                res.inserted = insert_signals(conn, signals)
                log.info("%s: %d hämtade, %d nya", src.name, res.fetched, res.inserted)
            except Exception as exc:  # noqa: BLE001 — källfel stoppar aldrig körningen
                res.error = f"{type(exc).__name__}: {exc}"
                log.error("%s: FEL %s", src.name, res.error)

        # Taggning + larmstubb (aldrig UPDATE)
        tagged = tag_all_signals(conn)
        log.info("signal_tag: %d nya taggar", tagged)
        fired = check_and_fire(conn, since_days=1)
        log.info("alerts: %s", fired)
    finally:
        conn.close()
    return result
