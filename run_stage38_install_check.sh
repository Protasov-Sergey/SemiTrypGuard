#!/usr/bin/env bash
# Stage 3.8 read-only checks. Invoked as:
# bash run_stage38_install_check.sh DB_PATH EXPECTED_SQLITE_SHA REVISION
set -euo pipefail

if [[ "$#" -ne 3 ]]; then
  printf 'Usage: bash run_stage38_install_check.sh /path/native.sqlite SHA256 REVISION\n' >&2
  exit 2
fi

stg38_source_db="$1"
stg38_expected_sha="$2"
stg38_expected_revision="$3"
stg38_python="${STG_PYTHON:-python3}"
stg38_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

if [[ ! -r "$stg38_source_db" ]]; then
  printf 'ERROR: native SQLite is not readable: %s\n' "$stg38_source_db" >&2
  exit 2
fi
if ! command -v "$stg38_python" >/dev/null 2>&1; then
  printf 'ERROR: Python interpreter not available: %s\n' "$stg38_python" >&2
  exit 2
fi

printf '=== STAGE 3.8 IMMUTABLE SOURCE HASH (BEFORE) ===\n'
stg38_actual_sha="$(sha256sum -- "$stg38_source_db")"
printf '%s\n' "$stg38_actual_sha"
if [[ "${stg38_actual_sha%% *}" != "$stg38_expected_sha" ]]; then
  printf 'ERROR: source SQLite SHA256 does not match expected bytes\n' >&2
  exit 2
fi

printf '=== STAGE 3.8 REGRESSION TESTS ===\n'
(
  cd -- "$stg38_dir"
  "$stg38_python" -m unittest discover -p 'test_*.py'
)

printf '=== STAGE 3.8 REAL SQLITE PREFLIGHT ===\n'
"$stg38_python" "$stg38_dir/stage38_preflight.py" \
  --db "$stg38_source_db" \
  --sha256 "$stg38_expected_sha" \
  --revision "$stg38_expected_revision"

printf '=== STAGE 3.8 IMMUTABLE SOURCE HASH (AFTER) ===\n'
stg38_actual_sha="$(sha256sum -- "$stg38_source_db")"
printf '%s\n' "$stg38_actual_sha"
if [[ "${stg38_actual_sha%% *}" != "$stg38_expected_sha" ]]; then
  printf 'ERROR: source SQLite SHA256 changed\n' >&2
  exit 2
fi
printf 'STAGE 3.8 INSTALLATION CHECK: PASS\n'
