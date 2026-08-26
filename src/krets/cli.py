"""CLI. En kommandorad: `python -m krets <kommando>`."""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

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

    sub.add_parser("rfq-add", help="Lägg till RFQ interaktivt")

    p_uni = sub.add_parser("universe-import", help="Importera universe från CSV")
    p_uni.add_argument("csv_path")

    p_ep = sub.add_parser("seed-episodes", help="Synka episodbiblioteket från JSON-seed (kräver --allow-prod)")
    p_ep.add_argument("--file", default="data/episodes_seed.json")
    p_ep.add_argument("--allow-prod", action="store_true", help="Bekräfta att du vill synka mot denna databas")

    p_email = sub.add_parser("email-ingest", help="Hämta PCN/EOL från dedikerad inkorg (IMAP eller --from-dir)")
    p_email.add_argument("--from-dir", type=Path, help="Läs .eml-filer från katalog istället för IMAP")

    p_match = sub.add_parser("match", help="Träffmotor: korsreferera MPN mot universe/signal/episode")
    p_match.add_argument("csv_path", help="CSV med 'mpn'-kolumn")
    p_match.add_argument("--days", type=int, default=30, help="Dagar bakåt för signaler")

    p_bom = sub.add_parser("bom-report", help="Generera BOM-signalrapport (HTML + markdown)")
    p_bom.add_argument("csv_path", help="CSV med 'mpn'-kolumn")
    p_bom.add_argument("--out-dir", default="reports", help="Utmatningskatalog")

    p_ext = sub.add_parser("import-external", help="Importera extern licensierad referensdata till external_ref")
    p_ext.add_argument("csv_path", help="CSV med kolumner mpn, lifecycle_status, eol_forecast")
    p_ext.add_argument("--source", required=True, help="Källnamn")
    p_ext.add_argument("--license", required=True, dest="license_id", help="Licens-ID")

    sub.add_parser("sources", help="Lista källor och deras status")
    sub.add_parser("status", help="Visa driftstatus för KRETS")

    p_digest = sub.add_parser("digest", help="Generera veckosammanfattning av signaler")
    p_digest.add_argument("--days", type=int, default=7, help="Antal dagar bakåt")

    sub.add_parser("retag", help="Tagga om alla signaler i signal_tag (aldrig UPDATE)")
    sub.add_parser("sync-lovable", help="Synka public_signal till Lovable Cloud")

    p_clean = sub.add_parser("clean-fixtures", help="Rensa fixture/test-data från databasen (kräver --allow-prod)")
    p_clean.add_argument("--allow-prod", action="store_true", required=True, help="Bekräfta att du vill rensa denna databas")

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

    if args.cmd == "rfq-add":
        from .rfq_add import main as rfq_add_main
        return rfq_add_main()

    if args.cmd == "universe-import":
        from .universe_ingest import import_csv
        conn = get_conn()
        try:
            res = import_csv(args.csv_path, conn)
        finally:
            conn.close()
        for r in res.results:
            if r.status == "rejected":
                print(f"  {r.mpn or '?'}: AVVISAD — {'; '.join(r.errors)}")
        print(f"Universe-import: {res.inserted} infogade, {res.duplicates} dubbletter, {res.rejected} avvisade")
        return 0

    if args.cmd == "seed-episodes":
        from .episodes import seed_episodes
        conn = get_conn()
        try:
            res = seed_episodes(conn, args.file, allow_prod=args.allow_prod)
        finally:
            conn.close()
        if res["status"] == "blocked":
            print(res["message"])
            return 1
        print(f"Episoder: {res['inserted']} infogade, {res['deleted']} borttagna, {res['unchanged']} oförändrade")
        return 0

    if args.cmd == "email-ingest":
        from .sources.email_ingest import run_email_ingest
        stats = run_email_ingest(from_dir=args.from_dir)
        print(
            f"email-ingest: {stats['seen']} mejl, {stats['archived']} arkiverade, "
            f"{stats['skipped_dup']} dubbletter, {stats['unrouted']} okända, "
            f"{stats['signals']} signaler, {stats['inserted']} nya rader"
        )
        return 0

    if args.cmd == "match":
        from .match import print_matches
        print_matches(args.csv_path, args.days)
        return 0

    if args.cmd == "bom-report":
        from .bom_report import generate_report
        html_path, md_path = generate_report(args.csv_path, args.out_dir)
        print(f"HTML: {html_path}")
        print(f"Markdown: {md_path}")
        return 0

    if args.cmd == "import-external":
        from .external_ref_ingest import import_external
        res = import_external(args.csv_path, args.source, args.license_id)
        for r in res.results:
            if r["status"] == "rejected":
                print(f"  rad {r['row']}: AVVISAD — {'; '.join(r['errors'])}")
        print(f"external_ref-import: {res.inserted} infogade, {res.rejected} avvisade")
        return 0

    if args.cmd == "status":
        from .status import print_status
        print_status()
        return 0

    if args.cmd == "digest":
        from .digest import print_digest
        print_digest(days=args.days)
        return 0

    if args.cmd == "retag":
        from .signal_tag import cli_retag
        return cli_retag()

    if args.cmd == "sync-lovable":
        from .sync.lovable_push import main as sync_main
        return sync_main()

    if args.cmd == "clean-fixtures":
        from .clean_fixtures import clean_fixtures
        res = clean_fixtures(allow_prod=args.allow_prod)
        if res["status"] == "blocked":
            print(res["message"])
            return 1
        print(f"Rensade {res['deleted_episodes']} fixture-episoder och {res['deleted_signals']} fixture-signaler")
        return 0

    return 1
