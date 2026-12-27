# SemiTrypGuard Studio — Stage 3.3 development candidate

Status: **local development candidate**, not a production deployment or a
scientifically calibrated event-analysis pipeline. Date: 2026-11-09.

## What changed

- A second Streamlit entrypoint, `studio_app_stage33.py`, presents an
  accession- and peptide-searchable biological atlas. The existing
  `studio_app.py` remains unchanged and can still be launched.
- `biological_reader.py` joins the frozen `site` table to the frozen `protein`
  table only when **both** `protein_id` and `reference_source_id/source_id`
  match. Sequence context is never borrowed from a different reference.
- `bond0` is presented as a source sequence boundary, with P1 and P1′ from
  indices `bond0-1` and `bond0`. Unknown, terminal and out-of-range states
  are explicit; none is silently corrected.
- Event classes are reported as recorded, even if `fully_tryptic` or another
  non-semi classification is present.
- Evidence rows preserve every `mapping_id`, `psm_id` and
  `attribution_ordinal`; distinct PSM IDs are not treated as biological
  replicates. Raw IDs and lineage remain available as technical provenance.
- Accessions and peptide fragments use parameterised read-only SQL; the
  latter searches *observed peptidoform sequences*, not an in-silico digest.
- `PRODUCT_PRINCIPLES.md` records the requirement for a no-SSH/no-CLI end-user
  launch experience and a separate, secure distribution phase.

## Source compatibility

The eight Stage 3.2 handoff files are included **byte-for-byte unchanged**.
No Stage 2.3 core/contract file or scientific transformation is included or
modified. The SQLite database is opened in SQLite read-only mode.

## Install as a separate directory on `omics`

Copy the release archive to:

`/home/protasovs/SemiTrypGuard_Stage23_External_20261022/`

In the **interactive SSH shell**, execute the commands in a child shell, so
validation failure cannot close the user's login session:

```bash
bash <<'BASH'
set -euo pipefail
ROOT="/home/protasovs/SemiTrypGuard_Stage23_External_20261022"
ARCHIVE="$ROOT/SemiTrypGuard_Stage33_Dev_BiologicalAtlas_20261109.tar.gz"
NEW="$ROOT/stage33_biological_explorer_20261109"
test -f "$ARCHIVE"
test ! -e "$NEW" || { echo "STOP: destination already exists"; exit 2; }
mkdir -m 700 "$NEW"
tar -xzf "$ARCHIVE" --no-same-owner -C "$NEW"
"$ROOT/py312/bin/python" -m unittest discover -s "$NEW" -p 'test_*.py' -v
echo "STAGE 3.3 SOURCE INSTALLED: $NEW"
BASH
```

Run the bounded **read-only real-data preflight** (this independently hashes
the large SQLite file before and after):

```bash
ROOT="/home/protasovs/SemiTrypGuard_Stage23_External_20261022"
NEW="$ROOT/stage33_biological_explorer_20261109"
DB="$ROOT/untraced_pair_20261109T172821Z/observed/native.sqlite"
SHA="3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a"
REV="5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd"
"$ROOT/py312/bin/python" "$NEW/stage33_preflight.py" \
    --db "$DB" --sha256 "$SHA" --revision "$REV"
```

Expected final line: `STAGE 3.3 READ-ONLY PREFLIGHT: PASS`.
Record the JSON preflight output, especially `page_with_accession`, event
classes, relationship checks and query timings. The preflight should not be
repeated blindly on a failure.

After the preflight, **run the new UI** using the already installed isolated
Streamlit environment:

```bash
ROOT="/home/protasovs/SemiTrypGuard_Stage23_External_20261022"
NEW="$ROOT/stage33_biological_explorer_20261109"
export STG_DB="$ROOT/untraced_pair_20261109T172821Z/observed/native.sqlite"
export STG_SQLITE_SHA="3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a"
export STG_REVISION="5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd"
"$ROOT/ui_py312/bin/python" -m streamlit run \
    "$NEW/studio_app_stage33.py" \
    --server.address 127.0.0.1 --server.port 8501 \
    --server.headless true --server.fileWatcherType none \
    --browser.gatherUsageStats false
```

From Windows, while the server is running, in another PowerShell window:

```powershell
ssh -N -L 8501:127.0.0.1:8501 protasovs@omics
```

Open `http://localhost:8501` in a browser. If port 8501 is already occupied
by Stage 3.2, stop the previous development server first or use a different
port consistently in both the Streamlit and tunnel commands.

## Acceptance gates before calling Stage 3.3 complete

1. All 39 offline tests PASS, without editing the Stage 3.2 sources.
2. The exact real SQLite SHA256 and revision match before and after.
3. At least a sampled set of real sites resolves accession, sequence and
   bond context correctly against the *same* reference source. Investigate
   any unknown/out-of-range examples; do not force a match.
4. Verify `end_class` semantics against original source records, especially
   if fully tryptic classes appear. Do not silently discard them.
5. Search results, site-to-event drill-down, evidence paging, provenance and
   CSV/JSON downloads work in a browser, including empty and invalid searches.
6. Measure real search latency. Define performance limits before production
   deployment; a fixture test cannot establish responsiveness at scale.
7. The existing Stage 3.2 UI still starts unchanged from its original entry.

## Not included yet

- No-SSH end-user deployment/installer/hosted HTTPS service (separate
  productization phase; see `PRODUCT_PRINCIPLES.md`).
- Uploads, processing jobs, multiuser authentication or data retention.
- Statistical FDR recalibration, parent-protein correction, or protease
  activity inference. `identification_only` remains binding.

