"""Uppgift 3 — RFQ-ingest. Läser KRETS_RFQ-logg_mall.csv-formatet, validerar
och skriver till rfq-tabellen. Duplikatskydd på rfq_id (INSERT .. DO NOTHING).
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

import psycopg

EXPECTED_HEADER = [
    "rfq_id", "datum", "riktning", "mpn", "tillverkare", "kategori", "kvantitet",
    "offererat_styckpris", "valuta", "ledtid_dagar", "offert_giltig_till",
    "leverantor_kund", "auktoriserad_kanal", "utfall", "vunnet_pris", "anteckning",
]

VALID_DIRECTIONS = {"IN", "UT"}
VALID_OUTCOMES = {"OFFERT_MOTTAGEN", "KOPT", "FORLORAD", "UTGANGEN"}
_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


@dataclass
class RowResult:
    row: int
    rfq_id: str | None
    status: str          # inserted|duplicate|rejected
    errors: list[str] = field(default_factory=list)


@dataclass
class ImportResult:
    results: list[RowResult] = field(default_factory=list)

    @property
    def inserted(self) -> int:
        return sum(1 for r in self.results if r.status == "inserted")

    @property
    def duplicates(self) -> int:
        return sum(1 for r in self.results if r.status == "duplicate")

    @property
    def rejected(self) -> int:
        return sum(1 for r in self.results if r.status == "rejected")


def _opt_date(value: str, field_name: str, errors: list[str]) -> date | None:
    value = value.strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        errors.append(f"{field_name}: ogiltigt datum '{value}' (YYYY-MM-DD förväntas)")
        return None


def _opt_int(value: str, field_name: str, errors: list[str]) -> int | None:
    value = value.strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        errors.append(f"{field_name}: ogiltigt heltal '{value}'")
        return None


def _opt_decimal(value: str, field_name: str, errors: list[str]) -> Decimal | None:
    value = value.strip()
    if not value:
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        errors.append(f"{field_name}: ogiltigt belopp '{value}'")
        return None


def validate_row(row: dict[str, str]) -> tuple[dict, list[str]]:
    """Validera en CSV-rad. Returnerar (värden, fel). Värden är None-safe."""
    errors: list[str] = []

    rfq_id = row.get("rfq_id", "").strip()
    if not rfq_id:
        errors.append("rfq_id saknas")

    rfq_date = _opt_date(row.get("datum", ""), "datum", errors)
    if rfq_date is None and not row.get("datum", "").strip():
        errors.append("datum saknas (NOT NULL)")

    direction = row.get("riktning", "").strip().upper()
    if direction not in VALID_DIRECTIONS:
        errors.append(f"riktning måste vara IN eller UT, fick '{row.get('riktning', '')}'")

    mpn = row.get("mpn", "").strip()
    if not mpn:
        errors.append("mpn saknas (NOT NULL)")

    qty = _opt_int(row.get("kvantitet", ""), "kvantitet", errors)
    unit_price = _opt_decimal(row.get("offererat_styckpris", ""), "offererat_styckpris", errors)
    lead_days = _opt_int(row.get("ledtid_dagar", ""), "ledtid_dagar", errors)
    valid_until = _opt_date(row.get("offert_giltig_till", ""), "offert_giltig_till", errors)
    won_price = _opt_decimal(row.get("vunnet_pris", ""), "vunnet_pris", errors)

    currency = row.get("valuta", "").strip().upper() or None
    if currency and not _CURRENCY_RE.match(currency):
        errors.append(f"valuta måste vara 3 bokstäver (ISO 4217), fick '{currency}'")

    auth_raw = row.get("auktoriserad_kanal", "").strip().upper()
    authorized = None
    if auth_raw:
        if auth_raw == "JA":
            authorized = True
        elif auth_raw == "NEJ":
            authorized = False
        else:
            errors.append(f"auktoriserad_kanal måste vara JA eller NEJ, fick '{auth_raw}'")

    outcome = row.get("utfall", "").strip().upper() or None
    if outcome and outcome not in VALID_OUTCOMES:
        errors.append(f"utfall måste vara en av {sorted(VALID_OUTCOMES)}, fick '{outcome}'")

    values = {
        "rfq_id": rfq_id,
        "rfq_date": rfq_date,
        "direction": direction or None,
        "mpn": mpn or None,
        "manufacturer": row.get("tillverkare", "").strip() or None,
        "category": row.get("kategori", "").strip() or None,
        "qty": qty,
        "unit_price": unit_price,
        "currency": currency,
        "lead_days": lead_days,
        "quote_valid_until": valid_until,
        "counterparty": row.get("leverantor_kund", "").strip() or None,
        "authorized_channel": authorized,
        "outcome": outcome,
        "won_price": won_price,
        "note": row.get("anteckning", "").strip() or None,
    }
    return values, errors


def import_csv(path: str, conn: psycopg.Connection) -> ImportResult:
    result = ImportResult()
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != EXPECTED_HEADER:
            raise ValueError(
                f"CSV-header matchar inte KRETS_RFQ-logg_mall: {reader.fieldnames}"
            )
        for i, row in enumerate(reader, start=2):  # rad 1 = header
            values, errors = validate_row(row)
            rfq_id = values.get("rfq_id")
            if errors:
                result.results.append(RowResult(i, rfq_id, "rejected", errors))
                continue
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO rfq (rfq_id, rfq_date, direction, mpn, manufacturer,
                        category, qty, unit_price, currency, lead_days,
                        quote_valid_until, counterparty, authorized_channel,
                        outcome, won_price, note)
                    VALUES (%(rfq_id)s, %(rfq_date)s, %(direction)s, %(mpn)s,
                        %(manufacturer)s, %(category)s, %(qty)s, %(unit_price)s,
                        %(currency)s, %(lead_days)s, %(quote_valid_until)s,
                        %(counterparty)s, %(authorized_channel)s, %(outcome)s,
                        %(won_price)s, %(note)s)
                    ON CONFLICT (rfq_id) DO NOTHING
                    RETURNING rfq_id
                    """,
                    values,
                )
                if cur.fetchone() is not None:
                    result.results.append(RowResult(i, rfq_id, "inserted"))
                else:
                    result.results.append(RowResult(i, rfq_id, "duplicate"))
    return result
