# Stage 4.0 — Protease annotation foundation, source intake checkpoint

This is an internal development checkpoint, not a protease annotation release. Stage 3.9 is unchanged. No new Streamlit screen, protease assignments, or external-database data are included.

## Source acquisition audit (2026-12-09)

- MEROPS: https://www.ebi.ac.uk/merops/download_list.shtml . The page labels the current release 12.4 and names `meropsweb124.tar.gz`, but its download link targets `https://ftp.ebi.ac.uk/pub/databases/merops/current_release/meropsweb121.tar.gz`. Confirm the actual release with upstream metadata before accepting a snapshot; a filename is not evidence of release identity. License: https://www.ebi.ac.uk/merops/about/availability.shtml (GNU Library General Public License; assess conditions before redistribution). The FTP archive itself was not accessible for verification in this environment.
- TopFIND: https://topfind.clip.msl.ubc.ca/documentations/download links to `https://topfind.clip.msl.ubc.ca/assets/TopFIND_20211220.sql.gz`. The site reports UniProt 2019_07 and MEROPS 12.1: https://topfind.clip.msl.ubc.ca/home/index . License page https://topfind.clip.msl.ubc.ca/documentations/license requires attribution and asks for permission before redistributing modified databases. Use locally; do not bundle normalized database without resolving permissions. Download not verified here. Imported MEROPS evidence must not be counted as independent TopFIND evidence.
- UniProt: https://www.uniprot.org/help/sequence_annotation and https://www.uniprot.org/help/license . CC BY 4.0 per https://pubchem.ncbi.nlm.nih.gov/source/15338 . Use versioned protein sequence and annotated processing features; do not automatically equate feature boundaries or all Site features with protease-specific cleavage. Keep evidence and sequence version.
- CutDB: https://doi.org/10.1093/nar/gkl813 . Defer until availability, provenance and reuse terms are verified.

## Local intake

`stage40_sources.py` inventories source-scoped physical sites recorded as semi_N/semi_C, preserves both orientations, records sequence SHA256, and reports explicit status for decoys, unknown targets and invalid/missing references. It inventories supplied SQL or compressed SQL/tar archives without running SQL or extracting third-party files. SQL parsing is intentionally limited to bounded CREATE TABLE statements, not a generic SQL parser. Archive metadata and DDL are not release verification or biological annotations. Inspect DDL and upstream release metadata before writing adapters. Missing tables are reported, not treated as absence of biological evidence.

```sh
python stage40_sources.py --db native.sqlite --sha256 SHA --revision REV --merops /path/to/local/merops.tar.gz --output intake.json
```
`--topfind /path/to/TopFIND.sql.gz` is optional. Without external files the script reports native scope only. Do not upload the native SQLite or source archives to GitHub. `intake.json` contains local source-scoped IDs/accessions and DDL; review before sharing externally.

## Next scientific contract

Coordinates: P1 position is one-based on the full reference sequence; `bond0` equals the number of residues on its left. Exact match requires source-scoped protein identity, accession/isoform, sequence identity and the internal bond. Sequence version mismatches are unresolved; no silent isoform fallback, position shift, or I/L equivalence. Preserve original source records, evidence codes, experimental context, publication IDs, and upstream lineage. Separate known cleavage, known processing boundary without enzyme, specificity compatibility and biological hypothesis. A match is not evidence of protease activity in this study. No-match and unassessed are distinct.

## Acceptance

1. Verify all release manifests and run regression tests.
2. Run native-scope intake on the accepted SQLite; verify counts, overlap and unchanged SHA256.
3. Supply at least one local external dump; inspect its file hash and detected DDL, and independently establish release identity. A schema-only PASS is not an annotation PASS.
4. Return the terminal log and intake JSON (internal only). No new UI screenshots required.
