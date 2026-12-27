# SemiTrypGuard Studio

SemiTrypGuard Studio is a local application for mass spectrometry-based proteomics. It processes semi-tryptic peptide identifications, reconstructs physical cleavage sites and explores sequence context and protease-associated biological evidence.

## Main functionality

- Semi-tryptic peptide processing and physical cleavage site reconstruction.
- Semi-N and semi-C classification.
- Sequence context, motif analysis and reference-model comparison.
- MEROPS-based protease evidence integration and coverage analysis.
- Protease-substrate association matrices and network exploration.
- Site-level inspection, result export and study management.

## Installation

Download [v1.0.0](https://github.com/Protasov-Sergey/SemiTrypGuard/releases/tag/v1.0.0) for your platform. Both packages include a Python runtime and an integrated synthetic tutorial.

**Windows x64**

1. Download and extract the complete Windows ZIP to a writable folder.
2. Run `SemiTrypGuard Studio.exe`.

**Linux x86_64**

1. Download and extract the Linux archive.
2. In the extracted SemiTrypGuard directory, run `./Prepare.sh` once, then `./Start.sh`.
3. Open the displayed local address in your browser.

Linux testing was performed on Arch Linux x86_64.

## Biological demonstration

A precomputed study from ProteomeXchange dataset PXD049007 is available as a [separate download](https://github.com/Protasov-Sergey/SemiTrypGuard/releases/download/v1.0.0/SemiTrypGuard_PXD049007_Biological_Demo_v1.0.0.zip). Follow the [user guide](USER_GUIDE.md) to open it.

## Input formats

- IdentiPy–Scavager
- FragPipe
- Universal TSV v1

Supply the corresponding identification files, search FASTA and documented search and digestion parameters.

## Scope

SemiTrypGuard analyzes peptide identifications under the supported tryptic digestion protocols and retains the distinction between physical cleavage sites, analytical events and supporting evidence. See [Scientific methods](SCIENTIFIC_METHODS.md) for definitions and evidence interpretation.

## Verification

Software verification records, frozen scientific component manifests, checksums and acceptance evidence are available in [validation/](validation/).

## Citation

Cite SemiTrypGuard Studio v1.0.0 using [CITATION.cff](CITATION.cff).

[Repository](https://github.com/Protasov-Sergey/SemiTrypGuard) | [v1.0.0 release](https://github.com/Protasov-Sergey/SemiTrypGuard/releases/tag/v1.0.0)

[License](LICENSE) | [Data rights](DATA_RIGHTS.md) | [Attribution](LICENSES_AND_ATTRIBUTION.md)
