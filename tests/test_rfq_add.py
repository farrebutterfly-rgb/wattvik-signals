import sqlite3
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest

from krets.rfq_add import CSV_LOG, run_interactive_add


def _sqlite_conn():
    c = sqlite3.connect(":memory:")
    c.execute("""
        CREATE TABLE rfq (
            rfq_id TEXT PRIMARY KEY,
            rfq_date TEXT,
            direction TEXT,
            mpn TEXT,
            manufacturer TEXT,
            category TEXT,
            qty INTEGER,
            unit_price REAL,
            currency TEXT,
            lead_days INTEGER,
            quote_valid_until TEXT,
            counterparty TEXT,
            authorized_channel INTEGER,
            outcome TEXT,
            won_price REAL,
            note TEXT
        )
    """)
    return c


def test_valid_input_inserts_and_writes_csv(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript("""
        CREATE TABLE rfq (
            rfq_id TEXT PRIMARY KEY,
            rfq_date TEXT, direction TEXT, mpn TEXT,
            manufacturer TEXT, category TEXT, qty INTEGER,
            unit_price REAL, currency TEXT, lead_days INTEGER,
            quote_valid_until TEXT, counterparty TEXT,
            authorized_channel INTEGER, outcome TEXT, won_price REAL, note TEXT
        );
    """)
    conn.close()

    def make_conn():
        return sqlite3.connect(str(db_path))

    monkeypatch.setattr("krets.rfq_add.get_conn", make_conn)
    monkeypatch.setattr("krets.rfq_add.CSV_LOG", tmp_path / "rfq_test.csv")

    inputs = [
        "2026-08-22", "IN", "TEST123", "Vendor", "CAT", "10",
        "1.50", "SEK", "14", "2026-09-01", "Digi", "JA",
        "2", "1.40", "note", "j",
    ]
    monkeypatch.setattr("builtins.input", lambda _: inputs.pop(0))

    rc = run_interactive_add()
    assert rc == 0

    c2 = sqlite3.connect(str(db_path))
    rows = c2.execute("SELECT rfq_id, mpn, direction FROM rfq").fetchall()
    assert len(rows) == 1
    assert rows[0][1] == "TEST123"
    c2.close()

    log = tmp_path / "rfq_test.csv"
    assert log.exists()
    text = log.read_text(encoding="utf-8")
    assert "TEST123" in text


def test_abort_during_input_does_not_write(tmp_path, monkeypatch):
    conn = _sqlite_conn()
    monkeypatch.setattr("krets.rfq_add.get_conn", lambda: conn)
    monkeypatch.setattr("krets.rfq_add.CSV_LOG", tmp_path / "rfq_test.csv")

    inputs = ["2026-08-22", "q"]
    monkeypatch.setattr("builtins.input", lambda _: inputs.pop(0))

    rc = run_interactive_add()
    assert rc == 0

    assert conn.execute("SELECT count(*) FROM rfq").fetchone()[0] == 0
    assert not (tmp_path / "rfq_test.csv").exists()
