import sqlite3
from datetime import date
from pathlib import Path

from krets.match import match_mpns_with_conn

# Relativt datum: signalfönstren räknas bakåt från idag.
TODAY = date.today().isoformat()


def _conn():
    c = sqlite3.connect(":memory:")
    c.execute("""
        CREATE TABLE public_signal (
            sig_date TEXT,
            source TEXT,
            kind TEXT,
            mpn_hint TEXT,
            category_hint TEXT,
            title TEXT,
            url TEXT,
            PRIMARY KEY (sig_date, source, url)
        )
    """)
    c.execute("""
        CREATE TABLE universe (
            mpn TEXT PRIMARY KEY,
            category TEXT,
            grade TEXT
        )
    """)
    c.execute("""
        CREATE TABLE episode (
            episode_id TEXT PRIMARY KEY,
            mpn_pattern TEXT,
            category TEXT,
            onset_date TEXT,
            peak_date TEXT,
            price_delta_pct REAL,
            source_doc TEXT
        )
    """)
    return c


def test_match_universe_and_signal():
    conn = _conn()
    conn.execute("INSERT INTO universe VALUES ('STM32H723ZGT6','MCU','A')")
    conn.execute(
        f"INSERT INTO public_signal VALUES ('{TODAY}','st','pcn','STM32H723ZGT6',NULL,'PCN','http://x')"
    )
    p = Path("/tmp/test_match2.csv")
    p.write_text("mpn\nSTM32H723ZGT6\n", encoding="utf-8")
    results = match_mpns_with_conn(conn, p)
    types = {r.hit_type for r in results}
    assert "universe" in types
    assert "signal" in types


def test_match_episode_pattern():
    conn = _conn()
    conn.execute("INSERT INTO episode VALUES ('stm-test','STM32*','MCU',NULL,NULL,NULL,NULL)")
    conn.execute(
        f"INSERT INTO public_signal VALUES ('{TODAY}','st','pcn','STM32H723ZGT6',NULL,'PCN','http://x')"
    )
    p = Path("/tmp/test_match3.csv")
    p.write_text("mpn\nSTM32H723ZGT6\n", encoding="utf-8")
    results = match_mpns_with_conn(conn, p)
    assert any(r.hit_type == "episode" for r in results)
