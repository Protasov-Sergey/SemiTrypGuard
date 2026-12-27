# SemiTrypGuard Studio — Stage 3.6 Protein-matched Motif Background

**2026-11-10** · New, isolated, read-only development release built on the
accepted Stage 3.5.1 Motif UX. Scientific source and prior release files are
untouched. The sole new UI entry point is `studio_app_stage36.py`.

## Scientific question

> Among recorded source-scoped cleavage sites with a complete P4–P4′ window,
> which residue frequencies differ from the frequencies possible at internal
> bonds of **these same source-scoped proteins**, preserving each protein's
> contribution to the observed site profile?

This is **protein-matched opportunity composition**, not a calibrated
experimental null, statistical enrichment test, proof of endogenous cleavage,
or protease identification. Experimental trypsin digestion, peptide
observability, search-engine selection, sample dependence and protein
detectability are not modeled. No p-values or BH-adjusted quantities are
assigned. See Colaert et al., *Nature Methods* 6, 786–787 (2009),
doi:10.1038/nmeth1109-786, and O'Shea et al., *Nature Methods* 10, 1211–1212
(2013), doi:10.1038/nmeth.2646, for established literature on comparing
sequence logos with defined backgrounds. **Stage 3.6 does not claim to
implement iceLogo or pLogo significance tests.**

## Exact method and scope

1. Use the already audited Stage 3.5 source-scoped site catalog. Include
   distinct physical-site IDs, each once in its selected *recorded* event
   class. Exclude partial and native-terminal windows from both frequency
   distributions; keep their counts visible. Explicit decoys remain optional.
2. Group complete-window sites by **both** `protein_id` and
   `reference_source_id`. Fetch the protein sequence only by this same pair,
   via a parameterized read-only SQLite query. Refuse mismatched coordinates,
   missing source-matched sequences, and limits exceeding five million bonds;
   never substitute a similar accession from another reference source.
3. For a protein of length `L`, consider bonds `b=4 ... L-4` inclusive.
   Thus `max(0, L-7)` complete internal windows exist before user motifs.
   Apply any active `F|S`, `F|X`, `F|!F`, `F|`, `|S`, etc. motif **to these
   opportunity bonds too**. Conditioning both foreground and reference is
   essential to avoid mechanical enrichment at fixed motif positions.
4. If a protein supplies `k_p` selected complete-window sites and contains
   `N_p` motif-compatible full-window bonds, let `N_p(j,a)` be the number of
   those bonds whose residue at position `j` is `a`. Then the exact expected
   residue count is:

       E[j,a] = sum over p: k_p * N_p(j,a) / N_p

   The denominator of both observed and expected fractions is `sum_p k_p`.
   This preserves observed protein-level contributions instead of letting
   long proteins dominate the background by sheer sequence length. These
   are exact analytic expectations: **no Monte Carlo sampling**.
5. Report eight-position, residue-level `observed_count`, `expected_count`,
   observed and expected fractions, `100×(observed−expected)` in percentage
   points, descriptive observed/expected ratio and log2 ratio where defined.
   No pseudocounts; undefined ratios remain null with an explicit status.
6. Render a responsive, downloadable SVG difference heatmap, highlighting
   the P1|P1′ bond, and display ranked numerical differences and all protein
   opportunity contributions. A click initiates the computation, so routine
   site exploration is not slowed by rebuilding a reference unnecessarily.

## New files

- `stage36_reader.py`: protein-matched exact expectations and safeguards.
- `stage36_viewmodel.py`: ZIP with the full contributing-site universe,
  position comparison, per-protein opportunity counts and methods manifest.
- `stage36_presentation.py`: printable, responsive SVG composition heatmap.
- `studio_app_stage36.py`: read-only Streamlit with new Background comparison
  tab; all older tabs retained without modifying earlier entry points.
- `stage36_preflight.py`: complete position-sum, source hash, conditional
  motif and SVG checks on the real source.
- `test_stage36_opportunity.py`: hand-checkable mathematical fixtures,
  filtering, source-scoping, read-only, export and diagram tests.

All Stage 3.5.1 files remain byte-identical to the accepted release. The
28 earlier frozen Stage 3.4.1 upstream files were not changed.

## Install into the agreed omics project root

Upload the archive to:

`/home/protasovs/my_software/SemiTrypGuard/archives/releases/`

Extract only into **a new** directory under:

`/home/protasovs/my_software/SemiTrypGuard/releases/`

Expected relative folder within the archive:

`stage36_protein_matched_motif_background_20261110/`

The archive hash is provided separately with the deliverable. Check SHA256
before extraction. Do not overwrite or edit Stage 3.5.1, any prior archive,
the scientific revision, or the native SQLite.

Run all fixture tests, then Stage 3.5, Stage 3.5.1 and Stage 3.6 preflights
with the verified native DB. The critical **Stage 3.6** command is:

```bash
"$PY" "$RELEASE/stage36_preflight.py" \
  --db "$DB" --sha256 "$DIGEST" --revision "$REVISION"
```

The expected final line is:

`STAGE 3.6 READ-ONLY OPPORTUNITY PREFLIGHT: PASS`

Run the Stage 3.6 UI separately from the stable app, on **port 8506**:

```bash
STG_DB="$DB" STG_SQLITE_SHA="$DIGEST" STG_REVISION="$REVISION" \
"$PY" -m streamlit run "$RELEASE/studio_app_stage36.py" \
  --server.address 127.0.0.1 --server.port 8506 \
  --server.headless true --server.fileWatcherType none \
  --browser.gatherUsageStats false
```

`PY`, `RELEASE`, `DB`, `DIGEST`, `REVISION` are set to explicit verified
absolute values in the accompanying installation commands. A separate SSH
tunnel can expose the local port; no public binding is necessary.

## Acceptance criteria on the real SQLite

1. Full Stage 3.5/3.5.1 preflights stay unchanged. For `semi_N`, the expected
   catalog currently has 2,585 physical sites; 2,579 complete windows and
   6 partial windows. Stage 3.6 must preserve the 2,579 denominator exactly.
2. At each of P4, P3, P2, P1, P1′, P2′, P3′, P4′, both observed-count sum
   and exact expected-count sum are 2,579 for the same unfiltered selection.
3. The selected `F|X` motif must have the P1 `F` frequency exactly 100%
   both in observation and motif-constrained opportunity reference.
4. No protease/biological activity/significance assignment appears in
   interface or exports. Read-only byte hash remains unchanged.
5. Download the 7-file ZIP and SVG. Resizing or printing should not cut off
   the residue rows or the P1|P1′ labels. Changing motif filters requires
   rebuilding the comparison and must not silently reuse the old result.

## Deferred scientific extensions

If a statistically calibrated motif test is desired, first construct and
validate a foreground-compatible **protocol-aware** background controlling
trypsin cleavage rules, peptide length/missed-cleavage admissibility,
detectability and peptide-search biases. Assess biological dependence and
whether site counts are valid inferential units. The present exact
composition reference should remain an explicit descriptive layer, rather
than retroactively labelling its ratios as statistically significant.
