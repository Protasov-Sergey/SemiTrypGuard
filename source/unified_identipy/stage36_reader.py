"""Stage 3.6: exact, protein-matched *opportunity* reference for motifs.

Descriptive comparison only. A uniformly chosen internal bond is NOT a
calibrated null model for semi-tryptic peptide detection, digestion, MS
observability, endogenous proteolysis, or protease specificity. No tests,
p-values, significance calls, or inferred enzymes are produced here.

For each source-scoped protein p contributing k_p selected full-window sites,
the expected count of residue a at motif position j is exactly

    sum_p k_p * (N_p(j,a) / N_p),

where N_p is the number of that protein's full-window internal bonds that
*also match the active motif filter*. Thus each selected protein retains its
observed site contribution; long proteins cannot dominate simply because
they contain more bonds, and a filtered motif is not compared to an
unfiltered opportunity population.
"""

from collections import Counter, defaultdict
import math

from .stage35_reader import (
    POSITIONS, CleavageMotifReader, _pattern_tokens, parse_motif,
)


STANDARD_RESIDUES = tuple("ACDEFGHIKLMNPQRSTVWY")
MAX_OPPORTUNITY_BONDS = 5_000_000


def motif_position_restrictions(pattern):
    """Map each 8-column position to its active bond-anchored constraint."""
    restrictions = {i: "unrestricted" for i in range(8)}
    if pattern is not None:
        left, right = parse_motif(pattern).split("|")
        left_tokens = _pattern_tokens(left)
        right_tokens = _pattern_tokens(right)
        for j, token in enumerate(left_tokens):
            restrictions[4 - len(left_tokens) + j] = (
                "any" if token == "X" else
                "excluded:" + token[1:] if token.startswith("!") else
                "fixed:" + token
            )
        for j, token in enumerate(right_tokens):
            restrictions[4 + j] = (
                "any" if token == "X" else
                "excluded:" + token[1:] if token.startswith("!") else
                "fixed:" + token
            )
    return restrictions


def _site_bond_constraints(pattern):
    """Precompile a motif into (relative-to-bond offset, token) checks."""
    if pattern is None:
        return ()
    left, right = parse_motif(pattern).split("|")
    lt, rt = _pattern_tokens(left), _pattern_tokens(right)
    return tuple(
        (j - len(lt), token) for j, token in enumerate(lt) if token != "X"
    ) + tuple((j, token) for j, token in enumerate(rt) if token != "X")


def _bond_matches_constraints(seq, bond, constraints):
    for offset, token in constraints:
        observed = seq[bond + offset]
        if token.startswith("!"):
            if observed == token[1:]:
                return False
        elif observed != token:
            return False
    return True


class CleavageOpportunityReader(CleavageMotifReader):
    def opportunity_comparison(self, catalog):
        """Compare exact site frequencies with composition-only opportunities.

        `catalog` comes from the Stage 3.5 reader and is never reconstructed
        from frontend counts or PSM joins. Only complete, unambiguous windows
        enter either side. A missing source-scoped reference is an error, not
        a reason to substitute an accession-matched protein from elsewhere.
        """
        if not isinstance(catalog, dict) or not all(
            key in catalog for key in ("records", "frequencies", "filters", "n_full_window_sites")
        ):
            raise ValueError("A complete Stage 3.5 motif catalog is required")
        pattern = parse_motif(catalog["filters"].get("motif"))
        restrictions = motif_position_restrictions(pattern)
        checks = _site_bond_constraints(pattern)
        full = [r for r in catalog["records"] if r["window_status"] == "full_window"]
        if len(full) != catalog["n_full_window_sites"]:
            raise ValueError("Stage 3.5 complete-window denominator mismatch")

        grouped = defaultdict(list)
        for row in full:
            grouped[(row["protein_id"], row["reference_source_id"])].append(row)

        observed_counts = {
            (f["position"], f["residue"]): f["site_count"]
            for f in catalog["frequencies"]
        }
        expected_counts = defaultdict(float)
        opportunities_by_protein = []
        total_all_bonds = 0
        total_conditional_bonds = 0
        total_examined = 0

        with self.connect() as con:
            for (protein_id, source_id), site_rows in sorted(grouped.items()):
                protein = con.execute(
                    "SELECT protein_id, source_id, accession, sequence "
                    "FROM protein WHERE protein_id = ? AND source_id = ?",
                    (protein_id, source_id),
                ).fetchone()
                if protein is None:
                    raise ValueError("Missing exact source-scoped protein reference")
                sequence = protein["sequence"]
                if (not isinstance(sequence, str) or not sequence.isascii()
                        or not sequence.isalpha()):
                    raise ValueError("Invalid protein sequence in complete-window group")
                sequence = sequence.upper()
                length = len(sequence)
                all_bonds = max(0, length - 7)
                total_examined += all_bonds
                if total_examined > MAX_OPPORTUNITY_BONDS:
                    raise ValueError(
                        f"More than {MAX_OPPORTUNITY_BONDS:,} background bonds: "
                        "narrow the protein or motif scope"
                    )
                # Recheck exact source sequence and coordinates, not just IDs.
                for row in site_rows:
                    b = row["bond0"]
                    if (type(b) is not int or not 4 <= b <= length - 4
                            or sequence[b - 4:b] != row["left_flank"]
                            or sequence[b:b + 4] != row["right_flank"]):
                        raise ValueError("Selected site disagrees with its source protein")

                per_position = [Counter() for _ in POSITIONS]
                conditional_bonds = 0
                # range(4, L - 3) covers inclusive b=4..L-4.
                for bond in range(4, length - 3):
                    if checks and not _bond_matches_constraints(sequence, bond, checks):
                        continue
                    conditional_bonds += 1
                    letters = sequence[bond - 4:bond + 4]
                    for i, aa in enumerate(letters):
                        per_position[i][aa] += 1
                if not conditional_bonds:
                    raise ValueError("Selected sites have no matching opportunities")
                if len(site_rows) > conditional_bonds:
                    raise ValueError("More distinct sites than motif-matched bonds in a protein")

                k = len(site_rows)
                weight = k / conditional_bonds
                for pos, counts in zip(POSITIONS, per_position):
                    for aa, n in counts.items():
                        expected_counts[(pos, aa)] += weight * n
                total_all_bonds += all_bonds
                total_conditional_bonds += conditional_bonds
                opportunities_by_protein.append({
                    "protein_id": protein_id,
                    "reference_source_id": source_id,
                    "accession": protein["accession"],
                    "sequence_length": length,
                    "observed_complete_sites": k,
                    "all_full_window_internal_bonds": all_bonds,
                    "motif_matched_background_bonds": conditional_bonds,
                    "protein_weight_per_background_bond": weight,
                })

        n = len(full)
        if n:
            for pos in POSITIONS:
                obs_sum = sum(v for (p, _), v in observed_counts.items() if p == pos)
                exp_sum = sum(v for (p, _), v in expected_counts.items() if p == pos)
                if obs_sum != n or not math.isclose(exp_sum, n, abs_tol=1e-7):
                    raise ValueError("Observed or opportunity position sum not conserved")

        alphabet = sorted(set(STANDARD_RESIDUES) | {
            aa for _, aa in observed_counts
        } | {aa for _, aa in expected_counts})
        comparison_rows = []
        for i, pos in enumerate(POSITIONS):
            for aa in alphabet:
                observed_n = observed_counts.get((pos, aa), 0)
                expected_n = expected_counts.get((pos, aa), 0.0)
                observed_f = observed_n / n if n else None
                expected_f = expected_n / n if n else None
                ratio = (
                    observed_f / expected_f
                    if n and expected_f > 0 else None
                )
                if not n:
                    ratio_status = "empty"
                elif expected_n == 0 and observed_n == 0:
                    ratio_status = "both_zero"
                elif expected_n == 0:
                    ratio_status = "no_reference_opportunity"
                elif observed_n == 0:
                    ratio_status = "not_observed"
                else:
                    ratio_status = "defined"
                comparison_rows.append({
                    "position": pos,
                    "residue": aa,
                    "motif_constraint": restrictions[i],
                    "observed_sites": observed_n,
                    "expected_sites_exact": expected_n,
                    "observed_fraction": observed_f,
                    "expected_fraction": expected_f,
                    "difference_percentage_points": (
                        100 * (observed_f - expected_f) if n else None
                    ),
                    "observed_to_expected_ratio": ratio,
                    "log2_observed_to_expected": (
                        math.log2(ratio) if ratio is not None and ratio > 0 else None
                    ),
                    "ratio_status": ratio_status,
                    "denominator_observed_complete_sites": n,
                })

        return {
            "filters": dict(catalog["filters"]),
            "background_type": "protein_matched_internal_bond_opportunities",
            "background_sampling": (
                "exact expectation conditional on contributing source-scoped protein "
                "and active motif; each protein weighted by observed complete sites"
            ),
            "data_type": "identification_only",
            "inferential_status": "descriptive_composition_only_no_pvalues",
            "n_observed_complete_sites": n,
            "n_selected_source_scoped_proteins": len(grouped),
            "n_all_internal_bond_opportunities": total_all_bonds,
            "n_motif_constrained_opportunities": total_conditional_bonds,
            "n_observed_partial_or_terminal_excluded": (
                catalog["n_partial_window_sites"]
                + catalog["n_terminal_boundary_sites"]
            ),
            "comparison_rows": comparison_rows,
            "opportunity_proteins": opportunities_by_protein,
            "selected_full_sites": full,
        }
