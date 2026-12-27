"""Stage 3.7 read-only protocol sensitivity preflight on the verified source DB."""

import argparse
import json
import math
from time import perf_counter
from xml.etree import ElementTree

from native_reader import sha256
from stage35_reader import POSITIONS
from stage37_reader import ProtocolSettings
from stage37_presentation import protocol_heatmap_svg
from stage37_viewmodel import CleavageProtocolViewModel


def validate_protocol_comparison(c):
    n_before = c["n_observed_complete_sites_before_eligibility"]
    n = c["n_observed_complete_sites"]
    excluded = c["n_observed_excluded_by_protocol"]
    if n + excluded != n_before:
        raise ValueError("Eligible/excluded observed sites do not partition input")
    if len(c["selected_full_sites"]) != n or len(c["excluded_full_sites"]) != excluded:
        raise ValueError("Eligible/excluded site lists do not match denominators")
    if sum(c["excluded_reasons"].values()) != excluded:
        raise ValueError("Observed exclusion reasons do not match count")
    if len({r["site_id"] for r in c["selected_full_sites"] + c["excluded_full_sites"]}) != n_before:
        raise ValueError("Physical sites are not unique")
    if n != sum(x["sequence_eligible_observed_sites"] for x in c["opportunity_proteins"]):
        raise ValueError("Protein-level observed count not conserved")
    if c["n_motif_constrained_opportunities"] != sum(x["motif_eligible_internal_bonds"] for x in c["opportunity_proteins"]):
        raise ValueError("Opportunity totals not conserved")
    if c["n_effective_matched_opportunities"] > c["n_motif_constrained_opportunities"]:
        raise ValueError("Effective strata exceed available bonds")
    if c["n_selected_source_scoped_proteins"] != sum(x["sequence_eligible_observed_sites"] > 0 for x in c["opportunity_proteins"]):
        raise ValueError("Contributing-protein count mismatch")
    if c["n_source_scoped_proteins_before_eligibility"] != len(c["opportunity_proteins"]):
        raise ValueError("Pre-filter protein denominator mismatch")
    if len(c["comparison_rows"]) != 8 * 20:
        raise ValueError("Expected 8 positions x 20 canonical residues")
    for pos in POSITIONS:
        rows = [r for r in c["comparison_rows"] if r["position"] == pos]
        if sum(r["observed_sites"] for r in rows) != n:
            raise ValueError("Observed residue frequency denominator not conserved")
        if not math.isclose(sum(r["expected_sites_exact"] for r in rows), n, abs_tol=1e-7):
            raise ValueError("Expected residue frequency denominator not conserved")
    if any("p_value" in r or "q_value" in r or "protease_activity" in r for r in c["comparison_rows"]):
        raise ValueError("Unsupported inferential result found")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    start = perf_counter()
    model = CleavageProtocolViewModel(args.db, args.sha256, args.revision)
    observed_classes = {r["end_class"] for r in model.event_class_totals()}
    result = {}
    for cls in ("semi_N", "semi_C"):
        if cls not in observed_classes:
            continue
        catalog = model.motif_catalog(event_class=cls)
        comp = model.protocol_comparison(catalog, ProtocolSettings())
        validate_protocol_comparison(comp)
        picture = protocol_heatmap_svg(comp)
        if picture:
            ElementTree.fromstring(picture)
        archive = model.export_protocol_zip(comp)
        if not archive.startswith(b"PK"):
            raise ValueError("Invalid protocol ZIP")
        result[cls] = {
            "full_window_sites": comp["n_observed_complete_sites_before_eligibility"],
            "sequence_eligible_sites": comp["n_observed_complete_sites"],
            "excluded_sites": comp["n_observed_excluded_by_protocol"],
            "excluded_reasons": comp["excluded_reasons"],
            "source_scoped_proteins": comp["n_selected_source_scoped_proteins"],
            "motif_eligible_internal_bonds": comp["n_motif_constrained_opportunities"],
            "matched_reference_bonds": comp["n_effective_matched_opportunities"],
            "heatmap_svg_validated": picture is not None,
        }
    if "semi_N" in observed_classes:
        # Fixed-position constraints must operate on both observed and
        # eligible background. A zero difference is expected at P1=F.
        catalog = model.motif_catalog(event_class="semi_N", motif="F|X")
        comp = model.protocol_comparison(catalog, ProtocolSettings())
        validate_protocol_comparison(comp)
        if comp["n_observed_complete_sites"]:
            row = next(r for r in comp["comparison_rows"]
                       if (r["position"], r["residue"]) == ("P1", "F"))
            if not (math.isclose(row["observed_fraction"], 1.0) and
                    math.isclose(row["expected_fraction"], 1.0)):
                raise ValueError("Motif conditioning lost at P1")
        result["F_X_eligible_sites"] = comp["n_observed_complete_sites"]
    unchanged = sha256(args.db) == args.sha256
    if not unchanged:
        raise RuntimeError("Source native SQLite mutated")
    print(json.dumps({
        "stage": "3.7_dev_preflight",
        "data_type": "identification_only",
        "inferential_status": "descriptive_sensitivity_no_pvalues",
        "source_sha256_unchanged": unchanged,
        "scientific_revision": model.revision,
        "settings": ProtocolSettings().__dict__,
        "by_class": result,
        "duration_seconds": round(perf_counter() - start, 3),
    }, ensure_ascii=False, indent=2))
    print("STAGE 3.7 READ-ONLY PROTOCOL PREFLIGHT: PASS")


if __name__ == "__main__":
    main()
