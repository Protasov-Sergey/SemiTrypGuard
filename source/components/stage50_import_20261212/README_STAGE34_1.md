# SemiTrypGuard Studio — Stage 3.4.1 (presentation-only UX polish)

Date: 2026-11-10. Isolated, read-only development release.

## Why this follow-up exists

The real-server Stage 3.4 preflight passed all 54 regression tests, and a
2-page browser-printed PDF confirmed that the interface shows a real semi-N
site, source-scoped bond position, evidence records and peptide coordinates.
However, the normal tables were visually crowded: a long raw UniProt label
and 60+-character PSM IDs consumed columns, and missing ProForma sometimes
appeared as Python `None` in the main view.

## Display changes only

1. The primary site table shows six compact columns: Protein, Bond, Classes,
   PSM IDs, Evidence, Events. It prefers a recorded gene name plus the primary
   accession (`IGKV2-28 · A0A075B6P5`) while full raw accessions remain
   available in the site detail and downloads.
2. Decoy and unknown-reference status is displayed clearly inside the protein
   label if present. Unknown is not silently classified as target.
3. Event dropdowns display readable class labels (`Semi-tryptic N terminus`)
   rather than an internal class code alone.
4. The primary evidence table shows Peptide, Residues, Run, a shortened PSM
   display label, and Evidence status. This keeps the biological evidence in
   view without burying it under long internal IDs.
5. A collapsed details table retains **full** PSM and mapping IDs, attribution
   ordinal, ProForma, modification status, charge, source locator and recorded
   status/reason. Unavailable ProForma is written `Not recorded`, never
   interpreted as evidence of an unmodified peptide.
6. The original full source rows are still supplied unmodified to the Stage
   3.4 CSV and provenance JSON exporters; only ZIP stems include `stage34_1`.

The 23 source files from Stage 3.4 remain byte-for-byte unchanged. This
release adds only:

- `studio_app_stage34_1.py`
- `stage34_1_presentation.py`
- `stage34_1_preflight.py`
- `test_stage34_1_presentation.py`
- `README_STAGE34_1.md`

No new scientific analysis, database writes, remapping, motif analysis,
protease assignment, sample-level statistics, imports or data uploads.

## Install on omics into the stable project tree

1. Upload `SemiTrypGuard_Stage34_1_Dev_UXPolish_20261110.tar.gz` into
   `/home/protasovs/my_software/SemiTrypGuard/archives/releases/`.
2. Check its supplied SHA256 before extracting.
3. Extract in a new directory (must not exist):
   `/home/protasovs/my_software/SemiTrypGuard/releases/stage34_1_ux_polish_20261110/`.
4. Run all tests with the existing Python 3.12 environment:

   `python -m unittest discover -s RELEASE -p 'test_*.py' -v`

5. Run both read-only preflights against the **verified existing** SQLite:

   ```bash
   python RELEASE/stage34_preflight.py \
       --db ABSOLUTE_NATIVE_SQLITE_PATH \
       --sha256 3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a \
       --revision 5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd

   python RELEASE/stage34_1_preflight.py \
       --db ABSOLUTE_NATIVE_SQLITE_PATH \
       --sha256 3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a \
       --revision 5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd
   ```

6. Preview on a **new** local port (8503), leaving earlier versions running:

   ```bash
   export STG_DB=ABSOLUTE_NATIVE_SQLITE_PATH
   export STG_SQLITE_SHA=3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a
   export STG_REVISION=5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd
   python -m streamlit run RELEASE/studio_app_stage34_1.py \
       --server.address 127.0.0.1 --server.port 8503 \
       --server.headless true --server.fileWatcherType none \
       --browser.gatherUsageStats false
   ```

Replace `RELEASE` and `ABSOLUTE_NATIVE_SQLITE_PATH` with the exact paths
present on omics. This local development Streamlit endpoint is not intended
for unauthenticated public Internet exposure.

## Browser acceptance checks

- Confirm the site table fits more of its important columns in the viewport.
- Select a source-scoped site and verify that the complete protein accession
  still appears in its detail.
- Inspect an event with long PSM IDs: main table shows short labels while the
  advanced details table shows complete IDs and mapping attribution ordinals.
- Check unavailable ProForma is `Not recorded`, not `None` or `unmodified`.
- Download CSV and ZIP; inspect that full original PSM IDs are in **both**
  CSV and JSON, with source hash, revision and filter provenance in JSON.
- Ensure older Stage 3.4 continues to operate on 8502 without interference.

The frontend runtime was not available in the packaging workspace. Unit tests
plus this source preflight do not replace an omics browser smoke test.
