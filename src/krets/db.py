"""Databaslager. Aldrig UPDATE mot kärntabellerna — endast INSERT.

Idempotens: public_signal har PK (sig_date, source, url) och rfq har PK rfq_id,
så återkörning samma dag ger inga dubbletter (ON CONFLICT DO NOTHING).
"""
from __future__ import annotations

from pathlib import Path

import psycopg

from .config import REPO_ROOT, pg_dsn
from .signals import Signal


def get_conn(dsn: str | None = None) -> psycopg.Connection:
    return psycopg.connect(dsn or pg_dsn(), autocommit=True)


def init_db(conn: psycopg.Connection, schema_path: Path | None = None) -> None:
    sql = (schema_path or REPO_ROOT / "schema.sql").read_text(encoding="utf-8")
    conn.execute(sql)
    # Kör migrationer i nummerordning
    migrations_dir = REPO_ROOT / "db" / "migrations"
    if migrations_dir.exists():
        for path in sorted(migrations_dir.glob("*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))


def insert_signals(conn: psycopg.Connection, signals: list[Signal]) -> int:
    """Infoga signaler idempotent. Returnerar antal faktiskt infogade rader."""
    inserted = 0
    with conn.cursor() as cur:
        for s in signals:
            cur.execute(
                """
                INSERT INTO public_signal
                    (sig_date, source, kind, mpn_hint, category_hint, title, url)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (sig_date, source, url) DO NOTHING
                RETURNING sig_date
                """,
                (s.sig_date, s.source, s.kind, s.mpn_hint, s.category_hint, s.title, s.url),
            )
            if cur.fetchone() is not None:
                inserted += 1
    return inserted


def count_signals(conn: psycopg.Connection) -> int:
    row = conn.execute("SELECT count(*) FROM public_signal").fetchone()
    return int(row[0])
