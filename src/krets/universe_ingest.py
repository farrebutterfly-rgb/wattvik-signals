"""Importera universe från CSV. Aldrig UPDATE — endast INSERT."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

import psycopg
import sqlite3


@dataclass
class RowResult:
    mpn: str | None
    status: str  # inserted | duplicate | rejected
    errors: list[str] = field(default_factory=list)


@dataclass
class ImportResult:
    inserted: int = 0
    duplicates: int = 0
    rejected: int = 0
    results: list[RowResult] = field(default_factory=list)


_TRUE = {"ja", "j", "true", "1", "yes"}
_FALSE = {"nej", "n", "false", "0", "no"}


def _bool(val: str) -> bool | None:
    v = (val or "").strip().lower()
    if v in _TRUE:
        return True
    if v in _FALSE:
        return False
    return None


def _int_or_none(val: str) -> tuple[int | None, str | None]:
    v = (val or "").strip()
    if not v:
        return None, None
    try:
        n = int(v)
        if n < 0:
            return None, "alt_antal får inte vara negativt"
        return n, None
    except ValueError:
        return None, "alt_antal måste vara ett heltal"


def _decimal_or_none(val: str) -> tuple[Decimal | None, str | None]:
    v = (val or "").strip()
    if not v:
        return None, None
    try:
        return Decimal(v.replace(",", ".")), None
    except InvalidOperation:
        return None, "unit_floor_sek måste vara ett tal"


def validate_row(row: dict[str, str]) -> tuple[dict | None, list[str]]:
    errors: list[str] = []
    mpn = (row.get("mpn") or "").strip()
    if not mpn:
        errors.append("mpn krävs")

    alt, err = _int_or_none(row.get("alt_antal") or "")
    if err:
        errors.append(err)

    floor, err = _decimal_or_none(row.get("unit_floor_sek") or "")
    if err:
        errors.append(err)

    active_in = (row.get("aktiv") or "").strip()
    active = _bool(active_in)
    if active_in and active is None:
        errors.append("aktiv måste vara JA/NEJ")

    if errors:
        return None, errors

    return {
        "mpn": mpn,
        "manufacturer": (row.get("tillverkare") or "").strip() or None,
        "category": (row.get("kategori") or "").strip() or None,
        "grade": (row.get("grade") or "").strip() or None,
        "alt_count": alt,
        "unit_floor_sek": floor,
        "active": active if active is not None else True,
        "added_by": (row.get("lagt_till_av") or "").strip() or "import",
    }, []


def _ph(conn) -> str:
    return "?" if isinstance(conn, sqlite3.Connection) else "%s"


def import_csv(path: str | Path, conn) -> ImportResult:
    path = Path(path)
    result = ImportResult()
    now = datetime.now(timezone.utc)
    ph = _ph(conn)
    now_str = now.isoformat() if isinstance(conn, sqlite3.Connection) else now
    sql = f"""
        INSERT INTO universe
            (mpn, category, grade, alt_count, unit_floor_sek, added_by, added_at, active)
        VALUES ({','.join([ph]*8)})
        ON CONFLICT (mpn) DO NOTHING
        RETURNING mpn
    """

    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=",")
        for row in reader:
            values, errors = validate_row(row)
            if values is None:
                result.rejected += 1
                result.results.append(RowResult(row.get("mpn"), "rejected", errors))
                continue

            cur = conn.cursor()
            try:
                cur.execute(
                    sql,
                    (values["mpn"], values["category"], values["grade"],
                     values["alt_count"], values["unit_floor_sek"],
                     values["added_by"], now_str, values["active"]),
                )
                if cur.fetchone() is not None:
                    result.inserted += 1
                    result.results.append(RowResult(values["mpn"], "inserted"))
                else:
                    result.duplicates += 1
                    result.results.append(RowResult(values["mpn"], "duplicate"))
            finally:
                cur.close()
    return result
