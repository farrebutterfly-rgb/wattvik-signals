"""`krets status` — operational statusrapport."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .config import REPO_ROOT
from .db import get_conn


def _latest_cron_run() -> datetime | None:
    cron_log = REPO_ROOT / "logs" / "cron.log"
    if not cron_log.exists():
        return None
    text = cron_log.read_text(encoding="utf-8")
    # leta efter tidsstämplar på formen 2026-08-21T19:53:11+02:00
    stamps = re.findall(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2})", text)
    if not stamps:
        return None
    return datetime.fromisoformat(stamps[-1])


def _dir_size(path: Path) -> int:
    total = 0
    if path.exists():
        for p in path.rglob("*"):
            if p.is_file():
                total += p.stat().st_size
    return total


def _human_bytes(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def status_report() -> dict:
    conn = get_conn()
    today = datetime.now(timezone.utc).date()
    week_ago = today - timedelta(days=7)

    latest_run = _latest_cron_run()

    total = conn.execute("SELECT COUNT(*) FROM public_signal").fetchone()[0]

    rows_7d = conn.execute(
        "SELECT source, COUNT(*) FROM public_signal WHERE sig_date >= %s GROUP BY source ORDER BY source",
        (week_ago,),
    ).fetchall()
    rows_7d = {r[0]: r[1] for r in rows_7d}

    latest_per_source = conn.execute(
        "SELECT source, MAX(sig_date), COUNT(*) FROM public_signal GROUP BY source ORDER BY source"
    ).fetchall()

    source_rows = []
    for source, latest, cnt in latest_per_source:
        days_since = (today - latest).days if latest else None
        source_rows.append({
            "source": source,
            "latest": latest.isoformat() if latest else None,
            "days_since": days_since,
            "total": cnt,
            "last_7d": rows_7d.get(source, 0),
        })

    archive_size = _dir_size(REPO_ROOT / "data" / "mail_archive")
    pcn_archive_size = _dir_size(REPO_ROOT / "data" / "pcn_archive")

    conn.close()
    return {
        "latest_run": latest_run.isoformat() if latest_run else None,
        "total_signals": total,
        "sources": source_rows,
        "archive_size": archive_size,
        "pcn_archive_size": pcn_archive_size,
    }


def print_status() -> None:
    r = status_report()
    print(f"Senaste körning: {r['latest_run'] or 'okänt'}")
    print(f"Totalt antal signaler: {r['total_signals']}")
    print(f"Arkivstorlek mail: {_human_bytes(r['archive_size'])}  PCN: {_human_bytes(r['pcn_archive_size'])}")
    print("")
    print(f"{'Källa':<22} {'Senaste':<12} {'Dagar':>5} {'7d':>5} {'Tot':>5}")
    print("-" * 60)
    for s in r["sources"]:
        latest = s["latest"] or "--"
        days = str(s["days_since"]) if s["days_since"] is not None else "--"
        print(f"{s['source']:<22} {latest:<12} {days:>5} {s['last_7d']:>5} {s['total']:>5}")
