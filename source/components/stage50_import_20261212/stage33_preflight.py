"""Bounded read-only smoke test for a real Stage 2.3 native SQLite atlas."""

import argparse
import json
from time import perf_counter

from biological_reader import BiologicalAtlasReader
from native_reader import sha256


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()

    start = perf_counter()
    reader = BiologicalAtlasReader(args.db, args.sha256, args.revision)
    overview = reader.overview()
    t_open = perf_counter()

    sites = reader.annotated_sites(limit=25)
    t_search = perf_counter()
    classes = reader.event_class_totals()
    audit = reader.relation_audit()
    t_audit = perf_counter()

    context = reader.site_context(sites[0]["site_id"]) if sites else None
    events = reader.events(sites[0]["site_id"]) if sites else []
    evidence = (
        reader.event_evidence_display(events[0]["event_id"], limit=5)
        if events else []
    )
    t_detail = perf_counter()
    sha_after = sha256(args.db)
    if sha_after != args.sha256:
        raise RuntimeError("STOP: native SQLite SHA256 changed")
    if any(value != 0 for value in audit.values()):
        raise RuntimeError("STOP: relationship checks reported violations")

    report = {
        "stage": "3.3_dev_preflight",
        "data_type": overview["data_type"],
        "source_sha256_unchanged": True,
        "scientific_revision": overview["scientific_revision"],
        "counts": {key: overview["counts"].get(key) for key in (
            "psm", "site", "event", "evidence", "protein"
        )},
        "page_sites": len(sites),
        "page_with_accession": sum(
            bool(item["accession"]) for item in sites
        ),
        "example_context": context,
        "event_classes": classes,
        "example_event_count": len(events),
        "example_evidence_count": len(evidence),
        "relationship_checks": audit,
        "timing_seconds": {
            "open_and_verify": round(t_open - start, 3),
            "first_page": round(t_search - t_open, 3),
            "classes_and_audit": round(t_audit - t_search, 3),
            "detail": round(t_detail - t_audit, 3),
            "final_sha256": round(perf_counter() - t_detail, 3),
        },
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("STAGE 3.3 READ-ONLY PREFLIGHT: PASS")


if __name__ == "__main__":
    main()
