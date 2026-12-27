# SemiTrypGuard Studio — Stage 3.4 Biological Cleavage Explorer

Development candidate dated 2026-11-10. Identification-only, read-only.

## Changes from verified Stage 3.3.1

1. User-facing event-class filter: semi-N, semi-C, the recorded control
   classes, or all events. The initial view uses semi-N when available.
2. Search by literal case-insensitive protein accession **or protein
   description** (including gene text when the source description contains it).
   Observed peptide-fragment search is matched to the selected event class.
3. Exact count of matching physical sites; deterministic pages of 25 sites.
   Site IDs remain distinct even with multiple events or mapping attributions.
4. Selected-class counts distinguish analytical events, distinct PSM IDs,
   and evidence attribution rows. All recorded classes at a physical bond
   remain visible for transparency. Peptide-fragment search determines which
   sites match, **not** a peptide-specific denominator for support counts.
5. A bounded protein-position diagram shows recorded physical sites on the
   source-matched protein sequence. Orange marks the selected bond. The
   plot is explicitly labelled incomplete if more than 500 positions exist;
   neither the sequence length nor any boundary is guessed.
6. Adjustable sequence context (4, 8, 12 or 20 flanking amino acids).
7. The CSV+JSON ZIP export records the current filter, page, source SHA256,
   scientific revision and original exact IDs. The previous exporters are
   byte-for-byte unchanged; individual CSV download remains supported.
8. Visible decoy control: explicitly marked decoys are hidden by default,
   while unknown target/decoy status stays visible and labelled.

## Frozen boundary

All 16 files shipped in Stage 3.3.1 remain byte-for-byte unchanged in
this new archive, including Stage 3.0–3.3 readers, serializers and tests.
Only the following Stage 3.4 modules are added:

- `stage34_reader.py`
- `stage34_viewmodel.py`
- `stage34_presentation.py`
- `studio_app_stage34.py`
- `stage34_preflight.py`
- `test_stage34_explorer.py`
- `README_STAGE34.md`

No scientific transformation, differential inference, protease assignment,
database modification, uploads, background jobs, login or external service is
implemented. A semi-tryptic observation is **not** proof of endogenous
proteolysis. No biological sample-level statistics are present in this store.

Stage 2.3 frozen scientific contracts remain untouched. G3-B is still OPEN;
do not trigger new imports into the work overlay.

## Server installation and verification

The single trusted project directory is:

`/home/protasovs/my_software/SemiTrypGuard`

1. Upload the accompanying `.tar.gz` to:
   `/home/protasovs/my_software/SemiTrypGuard/archives/releases/`
2. Verify the archive SHA256 against the checksum delivered separately.
3. Extract into a **new** nonexisting folder:
   `/home/protasovs/my_software/SemiTrypGuard/releases/stage34_biological_explorer_20261110/`
4. Run all unit tests using your already-installed Python 3.12 environment:

   `python -m unittest discover -s RELEASE_FOLDER -p 'test_*.py' -v`

5. Run the real source preflight, with the known frozen SQLite SHA256 and
   revision, using *the actual absolute DB path on omics*:

   ```bash
   python RELEASE_FOLDER/stage34_preflight.py \
       --db ABSOLUTE_NATIVE_SQLITE_PATH \
       --sha256 3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a \
       --revision 5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd
   ```

6. Only after successful preflight, start the isolated UI with the existing
   Streamlit environment. Example (use the correct local Python environment):

   ```bash
   export STG_DB=ABSOLUTE_NATIVE_SQLITE_PATH
   export STG_SQLITE_SHA=3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a
   export STG_REVISION=5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd
   python -m streamlit run RELEASE_FOLDER/studio_app_stage34.py \
       --server.address 127.0.0.1 --server.port 8502 \
       --server.headless true --server.fileWatcherType none \
       --browser.gatherUsageStats false
   ```

Use a *second* port (8502) so the verified Stage 3.3.1 build on 8501 is not
interrupted. Do not change the `current` symlink before accepting browser
smoke tests and real-DB preflight. Never expose this local development server
directly to the Internet.

## Real browser acceptance checklist

- On the same source, check `semi_N`, `semi_C`, all classes and controls;
  inspect how the site count and counts of PSM IDs change.
- Search a source protein by accession and, when present, gene name in its
  description; inspect the protein-position track and its source coordinate.
- Verify that the same physical bond is not duplicated for multiple events.
- Navigate pages; clear the filters and verify that totals are restored.
- Inspect exact-ID advanced mode, including decoy and reference-missing cases.
- Download a CSV+JSON ZIP and verify both files and the view_filters field.
- Confirm the old Stage 3.3.1 app remains available and that SHA256 of the
  native SQLite is unchanged after testing.

## Not yet delivered

The omics-hosted Streamlit browser workflow still requires the administrator
to launch the server and arrange a tunnel. A production, no-SSH user
deployment is a later separately secured release; this stage **does not**
claim that milestone is complete. No real-data preflight was possible in the
packaging workspace, where the remote 751 MB SQLite is not available.
