# SemiTrypGuard Studio v1.0.0

SemiTrypGuard Studio is a local application for studying semi-tryptic peptide
identifications and interpreting physical cleavage sites in proteomics data.
It brings together study management, sequence context, motif exploration,
protease evidence, coverage, association matrices, networks and site-level
inspection with exportable results.

## Installation

Download the platform archive from the repository's v1.0.0 release when
published. Windows x64: extract the entire ZIP into a writable folder and
double-click **SemiTrypGuard Studio.exe**. Linux x86_64: extract the archive,
run `./Prepare.sh` once and then `./Start.sh`; open the loopback URL printed
by the launcher. No system Python is required by these distributions.
Linux acceptance was performed on the omics Arch Linux x86_64 host; other
distributions and glibc versions have not been independently certified.

The integrated synthetic tutorial does not require external data. To explore
the separate PXD049007 biological study, see [USER_GUIDE.md](USER_GUIDE.md).
The benchmark is not embedded in either platform package.

## Scientific scope

The tool accepts the documented IdentiPy–Scavager, FragPipe and Universal TSV
v1 input contracts, with specified FASTA and search/protocol information.
It is not a general-purpose search engine, does not recompute search-engine
FDR, and does not infer a causal protease from an evidence association.
See [SCIENTIFIC_METHODS.md](SCIENTIFIC_METHODS.md) and
[DATA_PROVENANCE.md](DATA_PROVENANCE.md).

## Source and verification

The accepted application tree is preserved in `source/`. Its manifest and
frozen scientific contract are in `validation/`. The Linux dependency list
in the source records observed versions, not a fully hash-locked build.
For normal use, prefer the tested packaged runtime. Release asset hashes
are in `validation/RELEASE_ASSET_SHA256SUMS.txt`.

See [CITATION.cff](CITATION.cff) for software citation metadata.
Licensing and third-party attribution are documented separately.
