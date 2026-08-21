"""Daglig push av public_signal till Lovable Cloud.

Spegel, aldrig sanningskälla. Push-only: vi läser ingenting från Lovable.
Endast public_signal synkas – aldrig rfq, episode, universe eller mail-arkiv.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import date
from pathlib import Path

import requests

from ..config import REPO_ROOT
from ..db import get_conn
from ..db_compat import adapt_date, ph

log = logging.getLogger("krets.sync.lovable")

SYNC_STATE_PATH = REPO_ROOT / "data" / "sync_state.json"
BATCH_SIZE = 200
MAX_RETRIES = 3
BASE_DELAY = 2.0


def _load_state() -> dict:
    if not SYNC_STATE_PATH.exists():
        return {"last_sig_date": "1970-01-01", "last_count": 0}
    return json.loads(SYNC_STATE_PATH.read_text(encoding="utf-8"))


def _save_state(state: dict) -> None:
    SYNC_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    SYNC_STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _fetch_rows(conn, since: date):
    p = ph(conn)
    rows = conn.execute(
        f"""
        SELECT sig_date, source, kind, mpn_hint, category_hint, title, url
        FROM public_signal
        WHERE sig_date > {p}
        ORDER BY sig_date, source, url
        """,
        (adapt_date(conn, since),),
    ).fetchall()
    return [
        {
            "sig_date": r[0].isoformat() if isinstance(r[0], date) else r[0],
            "source": r[1],
            "kind": r[2],
            "mpn_hint": r[3],
            "category_hint": r[4],
            "title": r[5],
            "url": r[6],
        }
        for r in rows
    ]


def _post_batch(url: str, key: str, batch: list[dict]) -> dict:
    last_exc: Exception | None = None
    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.post(
                url,
                json=batch,
                headers={"X-KRETS-KEY": key, "Content-Type": "application/json"},
                timeout=60,
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            last_exc = exc
            log.warning("Sync-försök %d/%d misslyckades: %s", attempt + 1, MAX_RETRIES, exc)
            if attempt < MAX_RETRIES - 1:
                time.sleep(BASE_DELAY * (2 ** attempt))
    raise last_exc or RuntimeError("Sync misslyckades efter alla försök")


def run_sync() -> dict:
    url = os.environ.get("KRETS_LOVABLE_INGEST_URL")
    key = os.environ.get("KRETS_INGEST_KEY")
    if not url or not key:
        log.info("Lovable-sync ej konfigurerad (KRETS_LOVABLE_INGEST_URL/KRETS_INGEST_KEY saknas), hoppar")
        return {"status": "skipped", "batches": 0, "rows": 0}

    state = _load_state()
    since = date.fromisoformat(state.get("last_sig_date", "1970-01-01"))
    conn = get_conn()
    try:
        rows = _fetch_rows(conn, since)
    finally:
        conn.close()

    if not rows:
        log.info("Lovable-sync: inga nya rader sedan %s", since.isoformat())
        return {"status": "no_rows", "batches": 0, "rows": 0}

    total = len(rows)
    batches = 0
    inserted = 0
    for i in range(0, total, BATCH_SIZE):
        batch = rows[i : i + BATCH_SIZE]
        try:
            result = _post_batch(url, key, batch)
            batches += 1
            inserted += result.get("inserted", 0)
            log.info(
                "Lovable-sync batch %d: skickade %d, mottog %d, infogade %d",
                batches,
                len(batch),
                result.get("received", 0),
                result.get("inserted", 0),
            )
        except Exception as exc:
            log.error("Lovable-sync misslyckades på batch %d: %s", batches + 1, exc)
            return {"status": "failed", "batches": batches, "rows": i, "error": str(exc)}

    # Vattenstämpel flyttas bara vid fullständig succé
    last_row = rows[-1]
    _save_state({"last_sig_date": last_row["sig_date"], "last_count": total})
    log.info("Lovable-sync klar: %d rader i %d batcher", total, batches)
    return {"status": "ok", "batches": batches, "rows": total, "inserted": inserted}


def main(argv: list[str] | None = None) -> int:
    stats = run_sync()
    if stats["status"] == "failed":
        print(f"Lovable-sync misslyckades: {stats.get('error')}")
        return 0  # jobbet får aldrig faila
    print(
        f"Lovable-sync: {stats['status']}, {stats['rows']} rader, {stats['batches']} batcher"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
