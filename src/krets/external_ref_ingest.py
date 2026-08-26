"""Generisk import av extern referensdata till external_ref.

Aldrig till public_signal. Aldrig i sync-lovable.
Licensdata distribueras inte.
"""
from __future__ import annotations

import csv
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import psycopg

from .db import get_conn

log = logging.getLogger("krets.external_ref")


@dataclass
class ImportResult:
    inserted: int = 0
    rejected: int = 0
    results: list[dict] = field(default_factory=list)


def _iter_rows(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("CSV-filen har inga kolumner")
        for i, row in enumerate(reader, start=2):
            yield i, row


def import_external(
    path: str | Path,
    source_name: str,
    license_id: str,
    conn: psycopg.Connection | None = None,
) -> ImportResult:
    path = Path(path)
    res = ImportResult()
    close_conn = conn is None
    if conn is None:
        conn = get_conn()

    try:
        with conn.cursor() as cur:
            for row_num, row in _iter_rows(path):
                mpn = (row.get("mpn") or row.get("MPN") or "").strip()
                if not mpn:
                    res.rejected += 1
                    res.results.append({"row": row_num, "status": "rejected", "errors": ["mpn saknas"]})
                    continue

                lifecycle_status = (row.get("lifecycle_status") or "").strip() or None
                eol_forecast = (row.get("eol_forecast") or "").strip() or None

                # Alla övriga kolumner som jsonb
                raw = {k: v for k, v in row.items() if k not in ("mpn", "MPN", "lifecycle_status", "eol_forecast")}

                cur.execute(
                    """
                    INSERT INTO external_ref (mpn, source_name, license_id, lifecycle_status, eol_forecast, raw)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (mpn, source_name, license_id, lifecycle_status, eol_forecast, json.dumps(raw) if raw else None),
                )
                res.inserted += 1
                res.results.append({"row": row_num, "status": "inserted", "mpn": mpn})
    finally:
        if close_conn:
            conn.close()

    log.info("external_ref: %s infogade, %s avvisade från %s", res.inserted, res.rejected, path)
    return res


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="krets-import-external")
    ap.add_argument("csv_path", help="CSV med kolumner mpn, lifecycle_status, eol_forecast, ...")
    ap.add_argument("--source", required=True, help="Källnamn (t.ex. nexar, ihs)")
    ap.add_argument("--license", required=True, dest="license_id", help="Licens-ID")
    args = ap.parse_args(argv)

    res = import_external(args.csv_path, args.source, args.license_id)
    for r in res.results:
        if r["status"] == "rejected":
            print(f"  rad {r['row']}: AVVISAD — {'; '.join(r['errors'])}")
    print(f"external_ref-import: {res.inserted} infogade, {res.rejected} avvisade")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
