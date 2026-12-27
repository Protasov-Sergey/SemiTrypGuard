# SemiTrypGuard Studio — Stage 3.8 Interactive Motif Explorer

Release date: 2026-11-13. This is an **isolated, read-only development candidate** based on the byte-for-byte preserved Stage 3.7 package. It does not import or rewrite scientific data; earlier Stage 3.2–3.7 behavior and source SQLite remain unchanged.

## What Stage 3.8 does

Use the new **Motif explorer** section after choosing a single `semi_N` or `semi_C` class in **Cleavage motifs**. A dedicated settings form builds a sequence-eligible, source-protein-matched reference with the same illustrated trypsin settings as Stage 3.7.

The report includes four main sections:

- **A. Observed sequence profile** — frequency-scaled P4–P4′ logo for the selected observed motif.
- **B. Protocol-aware reference profile** — expected P4–P4′ logo for the same searched motif in the theoretical sequence opportunities, using fractional per-protein-and-proximity-stratum weights.
- **C. Amino-acid composition differences** — the frozen Stage 3.7 unrestricted eight-position descriptive heatmap.
- **D. Joint P1|P1′ landscape** — all 400 observed-versus-weighted-expected residue pairs, a two-dimensional SVG difference heatmap and a sortable descriptive shortlist.

The **Inspect this motif** text form accepts the existing notation, including `F|S`, `V|S`, `F|X`, `F|!F`, `F|`, `|S`, and P4–P4′ patterns. `X` means *any existing amino acid*, even an amino acid named elsewhere; `!F` excludes F only at that specific position. The cleavage bar `|` is mandatory.

Inspecting a motif **does not filter the baseline**. The unrestricted reference is calculated before matching the inspected pattern. For example, filtering the reference to `F|S` before comparing `F|S` would impose 100% at both fixed positions and hide the actual pair difference. This is a deliberate scientific separation from the Stage 3.7 *motif-conditioned* sensitivity page, which remains unchanged.

Each exact motif has its observed site count, fractional expected site-weight equivalents, observed/reference fractions, descriptive percentage-point difference and observed/expected ratio, plus a bounded site→event→evidence drill-down. The ZIP includes every matching eligible physical site ID, all 400 pair cells, position-level comparisons and explicit protocol exclusions. Sites whose full P4–P4′ window cannot be reconstructed are excluded in the inherited Stage 3.5/3.7 workflow with recorded reasons; no missing termini or source sequences are fabricated.

## Scientific contract and interpretation

- This is an identification-only, **descriptive sensitivity analysis**, not calibrated statistical inference.
- Eligible reference bonds are from the **exact same source-scoped protein** and, optionally, the same nearest-predicted-tryptic-cut stratum.
- In a stratum with `k` observed eligible physical sites and `m` admissible reference bonds, each reference bond contributes exactly `k/m` site-weight equivalents. Across all strata, expected counts sum to observed eligible site counts.
- Candidate bond eligibility and semi-N/semi-C orientations come **unchanged** from Stage 3.7; illustrative length 7–30 aa, up to two missed cleavages, K/R not before P by default. The chosen settings must not be represented as verified original search-protocol parameters.
- All 400 joint pair values use **real co-occurring P1|P1′ residues**, not products of P1 and P1′ marginal frequencies.
- Selected motif abundance is compared against the unrestricted denominator. When a motif is inspected, both conditional logos depict that motif's true flanking composition, whereas the C and D heatmaps remain the unrestricted baseline.
- Ratios can be undefined at zero reference frequency. No pseudocount, p-value, q-value, FDR, null probability, enrichment significance or protease assignment is produced.
- Protein abundance, sampling, peptide ionization, DDA/DIA detection probabilities and alternative protease specificities are **not** modeled.

## New files (no inherited source rewritten)

- `stage38_reader.py`: exact 400-pair joint composition and arbitrarily anchored motif masks.
- `stage38_viewmodel.py`: full-provenance, CSV-formula-safe 17-file ZIP.
- `stage38_presentation.py`: responsive, XML-validated SVG frequency logos and pair heatmap.
- `studio_app_stage38.py`: new navigation section, forms, persistent committed configuration, results and provenance drill-down.
- `stage38_preflight.py`: real-data invariants, both orientations, motif wildcard partition, integrity.
- `test_stage38_motif_explorer.py`: synthetic joint-pair oracle, marginals, wildcard, security, export, UI and read-only regressions.
- `VALIDATION_STAGE38.md`: browser acceptance and audit delivery checklist.
- `run_stage38_install_check.sh`: strict one-command unit tests, real preflight and before/after SQLite hashes.

## Installation on `omics`

1. Copy `SemiTrypGuard_Stage38_MotifExplorer_20261113.tar.gz` to
   `/home/protasovs/my_software/SemiTrypGuard/archives/releases/`.
2. Verify the SHA256 printed in the accompanying delivery message **before extracting**.
3. Extract under `/home/protasovs/my_software/SemiTrypGuard/releases/`. The archive contains exactly `stage38_motif_explorer_20261113/`.
4. Use the same Python 3.12 Streamlit environment and the **same read-only native SQLite path, expected hash and revision** as your working Stage 3.7. Do not create a new database or alter the source.
5. Run `bash run_stage38_install_check.sh "$STG_DB" "$STG_SQLITE_SHA" "$STG_REVISION"` inside the new directory, with `STG_PYTHON` set to the existing Python 3.12 interpreter. This verifies the source hash before/after, all unit tests (134 development fixture tests), and the real preflight in one command.
6. Launch `studio_app_stage38.py` on `127.0.0.1:8508` through your existing SSH tunnel. Keep Stage 3.7 on port 8507 for side-by-side validation.

The local development environment did not have Streamlit installed; source syntax/UI-state contracts and all 134 synthetic tests passed, but actual browser behavior and real native SQLite must be checked on `omics` before acceptance. Do not switch `current` yet.

See `VALIDATION_STAGE38.md` for exact checks and what evidence to return.
