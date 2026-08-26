import email
import email.policy
import sqlite3
from pathlib import Path

import pytest

from krets.sources.email_ingest import ingest, iter_dir, route
from krets.sources.email_parsers import DOMAIN_REGISTRY
from krets.sources.email_parsers.generic import detect_kind, extract_mpn

FIX = Path(__file__).parent / "fixtures" / "emails"

def _conn():
    c = sqlite3.connect(":memory:")
    c.execute("""CREATE TABLE public_signal(
        sig_date TEXT NOT NULL, source TEXT NOT NULL, kind TEXT,
        mpn_hint TEXT, category_hint TEXT, title TEXT, url TEXT,
        PRIMARY KEY (sig_date, source, url))""")
    return c

def _msg(name):
    return email.message_from_bytes((FIX / f"{name}.eml").read_bytes(), policy=email.policy.default)

ALL7 = ["stmicroelectronics","infineon","onsemi","nxp","ti","renesas","nexperia"]

def test_registry_has_all_seven():
    sources = {v[0] for v in DOMAIN_REGISTRY.values()}
    assert set(ALL7) <= sources

@pytest.mark.parametrize("name", ALL7)
def test_router_and_parse(name):
    hit = route(_msg(name))
    assert hit is not None and hit[0] == name
    sigs = hit[1](_msg(name))
    assert len(sigs) == 1
    s = sigs[0]
    assert s.source == name and s.kind in ("pcn","eol")
    assert s.title and s.url
    assert "JESD46" not in s.title  # aldrig brödtext

def test_kind_detection():
    assert detect_kind("End of Life notification: TPS54331DR") == "eol"
    assert detect_kind("last time buy for IPB60R099") == "eol"
    assert detect_kind("PCN: wafer fab change") == "pcn"

def test_mpn_extraction():
    assert extract_mpn("PCN ADV-2026-113: STM32H723ZGT6 assembly site transfer") == "STM32H723ZGT6"
    assert extract_mpn("Quarterly quality newsletter") is None

def test_url_fallback_is_msgid():
    s = route(_msg("infineon"))[1](_msg("infineon"))[0]
    assert s.url.startswith("msgid:")

def test_full_ingest_and_idempotence(tmp_path):
    conn = _conn()
    stats1 = ingest(iter_dir(FIX), conn, tmp_path / "arch")
    assert stats1["seen"] == 8
    assert stats1["unrouted"] == 1          # unknown sender: arkiverad, ej parsad
    assert stats1["inserted"] == 7
    stats2 = ingest(iter_dir(FIX), conn, tmp_path / "arch")   # körning 2, samma dag
    assert stats2["skipped_dup"] == 8       # arkiv-existens stoppar allt
    assert stats2["inserted"] == 0
    rows = conn.execute("SELECT COUNT(*) FROM public_signal").fetchone()[0]
    assert rows == 7                        # inga dubbletter

def test_db_conflict_guard_without_archive(tmp_path):
    conn = _conn()
    ingest(iter_dir(FIX), conn, tmp_path / "a1")
    ingest(iter_dir(FIX), conn, tmp_path / "a2")  # nytt arkiv -> DB-PK måste hålla emot
    rows = conn.execute("SELECT COUNT(*) FROM public_signal").fetchone()[0]
    assert rows == 7

def test_body_never_stored(tmp_path):
    conn = _conn()
    ingest(iter_dir(FIX), conn, tmp_path / "arch")
    for (title, url) in conn.execute("SELECT title,url FROM public_signal"):
        assert "Dear customer" not in title and "JESD46" not in title
