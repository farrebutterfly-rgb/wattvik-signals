"""Uppgift 2 — episodbibliotek (S4-facit). Laddar seed-data från JSON till
episode-tabellen. Osäkra fält är NULL i seed-filen — aldrig gissade.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import psycopg

REQUIRED_KEYS = {"episode_id", "category", "source_doc"}


def load_seed(path: str | Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Seed-filen måste vara en JSON-array")
    out = []
    for i, ep in enumerate(data):
        missing = REQUIRED_KEYS - set(ep)
        if missing:
            raise ValueError(f"Episod {i}: saknar obligatoriska fält {missing}")
        for f in ("onset_date", "peak_date"):
            if ep.get(f) is not None:
                date.fromisoformat(ep[f])  # kastar ValueError vid ogiltigt
        if ep.get("price_delta_pct") is not None and not isinstance(
            ep["price_delta_pct"], (int, float)
        ):
            raise ValueError(f"Episod {ep['episode_id']}: price_delta_pct måste vara tal eller null")
        out.append(ep)
    return out


def seed_episodes(conn: psycopg.Connection, path: str | Path) -> tuple[int, int]:
    """Infoga episoder idempotent. Returnerar (infogade, dubbletter)."""
    episodes = load_seed(path)
    inserted = dupes = 0
    with conn.cursor() as cur:
        for ep in episodes:
            cur.execute(
                """
                INSERT INTO episode (episode_id, mpn_pattern, category, onset_date,
                    peak_date, price_delta_pct, source_doc)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (episode_id) DO NOTHING
                RETURNING episode_id
                """,
                (
                    ep["episode_id"], ep.get("mpn_pattern"), ep["category"],
                    ep.get("onset_date"), ep.get("peak_date"),
                    ep.get("price_delta_pct"), ep["source_doc"],
                ),
            )
            if cur.fetchone() is not None:
                inserted += 1
            else:
                dupes += 1
    return inserted, dupes
