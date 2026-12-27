# Stage 3.9 — Advanced Motif Analysis & Sensitivity (internal development)

This isolated release adds a workspace to the accepted Stage 3.8 read-only app. No older source file is modified. Public v0.1.0 is outside the scope of this release.

## Interpretation

- Both recorded orientations (`semi_N`, `semi_C`) are calculated separately with their own unrestricted motif discovery baseline. The inspected motif does not select its own denominator. One physical site counts once per orientation. The overlap table explicitly reports their intersection and union.
- Conditional joint-pair analysis: given residue a at P1, divide the observed joint count by the observed P1=a marginal, and the weighted reference joint count by the weighted reference P1=a marginal. Reverse conditioning fixes P1′. Undefined conditional fractions and ratios remain null. Conditional ratios are descriptive, not interaction tests.
- Pair rankings are display-only; all 400 pairs and 800 conditional rows per orientation/scenario are exported. Minimum expected weight and minimum observed support are independently adjustable.
- Baseline length/missed-cleavage/trypsin assumptions are editable. The optional one-factor sensitivity analysis flips preproline permission and proximity matching separately, keeping all other settings constant. Each scenario recalculates eligible observations and reference. It is not a fixed-cohort causal comparison.
- Observed support is grouped by exact source-scoped proteins and identical P4–P4′ windows. This detects concentration or repeated contexts, not proven homology, peptide uniqueness, or independent evidence. No collapse of proteins or inferred homology is performed; protein-level expected motif weights, leave-one-protein-out reweighting and homology clustering are future work.
- No p-values, protease assignment, calibrated MS detectability, FDR, or biological differential inference.

## Run

Use the existing verified Python environment and `STG_DB`, `STG_SQLITE_SHA`, `STG_REVISION`. Run `python -m streamlit run studio_app_stage39.py --server.address 127.0.0.1 --server.port 8509 --server.headless true --server.fileWatcherType none --browser.gatherUsageStats false`.

Choose **Advanced motif analysis**. Protein scope and decoy filter follow the applied Cleavage motifs filters. Recorded orientation and motif on that old page do not limit the advanced analysis. Enter a motif such as `F|S`, and click Compute advanced analysis. For faster initial exploration disable the optional sensitivity scenarios; enabling them runs both orientations under all three configurations. Settings are committed only on a successful calculation; unsubmitted edits do not alter the displayed result. A new protein scope requires recomputation. Results persist in the current browser session, not across restarts.

The export includes 12 complete tables in CSV/JSON and a manifest (25 files). All rows are labelled by scenario and event class where applicable. Orientation overlap is per scenario. Existing Stage 3.8 export and evidence drill-down remain available in Motif explorer.

## Validation

`bash run_stage39_install_check.sh DB SHA REV OUTPUT_ZIP` verifies all inherited and new checksums, runs all tests, checks the DB digest before and after the real preflight and writes a new ZIP for F|S with both orientations and all three scenarios. Output must be a new file. See VALIDATION_STAGE39.md.
