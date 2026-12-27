"""Stage 3.7 sequence-eligibility sensitivity background, read-only.

This is NOT empirical peptide detectability or a calibrated null hypothesis.
For each observed full-window semi_N / semi_C site, ask whether at least
one candidate peptide of a selected length, missed-cleavage limit and rule
can connect that non-enzymatic boundary to a predicted tryptic terminus.
Reference opportunities are all *equally eligible* internal bonds in the
same exact source-scoped protein, conditional on the active motif. A
sensitivity option additionally matches distance to a canonical tryptic
boundary within the same protein. Only eligible observed sites enter the
new comparison; excluded observations are reported, never silently erased.
"""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, asdict
import math

from .stage35_reader import POSITIONS, parse_motif
from .stage36_reader import (
    CleavageOpportunityReader, MAX_OPPORTUNITY_BONDS, STANDARD_RESIDUES,
    _site_bond_constraints, _bond_matches_constraints,
    motif_position_restrictions,
)

CANONICAL = frozenset(STANDARD_RESIDUES)


@dataclass(frozen=True)
class ProtocolSettings:
    min_length: int = 7
    max_length: int = 30
    max_missed_cleavages: int = 2
    allow_preproline: bool = False
    require_nontryptic_boundary: bool = True
    match_tryptic_proximity: bool = True
    allow_initiator_m_clip: bool = False

    def __post_init__(self):
        for key in ("min_length", "max_length", "max_missed_cleavages"):
            if type(getattr(self, key)) is not int:
                raise ValueError(f"{key} must be an integer")
        if not (4 <= self.min_length <= self.max_length <= 60):
            raise ValueError("Require 4 <= min_length <= max_length <= 60")
        if not 0 <= self.max_missed_cleavages <= 5:
            raise ValueError("Missed cleavages must be between 0 and 5")
        for key in ("allow_preproline", "require_nontryptic_boundary", "match_tryptic_proximity", "allow_initiator_m_clip"):
            if type(getattr(self, key)) is not bool:
                raise ValueError(f"{key} must be true or false")


def tryptic_bonds(sequence, *, allow_preproline=False):
    """0-based bond positions after K/R, excluding protein boundaries."""
    if not isinstance(sequence, str) or not sequence.isascii() or not sequence.isalpha():
        raise ValueError("A protein sequence of ASCII letters is required")
    seq = sequence.upper()
    return tuple(i for i in range(1, len(seq))
                 if seq[i - 1] in "KR" and (allow_preproline or seq[i] != "P"))


def _unknown_prefix(seq):
    prefix = [0]
    for c in seq:
        prefix.append(prefix[-1] + (c not in CANONICAL))
    return prefix


def nearest_tryptic_stratum(bond, cuts):
    if not cuts:
        return "no_kr_cut"
    i = bisect_left(cuts, bond)
    distance = min((abs(cuts[k] - bond) for k in (i - 1, i) if 0 <= k < len(cuts)), default=10**12)
    if distance == 0:
        return "0"
    if distance == 1:
        return "1"
    if distance <= 3:
        return "2-3"
    return "4+"


def theoretical_partner(seq, bond, cuts, settings, orientation, noncanonical_prefix=None):
    """Return candidate partner metadata or an explicit exclusion reason.

    Partner boundaries are predicted trypsin cuts or a protein terminus.
    One eligible bond counts once, regardless of its number of partners.
    """
    if orientation not in ("semi_N", "semi_C"):
        raise ValueError("Only semi_N or semi_C have defined peptide orientation")
    length = len(seq)
    if not 4 <= bond <= length - 4:
        return {"eligible": False, "reason": "incomplete_P4_window"}
    if settings.require_nontryptic_boundary and bond in cuts:
        return {"eligible": False, "reason": "predicted_tryptic_boundary"}
    if noncanonical_prefix is None:
        noncanonical_prefix = _unknown_prefix(seq)
    if noncanonical_prefix[bond + 4] - noncanonical_prefix[bond - 4]:
        return {"eligible": False, "reason": "noncanonical_window"}
    partners = []
    ends = (*cuts, length) if orientation == "semi_N" else (0, *cuts)
    if orientation == "semi_C" and settings.allow_initiator_m_clip and seq.startswith("M"):
        # Initiator excision supplies an optional N-terminal anchor only; not a K/R cut, missed cleavage or proximity stratum.
        ends = tuple(sorted(set(ends) | {1}))
    if orientation == "semi_N":
        # Any downstream predicted tryptic bond or native C terminus.
        lo = bisect_left(ends, bond + settings.min_length)
        hi = bisect_right(ends, bond + settings.max_length)
        for partner in ends[lo:hi]:
            peptide_length = partner - bond
            if peptide_length > settings.max_length:
                break
            missed = bisect_left(cuts, partner) - bisect_right(cuts, bond)
            if missed > settings.max_missed_cleavages:
                continue
            if noncanonical_prefix[partner] != noncanonical_prefix[bond]:
                continue
            partners.append((peptide_length, missed))
    else:
        # Any upstream predicted tryptic bond or native N terminus.
        hi = bisect_right(ends, bond - settings.min_length)
        lo = bisect_left(ends, bond - settings.max_length)
        for partner in reversed(ends[lo:hi]):
            peptide_length = bond - partner
            if peptide_length > settings.max_length:
                break
            missed = bisect_left(cuts, bond) - bisect_right(cuts, partner)
            if missed > settings.max_missed_cleavages:
                continue
            if noncanonical_prefix[bond] != noncanonical_prefix[partner]:
                continue
            partners.append((peptide_length, missed))
    if not partners:
        return {"eligible": False, "reason": "no_length_missed_partner"}
    return {
        "eligible": True, "reason": "sequence_eligible",
        "n_feasible_tryptic_partners": len(partners),
        "shortest_feasible_length": min(x[0] for x in partners),
        "minimum_missed_cleavages": min(x[1] for x in partners),
    }


class CleavageProtocolReader(CleavageOpportunityReader):
    def protocol_comparison(self, catalog, settings=None):
        settings = settings or ProtocolSettings()
        if not isinstance(settings, ProtocolSettings):
            raise ValueError("ProtocolSettings required")
        if not isinstance(catalog, dict) or not all(k in catalog for k in (
            "records", "filters", "n_full_window_sites", "n_partial_window_sites",
            "n_terminal_boundary_sites",
        )):
            raise ValueError("Complete motif catalog required")
        orientation = catalog["filters"].get("event_class")
        if orientation not in ("semi_N", "semi_C"):
            raise ValueError("Select exactly semi_N or semi_C for protocol comparison")
        pattern = parse_motif(catalog["filters"].get("motif"))
        checks = _site_bond_constraints(pattern)
        restrictions = motif_position_restrictions(pattern)
        selected = [r for r in catalog["records"] if r["window_status"] == "full_window"]
        if len(selected) != catalog["n_full_window_sites"]:
            raise ValueError("Stage 3.5 full-window denominator mismatch")
        distinct_ids = {r["site_id"] for r in selected}
        if len(distinct_ids) != len(selected):
            raise ValueError("Repeated physical site in motif catalog")
        grouped = defaultdict(list)
        for r in selected:
            grouped[(r["protein_id"], r["reference_source_id"])].append(r)

        by_stratum_counts = defaultdict(lambda: [Counter() for _ in POSITIONS])
        obs_by_stratum = defaultdict(lambda: [Counter() for _ in POSITIONS])
        obs_strata_sizes = Counter()
        opportunities_strata_sizes = Counter()
        annotated_sites = []
        protein_details = []
        excluded_reasons = Counter()
        total_probed = 0
        total_eligible_bonds = 0
        total_eligible_obs = 0
        effective_contributing_proteins = 0
        all_feasible_bonds_per_group = {}

        with self.connect() as con:
            for (pid, sid), rows in sorted(grouped.items()):
                protein = con.execute(
                    "SELECT protein_id, source_id, accession, sequence "
                    "FROM protein WHERE protein_id=? AND source_id=?", (pid, sid)
                ).fetchone()
                if protein is None:
                    raise ValueError("Missing exact source-scoped protein reference")
                sequence = protein["sequence"]
                if not isinstance(sequence, str) or not sequence.isascii() or not sequence.isalpha():
                    raise ValueError("Invalid source-scoped protein sequence")
                seq = sequence.upper()
                length = len(seq)
                total_probed += max(0, length - 7)
                if total_probed > MAX_OPPORTUNITY_BONDS:
                    raise ValueError("Too many full-window bonds; narrow filters")
                for r in rows:
                    b = r["bond0"]
                    if (type(b) is not int or not 4 <= b <= length - 4
                            or seq[b-4:b] != r["left_flank"]
                            or seq[b:b+4] != r["right_flank"]):
                        raise ValueError("Selected site differs from exact source protein")
                cuts = tryptic_bonds(seq, allow_preproline=settings.allow_preproline)
                cuts_set = set(cuts)
                unknown = _unknown_prefix(seq)
                # Fast precheck of the common exclusion, avoiding partner enumeration.
                def classify(bond):
                    if settings.require_nontryptic_boundary and bond in cuts_set:
                        return {"eligible": False, "reason": "predicted_tryptic_boundary"}
                    return theoretical_partner(seq, bond, cuts, settings, orientation, unknown)

                candidates = defaultdict(list)
                for b in range(4, length - 3):
                    if checks and not _bond_matches_constraints(seq, b, checks):
                        continue
                    partner = classify(b)
                    if partner["eligible"]:
                        stratum = (nearest_tryptic_stratum(b, cuts)
                                   if settings.match_tryptic_proximity else "all")
                        candidates[stratum].append(b)
                all_feasible_bonds_per_group[(pid, sid)] = sum(map(len, candidates.values()))
                total_eligible_bonds += all_feasible_bonds_per_group[(pid, sid)]

                retained_per_stratum = defaultdict(list)
                for r in rows:
                    b = r["bond0"]
                    partner = classify(b)
                    augmented = dict(r)
                    augmented.update({
                        "sequence_eligibility": partner["reason"],
                        "eligible_for_protocol_reference": partner["eligible"],
                        "nearest_tryptic_stratum": nearest_tryptic_stratum(b, cuts),
                    })
                    for key in ("n_feasible_tryptic_partners", "shortest_feasible_length", "minimum_missed_cleavages"):
                        augmented[key] = partner.get(key)
                    annotated_sites.append(augmented)
                    if partner["eligible"]:
                        bin_id = (augmented["nearest_tryptic_stratum"]
                                  if settings.match_tryptic_proximity else "all")
                        retained_per_stratum[bin_id].append(augmented)
                    else:
                        excluded_reasons[partner["reason"]] += 1
                p_eligible_observed = sum(map(len, retained_per_stratum.values()))
                total_eligible_obs += p_eligible_observed
                if p_eligible_observed:
                    effective_contributing_proteins += 1

                for stratum, eligible_rows in retained_per_stratum.items():
                    candidate_bonds = candidates[stratum]
                    if not candidate_bonds:
                        raise ValueError("Eligible observation absent from its opportunity stratum")
                    if len(eligible_rows) > len(candidate_bonds):
                        raise ValueError("Observed site count exceeds candidate opportunity count")
                    scope = (pid, sid, stratum)
                    k = len(eligible_rows)
                    obs_strata_sizes[scope] = k
                    opportunities_strata_sizes[scope] = len(candidate_bonds)
                    for r in eligible_rows:
                        for i, residue in enumerate(r["left_flank"] + r["right_flank"]):
                            obs_by_stratum[scope][i][residue] += 1
                    for bond in candidate_bonds:
                        for i, aa in enumerate(seq[bond - 4:bond + 4]):
                            by_stratum_counts[scope][i][aa] += 1

                protein_details.append({
                    "protein_id": pid,
                    "reference_source_id": sid,
                    "accession": protein["accession"],
                    "protein_sequence_length": length,
                    "selected_complete_window_sites": len(rows),
                    "sequence_eligible_observed_sites": p_eligible_observed,
                    "sequence_ineligible_observed_sites": len(rows) - p_eligible_observed,
                    "motif_eligible_internal_bonds": sum(map(len, candidates.values())),
                    "represented_proximity_strata": len(retained_per_stratum),
                })

        observed_counts = defaultdict(int)
        expected_counts = defaultdict(float)
        for scope, k in obs_strata_sizes.items():
            opportunities = opportunities_strata_sizes[scope]
            for i, pos in enumerate(POSITIONS):
                for aa, count in obs_by_stratum[scope][i].items():
                    observed_counts[(pos, aa)] += count
                for aa, count in by_stratum_counts[scope][i].items():
                    expected_counts[(pos, aa)] += (k / opportunities) * count

        n = total_eligible_obs
        for pos in POSITIONS:
            if sum(v for (p, _), v in observed_counts.items() if p == pos) != n:
                raise ValueError("Observed position denominator not conserved")
            if not math.isclose(sum(v for (p, _), v in expected_counts.items() if p == pos),
                                n, abs_tol=1e-7):
                raise ValueError("Expected position denominator not conserved")
        letters = sorted(CANONICAL | {aa for _, aa in observed_counts} | {aa for _, aa in expected_counts})
        comparison = []
        for i, pos in enumerate(POSITIONS):
            for aa in letters:
                observed_n = observed_counts[(pos, aa)]
                expected_n = expected_counts[(pos, aa)]
                observed_f = observed_n / n if n else None
                expected_f = expected_n / n if n else None
                ratio = observed_f / expected_f if n and expected_f else None
                if not n:
                    ratio_status = "empty"
                elif not expected_n and not observed_n:
                    ratio_status = "both_zero"
                elif not expected_n:
                    ratio_status = "no_reference_opportunity"
                elif not observed_n:
                    ratio_status = "not_observed"
                else:
                    ratio_status = "defined"
                comparison.append({
                    "position": pos, "residue": aa,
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
            "protocol_settings": asdict(settings),
            "background_type": "semi_tryptic_sequence_eligible_trypsin_opportunities",
            "background_sampling": (
                "exact per-source-protein expected composition among bonds admitting "
                "at least one predicted tryptic partner; conditional on active "
                "motif, sequence eligibility, and optionally nearest tryptic distance"
            ),
            "data_type": "identification_only",
            "inferential_status": "descriptive_sequence_eligibility_sensitivity_no_pvalues",
            "n_observed_complete_sites_before_eligibility": len(selected),
            "n_observed_complete_sites": n,
            "n_observed_excluded_by_protocol": len(selected) - n,
            "excluded_reasons": dict(sorted(excluded_reasons.items())),
            "n_selected_source_scoped_proteins": effective_contributing_proteins,
            "n_source_scoped_proteins_before_eligibility": len(grouped),
            "n_all_internal_bond_opportunities": total_probed,
            "n_motif_constrained_opportunities": total_eligible_bonds,
            "n_effective_matched_opportunities": sum(opportunities_strata_sizes.values()),
            "n_observed_partial_or_terminal_excluded": (
                catalog["n_partial_window_sites"] + catalog["n_terminal_boundary_sites"]
            ),
            "comparison_rows": comparison,
            "opportunity_proteins": protein_details,
            "selected_full_sites": [r for r in annotated_sites if r["eligible_for_protocol_reference"]],
            "excluded_full_sites": [r for r in annotated_sites if not r["eligible_for_protocol_reference"]],
            "n_proximity_strata": len(obs_strata_sizes),
            "unvalidated_assumptions": (
                "In silico K/R digestion with optional K/R|P sensitivity and initiator-M N-terminal anchor; possible "
                "peptide length and missed-cleavage constraints are not an MS response "
                "model. No inferred protease activity, p-values, or FDR."
            ),
        }
