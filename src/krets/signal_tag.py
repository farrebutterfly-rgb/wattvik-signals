"""Deterministisk taggning av public_signal i separat tabell.

Regler:
- Aldrig UPDATE mot public_signal.
- Nyckelordsregler i kod, versionerade via rule_version.
- Inga LLM-anrop.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from .db_compat import adapt_date, ph

RULE_VERSION = "v1-20260821"

TAG_PATTERNS: dict[str, list[str]] = {
    "eol": [
        "end of life",
        "end-of-life",
        "last time buy",
        "last-time-buy",
        "ltb",
        "obsolete",
        "obsolescence",
        "discontinued",
        "production discontinued",
    ],
    "pcn": [
        "product change notification",
        "product change notice",
        "pcn",
        "process change notification",
        "process change notice",
    ],
    "price_hike": [
        "price increase",
        "price hike",
        "raises prices",
        "raising prices",
        "price adjustment",
        "price rise",
        "increases prices",
    ],
    "shortage": [
        "shortage",
        "supply constraint",
        "tight supply",
        "supply tight",
        "allocation",
        "supply crunch",
        "undersupply",
    ],
    "capacity": [
        "capacity expansion",
        "capacity crunch",
        "capacity shortage",
        "fab capacity",
        "production ramp",
        "ramping production",
        "adds capacity",
    ],
    "merger": [
        "acquisition",
        "acquires",
        "acquired",
        "merger",
        "merged",
        "to acquire",
    ],
}


def classify(title: str | None) -> str:
    """Klassificera en signalrubrik till en tagg. 'other' om inget matchar."""
    t = (title or "").lower()
    for tag in ("eol", "pcn", "price_hike", "shortage", "capacity", "merger"):
        for pattern in TAG_PATTERNS[tag]:
            if pattern in t:
                return tag
    return "other"


def tag_signal(conn, sig_date, source, url, title: str | None) -> bool:
    tag = classify(title)
    p = ph(conn)
    cur = conn.cursor()
    try:
        cur.execute(
            f"""
            INSERT INTO signal_tag (sig_date, source, url, tag, rule_version)
            VALUES ({p}, {p}, {p}, {p}, {p})
            ON CONFLICT (sig_date, source, url, tag) DO NOTHING
            """,
            (adapt_date(conn, sig_date), source, url, tag, RULE_VERSION),
        )
        return cur.rowcount is not None and cur.rowcount > 0
    finally:
        cur.close()


def tag_all_signals(conn) -> int:
    """Tagga alla rader i public_signal som inte redan har en tagg."""
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT ps.sig_date, ps.source, ps.url, ps.title
            FROM public_signal ps
            LEFT JOIN signal_tag st
              ON ps.sig_date = st.sig_date AND ps.source = st.source AND ps.url = st.url
            WHERE st.sig_date IS NULL
            """
        )
        rows = cur.fetchall()
    finally:
        cur.close()

    inserted = 0
    for sig_date, source, url, title in rows:
        if tag_signal(conn, sig_date, source, url, title):
            inserted += 1
    return inserted


def cli_retag() -> int:
    from .db import get_conn
    conn = get_conn()
    try:
        n = tag_all_signals(conn)
        print(f"signal_tag: {n} nya taggar (rule_version {RULE_VERSION})")
    finally:
        conn.close()
    return 0
