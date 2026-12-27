"""Stage 3.6.1 read-only check of browser-compatible SVG markup."""

import argparse
import json
from time import perf_counter
from xml.etree import ElementTree

from native_reader import sha256
from stage36_presentation import composition_heatmap_svg, svg_for_streamlit
from stage36_viewmodel import CleavageBackgroundViewModel


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--revision", required=True)
    args = p.parse_args()
    start = perf_counter()

    model = CleavageBackgroundViewModel(args.db, args.sha256, args.revision)
    catalog = model.motif_catalog(event_class="semi_N", motif="F|X")
    comp = model.opportunity_comparison(catalog)
    svg_bytes = composition_heatmap_svg(comp)
    if not svg_bytes:
        raise RuntimeError("Could not generate nonempty comparison SVG")
    if not isinstance(svg_bytes, bytes):
        raise RuntimeError("Downloadable SVG must remain unchanged bytes")
    markup = svg_for_streamlit(svg_bytes)
    if not isinstance(markup, str) or markup.encode("utf-8") != svg_bytes:
        raise RuntimeError("SVG UI conversion did not preserve source bytes")
    svg_root = ElementTree.fromstring(markup)
    if svg_root.tag != "{http://www.w3.org/2000/svg}svg":
        raise RuntimeError("SVG has invalid root")

    intact = sha256(args.db) == args.sha256
    if not intact:
        raise RuntimeError("Native SQLite changed")
    report = {
        "stage": "3.6.1_dev_preflight",
        "source_sha256_unchanged": intact,
        "scientific_revision": model.revision,
        "observed_F_X_complete_sites": comp["n_observed_complete_sites"],
        "svg_markup_passed_as_text_not_raster_bytes": True,
        "svg_download_bytes_preserved": True,
        "duration_seconds": round(perf_counter() - start, 3),
    }
    print(json.dumps(report, indent=2))
    print("STAGE 3.6.1 READ-ONLY SVG PREFLIGHT: PASS")


if __name__ == "__main__":
    main()
