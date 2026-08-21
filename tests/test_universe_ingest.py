from io import StringIO
from pathlib import Path

import pytest

from krets.universe_ingest import import_csv, validate_row


def _conn():
    import sqlite3
    c = sqlite3.connect(":memory:")
    c.execute("""
        CREATE TABLE universe (
            mpn TEXT PRIMARY KEY,
            category TEXT,
            grade TEXT,
            alt_count INTEGER,
            unit_floor_sek REAL,
            added_by TEXT,
            added_at TEXT,
            active BOOLEAN DEFAULT 1
        )
    """)
    return c


def test_giltig_rad_passerar():
    values, errors = validate_row({
        "mpn": "STM32H723ZGT6",
        "tillverkare": "ST",
        "kategori": "MCU",
        "grade": "A",
        "alt_antal": "2",
        "unit_floor_sek": "45.50",
        "aktiv": "JA",
        "lagt_till_av": "test",
    })
    assert errors == []
    assert values is not None
    assert values["mpn"] == "STM32H723ZGT6"
    assert values["active"] is True


def test_saknad_mpn_avvisas():
    _, errors = validate_row({"mpn": "", "aktiv": "JA"})
    assert "mpn krävs" in errors


def test_dublett_skippas():
    csv = "mpn,kategori\nCAP001,CAP\nCAP001,CAP"
    p = Path("/tmp/test_universe.csv")
    p.write_text(csv, encoding="utf-8")
    conn = _conn()
    res = import_csv(p, conn)
    assert res.inserted == 1
    assert res.duplicates == 1


def test_alt_antal_negativt_avvisas():
    _, errors = validate_row({"mpn": "X", "alt_antal": "-1"})
    assert any("negativt" in e for e in errors)


def test_aktiv_default_true():
    values, errors = validate_row({"mpn": "X"})
    assert errors == []
    assert values is not None
    assert values["active"] is True
