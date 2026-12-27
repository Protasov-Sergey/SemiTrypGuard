"""Stage 3.8: descriptive motif discovery against the frozen Stage 3.7 model.

The discovery denominator is intentionally UNRESTRICTED by the inspected
motif. Otherwise comparing F|S to an F|S-conditioned reference would be
tautological. All reported expected counts are exact, fractional
protein-and-proximity-stratum weighted sequence opportunities, not PSMs,
MS-observability estimates, p-values, or inferred protease activities.
"""

from collections import Counter, defaultdict
from dataclasses import asdict
import math

from .stage35_reader import POSITIONS, motif_matches, parse_motif
from .stage36_reader import MAX_OPPORTUNITY_BONDS, STANDARD_RESIDUES
from .stage37_reader import (
    CleavageProtocolReader, ProtocolSettings, _unknown_prefix,
    nearest_tryptic_stratum, theoretical_partner, tryptic_bonds,
)


class MotifExplorerReader(CleavageProtocolReader):
    def explore(self, catalog, settings=None, query_motif=None, baseline=None):
        if not isinstance(catalog, dict) or not isinstance(catalog.get("filters"), dict):
            raise ValueError("Complete Stage 3.5 motif catalog required")
        if catalog["filters"].get("motif") is not None:
            raise ValueError("Motif discovery requires an unrestricted baseline catalog")
        query = parse_motif(query_motif)
        settings = settings or ProtocolSettings()
        if not isinstance(settings, ProtocolSettings):
            raise ValueError("ProtocolSettings required")

        if baseline is None:
            baseline = self.protocol_comparison(catalog, settings)
        elif (
            not isinstance(baseline, dict)
            or baseline.get("filters") != catalog["filters"]
            or baseline.get("protocol_settings") != asdict(settings)
            or not isinstance(baseline.get("selected_full_sites"), list)
        ):
            raise ValueError("Cached baseline filters/settings do not match motif request")
        eligible_rows = baseline["selected_full_sites"]
        n = baseline["n_observed_complete_sites"]
        oriented_class = baseline["filters"]["event_class"]
        selected_by_protein = defaultdict(list)
        for row in eligible_rows:
            selected_by_protein[(row["protein_id"], row["reference_source_id"])].append(row)
        all_groups = {
            (row["protein_id"], row["reference_source_id"])
            for row in catalog["records"] if row["window_status"] == "full_window"
        }
        observed_pairs = Counter()
        expected_pairs = defaultdict(float)
        observed_profile = [Counter() for _ in POSITIONS]
        expected_profile = [defaultdict(float) for _ in POSITIONS]
        motif_site_rows = []
        expected_motif_count = 0.0
        raw_motif_bonds_in_matched_strata = 0
        total_bonds = 0
        matched_bonds = 0
        scanned = 0

        with self.connect() as con:
            for pid, sid in sorted(all_groups):
                protein = con.execute(
                    "SELECT sequence FROM protein WHERE protein_id=? AND source_id=?",
                    (pid, sid),
                ).fetchone()
                if protein is None or not isinstance(protein["sequence"], str):
                    raise ValueError("Exact source-scoped sequence is unavailable")
                seq = protein["sequence"].upper()
                cuts = tryptic_bonds(seq, allow_preproline=settings.allow_preproline)
                unknown = _unknown_prefix(seq)
                observed_strata = defaultdict(list)
                for row in selected_by_protein[(pid, sid)]:
                    stratum = (row["nearest_tryptic_stratum"]
                               if settings.match_tryptic_proximity else "all")
                    observed_strata[stratum].append(row)
                candidate_strata = defaultdict(list)
                scanned += max(0, len(seq) - 7)
                if scanned > MAX_OPPORTUNITY_BONDS:
                    raise ValueError("Too many internal bonds; narrow protein/class filters")
                for bond in range(4, len(seq) - 3):
                    if not theoretical_partner(seq, bond, cuts, settings,
                                               oriented_class, unknown)["eligible"]:
                        continue
                    stratum = (nearest_tryptic_stratum(bond, cuts)
                               if settings.match_tryptic_proximity else "all")
                    candidate_strata[stratum].append((bond, seq[bond - 4:bond + 4]))
                total_bonds += sum(len(values) for values in candidate_strata.values())

                for stratum, rows in observed_strata.items():
                    candidates = candidate_strata[stratum]
                    if not candidates or len(rows) > len(candidates):
                        raise ValueError("Observed stratum has no matching reference")
                    matched_bonds += len(candidates)
                    weight = len(rows) / len(candidates)
                    for row in rows:
                        pair = (row["left_flank"][-1], row["right_flank"][0])
                        observed_pairs[pair] += 1
                        if motif_matches(row["left_flank"] + row["right_flank"], 4, query):
                            motif_site_rows.append(row)
                            for index, residue in enumerate(row["left_flank"] + row["right_flank"]):
                                observed_profile[index][residue] += 1
                    for bond, window in candidates:
                        expected_pairs[(window[3], window[4])] += weight
                        if motif_matches(seq, bond, query):
                            expected_motif_count += weight
                            raw_motif_bonds_in_matched_strata += 1
                            for index, residue in enumerate(window):
                                expected_profile[index][residue] += weight

        if total_bonds != baseline["n_motif_constrained_opportunities"]:
            raise ValueError("Unrestricted protocol reference bond count drifted")
        if matched_bonds != baseline["n_effective_matched_opportunities"]:
            raise ValueError("Protocol proximity/reference strata drifted")
        if sum(observed_pairs.values()) != n:
            raise ValueError("Observed pair counts do not sum to eligible physical sites")
        if not math.isclose(sum(expected_pairs.values()), n, rel_tol=0, abs_tol=1e-7):
            raise ValueError("Expected pair counts do not conserve denominator")
        if not math.isclose(sum(expected_profile[0].values()), expected_motif_count,
                            rel_tol=0, abs_tol=1e-7):
            raise ValueError("Query-conditioned reference logo denominator drifted")
        if not all(sum(bucket.values()) == len(motif_site_rows) for bucket in observed_profile):
            raise ValueError("Query-conditioned observed logo denominator drifted")
        if not all(math.isclose(sum(bucket.values()), expected_motif_count,
                                rel_tol=0, abs_tol=1e-7) for bucket in expected_profile):
            raise ValueError("Query-conditioned reference logo position drifted")

        pair_rows = []
        for left in STANDARD_RESIDUES:
            for right in STANDARD_RESIDUES:
                obs = observed_pairs[(left, right)]
                exp = expected_pairs[(left, right)]
                obs_fraction = obs / n if n else None
                exp_fraction = exp / n if n else None
                pair_rows.append({
                    "motif": f"{left}|{right}",
                    "P1": left, "P1_prime": right,
                    "observed_sites": obs,
                    "expected_sites_exact": exp,
                    "observed_fraction": obs_fraction,
                    "expected_fraction": exp_fraction,
                    "difference_percentage_points": (
                        100 * (obs - exp) / n if n else None
                    ),
                    "observed_to_expected_ratio": obs / exp if exp else None,
                    "ratio_status": (
                        "empty" if not n else
                        "both_zero" if not obs and not exp else
                        "no_reference_opportunity" if not exp else
                        "not_observed" if not obs else "defined"
                    ),
                    "denominator_eligible_observed_sites": n,
                })
        def profile_rows(buckets, denominator, is_observed):
            return [
                {
                    "position": position, "residue": residue,
                    "site_count" if is_observed else "expected_sites_exact": bucket[residue],
                    "fraction": bucket[residue] / denominator if denominator else None,
                    "denominator": denominator,
                }
                for position, bucket in zip(POSITIONS, buckets)
                for residue in STANDARD_RESIDUES
            ]

        motif_obs = len(motif_site_rows)
        return {
            "stage": "3.8_dev_motif_explorer",
            "filters": dict(baseline["filters"]),
            "inspected_motif": query,
            "protocol_settings": dict(baseline["protocol_settings"]),
            "background_type": baseline["background_type"],
            "discovery_baseline": "unrestricted_motif_same_protein_and_proximity_strata",
            "inferential_status": "descriptive_motif_composition_only_no_pvalues",
            "n_eligible_observed_sites": n,
            "n_excluded_observed_sites": baseline["n_observed_excluded_by_protocol"],
            "n_full_window_sites_before_eligibility": baseline[
                "n_observed_complete_sites_before_eligibility"],
            "n_source_scoped_proteins": baseline["n_selected_source_scoped_proteins"],
            "n_reference_bonds": matched_bonds,
            "n_unstratified_reference_bonds": total_bonds,
            "n_query_observed_sites": motif_obs,
            "n_query_reference_bonds": raw_motif_bonds_in_matched_strata,
            "expected_query_sites_exact": expected_motif_count,
            "observed_query_fraction": motif_obs / n if n else None,
            "expected_query_fraction": expected_motif_count / n if n else None,
            "query_difference_percentage_points": (
                100 * (motif_obs - expected_motif_count) / n if n else None
            ),
            "query_observed_to_expected_ratio": (
                motif_obs / expected_motif_count if expected_motif_count else None
            ),
            "pair_rows": pair_rows,
            "observed_profile": profile_rows(observed_profile, motif_obs, True),
            "reference_profile": profile_rows(expected_profile, expected_motif_count, False),
            "matching_sites": motif_site_rows,
            "position_rows": baseline["comparison_rows"],
            "excluded_sites": baseline["excluded_full_sites"],
            "protein_opportunities": baseline["opportunity_proteins"],
            "unvalidated_assumptions": baseline["unvalidated_assumptions"],
        }
