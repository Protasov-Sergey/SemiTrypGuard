# Stage 5.0 — verified import integration (internal release candidate)

This checkpoint packages the received, checksum-verified Stage 2 native importer and the accepted Stage 4.1.2 Studio together. No frozen scientific source is edited. It is not a public release or a general-purpose pepXML importer.

## Supported intake

The existing bounded adapter requires IdentiPy 0.3.9.18 pepXML with the declared trypsin KR/not-P rule, matching Scavager full/filtered TSV tables, supplied FASTA, and actual validation log, command and membership documents. Native-intake-2 requires explicit run and validation-invocation bindings. Auxiliary tables and union tables retain the frozen contract. No automatic remapping, confidence fitting, fabricated historical provenance, or relaxed row quarantine is introduced. Core historical limitation strings are retained byte-for-byte; they are not generic claims about every new study. Constructed synthetic fixture inputs are clearly marked in their manifest and Studio. Do not treat fixture q/PEP as measured confidence.

## Internal acceptance on omics

`bash run_stage50_acceptance.sh /home/protasovs/my_software/SemiTrypGuard`

Uses the existing core Python 3.12 and existing Studio Python environment. No software installation or network transfer. Creates a new private audit directory containing a synthetic import and a real historical reimport, never overwriting the accepted native SQLite. The real branch checks the handoff manifest hash and every frozen non-meta table digest, reruns the MEROPS and motif preflights on the new database, and binds newly computed annotation to its actual SQLite SHA256. The demo branch checks run IDs, sites and motif calculations without requiring MEROPS matches. The launch scripts are generated only after acceptance succeeds. `--demo-only` skips historical inputs, and has a distinct mode in status.json. The audit ZIP deliberately omits native DBs, historical source files and forensic candidates; failure artifacts remain private on the server. An abrupt process kill or storage failure may prevent audit packaging.

## Minimal standalone CLI (Linux with Python 3.12)

Install core dependencies from `import_core/requirements-min.txt` in a dedicated environment. Use a separate, validated Streamlit environment for Studio. The versions available locally in the development container were Python 3.13.5, pydantic 2.13.5 and lxml 6.1.1; the full core diagnostic suite requires the original 3.12 environment. The two environments have separate roles. The distributable installer and clean-machine test are still pending.

```
python stage50_demo.py /tmp/stg-demo-new
python stage50_import.py manifest --config /tmp/stg-demo-new/config.json --out /tmp/stg-demo-new/manifest.json
python stage50_import.py import --manifest /tmp/stg-demo-new/manifest.json --out /tmp/stg-demo-new/workspace
python stage50_ui_check.py /tmp/stg-demo-new/workspace.stage50.json
```

`config.json` is a template for an explicit input graph, not a way to manufacture validation documents. For real data, supply real source documents and set `provenance_kind` to `historical_source_documents`. The manifest builder calculates file hashes and refuses inconsistent supplied hashes. Paths relative to config are resolved before writing the manifest. The importer refuses overwriting an existing workspace. The separate post-close verifier opens SQLite in normal read-only mode and checks revision, schema, membership and artifact hashes. A completed core import is not scientific validity; the launcher is gated on successful verification. On failure, a directory might exist but must not be used as an accepted workspace. The import CLI is for trusted local input, not untrusted multi-user web uploads.

## UI overlay

`product_ui/` contains six presentation files derived from frozen sources; only dataset-label provenance, fixture banner, and app bootstrap/caption are changed. Dataset names come from recorded run IDs. Original files in the release root remain unchanged. No full-browser test was possible locally. The server checks Streamlit AppTest and actual database exports. Future work: user-friendly input selection, independent installation and a real shareable demonstration data set, generic provenance limitations, benchmark and packaging.

## Audit boundaries

Historical expected science requires exact analysis revision, core/parameter hashes and every frozen non-meta logical table digest. A new SQLite binary need not match the old file byte-for-byte; the old file is still protected by its fixed hash. Test fixture relocation checks logical equivalence. MEROPS exact-site counts remain descriptive. Do not publish this internal package: it contains historical internal core documents and test policy. GitHub v0.1.0 is unchanged.
