#!/bin/bash
# KRETS VPS-migration — idempotent flytt till Ubuntu-server.
# Användning: ./ops/migrate_to_vps.sh [--dry-run] [user@host]
#
# Torrkörning:     ./ops/migrate_to_vps.sh --dry-run
# Mot live VPS:     ./ops/migrate_to_vps.sh user@vps.example.com
#
set -uo pipefail

DRY_RUN=${DRY_RUN:-}
if [ "${1:-}" = "--dry-run" ]; then
  DRY_RUN=1
  shift
fi

TARGET=${1:-}
KRETS_DIR="${KRETS_DIR:-$HOME/krets}"
REMOTE_DIR="${REMOTE_DIR:-$HOME/krets}"
REPO_URL="${REPO_URL:-}"

echo "=== KRETS VPS-migration ==="
echo "Torrläge: ${DRY_RUN:-nej}"
echo "Mål: ${TARGET:-lokal}"
echo ""

# --- Hjälpfunktioner ---
run() {
  if [ -n "$DRY_RUN" ]; then
    echo "[DRY-RUN] $*"
  else
    "$@"
  fi
}

run_ssh() {
  if [ -z "$TARGET" ]; then
    echo "[FEL] SSH-mål krävs för detta steg"
    return 1
  fi
  if [ -n "$DRY_RUN" ]; then
    echo "[DRY-RUN] ssh $TARGET -- $*"
  else
    ssh "$TARGET" "$@"
  fi
}

# --- 1. Systemberoenden ---
step1_deps() {
  echo "--- Steg 1: Systemberoenden ---"
  local pkgs="git curl ca-certificates gnupg lsb-release"
  run_ssh "sudo apt-get update && sudo apt-get install -y $pkgs"

  # Docker
  run_ssh "command -v docker >/dev/null 2>&1 || (curl -fsSL https://get.docker.com | sh)"
  run_ssh "sudo usermod -aG docker \$USER 2>/dev/null || true"

  # uv
  run_ssh "command -v uv >/dev/null 2>&1 || (curl -LsSf https://astral.sh/uv/install.sh | sh)"

  echo "Steg 1 klart"
}

# --- 2. Kodbas ---
step2_code() {
  echo "--- Steg 2: Kodbas ---"
  if [ -n "$REPO_URL" ]; then
    run_ssh "if [ -d $REMOTE_DIR/.git ]; then cd $REMOTE_DIR && git pull; else git clone $REPO_URL $REMOTE_DIR; fi"
  else
    echo "REPO_URL ej satt — rsynkar lokala filer"
    if [ -z "$DRY_RUN" ] && [ -n "$TARGET" ]; then
      rsync -avz --exclude='.venv' --exclude='data/pgdata' --exclude='__pycache__' \
        --exclude='*.pyc' --exclude='.git' \
        "$KRETS_DIR/" "$TARGET:$REMOTE_DIR/"
    elif [ -n "$DRY_RUN" ]; then
      echo "[DRY-RUN] rsync -avz --exclude='.venv' ... $KRETS_DIR/ $TARGET:$REMOTE_DIR/"
    fi
  fi
  echo "Steg 2 klart"
}

# --- 3. Python-venv ---
step3_venv() {
  echo "--- Steg 3: Python-venv ---"
  run_ssh "cd $REMOTE_DIR && uv venv .venv --python 3.11"
  run_ssh "cd $REMOTE_DIR && uv pip install -e ."
  echo "Steg 3 klart"
}

# --- 4. Miljö ---
step4_env() {
  echo "--- Steg 4: Miljövariabler ---"
  if [ -z "$DRY_RUN" ] && [ -n "$TARGET" ]; then
    if [ -f "$KRETS_DIR/.env" ]; then
      echo "Observera: .env måste kopieras manuellt eller sättas på målmaskinen."
      echo "Innehåll som behövs: KRETS_PG_*, KRETS_LOVABLE_INGEST_URL, KRETS_INGEST_KEY, KRETS_IMAP_*"
    fi
  fi
  echo "Steg 4 klart (manuell .env krävs)"
}

# --- 5. Databas ---
step5_db() {
  echo "--- Steg 5: Databas ---"
  run_ssh "cd $REMOTE_DIR && docker compose up -d db"
  run_ssh "sleep 5 && cd $REMOTE_DIR && $REMOTE_DIR/.venv/bin/python -m krets init-db"
  echo "Steg 5 klart"
}

# --- 6. Cron ---
step6_cron() {
  echo "--- Steg 6: Cron-jobb ---"
  run_ssh "cd $REMOTE_DIR && bash ops/install_cron.sh"
  # Backup-cron
  local backup_mark='# KRETS backup daily'
  local backup_line='30 6 * * * $HOME/krets/ops/backup.sh'
  run_ssh "(crontab -l 2>/dev/null || true) | grep -v '$backup_mark' | grep -v 'krets/ops/backup.sh' > /tmp/krets-crontab2; echo '$backup_mark' >> /tmp/krets-crontab2; echo '$backup_line' >> /tmp/krets-crontab2; crontab /tmp/krets-crontab2; rm /tmp/krets-crontab2"
  echo "Steg 6 klart"
}

# --- 7. Verifiering ---
step7_verify() {
  echo "--- Steg 7: Verifiering ---"
  run_ssh "cd $REMOTE_DIR && $REMOTE_DIR/.venv/bin/python -m krets status"
  run_ssh "cd $REMOTE_DIR && $REMOTE_DIR/.venv/bin/python -m pytest tests/ -q || true"
  echo "Steg 7 klart"
}

# --- Kör alla steg ---
step1_deps
step2_code
step3_venv
step4_env
step5_db
step6_cron
step7_verify

echo ""
echo "=== Migration klar ==="
if [ -n "$DRY_RUN" ]; then
  echo "Detta var en torrkörning. Kör utan --dry-run för att applicera."
fi
