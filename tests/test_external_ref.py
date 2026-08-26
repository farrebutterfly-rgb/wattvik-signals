"""Tester för external_ref-import.

Regel: Aldrig till public_signal. Aldrig i sync-lovable.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from krets.external_ref_ingest import import_external


@pytest.fixture
def external_csv(tmp_path: Path) -> Path:
    p = tmp_path / "external.csv"
    p.write_text("mpn,lifecycle_status,eol_forecast\nABC123,ACTIVE,2030-01-01\n,OBSOLETE,2026-01-01\n", encoding="utf-8")
    return p


def test_import_external_infogar_och_avvisar(db_conn, external_csv):
    import uuid
    lic = f"LIC-TEST-{uuid.uuid4().hex[:8]}"
    res = import_external(external_csv, "testsrc", lic, conn=db_conn)
    assert res.inserted == 1
    assert res.rejected == 1

    cur = db_conn.execute("SELECT mpn, source_name, license_id, lifecycle_status FROM external_ref WHERE license_id = %s", (lic,))
    rows = cur.fetchall()
    assert len(rows) == 1
    assert rows[0][0] == "ABC123"
    assert rows[0][1] == "testsrc"
    assert rows[0][2] == lic
    assert rows[0][3] == "ACTIVE"


def test_import_external_inte_i_public_signal(db_conn, external_csv):
    import uuid
    lic = f"LIC-TEST-{uuid.uuid4().hex[:8]}"
    import_external(external_csv, "testsrc", lic, conn=db_conn)
    cur = db_conn.execute("SELECT count(*) FROM public_signal WHERE source = 'testsrc'")
    assert cur.fetchone()[0] == 0
