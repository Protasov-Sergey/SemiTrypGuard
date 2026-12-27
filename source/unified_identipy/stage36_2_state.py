"""Stage 3.6.2 UI-state helpers; no scientific transformations.

Use a persistent navigation widget rather than non-tracked Streamlit tabs.
Keep committed filters in non-widget Session State keys and use separate,
stable keys for form widgets. This prevents widget identity changes when
defaults update after a submission.
"""

from .stage35_reader import parse_motif


SECTIONS = (
    "Explore cleavage sites",
    "Cleavage motifs",
    "Background comparison",
    "Study summary",
    "Provenance & QC",
)


def starting_motif_filters(classes):
    return {
        "event_class": "semi_N" if "semi_N" in classes else None,
        "protein_query": None,
        "motif": None,
        "hide_decoys": True,
    }


def profile_signature(filters):
    """Canonical, serializable identity for a particular result set."""
    return tuple(filters[key] for key in (
        "event_class", "protein_query", "motif", "hide_decoys",
    ))


def submit_motif_profile(state, *, event_class, motif, protein_query, hide_decoys):
    """Validate first, then atomically commit all active filters.

    Invalid input leaves the previous successful profile untouched.
    """
    if event_class is not None and not isinstance(event_class, str):
        raise ValueError("Recorded event class must be text or All")
    if type(hide_decoys) is not bool:
        raise ValueError("Hide decoys must be a checkbox value")
    if not isinstance(protein_query, str):
        raise ValueError("Protein search must be text")
    search = protein_query.strip() or None
    if search is not None and len(search) > 128:
        raise ValueError("Protein search must contain at most 128 characters")
    normalized = parse_motif(motif)
    updated = {
        "event_class": event_class,
        "protein_query": search,
        "motif": normalized,
        "hide_decoys": hide_decoys,
    }
    state["stage35_filters"] = updated
    state["stage35_page"] = 1
    return updated


def remember_background_request(state, active_filters):
    """Remember which exactly filtered profile the user computed."""
    state["stage36_requested_key"] = profile_signature(active_filters)


def background_request_is_current(state, active_filters):
    return state.get("stage36_requested_key") == profile_signature(active_filters)
