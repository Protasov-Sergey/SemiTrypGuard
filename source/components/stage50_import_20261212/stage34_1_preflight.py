"""Stage 3.4.1: verify display projections against a frozen native SQLite."""

import argparse
import json
from time import perf_counter

from native_reader import sha256
from stage34_viewmodel import CleavageExplorerViewModel
from stage34_1_presentation import (
    evidence_detail_rows, evidence_table_rows, site_table_rows,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()

    t0 = perf_counter()
    model = CleavageExplorerViewModel(args.db, args.sha256, args.revision)
    overview = model.overview()
    classes = {row["end_class"] for row in model.event_class_totals()}
    event_class = "semi_N" if "semi_N" in classes else None
    sites = model.explorer_sites(event_class=event_class, limit=25)
    displayed_sites = site_table_rows(sites)
    if len(sites) != len(displayed_sites):
        raise RuntimeError("Display site count changed during presentation")

    evidence = []
    if sites:
        events = model.events_for_site(sites[0]["site_id"], event_class)
        if events:
            evidence = model.event_evidence_display(events[0]["event_id"])
    compact = evidence_table_rows(evidence)
    detail = evidence_detail_rows(evidence)
    if len(compact) != len(evidence) or len(detail) != len(evidence):
        raise RuntimeError("Evidence was lost in the display-only view")
    for full, short, expanded in zip(evidence, compact, detail):
        if full["psm_id"] != expanded["Full PSM ID"]:
            raise RuntimeError("Full PSM ID missing from advanced presentation")
        if full["mapping_id"] != expanded["Mapping ID"]:
            raise RuntimeError("Mapping attribution missing from advanced view")
        if not short["PSM"]:
            raise RuntimeError("Missing visible PSM label")

    source_unchanged = sha256(args.db) == args.sha256
    if not source_unchanged:
        raise RuntimeError("Source SQLite SHA256 changed")

    report = {
        "stage": "3.4.1_dev_preflight",
        "data_type": overview["data_type"],
        "scientific_revision": overview["scientific_revision"],
        "source_sha256_unchanged": source_unchanged,
        "class_filter": event_class,
        "display_site_rows": len(displayed_sites),
        "display_evidence_rows": len(compact),
        "full_evidence_ids_retained": True,
        "duration_seconds": round(perf_counter() - t0, 3),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print("STAGE 3.4.1 READ-ONLY UX PREFLIGHT: PASS")


if __name__ == "__main__":
    main()
