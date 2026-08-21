import sqlite3

import pytest

from krets.signal_tag import classify, tag_all_signals, tag_signal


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
        CREATE TABLE signal_tag (
            sig_date TEXT,
            source TEXT,
            url TEXT,
            tag TEXT,
            rule_version TEXT,
            PRIMARY KEY (sig_date, source, url, tag)
        )
    """)
    return c


def test_classify_pcn():
    assert classify("Product Change Notification for XYZ") == "pcn"


def test_classify_eol():
    assert classify("End of Life notice: ABC123") == "eol"


def test_classify_price_hike():
    assert classify("Vendor raises prices 10%") == "price_hike"


def test_classify_other():
    assert classify("Quarterly market report") == "other"


def test_tag_signal_creates_row():
    conn = _conn()
    conn.execute(
        "INSERT INTO public_signal VALUES ('2026-08-21','v','pcn',NULL,NULL,'PCN','http://x')"
    )
    assert tag_signal(conn, "2026-08-21", "v", "http://x", "PCN notice")
    rows = conn.execute("SELECT tag FROM signal_tag").fetchall()
    assert rows == [("pcn",)]


def test_tag_all_signals_skips_already_tagged():
    conn = _conn()
    conn.execute(
        "INSERT INTO public_signal VALUES ('2026-08-21','v','press',NULL,NULL,'Shortage report','http://x')"
    )
    assert tag_all_signals(conn) == 1
    assert tag_all_signals(conn) == 0
