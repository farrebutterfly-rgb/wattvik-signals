#!/bin/bash
# Daglig körning av KRETS S1b-signaltjänst.
# Alltid exit 0: fel loggas, larm stubbas, ingen manuell eskalering före 2026-10-13.
set -u

cd "$HOME/krets"
mkdir -p logs data/pcn_archive
TS=$(date +%Y%m%d)
LOG="logs/ingest-${TS}.log"

{
  echo "=== $(date -Iseconds) start ==="
  "$HOME/krets/.venv/bin/python" -m krets ingest >> "$LOG" 2>&1
  RC=$?
  echo "=== $(date -Iseconds) done rc=$RC ==="
} >> logs/cron.log 2>&1

exit 0
