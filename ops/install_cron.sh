#!/bin/bash
# Installerar KRETS dagliga cron. Idempotent (ersätter bara KRETS-rader).
set -u

CRON_LINE='10 6 * * * $HOME/krets/ops/run_daily.sh'
MARK='# KRETS S1b daily ingest'

(crontab -l 2>/dev/null || true) | grep -v "$MARK" | grep -v 'krets/ops/run_daily.sh' > /tmp/krets-crontab
echo "$MARK" >> /tmp/krets-crontab
echo "$CRON_LINE" >> /tmp/krets-crontab
crontab /tmp/krets-crontab
rm /tmp/krets-crontab
echo "KRETS cron installerad:"
crontab -l | grep -A1 -B1 krets
