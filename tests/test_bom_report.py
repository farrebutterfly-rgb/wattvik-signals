"""Tester för bom-report.

Regel: INGEN score, INGEN sannolikhet, INGEN riskgradering.
Endast dokumenterade observationer.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from krets.bom_report import (
    BomRow,
    EpisodeHit,
    SignalHit,
    _build_report,
    _html_report,
    _markdown_report,
)


@pytest.fixture
def bom_csv(tmp_path: Path) -> Path:
    p = tmp_path / "bom.csv"
    p.write_text("mpn\nSTM32H723ZGT6\nNE555\n", encoding="utf-8")
    return p


def test_build_report_hittar_signaler_och_episoder(db_conn, bom_csv):
    rows = _build_report(db_conn, bom_csv)
    assert len(rows) == 2
    assert rows[0].mpn == "STM32H723ZGT6"
    assert rows[1].mpn == "NE555"


def test_html_innehaller_ingen_riskgradring():
    rows = [
        BomRow(
            mpn="ABC123",
            signals=[SignalHit(date(2026, 8, 21), "test", "pcn", "Test", None)],
            episodes=[EpisodeHit("ep-1", "MCU")],
        )
    ]
    html = _html_report(rows, date(2026, 8, 22))
    assert "ABC123" in html
    assert "pcn" in html
    assert "Test" in html
    assert "riskscore" not in html.lower()
    assert "sannolikhet" not in html.lower()
    assert "rekommendation" not in html.lower()
    assert "PILOTRAPPORT" in html


def test_markdown_innehaller_ingen_riskgradering():
    rows = [
        BomRow(
            mpn="ABC123",
            signals=[SignalHit(date(2026, 8, 21), "test", "pcn", "Test", "http://example.com")],
            episodes=[EpisodeHit("ep-1", "MCU")],
        )
    ]
    md = _markdown_report(rows, date(2026, 8, 22))
    assert "ABC123" in md
    assert "pcn" in md
    assert "[Test](http://example.com)" in md
    assert "riskscore" not in md.lower()
    assert "sannolikhet" not in md.lower()
    assert "rekommendation" not in md.lower()
    assert "PILOTRAPPORT" in md


def test_rader_utan_traff_listas_separat():
    rows = [
        BomRow(mpn="XYZ", signals=[], episodes=[]),
    ]
    html = _html_report(rows, date(2026, 8, 22))
    assert "Inga signaler" in html
    assert "XYZ" in html
    md = _markdown_report(rows, date(2026, 8, 22))
    assert "Inga signaler" in md
    assert "XYZ" in md
