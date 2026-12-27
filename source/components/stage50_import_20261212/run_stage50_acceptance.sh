#!/usr/bin/env bash
set -euo pipefail
ROOT=${1:?Usage: run_stage50_acceptance.sh ROOT [--demo-only]}
shift
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
OLD="$HOME/SemiTrypGuard_Stage23_External_20261022"
CORE_PY=${STG_CORE_PYTHON:-$OLD/py312/bin/python}
UI_PY=${STG_UI_PYTHON:-$ROOT/envs/ui_py312/bin/python}
if [[ ! -x "$UI_PY" ]]; then UI_PY="$OLD/ui_py312/bin/python"; fi
MANIFEST=${STG_HISTORICAL_MANIFEST:-$OLD/input/manifest.json}
exec "$CORE_PY" "$HERE/stage50_acceptance.py" --root "$ROOT" --core-python "$CORE_PY" --ui-python "$UI_PY" --manifest "$MANIFEST" "$@"
