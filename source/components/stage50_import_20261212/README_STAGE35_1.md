# SemiTrypGuard Studio — Stage 3.5.1 Motif UX correction

Date: 2026-11-10. Isolated read-only follow-up after Stage 3.5 real-server
acceptance (76 tests and real-SQLite preflight PASS). Use the already verified
native SQLite; no import or alteration of its contents is required.

## Changes

1. **Explicit residue-pattern notation.** `X` denotes exactly one existing
   amino acid, as is conventional in proteomics sequence notation. It **does
   not automatically exclude** other residues named in the same motif:
   `F|X` includes `F|F` as well as `F|S`. For the user's requirement that a
   position be *any amino acid except a specified one*, `!F` means any
   residue except F at that particular position: `F|!F` excludes `F|F`.
   E.g. `RQ|!Q` means R,Q followed by a residue other than Q.
2. The old single-position wildcard `*` is accepted only for compatibility
   and **normalized to `X`** in filters and provenance exports. New UI
   examples and tooltips use `X` exclusively.
3. The cleavage bond `|` is mandatory. A fragment lacking it cannot specify
   P1 versus P1′; invalid input gives a precise explanation, retaining the
   last valid motif profile instead of aborting the interface. One-sided
   motifs are supported (`F|` or `|S`).
4. The SVG logo now uses Streamlit's native responsive image display rather
   than a fixed-height iframe. This avoids crop/overflow at different widths.
   Its 380-high viewBox leaves separate space for 0-axis, position labels,
   sample count and footer. Plot letters are clipped inside the graph area,
   not over the labels. The SVG has a white background for PDF/print and is
   downloadable at vector resolution.
5. The eight positions are labelled P4 P3 P2 **P1 | P1′** P2′ P3′ P4′;
   the cleavage bond is drawn as a vertical red dashed marker with caption.
   Frequency computation, full-window denominator, site weighting, original
   source-scoped mapping and the four-file motif export remain unchanged.

## Modified files relative to Stage 3.5

- `stage35_reader.py`: `X`, `!A` and legacy pattern normalization;
- `stage35_presentation.py`: labelled, unclipped SVG logo;
- `test_stage35_motif.py`: updated normalization assertion.

New files:

- `studio_app_stage35_1.py`: corrected UI entry point;
- `stage35_1_preflight.py`: verified source, F|X partition and SVG checks;
- `test_stage35_1_motif_ux.py`: focused UX and pattern regression tests;
- `README_STAGE35_1.md`: this document.

All 28 Stage 3.4.1 upstream files remain byte-for-byte unchanged. The
Stage 3.5 release at its previous path and its archive are not modified.

## Install and test on omics

Upload the new archive to
`/home/protasovs/my_software/SemiTrypGuard/archives/releases/`.
Verify the supplied SHA256 before extracting into a new directory:

`/home/protasovs/my_software/SemiTrypGuard/releases/stage35_1_motif_ux_20261110/`

Run all regression tests and both read-only preflights:

```bash
python -m unittest discover -s RELEASE -p 'test_*.py' -v

python RELEASE/stage35_preflight.py \
  --db ABSOLUTE_NATIVE_SQLITE_PATH \
  --sha256 3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a \
  --revision 5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd

python RELEASE/stage35_1_preflight.py \
  --db ABSOLUTE_NATIVE_SQLITE_PATH \
  --sha256 3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a \
  --revision 5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd
```

Run the new app on a distinct local port (8505):

```bash
export STG_DB=ABSOLUTE_NATIVE_SQLITE_PATH
export STG_SQLITE_SHA=3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a
export STG_REVISION=5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd
python -m streamlit run RELEASE/studio_app_stage35_1.py \
  --server.address 127.0.0.1 --server.port 8505 \
  --server.headless true --server.fileWatcherType none \
  --browser.gatherUsageStats false
```

`RELEASE` and `ABSOLUTE_NATIVE_SQLITE_PATH` are placeholders for verified
absolute paths on omics. The Python 3.12 runtime must already contain
Streamlit. Keep port 8505 local to the server and use the existing SSH tunnel.

## Browser acceptance

1. `F|S` on all recorded classes should retain the previous 56 selected
   sites / 55 complete windows with the same filters and source.
2. `F|X` = `F|!F` + `F|F` in distinct-site counts; no site counted twice.
3. `Q|*` (legacy) produces the same results as `Q|X`; provenance records `Q|X`.
4. Enter `FS` without `|`: a helpful error appears, and the last valid
   motif profile stays available. `F|` and `|S` both work.
5. Resize the browser/print to PDF: the 0-axis, P4...P1 | P1′...P4′ labels
   and site count remain visible; the logo does not overlap the site table.
6. Download SVG and verify that the lower axis and red cleavage-bond marker
   are included. The previous CSV+JSON ZIP remains unchanged in structure.

CLI tests and a synthetic SVG rasterization validate implementation details,
but final layout and live native SQLite checks require the omics deployment.
