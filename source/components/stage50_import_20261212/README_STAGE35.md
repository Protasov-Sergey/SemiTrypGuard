# SemiTrypGuard Studio — Stage 3.5 (Cleavage Motif Explorer)

Date: 2026-11-10. Read-only, isolated development release built on the
server-tested Stage 3.4.1 release (63 tests, two preflights PASS).

## Scope and interpretation

Stage 3.5 adds a **descriptive motif explorer**, not a protease-inference
engine. It preserves the existing 28 Stage 3.4.1 source files byte-for-byte
and adds only:

- `stage35_reader.py` — source-aware, physical-site-weighted motif universe;
- `stage35_viewmodel.py` — provenance-preserving four-file ZIP export;
- `stage35_presentation.py` — dependency-free, frequency-scaled SVG logo;
- `studio_app_stage35.py` — existing explorer plus `Cleavage motifs` tab;
- `stage35_preflight.py` — real-SQLite read-only checks;
- `test_stage35_motif.py` — isolated coverage, matching and export tests;
- `README_STAGE35.md` — this document.

**Scientific boundaries**

1. An individual `site_id` represents one physical protein bond, scoped to
   the original protein ID **and** reference source. For a chosen event class,
   each physical site is counted **once**, irrespective of the number of
   PSMs, mapping attributions, evidence records or analytical events.
2. The default class is `semi_N` if recorded. `semi_C`, fully tryptic,
   native-terminus controls, and all recorded classes can be selected.
   Selecting all classes *deduplicates* physical sites; it does not treat
   overlapping event classes as independent observations.
3. The primary frequency logo uses **only complete** P4–P4′ windows (four
   recorded residues on each side). Every position has the *same* denominator
   `n_full_window_sites`. Partial near-terminal windows are retained in the
   site table but excluded from the logo. True termini, absent sequences,
   source mismatches, out-of-range bonds and non-letter source sequences are
   reported with explicit statuses; no flanking amino acids are invented.
4. The pattern `RQ|*` means P2=R, P1=Q, P1′=any **one existing** residue.
   Patterns can be 0–4 positions on each side of exactly one `|`; `*` is
   not a variable-length regular expression. `F|S`, `Q|`, and `|FS` are valid.
   Literal protein search cannot become a SQL predicate.
5. The SVG is a **frequency-scaled letter logo**, not a Shannon
   information-content or enrichment logo. A motif filter *conditions* the
   logo on matching sites, so specified residues must not be interpreted as
   independently enriched. No hypothesis test, protease specificity,
   activity, event-level FDR or biological replicate inference is produced.
6. Displayed results are paginated (25 physical sites/page), but the export
   includes the entire selected motif universe, clearly marked
   `all_matching_sites_not_a_results_page`. The ZIP contains site and
   position-frequency tables in **CSV and JSON** (four files). Full original
   site, protein and reference-source IDs, source SHA256, scientific revision,
   active filters and count semantics are retained. CSV formula injection
   protection remains applied; JSON retains original text.
7. Source SQLite is always opened read-only and hashed before and after
   preflight. No native SQLite, frozen transformation, scientific revision,
   original historical release or upstream canonical table is modified.

## Expected test and server preflight

Upload the archive to:

`/home/protasovs/my_software/SemiTrypGuard/archives/releases/`

Extract into a **new** directory:

`/home/protasovs/my_software/SemiTrypGuard/releases/stage35_motif_explorer_20261110/`

Check the supplied SHA256 before extracting. Do not overwrite the current
Stage 3.4.1 release. Use the existing Python 3.12 environment with Streamlit.

```bash
python -m unittest discover -s RELEASE -p 'test_*.py' -v

python RELEASE/stage35_preflight.py \
  --db ABSOLUTE_NATIVE_SQLITE_PATH \
  --sha256 3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a \
  --revision 5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd
```

Start a new local Streamlit port (8504), leaving 8502/8503 untouched:

```bash
export STG_DB=ABSOLUTE_NATIVE_SQLITE_PATH
export STG_SQLITE_SHA=3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a
export STG_REVISION=5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd
python -m streamlit run RELEASE/studio_app_stage35.py \
  --server.address 127.0.0.1 --server.port 8504 \
  --server.headless true --server.fileWatcherType none \
  --browser.gatherUsageStats false
```

Use an existing authenticated SSH tunnel for development preview. The local
Streamlit instance must not be exposed directly to the public Internet.

## Manual browser acceptance (not covered by CLI-only preflight)

- Open `Cleavage motifs`; compare default `semi_N` physical-site count with
  Stage 3.4.1 and the real-SQLite preflight. It should be 2,585 for the
  frozen B1S1 study, given the same hide-explicit-decoys default.
- Check that `F|S`, `Q|*`, and `RQ|` search distinct source-scoped bonds;
  a pattern with no matches gives a useful empty state.
- Confirm that the complete-window frequency logo and exact frequency table
  have equal per-position denominators; incomplete contexts stay visible.
- Download the ZIP: confirm four files, original full IDs, SHA256, revision,
  event-class/motif filters, and `all_matching_sites_not_a_results_page`.
- Select a motif site and inspect the associated recorded event, peptide,
  source PSM and mapping attribution without leaving the tab.
- Confirm that pre-existing `Explore cleavage sites`, `Study summary`, and
  `Provenance & QC` screens continue to work, and earlier ports stay live.

These tests are **local development checks**, not an independently verified
omics browser acceptance until run there. No statistical or protease-specific
biological inference is claimed.
