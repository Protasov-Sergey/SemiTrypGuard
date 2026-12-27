# Stage 5.0.1B — Native-compatible DDA PSM import

Internal checkpoint; install beside the accepted Stage 5.0 (`stage50_import_20261212`) and Stage 5.0.1A (`stage50_1_intake`). It does **not** replace either prior release, edit historical databases, or run a search engine. Do not copy external source tables, FASTA, or MEROPS into a public repository.

## Scientific contract

- Input: one FragPipe `psm.tsv` or Universal TSV v1 per explicitly named run; a supplied FASTA; explicit K/R C-terminal digestion with optional proline protection, initiator-M clipping, minimum NTT 1 or 2, and decoy prefix. Universal TSV columns are documented by `FIELDS` in `stg_identification_intake.py` (23 exact columns). The table must include reported primary protein, exact 1-based inclusive peptide coordinates, flanks, NTT, and target/contaminant flags. Confidence fields may be blank. This is not arbitrary peptide-level or precursor-table import.
- Retain all supplied PSM rows, source locators, reported Probability, q-value, modification representations and alternative protein occurrences. The original source SHA256 is checked for direct FragPipe input. A source SHA256 inside a Universal TSV is a **reported** provenance pointer, not independently verified without the source bytes. The actual input TSV and FASTA bytes are always hashed and checked again after import.
- Only the reported primary coordinate can create an event: exact sequence, flanks, NTT agreement, declared search specificity, target and non-contaminant status. Unknown decoy/contaminant status cannot create an event. Alternative exact and I/L-only occurrences remain separate diagnostics; no promotion to event/site. This is a conservative reported-primary scope, not exhaustive proteome remapping or unique biological assignment. `lineage.occurrences` counts all exact sequence occurrences in the reported primary protein; only the reported coordinate is used for site evidence. The fully specific control and semi-specific search of the same RAW are separate workspaces; duplicate source spectra across runs in one import are blocked.
- This uses a **new native-compatible contract** (`universal-native-1`), not the previous frozen `native-store-2` scientific contract. Shared table names permit read-only atlas queries. Historical-only confidence, validation and Scavager tables remain empty. No hit rank, PEP or FDR family is invented. The legacy `psm.filtered` projection is 1 only for direct FragPipe `psm.tsv` (source-filtered table convention), NULL for general TSV. Raw confidence is in `universal_identification` and `psm.scores_json`; reported status and alternatives in separate tables. Modifications are retained as source strings, not falsely converted to ProForma. Reference historical byte identity is unverified.
- Evidence is descriptive; no proof of endogenous cleavage, protease activity, or event-specific/subgroup FDR. In the actual validation search `group_variable=0`. No quantification support. Controls follow the historical display convention: fully enzymatic peptide contributes its C-terminal bond, native boundary classified as native control.
- New UI overlay uses imported digestion and reference length/missed-cleavage defaults. Initiator-M removal provides an N-terminal anchor only; not a K/R cut, missed cleavage or proximity stratum. Complete P4–P4′ windows only. No mass range/empirical MS response model. Existing Stage 5.0 reader/UI remain unchanged and are for historical native stores.
- Scientific revision is a SHA256 of canonical configuration and normalized rows ordered by explicit run ID and row order; it intentionally excludes physical TSV representation. Direct and Universal paths must match revision and independently checked scientific projection, while physical input provenance and SQLite bytes need not match.

## Server acceptance

```
bash run_native_acceptance.sh /home/protasovs/my_software/SemiTrypGuard
```

The runner discovers the accepted FragPipe recovery archive by its frozen SHA256. No download or repeat search. Runs old Studio/import regression tests, 26 new/retained intake/native/protocol tests, three real imports, independent reopen/QC, direct/TSV equivalence, read-only atlas + advanced motif analysis, MEROPS + independent export verification, and Streamlit AppTest. Historical SQLite, MEROPS and recovery archive hashes checked before/after. Output: `logs/stage50_1b_*/stage50_1b_audit.zip` even on failure. Only successful complete acceptance emits `launch.sh` for port 8515. Source TSV and SQLite remain local on server; the audit contains reports, logs and analysis ZIPs, not raw tables or databases. Disk usage is a few GB for this validation; three stores deliberately independent.

## Standalone CLI import (development)

Example direct FragPipe (separate search scope per workspace):

```
python stg_universal_native.py --stage50 /path/to/stage50_import_20261212 \
  --format fragpipe --fasta /path/search.fasta --input run_A=/path/psm.tsv \
  --out /path/new_workspace --nocut '' --clip-nterm-m yes --min-ntt 1 \
  --decoy-prefix rev_ --reference-min-length 7 --reference-max-length 50 --reference-missed 2
```

For Universal TSV, use `--format universal` and supply the matching run identifier in each table. Reference values passed by user are assumptions, not validated experimental settings. Use a new output directory; no overwrite. A failed candidate is preserved as `candidate.sqlite`, never published as accepted `native.sqlite`. A successful import writes `report.json` and `native.sqlite`. The GUI import wizard, clean-system installation, multi-engine validation outside the FragPipe-derived universal tables and benchmark are not included in this checkpoint.
