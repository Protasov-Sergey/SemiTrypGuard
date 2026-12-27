#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
[[ ! -e runtime ]] || { echo 'Runtime already exists; use a fresh extraction for relocation'; exit 1; }
sha256sum -c runtime.sha256
mkdir runtime
tar -xzf runtime.tar.gz -C runtime
unset PYTHONHOME PYTHONPATH LD_PRELOAD LD_LIBRARY_PATH
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
runtime/bin/python -B runtime/bin/conda-unpack
echo 'Prepared. Run ./Start.sh'
