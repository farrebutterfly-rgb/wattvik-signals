"""CLI. En kommandorad: `python -m krets <kommando>`."""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone

from .config import log_dir


def _setup_logging() -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    fh = logging.FileHandler(log_dir() / f"krets-{stamp}.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(fh)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(logging.Formatter("%(message)s"))
    root.addHandler(sh)


def main(argv: list[str] | None = None) -> int:
    _setup_logging()
    p = argparse.ArgumentParser(prog="krets", description="KRETS datapipeline")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init-db", help="Skapa tabeller enligt schema.sql (IF NOT EXISTS)")

    p_ing = sub.add_parser("ingest", help="Hämta publika signaler (daglig körning)")
    p_ing.add_argument("--source", action="append", help="Begränsa till given källa (upprepningsbart)")

    p_rfq = sub.add_parser("rfq-import", help="Importera RFQ-logg (CSV enligt KRETS_RFQ-logg_mall)")
    p_rfq.add_argument("csv_path")

    p_ep = sub.add_parser("seed-episodes", help="Ladda episodbiblioteket från JSON-seed")
    p_ep.add_argument("--file", default="data/episodes_seed.json")

    sub.add_parser("sources", help="Lista källor och deras status")

    args = p.parse_args(argv)

    if args.cmd == "sources":
        from .sources.registry import SOURCES
        for s in SOURCES:
            status = "AKTIV" if s.enabled else f"PARKERAD ({s.note})"
            print(f"{s.name:22s} {s.kind_default:14s} {status}")
        return 0

    from .db import get_conn, init_db

    if args.cmd == "init-db":
        conn = get_conn()
        init_db(conn)
        conn.close()
        print("Schema applicerat (IF NOT EXISTS).")
        return 0

    if args.cmd == "ingest":
        from .ingest import run_ingest
        res = run_ingest(only=args.source)
        for r in res.results:
            if r.error:
                print(f"  {r.source}: FEL {r.error}")
            else:
                print(f"  {r.source}: {r.fetched} hämtade, {r.inserted} nya")
        print(f"Totalt: {res.total_inserted} nya signaler ({res.run_date})")
        return 0  # alltid 0 — fel loggas, ingen eskalering (WO-001)

    if args.cmd == "rfq-import":
        from .rfq_ingest import import_csv
        conn = get_conn()
        try:
            res = import_csv(args.csv_path, conn)
        finally:
            conn.close()
        for r in res.results:
            if r.status == "rejected":
                print(f"  rad {r.row} ({r.rfq_id}): AVVISAD — {'; '.join(r.errors)}")
        print(f"RFQ-import: {res.inserted} infogade, {res.duplicates} dubbletter, {res.rejected} avvisade")
        return 0

    if args.cmd == "seed-episodes":
        from .episodes import seed_episodes
        conn = get_conn()
        try:
            inserted, dupes = seed_episodes(conn, args.file)
        finally:
            conn.close()
        print(f"Episoder: {inserted} infogade, {dupes} dubbletter")
        return 0

    return 1
