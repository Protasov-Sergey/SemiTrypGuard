#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 4 ]]; then echo 'Usage: bash run_stage39_install_check.sh DB SHA REV OUTPUT_ZIP' >&2; exit 2; fi
DB="$1"; EXPECTED="$2"; REV="$3"; OUT="$4"
PY="${STG_PYTHON:-python3}"
DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
test ! -e "$OUT"
printf '%s  %s\n' "$EXPECTED" "$DB" | sha256sum -c -
(cd "$DIR"; sha256sum -c RELEASE_CHECKSUMS.sha256; sha256sum -c RELEASE_CHECKSUMS_STAGE38.sha256; sha256sum -c RELEASE_CHECKSUMS_STAGE39.sha256)
"$PY" -m unittest discover -s "$DIR" -p 'test_*.py' -q
"$PY" "$DIR/stage39_preflight.py" --db "$DB" --sha256 "$EXPECTED" --revision "$REV" --output "$OUT"
printf '%s  %s\n' "$EXPECTED" "$DB" | sha256sum -c -
echo 'STAGE 3.9 INSTALLATION CHECK: PASS'
