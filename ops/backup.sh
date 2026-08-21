#!/bin/bash
# Wrapper: daglig backup av KRETS.
cd "$HOME/krets" || exit 1
exec uv run python ops/backup.py
