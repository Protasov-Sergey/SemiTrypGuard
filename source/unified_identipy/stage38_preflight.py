"""Stage 3.8 read-only joint-motif preflight against an immutable SQLite."""

import argparse
import io
import json
import math
from time import perf_counter
from xml.etree import ElementTree
import zipfile

from .native_reader import sha256
from .stage35_reader import POSITIONS
from .stage36_reader import STANDARD_RESIDUES
from .stage37_reader import ProtocolSettings
from .stage38_presentation import pair_difference_svg, profile_logo_svg
from .stage38_viewmodel import MotifExplorerViewModel


def validate_motif_exploration(result):
    n = result["n_eligible_observed_sites"]
    if result["filters"]["motif"] is not None:
        raise ValueError("Motif discovery must retain unrestricted denominator")
    if result["n_query_observed_sites"] != len(result["matching_sites"]):
        raise ValueError("Inspected motif count does not match full site list")
    if len({s["site_id"] for s in result["matching_sites"]}) != result["n_query_observed_sites"]:
        raise ValueError("Motif site IDs not unique")
    if len(result["pair_rows"]) != len(STANDARD_RESIDUES) ** 2:
        raise ValueError("Pair grid must contain all 400 combinations")
    if set(r["motif"] for r in result["pair_rows"]) != {
        f"{a}|{b}" for a in STANDARD_RESIDUES for b in STANDARD_RESIDUES
    }:
        raise ValueError("Missing or duplicate joint P1|P1′ pair")
    if sum(r["observed_sites"] for r in result["pair_rows"]) != n:
        raise ValueError("Observed physical-site denominator not conserved")
    if not math.isclose(sum(r["expected_sites_exact"] for r in result["pair_rows"]),
                        n, rel_tol=0, abs_tol=1e-7):
        raise ValueError("Matched reference expected denominator not conserved")
    for side, position in (("P1", "P1"), ("P1_prime", "P1'")):
        for aa in STANDARD_RESIDUES:
            p = next(x for x in result["position_rows"]
                     if x["position"] == position and x["residue"] == aa)
            rows = [r for r in result["pair_rows"] if r[side] == aa]
            if sum(r["observed_sites"] for r in rows) != p["observed_sites"]:
                raise ValueError(f"Joint pair observation/marginal drift at {position} {aa}")
            if not math.isclose(sum(r["expected_sites_exact"] for r in rows),
                                p["expected_sites_exact"], rel_tol=0, abs_tol=1e-7):
                raise ValueError(f"Joint pair expectation/marginal drift at {position} {aa}")
    for rows, denominator, observed in (
        (result["observed_profile"], result["n_query_observed_sites"], True),
        (result["reference_profile"], result["expected_query_sites_exact"], False),
    ):
        if len(rows) != len(POSITIONS) * len(STANDARD_RESIDUES):
            raise ValueError("A motif logo must include all eight positions and 20 residues")
        key = "site_count" if observed else "expected_sites_exact"
        for position in POSITIONS:
            current = [r for r in rows if r["position"] == position]
            if not math.isclose(sum(r[key] for r in current), denominator,
                                rel_tol=0, abs_tol=1e-7):
                raise ValueError("Profile position total not conserved")
    if any("p_value" in r or "q_value" in r for r in result["pair_rows"]):
        raise ValueError("Uncalibrated inferential output encountered")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    start = perf_counter()
    model = MotifExplorerViewModel(args.db, args.sha256, args.revision)
    available = {x["end_class"] for x in model.event_class_totals()}
    summary = {}
    settings = ProtocolSettings()
    for event_class in ("semi_N", "semi_C"):
        if event_class not in available:
            continue
        catalog = model.motif_catalog(event_class=event_class)
        result = model.explore_motifs(catalog, settings)
        validate_motif_exploration(result)
        pairs_svg = pair_difference_svg(result)
        observed_svg = profile_logo_svg(
            result["observed_profile"], result["n_query_observed_sites"],
            "Observed motif profile", observed=True,
        )
        reference_svg = profile_logo_svg(
            result["reference_profile"], result["expected_query_sites_exact"],
            "Reference motif profile", observed=False,
        )
        if result["n_eligible_observed_sites"]:
            for svg in (pairs_svg, observed_svg, reference_svg):
                ElementTree.fromstring(svg)
        archive = model.export_explorer_zip(result)
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            if len(z.namelist()) != 17:
                raise ValueError("Expected 17 provenance export entries")
            manifest = json.loads(z.read("stg_stage38_motif_explorer_manifest.json"))
            if manifest["source_sqlite_sha256"] != args.sha256:
                raise ValueError("Export source checksum mismatch")
        summary[event_class] = {
            "full_window_sites": result["n_full_window_sites_before_eligibility"],
            "sequence_eligible_observed_sites": result["n_eligible_observed_sites"],
            "excluded_observed_sites": result["n_excluded_observed_sites"],
            "reference_bonds": result["n_reference_bonds"],
            "source_scoped_proteins": result["n_source_scoped_proteins"],
            "pair_cells": len(result["pair_rows"]),
            "svg_profiles_parse": result["n_eligible_observed_sites"] > 0,
        }
        if event_class == "semi_N":
            # F|X is F|S + F|!S for observations AND the same baseline.
            subsets = {
                pattern: model.explore_motifs(catalog, settings, pattern)
                for pattern in ("F|X", "F|S", "F|!S")
            }
            for subset in subsets.values():
                validate_motif_exploration(subset)
                if subset["n_eligible_observed_sites"] != result["n_eligible_observed_sites"]:
                    raise ValueError("Inspected motif improperly changed baseline denominator")
            full, s, not_s = (subsets[x] for x in ("F|X", "F|S", "F|!S"))
            if full["n_query_observed_sites"] != (
                s["n_query_observed_sites"] + not_s["n_query_observed_sites"]
            ):
                raise ValueError("Wildcards do not partition observed motif matches")
            if not math.isclose(full["expected_query_sites_exact"],
                                s["expected_query_sites_exact"] +
                                not_s["expected_query_sites_exact"],
                                rel_tol=0, abs_tol=1e-7):
                raise ValueError("Wildcards do not partition expected reference")
            summary["F_X_sites"] = full["n_query_observed_sites"]
            summary["F_S_sites"] = s["n_query_observed_sites"]
            summary["F_notS_sites"] = not_s["n_query_observed_sites"]
            summary["wildcard_partition_valid"] = True
    if sha256(args.db) != args.sha256:
        raise RuntimeError("Source SQLite bytes changed during read-only preflight")
    print(json.dumps({
        "stage": "3.8_dev_preflight",
        "data_type": "identification_only",
        "inferential_status": "descriptive_only_no_pvalues",
        "source_sha256_unchanged": True,
        "scientific_revision": model.revision,
        "protocol_settings": settings.__dict__,
        "by_class": summary,
        "duration_seconds": round(perf_counter() - start, 3),
    }, ensure_ascii=False, indent=2, allow_nan=False))
    print("STAGE 3.8 READ-ONLY MOTIF EXPLORER PREFLIGHT: PASS")


if __name__ == "__main__":
    main()
