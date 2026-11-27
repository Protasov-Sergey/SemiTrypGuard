"""Stage 3.6 read-only real SQLite preflight for opportunity composition."""

import argparse
import json
import math
from time import perf_counter
from xml.etree import ElementTree

from native_reader import sha256
from stage35_reader import POSITIONS
from stage36_presentation import composition_heatmap_svg
from stage36_viewmodel import CleavageBackgroundViewModel


def validate_comparison(comp):
    n = comp["n_observed_complete_sites"]
    if n != sum(row["observed_complete_sites"]
                for row in comp["opportunity_proteins"]):
        raise RuntimeError("Site count is not conserved across proteins")
    if comp["n_selected_source_scoped_proteins"] != len(comp["opportunity_proteins"]):
        raise RuntimeError("Source-scoped protein count mismatch")
    if comp["n_motif_constrained_opportunities"] != sum(
        row["motif_matched_background_bonds"] for row in comp["opportunity_proteins"]
    ):
        raise RuntimeError("Background opportunity count mismatch")
    for pos in POSITIONS:
        rows = [r for r in comp["comparison_rows"] if r["position"] == pos]
        if sum(r["observed_sites"] for r in rows) != n:
            raise RuntimeError("Observed position denominator not conserved")
        if not math.isclose(
            sum(r["expected_sites_exact"] for r in rows), n, abs_tol=1e-7,
        ):
            raise RuntimeError("Expected position denominator not conserved")
    if any(row["log2_observed_to_expected"] is not None
           and not math.isfinite(row["log2_observed_to_expected"])
           for row in comp["comparison_rows"]):
        raise RuntimeError("Nonfinite effect")
    if any("p_value" in row or "q_value" in row for row in comp["comparison_rows"]):
        raise RuntimeError("An unsupported significance field was added")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()

    begin = perf_counter()
    model = CleavageBackgroundViewModel(args.db, args.sha256, args.revision)
    classes = {row["end_class"] for row in model.event_class_totals()}
    selected_class = "semi_N" if "semi_N" in classes else next(iter(sorted(classes)), None)
    catalog = model.motif_catalog(event_class=selected_class)
    full = model.opportunity_comparison(catalog)
    validate_comparison(full)
    if full["n_observed_complete_sites"] != catalog["n_full_window_sites"]:
        raise RuntimeError("Stage 3.5/3.6 denominator disagreement")

    # A fixed motif is conditioned on both sides: it must not create an
    # artificial enrichment at the positions explicitly selected by the user.
    constrained_catalog = model.motif_catalog(event_class=selected_class, motif="F|X")
    conditioned = model.opportunity_comparison(constrained_catalog)
    validate_comparison(conditioned)
    if conditioned["n_observed_complete_sites"]:
        fixed = next(r for r in conditioned["comparison_rows"]
                     if r["position"] == "P1" and r["residue"] == "F")
        if not (math.isclose(fixed["observed_fraction"], 1.0)
                and math.isclose(fixed["expected_fraction"], 1.0)):
            raise RuntimeError("Motif fixed-position conditioning is broken")

    svg = composition_heatmap_svg(full)
    if svg is not None:
        ElementTree.fromstring(svg)
        if b"percentage points" not in svg or "P1′".encode() not in svg:
            raise RuntimeError("Comparison SVG is missing axis labels")
    exported = model.export_opportunity_zip(full)
    if not exported.startswith(b"PK"):
        raise RuntimeError("ZIP export missing")

    unchanged = sha256(args.db) == args.sha256
    if not unchanged:
        raise RuntimeError("Native SQLite changed during opportunity preflight")
    report = {
        "stage": "3.6_dev_preflight",
        "data_type": "identification_only",
        "inferential_status": "descriptive_composition_only_no_pvalues",
        "source_sha256_unchanged": unchanged,
        "scientific_revision": model.revision,
        "recorded_class": selected_class,
        "observed_complete_window_sites": full["n_observed_complete_sites"],
        "source_scoped_contributing_proteins": full["n_selected_source_scoped_proteins"],
        "all_internal_bond_opportunities": full["n_all_internal_bond_opportunities"],
        "motif_conditional_opportunities": full["n_motif_constrained_opportunities"],
        "partial_or_terminal_sites_excluded": full[
            "n_observed_partial_or_terminal_excluded"
        ],
        "position_columns_checked": len(POSITIONS),
        "motif_conditioning_checked": True,
        "responsive_svg_parsed": svg is not None,
        "duration_seconds": round(perf_counter() - begin, 3),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("STAGE 3.6 READ-ONLY OPPORTUNITY PREFLIGHT: PASS")


if __name__ == "__main__":
    main()
