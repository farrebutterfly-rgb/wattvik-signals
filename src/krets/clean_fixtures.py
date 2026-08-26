"""Rensning av fixture/test-data från databasen.

Kräver --allow-prod för att köras (säkerhetsmekanism).
"""
from __future__ import annotations

import logging

from .db import get_conn

log = logging.getLogger("krets.clean_fixtures")

FIXTURE_EPISODES = {"test-episod-1"}
FIXTURE_SIGNALS = {
    ("2026-07-23", "fusion_greensheet", "Eyoel Industry Insider Test"),
    ("2026-07-28", "fusion_greensheet", "Mandar's test #2"),
    ("2026-07-28", "fusion_greensheet", "Mandar Industry Insider Test"),
}


def clean_fixtures(allow_prod: bool) -> dict:
    if not allow_prod:
        return {
            "status": "blocked",
            "message": "Använd --allow-prod för att bekräfta rensning mot denna databas.",
        }

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            # Radera fixture-episoder
            cur.execute(
                "DELETE FROM episode WHERE episode_id = ANY(%s)",
                (list(FIXTURE_EPISODES),),
            )
            deleted_episodes = cur.rowcount

            # Radera fixture-signaler (cascadar till signal_tag och alerts_fired)
            deleted_signals = 0
            for sig_date, source, title in FIXTURE_SIGNALS:
                cur.execute(
                    """
                    DELETE FROM public_signal
                    WHERE sig_date = %s AND source = %s AND title = %s
                    """,
                    (sig_date, source, title),
                )
                deleted_signals += cur.rowcount

        log.info(
            "Rensade %d fixture-episoder och %d fixture-signaler",
            deleted_episodes,
            deleted_signals,
        )
        return {
            "status": "ok",
            "deleted_episodes": deleted_episodes,
            "deleted_signals": deleted_signals,
        }
    finally:
        conn.close()
