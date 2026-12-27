# SemiTrypGuard Studio — Stage 3.7 Protocol-aware Background (development candidate)

Date: 2026-11-12. New files only; all Stage 3.6.2 source files inherited byte-for-byte. This is an isolated read-only development release for **B1S1/f01+f02**. It does not import data or change the scientific revision.

## Scientific contract

The prior Stage 3.6 **uniform internal-bond composition reference** remains available, unchanged. The new page **Protocol-aware background** is a separate, explicitly hypothetical **sequence-eligibility sensitivity analysis**. It does *not* estimate MS-detection probabilities, cleavage probabilities, or a calibrated null distribution. It does *not* calculate p-values, q-values, or protease activities.

A candidate internal bond must have a complete P4–P4′ window and satisfy the active bond-anchored motif. For an event recorded as `semi_N`, the candidate nontryptic N terminus is joined to **at least one downstream** predicted tryptic C terminus (or native C terminus). For `semi_C`, the candidate nontryptic C terminus is joined to **at least one upstream** predicted tryptic N terminus (or native N terminus). Each bond counts as **one opportunity**, regardless of how many partner endpoints meet the conditions. Candidate peptides must contain canonical amino acids and satisfy length and maximum missed-cleavage limits. The theoretical missed-cleavage count is the number of predicted tryptic cuts strictly inside the candidate peptide. No numerical MS response model is used.

**Default *illustrative* settings, not an assertion of the actual search protocol:** peptide length 7–30, up to 2 missed cleavages, predicted trypsin cuts after K/R unless the following amino acid is P, require a nontryptic candidate boundary, and additionally match the distance stratum to the closest predicted tryptic cut. Optional sensitivity changes include treating K/R|P as a predicted cut, allowing tryptic-looking candidate boundaries, and disabling the proximity matching.

Distances to nearest predicted tryptic bond are grouped within each exact source-scoped protein as 0, 1, 2–3, 4+, or `no_kr_cut`. Protein termini are permitted as partner endpoints but **do not count as tryptic cuts** for this proximity classification. A single protein is still matched by its ID *and exact reference source*. In each protein (and, when enabled, each distance stratum) the expected frequency is the average across all motif-matched sequence-eligible bonds, weighted by the number of sequence-eligible observed sites in that group. Each site contributes once. No reference from another source is borrowed.

**Denominator changes are always explicit.** Observed full-window sites not admitting a theoretical candidate peptide are kept in `excluded_full_sites` with reasons, while the new comparison uses **only eligible observed sites**. The previous uniform comparison's denominator is not reused or implied equivalent. Exclusion is **not** a claim that the original identification is wrong, and eligibility is **not** independent validation of the identification.

## New source files

- `stage37_reader.py` — independent theoretical-partner and proximity-stratified reference algorithm, read-only; no writes to SQLite.
- `stage37_viewmodel.py` — comparison and ZIP export; records both eligible and excluded sites.
- `stage37_presentation.py` — SVG figure labeling specific to the protocol-conditioned reference.
- `studio_app_stage37.py` — new page with settings, persistent navigation, summaries, quality diagnostics and exports.
- `stage37_preflight.py` — real SQLite preflight (both semi_N and semi_C, motif conditioning, source SHA).
- `test_stage37_protocol.py` — synthetic invariants, independent brute-force short-sequence oracle, export and UI structure.

## Installation on omics

Copy `SemiTrypGuard_Stage37_ProtocolAware_20261112.tar.gz` to:

`/home/protasovs/my_software/SemiTrypGuard/archives/releases/`

Extract it into `/home/protasovs/my_software/SemiTrypGuard/releases/` **after verifying SHA256 of the archive**. The archive contains exactly one top-level directory `stage37_protocol_aware_20261112/`. Run regression tests and `stage37_preflight.py` using the installed Python 3.12 environment and the existing immutable `data/native.sqlite` symlink. See the installation command in the accompanying chat message. Do not switch `current` before real-data and browser validation.

Run the new app on port 8507 while Stage 3.6.2 remains available on 8506. This does not enable external network access; the application is still bound to `127.0.0.1` and viewed via the established SSH tunnel.

## Expected checks

1. All inherited unit tests and new unit tests PASS.
2. The preflight prints `STAGE 3.7 READ-ONLY PROTOCOL PREFLIGHT: PASS` and reports the actual eligible/ineligible site counts for **both** `semi_N` and `semi_C`; never hard-code real-data counts from fixtures.
3. `F|X` P1=F has 100% frequency in *both* eligible observations and matched opportunities (if at least one eligible site exists).
4. `Download...ZIP` contains nine files: the manifest plus position comparison, per-protein opportunities, retained observed sites and excluded observed sites, each table in CSV and JSON.
5. The SVG is responsive, with all P4–P4′ labels and no cropped axis.
6. Profile `F|X -> F|S` commits on the first click; navigation back from Study summary retains both existing Stage 3.6 comparison and Stage 3.7 comparison **only while their filters/settings remain unchanged**.
7. Source SQLite SHA256 and scientific revision remain byte-for-byte unchanged.

## Suggested browser acceptance

In **Cleavage motifs** select `semi_N` with no motif, then open **Protocol-aware background**. Try default settings, then disable *match proximity*. Compare retained-site counts and the heatmap without expecting a p-value. Repeat for `semi_C`, then select `F|X` and verify the fixed P1 difference is zero. Open the excluded-sites table and export ZIP. All exported filters, source identifiers, and exclusion reasons must agree with the displayed request.

## Scientific limitations and references

- Trypsin specificity and proline exception are computational conventions, not a guarantee of cleavage in every chemical context. Proline-proximal alternative is intentionally a sensitivity setting.
- Missed-cleavage propensity depends on sequence and digestion conditions; an integer cutoff only defines an in silico candidate space.
- Sequence eligibility is not equivalent to detectability in DDA/DIA. No instrument-specific fragmentation, m/z, charge, peptide intensity, ion suppression, database-search performance or observed protein abundance is modeled.
- The distance-stratified comparison is a descriptive conditional expectation, not a sampling-null test. Neither endogenous proteolysis nor a particular protease is assigned.

Relevant background: Gupta et al., *Bioinformatics* (2007), doi:10.1093/bioinformatics/btm545; Rodriguez et al., *Journal of Proteome Research* (2008), doi:10.1021/pr0705035. Consult the primary literature before making publication-level claims.
