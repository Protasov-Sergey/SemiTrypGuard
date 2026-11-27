"""Real-data read-only preflight for Stage 3.4 (no external side effects)."""

import argparse
import json
from time import perf_counter

from native_reader import sha256
from stage34_reader import CleavageExplorerReader


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--db", required=True)
    cli.add_argument("--sha256", required=True)
    cli.add_argument("--revision", required=True)
    args = cli.parse_args()

    t0 = perf_counter()
    reader = CleavageExplorerReader(args.db, args.sha256, args.revision)
    overview = reader.overview()
    t1 = perf_counter()

    class_totals = reader.event_class_totals()
    if sum(x["n_events"] for x in class_totals) != overview["counts"]["event"]:
        raise RuntimeError("Recorded event classes do not account for all events")
    event_class = next(
        (x["end_class"] for x in class_totals if x["end_class"] == "semi_N"),
        class_totals[0]["end_class"] if class_totals else None,
    )
    criteria = {"event_class": event_class, "hide_decoys": True}
    matches = reader.count_explorer_sites(**criteria)
    first_page = reader.explorer_sites(**criteria, limit=25)
    if len(first_page) > matches:
        raise RuntimeError("Page exceeds the count of matching physical sites")
    if len({row["site_id"] for row in first_page}) != len(first_page):
        raise RuntimeError("Physical sites multiplied by attribution joins")
    if any(row["n_evidence_records"] < row["n_distinct_psm_ids"]
           for row in first_page):
        raise RuntimeError("Distinct PSM count exceeds evidence count")
    t2 = perf_counter()

    site = next((x for x in first_page if x["n_events"]), None)
    context = reader.site_context(site["site_id"]) if site else None
    track = reader.protein_track(site["site_id"]) if site else None
    if context and track and context["context_status"] == "sequence_located":
        if not any(x["site_id"] == site["site_id"] for x in track["sites"]):
            if not track["truncated"]:
                raise RuntimeError("Selected site missing from full protein track")
    audit = reader.relation_audit()
    if any(value != 0 for value in audit.values()):
        raise RuntimeError("Native relationship audit failed")
    t3 = perf_counter()

    if sha256(args.db) != args.sha256:
        raise RuntimeError("Native SQLite changed after Stage 3.4 inspection")

    result = {
        "stage": "3.4_dev_preflight",
        "data_type": "identification_only",
        "inferential_status": "unsupported",
        "source_sha256_unchanged": True,
        "scientific_revision": overview["scientific_revision"],
        "counts": {k: overview["counts"].get(k) for k in
                   ("psm", "site", "event", "evidence", "protein")},
        "event_class_filter": event_class,
        "matching_physical_sites": matches,
        "first_page_sites": len(first_page),
        "selected_site_context_status": context["context_status"] if context else None,
        "protein_track_sites": len(track["sites"]) if track else 0,
        "protein_track_truncated": track["truncated"] if track else None,
        "relationship_checks": audit,
        "timing_seconds": {
            "verify_and_overview": round(t1 - t0, 3),
            "filtered_first_page": round(t2 - t1, 3),
            "detail_and_relationships": round(t3 - t2, 3),
            "final_source_hash": round(perf_counter() - t3, 3),
        },
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print("STAGE 3.4 READ-ONLY PREFLIGHT: PASS")


if __name__ == "__main__":
    main()
