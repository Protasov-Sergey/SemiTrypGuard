# Stage 3.8 — user acceptance and independent audit checklist

Report **PASS / FAIL** for each item. Do not paste any identifying patient or private source-record content into external chats; site and technical IDs and summarized counts are sufficient.

## A. Environment and integrity

- [ ] A1. Archive SHA256 matches the published release digest; extracted directory is a **new** `releases/stage38_motif_explorer_20261113/`. Stage 3.7 is still accessible on 8507.
- [ ] A2. From the Stage 3.8 directory, **134 unit tests** pass: `python -m unittest discover -p 'test_*.py'`.
- [ ] A3. Real-data command `python stage38_preflight.py --db "$STG_DB" --sha256 "$STG_SQLITE_SHA" --revision "$STG_REVISION"` finishes with `STAGE 3.8 READ-ONLY MOTIF EXPLORER PREFLIGHT: PASS`.
- [ ] A4. Preflight reports `source_sha256_unchanged: true`, expected scientific revision unchanged, and metrics separately for `semi_N` and `semi_C`.

## B. Interface and reference

- [ ] B1. Select `semi_N` with no motif in **Cleavage motifs**, open **Motif explorer**, keep defaults 7–30 / 2 missed, normal K/R rule, require nontryptic, match distance; click **Compute motif landscape**. Record displayed eligible observed sites and matched reference bonds.
- [ ] B2. Cross-check eligible observed sites, excluded count, contributing proteins and matched reference bonds against Stage 3.7 **with identical settings and unrestricted motif**. The counts must agree; if using the previously shown source and settings the earlier UI reported 2,577 eligible sites, 2 excluded, 1,443 proteins and 367,995 matched bonds. Treat these as a comparison baseline, not hardcoded test success criteria.
- [ ] B3. Confirm profiles A/B display P4, P3, P2, P1 | P1′, P2′, P3′, P4′ completely, including bottom labels and 0 axis. Both are scalable SVGs and download properly.
- [ ] B4. Confirm C (8-position differences) and D (20×20 **joint** P1|P1′ differences) appear, are legible and do not crop. D table has 400 pairs including zero counts in full view/export; shortlist is display-only with count floor ≥3.

## C. Motif correctness and state

- [ ] C1. In Motif explorer enter `F|X`, click **Inspect this motif** once. Record **matching observed physical sites**, **expected site-weight equivalents**, difference and ratio.
- [ ] C2. Enter `F|S` and click once. Record the same four fields. Then `F|!S`, record them. Check **F|X = F|S + F|!S** for observed site counts and expected weights (allow tiny floating-point rounding). The *baseline denominator* must remain unchanged across all three.
- [ ] C3. Enter `V|S`, then `F|`, `|S`, and one longer motif (e.g. `AF|S`). Results must change on the **first** click, with no reverting to the previous motif.
- [ ] C4. Enter `A` (missing bond bar), `F||S` and `F|S' OR 1=1`; they must show validation errors, keep the last valid result, and never crash or turn the string into a SQL predicate.
- [ ] C5. Select a nonempty motif result, navigate to **Study summary**, then back. The committed motif and valid result must remain. Changing class/protein filters or protocol settings and *recomputing* must not show a stale result from the former scope.
- [ ] C6. Select `semi_C`, recompute, inspect a simple motif; verify orientation-specific reference counts and that the UI works.

## D. Traceability, data integrity and export

- [ ] D1. For a nonempty selected motif, open one site; confirm accession, exact `site_id`, reference-source ID, bond coordinate, P4|P4′, linked analytical event and peptide evidence; original PSM IDs remain accessible.
- [ ] D2. ZIP export contains **17 files**: manifest + eight data tables in CSV and JSON. Check manifest `inspected_motif`, `filters_for_baseline.motif: null`, class, protein scope, source SHA256, revision, sequence assumptions and descriptive limitations.
- [ ] D3. Pair table CSV and JSON both contain **400 pair rows**. Selected site CSV/JSON contain the same set of **full site IDs**, no first-page-only truncation. Excluded observed sites are in their own table.
- [ ] D4. Final `sha256sum "$STG_DB"` remains identical to the configured source hash.

## Send back for audit

1. Terminal output of **134 tests** (at least the last `Ran … tests / OK` lines).
2. **Full Stage 3.8 preflight JSON** and final `PASS` line.
3. Screenshot of initial unrestricted `semi_N` landscape with four counters and section C/D, **at browser zoom 100%**; optionally a full-page PDF to examine scaling.
4. The four motif result lines for `F|X`, `F|S`, `F|!S`, `V|S` (observed count, expected count, percentage-point delta, ratio) and confirmation of the wildcard partition.
5. Screenshot of a selected site→event→peptide evidence drill-down **without patient-sensitive information**.
6. One **Stage 3.8 ZIP export** for `F|S`, or if sharing the ZIP is inconvenient, its manifest plus first 10 lines of the pair and matching-site CSV files.
7. Any anomalous behavior: browser jump, second-click delay, cropped labels, mismatched counts, unsupported assumptions or exact traceback.

Keep the original source SQLite, all Stage 3.7 release files, and the extracted Stage 3.8 directory untouched while we do the audit.
