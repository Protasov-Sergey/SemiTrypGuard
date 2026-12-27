# Scientific methods

## Input processing

SemiTrypGuard processes peptide-spectrum matches (PSMs) from the IdentiPy–Scavager, FragPipe and Universal TSV v1 input contracts using the supplied search FASTA and documented digestion and search protocol. The analysis retains the original identification confidence information.

## Physical cleavage sites and sequence context

One physical cleavage site is a bond in a specific protein sequence from the supplied reference. Semi-N and semi-C events represent the non-tryptic N- and C-terminal peptide boundaries, respectively, under the recorded digestion protocol. Distinct analytical events and supporting PSMs are retained separately from the physical site identity.

Sequence context is obtained from the matching reference sequence. Motif analysis and reference-model comparisons follow the definitions in the application Methods.

## Biological evidence

MEROPS-linked coverage uses eligible target internal bonds as its denominator. Exact sequence and site matches are assessed at three cumulative evidence levels:

- Exact matches
- Experimental
- Physiological experimental

Coverage also reports mutually exclusive categories. Substrate organism filters the evidence associations while preserving the target-site denominator. Protease-associated evidence is descriptive; causal attribution requires experimental context and independent validation.

## Association analysis and exports

Matrix and Network display ranked subsets of protease-substrate associations based on distinct physical sites. MEROPS codes provide stable protease identifiers. Selected-protease exports use the complete filtered associations. Site explorer links physical sites, events and their supporting evidence. Exports retain the applicable filters, scope and provenance.

## Verification

The PXD049007 demonstration contains a previously accepted analytical database. Release verification checks study integrity and the recorded analytical controls. See [validation/](validation/) and [data provenance](DATA_PROVENANCE.md). The frozen algorithms and historical contracts are preserved in [source/](source/).
