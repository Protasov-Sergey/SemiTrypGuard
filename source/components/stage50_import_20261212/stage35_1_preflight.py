"""Stage 3.5.1: validate X/!F partition, read-only source and SVG rendering."""

import argparse
import json
from time import perf_counter
from xml.etree import ElementTree

from native_reader import sha256
from stage35_presentation import frequency_logo_svg
from stage35_reader import parse_motif
from stage35_viewmodel import CleavageMotifViewModel


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()

    start = perf_counter()
    model = CleavageMotifViewModel(args.db, args.sha256, args.revision)
    classes = {r["end_class"] for r in model.event_class_totals()}
    selected = "semi_N" if "semi_N" in classes else next(iter(sorted(classes)), None)
    f_any = model.motif_catalog(event_class=selected, motif="F|X")
    f_other = model.motif_catalog(event_class=selected, motif="F|!F")
    f_same = model.motif_catalog(event_class=selected, motif="F|F")
    if (
        f_any["n_selected_distinct_physical_sites"]
        != f_other["n_selected_distinct_physical_sites"]
        + f_same["n_selected_distinct_physical_sites"]
    ):
        raise RuntimeError("X wildcard does not partition into F and not-F")
    if parse_motif("F|*") != "F|X":
        raise RuntimeError("Legacy wildcard notation did not normalize")
    if f_any["filters"]["motif"] != "F|X":
        raise RuntimeError("Active motif normalization was not recorded")
    if any(
        r["cleavage_pair"] == "F|F" for r in f_other["records"]
    ):
        raise RuntimeError("F|!F incorrectly included an F|F pair")

    logo = frequency_logo_svg(f_any["frequencies"], f_any["n_full_window_sites"])
    if logo is not None:
        svg_root = ElementTree.fromstring(logo)
        if svg_root.attrib.get("viewBox") != "0 0 1010 380":
            raise RuntimeError("Responsive SVG viewBox missing")
        if "cleavage bond" not in logo or "P1′" not in logo:
            raise RuntimeError("Logo lacks position/bond labels")

    unchanged = sha256(args.db) == args.sha256
    if not unchanged:
        raise RuntimeError("Native SQLite changed during motif preflight")
    report = {
        "stage": "3.5.1_dev_preflight",
        "data_type": "identification_only",
        "scientific_revision": model.revision,
        "source_sha256_unchanged": unchanged,
        "recorded_class": selected,
        "F_X_sites": f_any["n_selected_distinct_physical_sites"],
        "F_notF_sites": f_other["n_selected_distinct_physical_sites"],
        "F_F_sites": f_same["n_selected_distinct_physical_sites"],
        "wildcard_partition_valid": True,
        "legacy_star_normalizes_to_X": True,
        "responsive_svg_parses_and_has_axis_labels": logo is not None,
        "duration_seconds": round(perf_counter() - start, 3),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("STAGE 3.5.1 READ-ONLY UX PREFLIGHT: PASS")


if __name__ == "__main__":
    main()
