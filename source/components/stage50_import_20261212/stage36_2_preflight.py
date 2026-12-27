"""Stage 3.6.2 read-only source and UI state transition preflight."""

import argparse
import json
from time import perf_counter

from native_reader import sha256
from stage36_2_state import (
    background_request_is_current, remember_background_request,
    starting_motif_filters, submit_motif_profile,
)
from stage36_viewmodel import CleavageBackgroundViewModel


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    start = perf_counter()

    model = CleavageBackgroundViewModel(args.db, args.sha256, args.revision)
    state = {"stage35_filters": starting_motif_filters(["semi_N"])}
    for motif in ("F|X", "F|S"):
        submit_motif_profile(
            state, event_class="semi_N", motif=motif,
            protein_query="", hide_decoys=True,
        )
        if state["stage35_filters"]["motif"] != motif:
            raise RuntimeError("Second form submission did not replace motif")
    catalog = model.motif_catalog(**state["stage35_filters"])
    if catalog["filters"]["motif"] != "F|S":
        raise RuntimeError("Second motif was not used in the model")
    remember_background_request(state, state["stage35_filters"])
    state["stage36_2_active_section"] = "Explore cleavage sites"
    if not background_request_is_current(state, state["stage35_filters"]):
        raise RuntimeError("Saved background request was lost on navigation")
    submit_motif_profile(
        state, event_class="semi_N", motif="F|X",
        protein_query="", hide_decoys=True,
    )
    if background_request_is_current(state, state["stage35_filters"]):
        raise RuntimeError("Stale background was accepted after motif change")

    if sha256(args.db) != args.sha256:
        raise RuntimeError("Native SQLite changed")
    print(json.dumps({
        "stage": "3.6.2_dev_preflight",
        "source_sha256_unchanged": True,
        "scientific_revision": model.revision,
        "first_motif": "F|X",
        "second_motif": "F|S",
        "second_motif_site_count": catalog["n_selected_distinct_physical_sites"],
        "consecutive_motif_commits": True,
        "background_request_survives_navigation": True,
        "stale_background_invalidated_on_filter_change": True,
        "duration_seconds": round(perf_counter() - start, 3),
    }, indent=2))
    print("STAGE 3.6.2 READ-ONLY UI STATE PREFLIGHT: PASS")


if __name__ == "__main__":
    main()
