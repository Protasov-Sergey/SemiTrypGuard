"""Stage 3.4: read-only biological cleavage explorer.

The deployment/runtime is still the controlled local Streamlit prototype.
This file deliberately does not implement uploads, users or remote execution.
"""

import hashlib
import os

import streamlit as st

from stage34_viewmodel import CleavageExplorerViewModel
from stage34_presentation import label_for_class, protein_track_html
from native_reader import sha256


st.set_page_config(
    page_title="SemiTrypGuard Studio | Cleavage Atlas",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="collapsed",
)


@st.cache_resource(show_spinner="Checking the study...")
def open_model(db, digest, revision):
    # The SHA256 verification is costly for the full DB, so instantiate once
    # per distinct path/hash/revision, not on every widget interaction.
    return CleavageExplorerViewModel(db, digest, revision)


def download_page(model, label, records, stem, view_filters):
    """One click produces both formats, each scoped to the displayed page."""
    left, right = st.columns(2)
    with left:
        st.download_button(
            "Download CSV", model.export_csv(records),
            file_name=f"{stem}.csv", mime="text/csv", key=f"{stem}_csv",
        )
    with right:
        st.download_button(
            "Download CSV + provenance JSON (ZIP)",
            model.export_filtered_page_zip(label, records, stem, view_filters),
            file_name=f"{stem}.zip", mime="application/zip",
            key=f"{stem}_bundle",
        )
    st.caption(
        "Downloads contain the current results page only. The ZIP includes "
        "both CSV and JSON; JSON records the study's source hash, "
        "scientific revision, and the active view filters."
    )


def show_detail(model, selected, site):
    """Make biological coordinates primary; retain technical IDs in detail."""
    accession = site["accession"] or "Unresolved protein reference"
    pos = site["bond0"]
    st.subheader(f"{accession} · bond {pos}")
    if site.get("description"):
        st.write(site["description"])
    if site.get("is_decoy") == 1:
        st.warning("This protein is marked as a decoy in the source reference.")
    elif site.get("is_decoy") is None:
        st.caption("Target/decoy status is unavailable for this reference.")

    c1, c2, c3 = st.columns(3)
    c1.metric("Distinct PSM IDs", selected["n_distinct_psm_ids"])
    c2.metric("Mapping evidence rows", selected["n_evidence_records"])
    c3.metric("Analytical events", selected["n_events"])
    st.caption(
        "PSM count is identification support, not a count of independent "
        "biological replicates. Evidence rows can share a PSM. On a filtered "
        "results page these counts refer to the selected event class; an "
        "advanced exact-ID lookup reports all classes."
    )

    if site["context_status"] == "sequence_located":
        st.markdown("**Recorded sites across this protein**")
        track = model.protein_track(site["site_id"])
        visual = protein_track_html(
            track["sites"], site["sequence_length"],
            site["site_id"], site["bond0"],
        )
        if visual:
            st.markdown(visual, unsafe_allow_html=True)
            st.caption(
                "Orange: selected bond; teal: includes semi-N; blue: "
                "includes semi-C; gray: control/other. Markers are physical "
                "sites, not counts of independent experiments."
            )
        if track["truncated"]:
            st.warning(
                "Protein track shows the first 500 recorded sites only; "
                "it is not a complete distribution for this protein."
            )
        st.markdown("**Protein sequence around the recorded bond**")
        flank = st.select_slider(
            "Residues on each side", options=[4, 8, 12, 20], value=8,
            key=f'flank_{site["site_id"]}',
        )
        context = model.site_context(site["site_id"], flank=flank)
        left = context["left_flank"]
        right = context["right_flank"]
        st.code(f"…{left} | {right}…", language=None)
        st.caption(
            f'P1|P1′ = {site["cleavage_pair"]} · bond0 = {pos} · '
            f'protein length = {site["sequence_length"]} residues. '
            "bond0 counts residues to the left; the flanking residues "
            "are numbered in the source sequence."
        )
        if site["P1"] is None or site["P1_prime"] is None:
            st.info("Terminal boundary: one flanking residue does not exist.")
    else:
        explanations = {
            "reference_not_found": (
                "No protein row with this exact protein ID and reference "
                "source was found. Coordinates have not been reconstructed."
            ),
            "sequence_unavailable": "The source protein has no sequence.",
            "bond_out_of_range": (
                "Recorded bond coordinate lies outside the source sequence. "
                "The atlas has not silently corrected it."
            ),
        }
        st.warning(explanations.get(site["context_status"],
                                    "Sequence context is unavailable."))

    with st.expander("Record identity and traceability"):
        st.write("Site ID:", site["site_id"])
        st.write("Internal protein ID:", site["protein_id"])
        st.write("Reference source ID:", site["reference_source_id"])
        st.write("Site coordinate (bond0):", site["bond0"])
        st.write("Sequence context status:", site["context_status"])


db = os.environ.get("STG_DB")
digest = os.environ.get("STG_SQLITE_SHA")
revision = os.environ.get("STG_REVISION")

st.title("SemiTrypGuard Studio")
st.caption("Stage 3.4 · Biological Cleavage Explorer · Read-only development build")

if not all((db, digest, revision)):
    st.error(
        "This study is not configured. Ask the person maintaining the "
        "installation to connect a verified native dataset."
    )
    st.stop()

try:
    model = open_model(db, digest, revision)
    overview = model.overview()
except Exception as exc:
    st.error("The verified study could not be opened. No data were changed.")
    with st.expander("Technical diagnostic for the administrator"):
        st.exception(exc)
    st.stop()

st.info(
    "Identification-only study. A recorded boundary is not proof of "
    "endogenous proteolysis or of a particular protease's activity. "
    "Calibrated event-level inference is not available."
)

counts = overview["counts"]
c1, c2, c3, c4 = st.columns(4)
c1.metric("PSMs", f'{counts.get("psm", 0):,}')
c2.metric("Physical sites", f'{counts.get("site", 0):,}')
c3.metric("Analytical events", f'{counts.get("event", 0):,}')
c4.metric("Evidence records", f'{counts.get("evidence", 0):,}')

explore_tab, summary_tab, qc_tab = st.tabs([
    "Explore cleavage sites", "Study summary", "Provenance & QC",
])

with explore_tab:
    st.header("Find and inspect a cleavage site")
    st.caption(
        "Start with a protein name/accession or an observed peptide. "
        "Choose a site to inspect its sequence, mapped evidence and "
        "original records. No programming knowledge is required."
    )

    available_classes = [r["end_class"] for r in model.event_class_totals()]
    if "stage34_filters" not in st.session_state:
        st.session_state["stage34_filters"] = {
            "protein_query": None, "peptide_fragment": None,
            "bond0": None, "hide_decoys": True,
            "event_class": "semi_N" if "semi_N" in available_classes else None,
        }
    if "stage34_page" not in st.session_state:
        st.session_state["stage34_page"] = 1

    with st.form("stage34_site_search"):
        col_a, col_b, col_c = st.columns([2, 2, 1])
        protein_query = col_a.text_input(
            "Protein accession or name", placeholder="e.g. P12345 or KLK7",
        )
        fragment = col_b.text_input(
            "Observed peptide contains", placeholder="e.g. PEPTIDE",
        )
        bond_text = col_c.text_input(
            "Bond position (optional)", placeholder="e.g. 231",
        )
        class_options = [None] + available_classes
        saved_class = st.session_state["stage34_filters"].get("event_class")
        class_index = (class_options.index(saved_class)
                       if saved_class in class_options else 0)
        col_class, col_decoys = st.columns([2, 2])
        event_class = col_class.selectbox(
            "Event class", class_options, index=class_index,
            format_func=lambda name: (
                "All recorded classes" if name is None else label_for_class(name)
            ),
        )
        hide_decoys = col_decoys.checkbox(
            "Hide explicitly marked decoys", value=True,
            help="Unknown target/decoy status remains visible and labelled.",
        )
        submitted = st.form_submit_button(
            "Search sites", type="primary", use_container_width=True,
        )

    if submitted:
        try:
            bond = int(bond_text) if bond_text.strip() else None
            if bond is not None and bond < 0:
                raise ValueError()
            if fragment.strip() and len(fragment.strip()) < 3:
                raise ValueError("Peptide search needs at least 3 letters")
            st.session_state["stage34_filters"] = {
                "protein_query": protein_query.strip() or None,
                "peptide_fragment": fragment.strip() or None,
                "bond0": bond,
                "hide_decoys": hide_decoys,
                "event_class": event_class,
            }
            st.session_state["stage34_page"] = 1
        except ValueError:
            st.error(
                "Enter a nonnegative whole-number bond position and "
                "at least 3 letters for peptide search."
            )
            st.stop()

    try:
        filters = st.session_state["stage34_filters"]
        matched_site_count = model.count_explorer_sites(**filters)
        max_page = max(1, (matched_site_count + 24) // 25)
        if st.session_state["stage34_page"] > max_page:
            st.session_state["stage34_page"] = max_page
        cpage, cnote = st.columns([1, 4])
        page = int(cpage.number_input(
            "Results page", min_value=1, max_value=max_page, step=1,
            key="stage34_page",
        ))
        cnote.caption(
            f"{matched_site_count:,} matching physical sites · "
            "25 sites per page · counts respect the selected event class. "
            "Peptide search determines site inclusion, not support counts."
        )
        sites = model.explorer_sites(
            **filters,
            limit=25, offset=(page - 1) * 25,
        )
    except Exception as exc:
        st.error(f"Could not search the atlas: {exc}")
        st.stop()

    if not sites:
        st.warning("No sites on this page. Try a broader search or page 1.")
    else:
        display_rows = [
            {
                "Protein": row["accession"] or "Unresolved reference",
                "Bond": row["bond0"],
                "Recorded classes": ", ".join(row["end_classes"]),
                "Class events": row["n_events"],
                "Distinct PSM IDs": row["n_distinct_psm_ids"],
                "Evidence rows": row["n_evidence_records"],
                "Decoy": (
                    "Yes" if row["is_decoy"] == 1 else
                    "No" if row["is_decoy"] == 0 else "Unknown"
                ),
            }
            for row in sites
        ]
        st.dataframe(display_rows, hide_index=True, use_container_width=True)
        download_page(
            model, "annotated_site_page", sites,
            f"stg_stage34_sites_page_{page}",
            {**filters, "page": page, "total_matching_sites": matched_site_count},
        )

        by_id = {row["site_id"]: row for row in sites}
        site_id = st.selectbox(
            "Select a site to inspect", options=list(by_id),
            format_func=lambda key: (
                f'{by_id[key]["accession"] or "Unknown protein"} '
                f'· bond {by_id[key]["bond0"]} '
                f'· {by_id[key]["n_distinct_psm_ids"]} PSM IDs'
            ),
        )
        with st.expander("Open by exact site ID (advanced)"):
            manual_id = st.text_input("Internal site_id").strip()
        if manual_id:
            site_id = manual_id

        site = model.site_context(site_id)
        if site is None:
            st.error("The requested site ID was not found.")
        else:
            selected = by_id.get(site_id)
            if selected is None:
                # Exact ID may refer to a site outside the current page.
                selected = model.site_stats(site_id)
                st.caption(
                    "Exact-ID lookup: counts cover all recorded "
                    "event classes, regardless of the active filter."
                )
            if selected is None:
                st.warning("Site statistics unavailable for this ID.")
            else:
                show_detail(model, selected, site)

            n_events = model.count_events_for_site(
                site_id, filters["event_class"]
            )
            events_page = int(st.number_input(
                "Analytical events page", min_value=1,
                max_value=max(1, (n_events + 24) // 25), step=1,
                key=f"stage34_events_page_{site_id}",
            ))
            events = model.events_for_site(
                site_id, event_class=filters["event_class"],
                limit=25, offset=(events_page - 1) * 25,
            )
            if not events:
                st.info("No events of the selected class were recorded for this site.")
            else:
                st.markdown(f"### Associated analytical events ({n_events})")
                event_by_id = {event["event_id"]: event for event in events}
                event_id = st.selectbox(
                    "Select event / peptide terminus class",
                    options=list(event_by_id),
                    format_func=lambda key: (
                        f'{event_by_id[key]["end_class"]} · '
                        f'{event_by_id[key]["n_distinct_psm_ids"]} PSM IDs · '
                        f'{event_by_id[key]["n_evidence_records"]} evidence rows'
                    ),
                )
                event = event_by_id[event_id]
                st.caption(
                    "Event class is the recorded source classification; "
                    "it is not a validated protease-specificity label."
                )
                evidence_page = int(st.number_input(
                    "Evidence page", min_value=1,
                    max_value=max(1, (event["n_evidence_records"] + 49) // 50),
                    step=1,
                    key=f"stage34_evidence_page_{event_id}",
                ))
                evidence = model.event_evidence_display(
                    event_id, offset=(evidence_page - 1) * 50,
                )
                if evidence:
                    display_evidence = [
                        {
                            "Peptide": r["peptide_sequence"],
                            "ProForma": r["proforma"],
                            "Position": (
                                f'{r["start1"]}–{r["end1"]}'
                                if r["start1"] is not None else "—"
                            ),
                            "Run": r["run_id"],
                            "PSM ID": r["psm_id"],
                            "Status": r["evidence_status"],
                            "Reason": r["reason_code"],
                        }
                        for r in evidence
                    ]
                    st.dataframe(
                        display_evidence, hide_index=True,
                        use_container_width=True,
                    )
                    download_page(
                        model, "event_evidence_page", evidence,
                        "stg_stage34_evidence_"
                        + hashlib.sha256(event_id.encode("utf-8")).hexdigest()[:10]
                        + f"_page_{evidence_page}",
                        {
                            "site_id": site_id, "event_id": event_id,
                            "event_class": event["end_class"],
                            "page": evidence_page,
                        },
                    )
                else:
                    st.info("No evidence rows on this page.")

                with st.expander("Technical provenance · original records"):
                    st.caption(
                        "Source IDs, mapping attributions and reported "
                        "statuses are preserved. Each section is paginated; "
                        "these are not necessarily all records for an event."
                    )
                    if st.checkbox("Load native provenance rows"):
                        raw = model.evidence(
                            event_id, offset=(evidence_page - 1) * 50,
                        )
                        st.dataframe(raw, hide_index=True,
                                     use_container_width=True)
                        st.markdown("**Original lineage (first 50 rows)**")
                        st.dataframe(model.lineage(event_id), hide_index=True,
                                     use_container_width=True)
                        psm_ids = [r["psm_id"] for r in raw]
                        rows = model.linked_rows("psm", "psm_id", psm_ids)
                        st.markdown("**Upstream PSM**")
                        st.dataframe(rows["rows"], hide_index=True,
                                     use_container_width=True)
                        if rows["truncated"]:
                            st.warning("PSM lookup limited to 100 rows.")
                        pf_ids = [r["peptidoform_id"] for r in evidence]
                        pf = model.linked_rows(
                            "peptidoform", "peptidoform_id", pf_ids
                        )
                        st.markdown("**Peptidoform**")
                        st.dataframe(pf["rows"], hide_index=True,
                                     use_container_width=True)

with summary_tab:
    st.header("Study summary")
    st.write("Dataset:", overview["dataset_scope"])
    st.write("Evidence level:", overview["data_type"])
    st.caption(
        "Counts below describe recorded entities, not inferred biological "
        "cleavage activity."
    )
    st.dataframe(
        [{"Entity": name, "Records": count}
         for name, count in sorted(counts.items())],
        hide_index=True, use_container_width=True,
    )
    st.subheader("Recorded event classes")
    st.dataframe(model.event_class_totals(), hide_index=True,
                 use_container_width=True)
    st.caption(
        "Fully tryptic and other classes, when present, are retained "
        "as recorded. They are not silently reclassified or excluded."
    )

with qc_tab:
    st.header("Source provenance and read-only checks")
    st.write("Scientific revision:", overview["scientific_revision"])
    st.write("Native SQLite SHA256:", overview["sqlite_sha256"])
    st.write("Scientific inference:", overview["inferential_status"])

    if st.button("Check recorded relationships"):
        with st.spinner("Checking site, event, mapping and evidence links..."):
            result = model.atlas.relation_audit()
        st.dataframe(
            [{"Check": key, "Violations": value}
             for key, value in result.items()],
            hide_index=True, use_container_width=True,
        )
        if all(value == 0 for value in result.values()):
            st.success("No violations detected by the four checks.")
        else:
            st.error("At least one relationship check found violations.")

    if st.button("Recheck SQLite file SHA256"):
        with st.spinner("Reading the complete native file..."):
            observed = sha256(db)
        if observed == digest:
            st.success("SQLite SHA256 matches the expected frozen bytes.")
        else:
            st.error("SQLite SHA256 mismatch: stop using this dataset.")

    st.caption(
        "The development UI does not write to the native SQLite database. "
        "The full-file hash check is on demand to keep navigation responsive."
    )
