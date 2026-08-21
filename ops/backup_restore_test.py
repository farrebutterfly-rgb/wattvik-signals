"""Testar restore av senaste pg_dump i en temporär databas."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from krets.config import REPO_ROOT, pg_dsn


def latest_backup_dir() -> Path | None:
    backups = REPO_ROOT / "backups"
    dirs = [d for d in backups.iterdir() if d.is_dir() and len(d.name) == 10]
    return max(dirs) if dirs else None


def main() -> int:
    latest = latest_backup_dir()
    if not latest:
        print("Ingen backup hittad")
        return 1
    dump = latest / "krets_db.sql"
    if not dump.exists():
        print(f"Dump saknas: {dump}")
        return 1

    dsn = pg_dsn()
    info = conninfo_to_dict(dsn)
    test_db = f"krets_restore_test_{date.today().strftime('%Y%m%d')}"

    base_info = dict(info)
    base_info.pop("dbname", None)
    base_conn = psycopg.connect(make_conninfo(**base_info))
    base_conn.autocommit = True
    base_conn.execute(f"DROP DATABASE IF EXISTS {test_db}")
    base_conn.execute(f"CREATE DATABASE {test_db}")

    psql = shutil.which("psql")
    if not psql:
        print("psql saknas")
        return 1

    env = os.environ.copy()
    env["PGPASSWORD"] = info.get("password", "")
    try:
        result = subprocess.run(
            [
                psql,
                "-h", info.get("host", "localhost"),
                "-p", str(info.get("port", 5432)),
                "-U", info.get("user", ""),
                "-d", test_db,
                "-f", str(dump),
            ],
            capture_output=True,
            text=True,
            env=env,
        )
        if result.returncode != 0:
            print("Restore misslyckades:")
            print(result.stderr)
            return 1

        test_info = dict(base_info)
        test_info["dbname"] = test_db
        conn = psycopg.connect(make_conninfo(**test_info))
        tables = {r[0] for r in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"
        )}
        required = {"public_signal", "rfq", "episode", "universe"}
        missing = required - tables
        if missing:
            print(f"Tabeller saknas efter restore: {missing}")
            return 1

        counts = {
            t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in required
        }
        print(f"Restore OK från {dump}")
        print(f"Tabeller: {counts}")
        conn.close()
        return 0
    finally:
        base_conn.execute(f"DROP DATABASE IF EXISTS {test_db}")
        base_conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
