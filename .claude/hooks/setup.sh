#!/usr/bin/env bash
# SessionStart hook — przygotowuje środowisko propgen w sesjach Claude Code (web).
# Idempotentny i szybki: instaluje zależności tylko, gdy ich brakuje.
set -u

need_install=0
python3 - <<'PY' 2>/dev/null || need_install=1
import importlib.util as u
import sys
mods = ["numpy", "yaml", "cadquery", "pytest"]
missing = [m for m in mods if u.find_spec(m) is None]
sys.exit(1 if missing else 0)
PY

if [ "$need_install" -eq 1 ]; then
  echo "[propgen setup] instaluję zależności..."
  pip3 install -q -r requirements.txt pytest 2>&1 | tail -3 || true
else
  echo "[propgen setup] zależności obecne."
fi

echo "[propgen setup] gotowe. Testy: python3 -m pytest -q -m 'not slow'"
