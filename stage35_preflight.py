"""Stage 3.5 read-only preflight on a verified source SQLite file."""

import argparse
from collections import Counter
import io
import json
from time import perf_counter
import zipfile

from native_reader import sha256
from stage35_reader import POSITIONS
from stage35_viewmodel import CleavageMotifViewModel


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()

    started = perf_counter()
    model = CleavageMotifViewModel(args.db, args.sha256, args.revision)
    overview = model.overview()
    classes = {row["end_class"] for row in model.event_class_totals()}
    chosen = "semi_N" if "semi_N" in classes else next(iter(sorted(classes)), None)
    catalog = model.motif_catalog(event_class=chosen)
    records = catalog["records"]
    ids = [r["site_id"] for r in records]
    if len(ids) != len(set(ids)):
        raise RuntimeError("A physical site was duplicated in the motif universe")
    if catalog["n_candidate_sites_before_motif"] != len(ids):
        raise RuntimeError("Unfiltered motif selection lost physical sites")
    if chosen is not None and len(ids) != model.count_explorer_sites(event_class=chosen):
        raise RuntimeError("Motif class universe differs from Stage 3.4 site count")
    n_full = catalog["n_full_window_sites"]
    freq_by_position = Counter()
    for row in catalog["frequencies"]:
        freq_by_position[row["position"]] += row["site_count"]
        if row["denominator_sites"] != n_full:
            raise RuntimeError("A motif column has an inconsistent denominator")
    if n_full and any(freq_by_position[pos] != n_full for pos in POSITIONS):
        raise RuntimeError("A complete-window motif column lost residues")
    if n_full != sum(r["window_status"] == "full_window" for r in records):
        raise RuntimeError("Complete-window site count is inconsistent")

    bundle = model.export_motif_zip(catalog)
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        names = archive.namelist()
        if len(names) != 4 or not all(name.endswith((".csv", ".json")) for name in names):
            raise RuntimeError("Expected two matching motif CSV+JSON export pairs")
        sites = json.loads(archive.read("stg_stage35_motif_profile_sites.json"))
        if sites["source_sqlite_sha256"] != args.sha256 or sites["records"] != records:
            raise RuntimeError("Motif export lost provenance or site identifiers")

    source_unchanged = sha256(args.db) == args.sha256
    if not source_unchanged:
        raise RuntimeError("Read-only motif exploration changed source bytes")
    result = {
        "stage": "3.5_dev_preflight",
        "data_type": overview["data_type"],
        "inferential_status": "descriptive_only_no_protease_assignment",
        "scientific_revision": overview["scientific_revision"],
        "source_sha256_unchanged": source_unchanged,
        "recorded_class": chosen,
        "distinct_physical_sites": len(records),
        "complete_P4_P4prime_windows": n_full,
        "partial_windows": catalog["n_partial_window_sites"],
        "terminal_boundary_sites": catalog["n_terminal_boundary_sites"],
        "context_status_counts": catalog["context_status_counts"],
        "motif_position_columns": len(POSITIONS),
        "export_files": sorted(names),
        "duration_seconds": round(perf_counter() - started, 3),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("STAGE 3.5 READ-ONLY MOTIF PREFLIGHT: PASS")


if __name__ == "__main__":
    main()
