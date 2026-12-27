#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${1:-/home/protasovs/my_software/SemiTrypGuard}"
PY="${STG_PYTHON:-$ROOT/envs/ui_py312/bin/python}"
if [ ! -x "$PY" ]; then PY=/home/protasovs/SemiTrypGuard_Stage23_External_20261022/ui_py312/bin/python; fi
test -x "$PY"
exec "$PY" "$DIR/stage41_2_acceptance.py" --root "$ROOT"
