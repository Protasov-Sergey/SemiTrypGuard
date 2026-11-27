# Methods and validation — v0.1.0

Internal source baseline: Stage 3.8 Interactive Motif Explorer, 2026-11-13.

## Analysis contract

The unit of motif composition is the unique physical site within the selected class. Protein and coordinate mapping are scoped to the original reference source. Full P4–P4′ windows are used; missing windows are not reconstructed from other sources. The protocol-aware model filters theoretical partner termini by orientation, peptide length and missed-cleavage constraints, and can match proximity to predicted tryptic bonds. Within each matched protein/proximity stratum, each of m reference opportunities receives weight k/m for k eligible observed sites. The expected site-weight sum is therefore conserved. A searched motif is evaluated against the unrestricted baseline; conditional logos characterize its flanks, while the two landscape heatmaps describe the overall baseline. Ratios are descriptive and undefined when the reference expectation is zero; no pseudocount is imposed.

## Validation

The synthetic regression suite exercises site identity and mapping ambiguity, orientation, boundaries, wildcard partitions, denominator conservation, exact joint residue counts, SVG formatting, provenance export and read-only integrity. The original development build passed 134 tests and read-only preflight on a controlled research study. The actual database and results are not included. The public source snapshot does not establish validation on independent biological datasets, standalone ingestion or deployment security.

## Local acceptance checklist

1. Verify `SOURCE_CHECKSUMS.sha256` with `sha256sum -c SOURCE_CHECKSUMS.sha256`.
2. Run all unit tests (134 expected).
3. With a compatible verified study, run the read-only preflight before starting the interface.
4. Check both orientations and the 400-cell pair grid; verify `F|X = F|S + F|!S` for observed counts and weighted expectations.
5. Verify navigation, correct active filters, labels, SVG/ZIP export and evidence links. Check the SQLite digest again after the session.

## Source snapshot boundaries

The selected Python source files, tests, check script and product principles are copied without content changes from the Stage 3.8 archive. Superseded interface entry points not used by the tests are omitted. Historical deployment instructions, study-specific schema metadata, and internal archive checksum lists are not included. `native_schema_reference.json` contains only selected column descriptions, not a complete database schema or an import specification.
