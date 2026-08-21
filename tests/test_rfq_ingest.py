"""TDD Uppgift 3 — RFQ-ingest: validering + duplikatskydd."""
import pytest

from krets.rfq_ingest import EXPECTED_HEADER, import_csv, validate_row

BASE = {
    "rfq_id": "RFQ-9001", "datum": "2026-08-21", "riktning": "IN",
    "mpn": "STM32H723ZGT6", "tillverkare": "STMicroelectronics", "kategori": "MCU",
    "kvantitet": "25", "offererat_styckpris": "182.50", "valuta": "SEK",
    "ledtid_dagar": "140", "offert_giltig_till": "2026-09-04",
    "leverantor_kund": "Electrokit", "auktoriserad_kanal": "JA",
    "utfall": "OFFERT_MOTTAGEN", "vunnet_pris": "", "anteckning": "test",
}


def _row(**overrides):
    row = dict(BASE)
    row.update(overrides)
    return row


def test_giltig_rad_passerar():
    values, errors = validate_row(_row())
    assert errors == []
    assert values["rfq_id"] == "RFQ-9001"
    assert values["direction"] == "IN"
    assert values["authorized_channel"] is True
    assert str(values["unit_price"]) == "182.50"


def test_rfq_id_kravs():
    _, errors = validate_row(_row(rfq_id=""))
    assert any("rfq_id" in e for e in errors)


def test_riktning_maste_vara_in_eller_ut():
    _, errors = validate_row(_row(riktning="SIDOVÄG"))
    assert any("riktning" in e for e in errors)


def test_mpn_kravs():
    _, errors = validate_row(_row(mpn=""))
    assert any("mpn" in e for e in errors)


def test_ogiltigt_datum_avvisas():
    _, errors = validate_row(_row(datum="21 aug 2026"))
    assert any("datum" in e for e in errors)


def test_tomma_valfria_falt_blir_none_utan_fel():
    values, errors = validate_row(_row(kvantitet="", offererat_styckpris="",
                                       ledtid_dagar="", offert_giltig_till="",
                                       vunnet_pris="", valuta="", utfall="",
                                       auktoriserad_kanal="", tillverkare=""))
    assert errors == []
    assert values["qty"] is None
    assert values["unit_price"] is None
    assert values["authorized_channel"] is None


def test_utfall_valideras_mot_lista():
    _, errors = validate_row(_row(utfall="KANSKE"))
    assert any("utfall" in e for e in errors)


def test_auktoriserad_kanal_nej_blir_false():
    values, errors = validate_row(_row(auktoriserad_kanal="NEJ"))
    assert errors == []
    assert values["authorized_channel"] is False


def test_valuta_tre_bokstaver():
    _, errors = validate_row(_row(valuta="SE"))
    assert any("valuta" in e for e in errors)


def _write_csv(tmp_path, rows):
    p = tmp_path / "rfq.csv"
    lines = [",".join(EXPECTED_HEADER)]
    for r in rows:
        lines.append(",".join(r.get(h, "") for h in EXPECTED_HEADER))
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(p)


@pytest.mark.integration
def test_import_skriver_till_databas_och_stoppar_dubbletter(tmp_path, db_conn):
    db_conn.execute("DELETE FROM rfq WHERE rfq_id LIKE 'RFQ-9%'")
    path = _write_csv(tmp_path, [_row(), _row(rfq_id="RFQ-9002", mpn="VL53L0X")])
    res = import_csv(path, db_conn)
    assert res.inserted == 2
    assert res.duplicates == 0

    # Återkörning: samma fil igen → allt är dubbletter, inga nya rader
    res2 = import_csv(path, db_conn)
    assert res2.inserted == 0
    assert res2.duplicates == 2

    n = db_conn.execute(
        "SELECT count(*) FROM rfq WHERE rfq_id IN ('RFQ-9001','RFQ-9002')"
    ).fetchone()[0]
    assert n == 2


@pytest.mark.integration
def test_import_avvisar_daliga_rader_men_sparar_bra(tmp_path, db_conn):
    db_conn.execute("DELETE FROM rfq WHERE rfq_id LIKE 'RFQ-9%'")
    path = _write_csv(tmp_path, [
        _row(rfq_id="RFQ-9100"),
        _row(rfq_id="", datum="2026-08-21"),          # avvisas
        _row(rfq_id="RFQ-9101", riktning="FEL"),       # avvisas
    ])
    res = import_csv(path, db_conn)
    assert res.inserted == 1
    assert res.rejected == 2
