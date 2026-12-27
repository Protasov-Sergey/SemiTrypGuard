# SemiTrypGuard Studio — Stage 3.6.1 SVG compatibility fix

Date: 2026-11-10. Minimal isolated UI fix after Stage 3.6 read-only
preflight passed on the real `omics` SQLite.

## Verified root cause

Stage 3.6 generated a valid vector SVG heatmap as UTF-8 **bytes** and called
`st.image(svg, use_container_width=True)`. The server Streamlit version
treated the bytes as a raster image buffer, passed them to `PIL.Image.open`,
and raised `PIL.UnidentifiedImageError`. The 2,579 observed complete-window
sites, 1,443 contributing proteins, 896,183 opportunity bonds and the 8
position invariants were already correct and need no recalculation changes.

## Exact change

- `stage36_presentation.py` gains `svg_for_streamlit(svg)`, validating and
  decoding SVG bytes to markup text.
- New `studio_app_stage36_1.py` calls `st.image(svg_for_streamlit(svg), ...)`,
  following the already working Stage 3.5.1 logo representation.
- The **downloaded SVG remains the original bytes**, without conversion.
- `test_stage36_1_svg_runtime.py` tests the UI data type and exact bytes,
  the existing logo and malformed input.
- `stage36_1_preflight.py` independently checks the new path with real SQLite.

**No scientific calculation, reference background, motif parser, provenance,
site weighting, 39 upstream Stage 3.5.1 source files, or frozen 28 core files
is altered.** The original Stage 3.6 UI entry point remains present in the
package for audit, but **run `studio_app_stage36_1.py`**.

## Deployment

Upload the new archive into
`/home/protasovs/my_software/SemiTrypGuard/archives/releases/`.
After verifying SHA256, unpack it only into a new folder:

`/home/protasovs/my_software/SemiTrypGuard/releases/stage36_1_svg_compat_20261110/`

Run all `test_*.py` (95 tests) and:

```bash
"$PY" "$RELEASE/stage36_1_preflight.py" \
  --db "$DB" --sha256 "$DIGEST" --revision "$REVISION"
```

Expected:

`STAGE 3.6.1 READ-ONLY SVG PREFLIGHT: PASS`

If the old Stage 3.6 application still occupies port **8506**, stop only
that process using `Ctrl+C` in its terminal, then launch:

```bash
STG_DB="$DB" STG_SQLITE_SHA="$DIGEST" STG_REVISION="$REVISION" \
"$PY" -m streamlit run "$RELEASE/studio_app_stage36_1.py" \
  --server.address 127.0.0.1 --server.port 8506 \
  --server.headless true --server.fileWatcherType none \
  --browser.gatherUsageStats false
```

Under `Background comparison`, click `Compute protein-matched opportunity
reference`, verify the new heatmap displays, and download its SVG and ZIP.
No new native import or SQLite mutation is required.
