"""Täckningsbladet mot påhittade körloggar. Ingen databas."""
from datetime import UTC, date, datetime

import pytest

from krets.tackning import EJ_BEVAKAD, INSAMLAT, SAKNAS, html_blad, tackning

TILLVERKARE = [("vishay", True), ("nxp", False), ("acme", True)]

# Påhittade rader i cli.py:s format, blandat med brus som ska ignoreras.
LOGG = """\
2026-10-01 06:00:01,100 INFO krets.ingest: vishay: 4 hämtade, 1 nya
2026-10-01 06:00:02,100 ERROR krets.ingest: acme: FEL ConnectionError: timeout
2026-10-01 06:00:03,100 INFO krets.ingest: signal_tag: 2 nya taggar
2026-10-02 06:00:01,100 INFO krets.ingest: vishay: 0 hämtade, 0 nya
2026-10-02 06:00:02,100 INFO krets.ingest: acme: 3 hämtade, 3 nya
2026-10-02 06:00:03,100 INFO krets.alerts: vishay: 99 hämtade
skräprad utan format
""".splitlines()


def test_status_per_dag_och_tillverkare():
    t = tackning(LOGG, TILLVERKARE, datetime(2026, 10, 3, 5, 0, tzinfo=UTC), dagar=3)
    assert t.dagar == [date(2026, 10, 1), date(2026, 10, 2), date(2026, 10, 3)]
    assert t.tillverkare == ["vishay", "nxp", "acme"]
    s = t.status
    assert s[(date(2026, 10, 1), "vishay")] == INSAMLAT
    assert s[(date(2026, 10, 1), "acme")] == SAKNAS          # FEL räknas som saknas
    assert s[(date(2026, 10, 2), "vishay")] == INSAMLAT      # 0 hämtade är ändå en lyckad körning
    assert s[(date(2026, 10, 2), "acme")] == INSAMLAT
    assert s[(date(2026, 10, 3), "vishay")] == SAKNAS        # ingen körning i dag
    assert all(s[(d, "nxp")] == EJ_BEVAKAD for d in t.dagar)


def test_farsk_korning_flaggas_inte():
    t = tackning(LOGG, TILLVERKARE, datetime(2026, 10, 3, 5, 0, tzinfo=UTC))
    assert t.senaste_korning == datetime(2026, 10, 2, 6, 0, 2, tzinfo=UTC)  # alerts-raden räknas inte
    assert not t.gammal


def test_korning_aldre_an_ett_dygn_flaggas():
    t = tackning(LOGG, TILLVERKARE, datetime(2026, 10, 3, 6, 0, 4, tzinfo=UTC))
    assert t.gammal
    assert "äldre än ett dygn" in html_blad(t)


def test_tom_logg_flaggas():
    t = tackning([], TILLVERKARE, datetime(2026, 10, 3, tzinfo=UTC), dagar=1)
    assert t.senaste_korning is None and t.gammal
    assert t.status[(date(2026, 10, 3), "vishay")] == SAKNAS
    assert "Ingen körning" in html_blad(t)


def test_html_har_alla_celler_och_escapar_namn():
    t = tackning(LOGG, [*TILLVERKARE, ("<x>", True)], datetime(2026, 10, 3, 5, 0, tzinfo=UTC), dagar=3)
    blad = html_blad(t)
    assert blad.count("<td") == 3 * 4
    assert "&lt;x&gt;" in blad and "<x>" not in blad
    assert "äldre än ett dygn" not in blad


def test_dagar_maste_vara_positivt_och_now_ha_zon():
    with pytest.raises(ValueError):
        tackning([], TILLVERKARE, datetime(2026, 10, 3, tzinfo=UTC), dagar=0)
    with pytest.raises(ValueError):
        tackning([], TILLVERKARE, datetime.fromisoformat("2026-10-03"))
