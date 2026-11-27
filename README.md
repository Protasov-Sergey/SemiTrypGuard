# SemiTrypGuard Studio

**v0.1.0 — early research prototype**

SemiTrypGuard Studio is a Python research interface for exploring recorded semi-tryptic peptide boundaries in mass-spectrometry proteomics. The purpose of this initial public source snapshot is to document the development of the software.

## Current capabilities

- Browse source-scoped proteins, physical cleavage sites, analytical events and peptide/PSM evidence.
- Explore `semi_N` and `semi_C` events separately, with P4–P4′ frequency profiles and motif filters (`F|S`, `F|X`, `F|!S`, `AF|S`).
- Compare observed sites with protein-matched internal bonds and a theoretical trypsin-constrained sequence-opportunity reference.
- Inspect all 400 joint P1|P1′ pairs, arbitrary bond-anchored patterns, conditional sequence profiles and descriptive observed/expected ratios.
- Export CSV/JSON bundles with source identifiers and provenance, and SVG graphics.
- Read an existing native SQLite study in read-only mode and verify the configured source hash and scientific revision.

## Scientific scope and limitations

This version analyzes identification-only data. Physical sites, events and PSM evidence are distinct; repeated PSMs do not independently weight the same physical site in the motif profile. The protocol-aware reference is a sequence-eligibility sensitivity model, not a calibrated MS detectability model. It does not supply p-values, FDR estimates for motifs, differential quantitative inference, proof of endogenous cleavage or protease activity. Default digestion settings (7–30 residues, up to two missed cleavages, no K/R cleavage before P, optional proximity matching) are illustrative.

The prototype is tied to a native study schema and still contains a legacy hard-coded dataset label (`B1S1/f01+f02`) in provenance presentation. That label is not a general dataset identifier. Do not use arbitrary datasets for scientific reporting in this version. The public snapshot does not include the native database, raw spectra, study results, or the upstream import/search pipeline. No data upload, multi-user hosting, or one-click installer is provided. See [methods and validation](docs/METHODS_AND_VALIDATION.md).

## Developer setup

Python 3.12 was used for the controlled server deployment. The exact Streamlit version of that deployment is not recorded in this snapshot; `requirements.txt` lists the direct runtime dependency.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -p 'test_*.py' -v
```

The regression tests use synthetic fixtures created in temporary directories. No experimental data are needed for this test suite. The expected result is 134 passing tests.

To launch the current interface, an already prepared compatible native SQLite study and its independently recorded SHA256 and scientific revision are required. These are supplied by the operator.

```bash
export STG_DB=/absolute/path/to/native.sqlite
export STG_SQLITE_SHA=YOUR_VERIFIED_SQLITE_SHA256
export STG_REVISION=YOUR_VERIFIED_SCIENTIFIC_REVISION
python -m streamlit run studio_app_stage38.py --server.address 127.0.0.1 --server.port 8508 --server.headless true --browser.gatherUsageStats false
```

Optional read-only preflight on a compatible study:

```bash
STG_PYTHON=python bash run_stage38_install_check.sh "$STG_DB" "$STG_SQLITE_SHA" "$STG_REVISION"
```


## Referencing this work

For a development report, cite the repository and the versioned Git tag `v0.1.0` once published. A formal manuscript or DOI is not claimed by this snapshot.

