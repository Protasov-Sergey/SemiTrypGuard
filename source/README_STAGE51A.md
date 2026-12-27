# SemiTrypGuard 5.1A — local product candidate (internal)

This source distribution bundles the accepted Stage 5.0, Stage 5.0.1B and MEROPS recovery components unchanged. It does not contain a historical SQLite, MEROPS dump, FragPipe RAW data or real PSM files. It does contain inherited internal test/diagnostic material and is **not ready for public redistribution**. License, removal or replacement of internal metadata, a clean dependency lock, independent install, real GUI workflow and visual UX acceptance are outstanding.

## Run (Linux / WSL candidate, Python 3.12)

Use a single environment containing Streamlit, pandas, Pydantic and lxml. For now `requirements-candidate.txt` is an installation candidate; a full exact dependency lock is pending verification. With the environment active:

```
python launch.py --workspace ~/SemiTrypGuard_workspace
```

Open http://127.0.0.1:8501. Analytical Studio is launched only on demand at http://127.0.0.1:8502. Both bind to loopback; **single-user trusted local application only**, not a shared/public web service. For a remote machine forward both ports over SSH. Close Studio using its Stop button before exiting the manager. Do not start multiple managers using the same viewer port. No external servers contacted by the launcher.

- **Demonstration** creates a clearly labelled synthetic IdentiPy fixture (4 PSM, 3 sites). It needs no external data.
- **New study** supports the existing IdentiPy–Scavager native contract: single-run wizard with original pepXML, full/filtered PSM tables, FASTA, log, command and documented input list, or an explicit local `native-intake-2` configuration for more complex runs. The simple wizard requires one complete documented validation member. It cannot infer missing validation documents.
- **FragPipe** and **Universal TSV v1** support DDA identification tables, a supplied search FASTA, explicit run identifiers and a common supported C-terminal K/R digestion specification. A shared effective MSFragger params file may be supplied for FragPipe; its SHA256 and derived settings are retained in the request. Alternative mappings are diagnostic only. This does not claim arbitrary TSV support, DIA precursor import or recalculated FDR.
- Input by browser upload (default 200 MB per file, editable at launch) or local path on the machine running the application. Browser uploads are staged with sanitized filenames; large files should be read by local path. For complex native config, local paths only. The original source documents are never executed as shell commands.
- **My studies** lists verified or failed studies. Each import has a new isolated workspace and cannot overwrite a prior study. Failed imports retain logs and cannot launch Studio. Verified databases are rehashed before viewing. A separate viewer process avoids scientific module namespace collisions.
- Optional MEROPS annotation accepts only the pinned dump SHA256 `da2e976c7993a7c19adebf8ae2a12a237d8731bcc8cc1a83053bae4252b53af2`. The dump is not bundled. Annotation failure does not invalidate the accepted import. Datasets without eligible sites or without accession overlap may not produce an accepted annotation.

## Acceptance

```
python run_acceptance.py --audit-root /path/to/logs --workspace /path/to/studies
```

This does not use any existing research SQLite or user data. It checks all included source files, captures environment versions, runs all 260 previous tests (34 core, 194 Studio/import, 26 universal, 6 recovery) and 12 manager tests, runs GUI synthetic imports for three formats, launches a viewer and checks its health, then AppTests each scientific UI. A single archive is produced even on failure. Only complete success produces a launch command. The new GUI browser upload transport, manual visual appearance, real dataset import through the manager, optional MEROPS integration from the manager, clean install and Windows-native execution require subsequent verification. Old analytical UI warnings remain inherited.
