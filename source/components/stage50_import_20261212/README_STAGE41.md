# Stage 4.1 — Known Cleavage Site Explorer (development candidate)

Uses the exact column order of five tables from the supplied MEROPS schema audit.
The supported source is the local gzip MySQL dump `meropsweb126.sql.gz` (filename release label only; internal release identity not verified). No source data bundled. No SQL statements from the external dump are executed. `stage41_merops.py` scans once, validates selected table columns, parses selected mysqldump INSERT statements with a bounded line size, and aborts on unsupported selected-table syntax. Source and native SHA256 are verified before/after. The binary `code.storable` field is not decoded or exported. This is a deliberately narrow parser, not a general MySQL importer.

## Scientific contract

- All target internal physical sites with recorded semi_N and/or semi_C events, including incomplete motif windows, not the Stage 3.9 eligibility subset. One site can belong to both orientations.
- `cleavage.p1` is the 1-based position of the residue immediately before the cut and equals `bond0` for identical sequences (Rawlings et al., DOI 10.1093/nar/gkr987; DOI 10.1002/pro.3948).
- Primary source `cleavage`; exact accession (including isoform), coordinate, full sequence SHA256 from `substrate`, and cleavage pair. No case folding, isoform collapse, coordinate shifts, or remapping. If a linked `Substrate_search` single-letter residue contradicts the external sequence, downgrade to conflict; other encodings are unverified, not interpreted. Same accession/position/code is a metadata link, not an independent experiment or proof of a shared publication. Search-only records retained separately, not promoted.
- Keep original evidence/type, literature Ref, identification flags, MERNUM, taxonomy, code, name and family. `Ref` is raw, not necessarily PMID. Protease taxonomy not established by substrate taxonomy. A mapped code need not represent an individual unique enzyme. No claims of experimental activity, statistical significance, or novel sites from absence.
- Output 15 files: manifest and 7 tables as CSV/JSON; JSON is authoritative for null, boolean and numeric types. Includes external substrate sequences (private audit bundle; do not redistribute automatically). All native source IDs retained. Full source hashes required for repeatability. Multiple codes can map to one site; counts of sites not additive across codes/orientations.

## Run

```
python stage41_merops.py --db /path/native.sqlite --sha256 NATIVE_SHA --revision REV --merops /path/meropsweb126.sql.gz --merops-sha256 MEROPS_SHA --output /new/path/stg_stage41_known_sites.zip
```

Set `STG_DB`, `STG_SQLITE_SHA`, `STG_REVISION`, `STG_MEROPS_ANNOTATION_ZIP`, `STG_MEROPS_ANNOTATION_SHA` (hash of generated zip), then `python -m streamlit run studio_app_stage41.py --server.address 127.0.0.1 --server.port 8510`. All other workspaces retained. The Known cleavage sites tab verifies bundle hash and provenance before use. No bundle: other tabs still function.

## Acceptance

1. Verify parent and new checksums, run all unit tests.
2. Run adapter with actual MEROPS dump. Confirm all five table counts, 3,210 distinct physical sites / 2,585 semi_N / 637 semi_C / 12 overlap in this study; exact counts unknown until execution.
3. Independently audit output ZIP: all tables, site status partition, source IDs, external sequence hashes and pairs, exact experimental subset, code counts and orientation totals; verify source hashes unchanged.
4. Open UI, filter orientations, evidence classes, accession, inspect exact and unconfirmed sites, navigate away/back, download ZIP and compare hash. Send log and ZIP plus two screenshots. If parser fails, send traceback, no need to transfer whole dump.

Local validation uses synthetic INSERT records with actual column contract, not the full MEROPS dump; Streamlit browser not tested here. Prior readers and scientific core unchanged.
