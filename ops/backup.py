"""Daglig backup av KRETS: Postgres-dump + mail-arkiv + 14 dagars rotation."""
from __future__ import annotations

import shutil
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

from krets.config import REPO_ROOT, pg_dsn


def backup() -> int:
    today = date.today().isoformat()
    dest = REPO_ROOT / "backups" / today
    dest.mkdir(parents=True, exist_ok=True)
    log_path = REPO_ROOT / "logs" / f"backup-{today}.log"

    def log(msg: str) -> None:
        line = f"{msg}\n"
        sys.stdout.write(line)
        with log_path.open("a", encoding="utf-8") as f:
            f.write(line)

    log(f"=== backup start {today} ===")

    # 1) Postgres-dump
    dsn = pg_dsn()
    pg_dump = shutil.which("pg_dump")
    if pg_dump:
        dump_file = dest / "krets_db.sql"
        try:
            with dump_file.open("w", encoding="utf-8") as f:
                subprocess.run([pg_dump, dsn], stdout=f, check=True)
            log(f"pg_dump OK: {dump_file}")
        except Exception as exc:
            log(f"pg_dump FEL: {exc}")
    else:
        log("pg_dump saknas — hoppar DB-dump")

    # 2) Mail-arkiv
    mail_archive = REPO_ROOT / "data" / "mail_archive"
    if mail_archive.exists():
        out = dest / "mail_archive.tar.gz"
        subprocess.run(["tar", "czf", str(out), "-C", str(REPO_ROOT / "data"), "mail_archive"], check=True)
        log(f"mail-arkiv OK: {out}")
    else:
        log("data/mail_archive saknas — hoppar")

    # 3) PCN-arkiv
    pcn_archive = REPO_ROOT / "data" / "pcn_archive"
    if pcn_archive.exists():
        out = dest / "pcn_archive.tar.gz"
        subprocess.run(["tar", "czf", str(out), "-C", str(REPO_ROOT / "data"), "pcn_archive"], check=True)
        log(f"pcn-arkiv OK: {out}")

    # 4) Rotation: ta bort kataloger äldre än 14 dagar
    cutoff = date.today() - timedelta(days=14)
    backups_dir = REPO_ROOT / "backups"
    kept = 0
    for d in backups_dir.iterdir():
        if not d.is_dir() or len(d.name) != 10:
            continue
        try:
            d_date = date.fromisoformat(d.name)
        except ValueError:
            continue
        if d_date < cutoff:
            shutil.rmtree(d)
        else:
            kept += 1
    log(f"Rotation klar: {kept} backup-kvar")

    log(f"=== backup done {today} ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(backup())
