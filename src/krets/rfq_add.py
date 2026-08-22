"""Interaktiv RFQ-inmatning för icke-utvecklare.

Fält-för-fält, svenska ledtexter, tydliga fel, avbryt när som helst.
Skriver raden till både `rfq`-tabellen och en CSV-logg atomiskt.
"""
from __future__ import annotations

import csv
import re
import sqlite3
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Callable

from .config import REPO_ROOT
from .db import get_conn
from .db_compat import ph

CSV_LOG = REPO_ROOT / "data" / "rfq_log.csv"

DIRECTIONS = {"in": "IN", "ut": "UT"}
OUTCOMES = {"": None, "1": "OFFERT_MOTTAGEN", "2": "KOPT", "3": "FORLORAD", "4": "UTGANGEN"}

FIELDS = [
    ("rfq_date", "Datum (YYYY-MM-DD)", True),
    ("direction", "Riktning (IN/UT)", True),
    ("mpn", "MPN", True),
    ("manufacturer", "Tillverkare", False),
    ("category", "Kategori", False),
    ("qty", "Kvantitet (heltal)", False),
    ("unit_price", "Offererat styckpris", False),
    ("currency", "Valuta (3 bokstäver, t.ex. SEK)", False),
    ("lead_days", "Ledtid i dagar (heltal)", False),
    ("quote_valid_until", "Offert giltig till (YYYY-MM-DD, tom om oklar)", False),
    ("counterparty", "Leverantör/Kund", False),
    ("authorized_channel", "Auktoriserad kanal? (JA/NEJ)", False),
    ("outcome", "Utfall (1=OFFERT_MOTTAGEN, 2=KOPT, 3=FORLORAD, 4=UTGANGEN, tom=oklar)", False),
    ("won_price", "Vunnet pris", False),
    ("note", "Anteckning", False),
]


def _next_rfq_id(conn) -> str:
    rows = conn.execute("SELECT rfq_id FROM rfq WHERE rfq_id LIKE 'RFQ-%'").fetchall()
    nums = []
    for (rid,) in rows:
        m = re.match(r"RFQ-(\d+)", rid)
        if m:
            nums.append(int(m.group(1)))
    if CSV_LOG.exists():
        with CSV_LOG.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader or []:
                m = re.match(r"RFQ-(\d+)", row.get("rfq_id", ""))
                if m:
                    nums.append(int(m.group(1)))
    nxt = max(nums, default=0) + 1
    return f"RFQ-{nxt:04d}"


def _parse_date(text: str) -> date:
    return date.fromisoformat(text.strip())


def _parse_int(text: str) -> int:
    return int(text.strip())


def _parse_decimal(text: str) -> Decimal:
    return Decimal(text.strip().replace(",", "."))


def _read_field(name: str, label: str, required: bool) -> tuple[bool, object]:
    """Return (ok, value). ok=False means user aborted."""
    while True:
        suffix = " *" if required else ""
        prompt = f"{label}{suffix} (q=avbryt): "
        raw = input(prompt).strip()
        if raw.lower() == "q":
            return False, None
        if raw == "" and not required:
            return True, None
        if raw == "" and required:
            print("  → Fältet är obligatoriskt.")
            continue
        try:
            if name == "rfq_date":
                return True, _parse_date(raw)
            if name == "direction":
                val = DIRECTIONS.get(raw.lower())
                if not val:
                    print("  → Ange IN eller UT.")
                    continue
                return True, val
            if name == "mpn":
                if len(raw) < 2:
                    print("  → MPN måste vara minst två tecken.")
                    continue
                return True, raw
            if name == "qty":
                val = _parse_int(raw)
                if val < 1:
                    print("  → Kvantiteten måste vara minst 1.")
                    continue
                return True, val
            if name == "unit_price":
                val = _parse_decimal(raw)
                if val < 0:
                    print("  → Priset kan inte vara negativt.")
                    continue
                return True, val
            if name == "currency":
                if not re.fullmatch(r"[A-Za-z]{3}", raw):
                    print("  → Valutan måste vara tre bokstäver.")
                    continue
                return True, raw.upper()
            if name == "lead_days":
                val = _parse_int(raw)
                if val < 0:
                    print("  → Ledtiden kan inte vara negativ.")
                    continue
                return True, val
            if name == "quote_valid_until":
                val = _parse_date(raw)
                return True, val
            if name == "authorized_channel":
                if raw.lower() in ("ja", "j", "yes"):
                    return True, True
                if raw.lower() in ("nej", "n", "no"):
                    return True, False
                print("  → Ange JA eller NEJ.")
                continue
            if name == "outcome":
                val = OUTCOMES.get(raw.lower())
                if raw.lower() not in OUTCOMES:
                    print("  → Ange 1, 2, 3, 4 eller lämna tom.")
                    continue
                return True, val
            if name == "won_price":
                val = _parse_decimal(raw)
                if val < 0:
                    print("  → Priset kan inte vara negativt.")
                    continue
                return True, val
            # Alla övriga textfält
            return True, raw
        except ValueError as exc:
            print(f"  → Ogiltigt format: {exc}")


def _cross_validate(row: dict) -> list[str]:
    errors = []
    if row.get("quote_valid_until") and row.get("rfq_date"):
        if row["quote_valid_until"] < row["rfq_date"]:
            errors.append("Offert giltig till kan inte vara före RFQ-datum.")
    return errors


def _row_to_csv(row: dict) -> dict:
    """Konvertera interna värden till CSV-kolumner enligt mallen."""
    bool_map = {True: "JA", False: "NEJ", None: ""}
    return {
        "rfq_id": row["rfq_id"],
        "datum": row["rfq_date"].isoformat() if row.get("rfq_date") else "",
        "riktning": row["direction"] or "",
        "mpn": row["mpn"] or "",
        "tillverkare": row.get("manufacturer") or "",
        "kategori": row.get("category") or "",
        "kvantitet": row.get("qty") if row.get("qty") is not None else "",
        "offererat_styckpris": str(row["unit_price"]) if row.get("unit_price") is not None else "",
        "valuta": row.get("currency") or "",
        "ledtid_dagar": row.get("lead_days") if row.get("lead_days") is not None else "",
        "offert_giltig_till": row["quote_valid_until"].isoformat() if row.get("quote_valid_until") else "",
        "leverantor_kund": row.get("counterparty") or "",
        "auktoriserad_kanal": bool_map.get(row.get("authorized_channel")),
        "utfall": row.get("outcome") or "",
        "vunnet_pris": str(row["won_price"]) if row.get("won_price") is not None else "",
        "anteckning": row.get("note") or "",
    }


def _write_csv(row: dict) -> None:
    CSV_LOG.parent.mkdir(parents=True, exist_ok=True)
    header = [
        "rfq_id", "datum", "riktning", "mpn", "tillverkare", "kategori",
        "kvantitet", "offererat_styckpris", "valuta", "ledtid_dagar",
        "offert_giltig_till", "leverantor_kund", "auktoriserad_kanal",
        "utfall", "vunnet_pris", "anteckning",
    ]
    exists = CSV_LOG.exists()
    with CSV_LOG.open("a", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=header)
        if not exists:
            writer.writeheader()
        writer.writerow(_row_to_csv(row))


def _insert_db(conn, row: dict) -> None:
    p = ph(conn)
    values = [
        row["rfq_id"], row["rfq_date"], row["direction"], row["mpn"],
        row.get("manufacturer"), row.get("category"), row.get("qty"),
        row.get("unit_price"), row.get("currency"), row.get("lead_days"),
        row.get("quote_valid_until"), row.get("counterparty"),
        row.get("authorized_channel"), row.get("outcome"), row.get("won_price"),
        row.get("note"),
    ]
    if isinstance(conn, sqlite3.Connection):
        values = [float(v) if isinstance(v, Decimal) else v for v in values]
    sql = f"""
    INSERT INTO rfq (
      rfq_id, rfq_date, direction, mpn, manufacturer, category, qty,
      unit_price, currency, lead_days, quote_valid_until, counterparty,
      authorized_channel, outcome, won_price, note
    ) VALUES ({p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p},{p})
    """
    cur = conn.cursor()
    try:
        cur.execute(sql, values)
    finally:
        cur.close()


def run_interactive_add() -> int:
    print("\n== Lägg till RFQ ==")
    print("Tryck q och Enter för att avbryta när som helst.\n")

    row: dict = {}
    for name, label, required in FIELDS:
        ok, value = _read_field(name, label, required)
        if not ok:
            print("\nAvbruten. Ingen rad har sparats.")
            return 0
        row[name] = value

    errors = _cross_validate(row)
    if errors:
        for e in errors:
            print(f"  → {e}")
        print("\nAvbruten. Ingen rad har sparats.")
        return 0

    print("\nSammanfattning:")
    for name, label, _ in FIELDS:
        print(f"  {label}: {row.get(name)}")
    confirm = input("\nSpara? (j/n): ").strip().lower()
    if confirm not in ("j", "ja", "y", "yes"):
        print("\nAvbruten. Ingen rad har sparats.")
        return 0

    conn = get_conn()
    try:
        row["rfq_id"] = _next_rfq_id(conn)
        _insert_db(conn, row)
        conn.commit()
        _write_csv(row)
        print(f"\nSparat som {row['rfq_id']}.")
    except Exception as exc:
        print(f"\nFel vid sparande: {exc}")
        print("Ingen rad har sparats.")
        return 1
    finally:
        conn.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return run_interactive_add()
    except EOFError:
        print("\nAvbruten (EOF).")
        return 0
    except KeyboardInterrupt:
        print("\nAvbruten.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
