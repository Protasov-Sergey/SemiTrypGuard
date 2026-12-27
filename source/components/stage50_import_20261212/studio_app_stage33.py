"""Stage 3.3: approachable, read-only biological site explorer.

The deployment/runtime is still the controlled local Streamlit prototype.
This file deliberately does not implement uploads, users or remote execution.
"""

import os

import streamlit as st

from biological_viewmodel import BiologicalViewModel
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
    return BiologicalViewModel(db, digest, revision)


def download_page(model, label, records, stem):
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
            model.export_csv_json_zip(label, records, stem),
            file_name=f"{stem}.zip", mime="application/zip",
            key=f"{stem}_bundle",
        )
    st.caption(
        "Downloads contain the current results page only. The ZIP includes "
        "both CSV and JSON; JSON records the study's source hash and "
        "scientific revision."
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
    c2.metric("Evidence records", selected["n_evidence_records"])
    c3.metric("Analytical events", selected["n_events"])
    st.caption(
        "PSM count is identification support, not a count of independent "
        "biological replicates. Evidence records can share a PSM."
    )

    if site["context_status"] == "sequence_located":
        st.markdown("**Protein sequence around the recorded bond**")
        left = site["left_flank"]
        right = site["right_flank"]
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
st.caption("Stage 3.3 · Biological Cleavage Atlas · Read-only development build")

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
        "Search by a protein accession or a fragment of an observed "
        "peptide sequence. Choose a result to see the protein context, "
        "experimental evidence and original source records."
    )

    if "stage33_filters" not in st.session_state:
        st.session_state["stage33_filters"] = {
            "accession": None, "peptide_fragment": None,
            "bond0": None, "hide_decoys": False,
        }
    if "stage33_page" not in st.session_state:
        st.session_state["stage33_page"] = 1

    with st.form("site_search"):
        col_a, col_b, col_c = st.columns([2, 2, 1])
        accession = col_a.text_input(
            "UniProt accession contains", placeholder="e.g. P12345",
        )
        fragment = col_b.text_input(
            "Observed peptide contains", placeholder="e.g. PEPTIDE",
        )
        bond_text = col_c.text_input(
            "Bond position (optional)", placeholder="e.g. 231",
        )
        hide_decoys = st.checkbox(
            "Hide proteins explicitly marked as decoys", value=False,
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
            st.session_state["stage33_filters"] = {
                "accession": accession.strip() or None,
                "peptide_fragment": fragment.strip() or None,
                "bond0": bond,
                "hide_decoys": hide_decoys,
            }
            st.session_state["stage33_page"] = 1
        except ValueError:
            st.error(
                "Enter a nonnegative whole-number bond position and "
                "at least 3 letters for peptide search."
            )
            st.stop()

    cpage, cnote = st.columns([1, 4])
    page = int(cpage.number_input(
        "Results page", min_value=1, step=1, key="stage33_page",
    ))
    cnote.caption("Each page contains up to 25 physical sites.")
    try:
        sites = model.annotated_sites(
            **st.session_state["stage33_filters"],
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
                "Event classes": ", ".join(row["end_classes"]),
                "Distinct PSM IDs": row["n_distinct_psm_ids"],
                "Evidence records": row["n_evidence_records"],
                "Decoy": (
                    "Yes" if row["is_decoy"] == 1 else
                    "No" if row["is_decoy"] == 0 else "Unknown"
                ),
            }
            for row in sites
        ]
        st.dataframe(display_rows, hide_index=True, use_container_width=True)
        download_page(model, "annotated_site_page", sites,
                      f"stg_stage33_sites_page_{page}")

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
            if selected is None:
                st.warning("Site statistics unavailable for this ID.")
            else:
                show_detail(model, selected, site)

            events = model.events(site_id)
            if not events:
                st.info("No analytical events were recorded for this site.")
            else:
                st.markdown("### Associated analytical events")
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
                    "Evidence page", min_value=1, step=1,
                    key="stage33_evidence_page",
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
                        f"stg_stage33_evidence_{evidence_page}",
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
