"""Local Streamlit Cleavage Atlas. Identification-only scientific scope."""

import os

import streamlit as st

from studio_viewmodel import StudioViewModel
from native_reader import sha256


st.set_page_config(
    page_title="SemiTrypGuard Studio",
    page_icon="🧬",
    layout="wide",
)


@st.cache_resource(show_spinner=False)
def open_model(db, digest, revision):
    return StudioViewModel(db, digest, revision)


db = os.environ.get("STG_DB")
digest = os.environ.get("STG_SQLITE_SHA")
revision = os.environ.get("STG_REVISION")

if not all((db, digest, revision)):
    st.error("Missing STG_DB, STG_SQLITE_SHA or STG_REVISION.")
    st.stop()

try:
    model = open_model(db, digest, revision)
    overview = model.overview()
except Exception as exc:
    st.error(f"Native database verification failed: {exc}")
    st.stop()


def show_table(name, rows, download_name):
    if not rows:
        st.info(f"No records for {name}.")
        return

    st.dataframe(rows, use_container_width=True, hide_index=True)

    c1, c2 = st.columns(2)
    with c1:
        st.download_button(
            "Export displayed rows · CSV",
            model.export_csv(rows),
            file_name=download_name + ".csv",
            mime="text/csv",
            key=download_name + "_csv",
        )
    with c2:
        st.download_button(
            "Export displayed rows + provenance · JSON",
            model.export_json(name, rows),
            file_name=download_name + ".json",
            mime="application/json",
            key=download_name + "_json",
        )


st.title("SemiTrypGuard Studio")
st.caption("Stage 3.2 · Native Cleavage Atlas · Local read-only prototype")

st.warning(
    "Identification-only dataset. Physical-site evidence is not proof "
    "of endogenous cleavage or protease activity. "
    "Event-level calibrated inference is not available."
)

counts = overview["counts"]

c1, c2, c3, c4 = st.columns(4)
c1.metric("PSM", f'{counts.get("psm", 0):,}')
c2.metric("Physical sites", f'{counts.get("site", 0):,}')
c3.metric("Analytical events", f'{counts.get("event", 0):,}')
c4.metric("Evidence records", f'{counts.get("evidence", 0):,}')

tab_study, tab_atlas, tab_audit = st.tabs(
    ["Study Overview", "Cleavage Atlas", "Provenance & QC"]
)

with tab_study:
    st.subheader("Study identity")
    st.write("Scientific revision:", overview["scientific_revision"])
    st.write("SQLite SHA256:", overview["sqlite_sha256"])
    st.write("Dataset:", overview["dataset_scope"])
    st.write("Data type:", overview["data_type"])

    st.subheader("Native entities")
    st.dataframe(
        [{"table": k, "records": v} for k, v in sorted(counts.items())],
        use_container_width=True,
        hide_index=True,
    )

    st.caption(
        "The study contains two observed fractions. "
        "External invocation members are not treated as imported data."
    )

with tab_atlas:
    st.subheader("Physical cleavage sites")

    col1, col2, col3 = st.columns(3)

    with col1:
        protein = st.text_input(
            "Protein ID (exact internal ID)",
            value="",
            help="This is the native protein_id, not necessarily a UniProt accession.",
        ).strip()

    with col2:
        bond_text = st.text_input(
            "Physical bond0 (optional)",
            value="",
            help="Zero-based cleavage bond coordinate.",
        ).strip()

    with col3:
        offset = int(st.number_input(
            "Site page offset",
            min_value=0,
            step=25,
            value=0,
        ))

    bond = None
    if bond_text:
        try:
            bond = int(bond_text)
            if bond < 0:
                raise ValueError()
        except ValueError:
            st.error("bond0 must be a nonnegative integer.")
            st.stop()

    try:
        sites = model.sites(
            protein_id=protein or None,
            bond0=bond,
            limit=25,
            offset=offset,
        )
    except Exception as exc:
        st.error(f"Atlas query failed: {exc}")
        st.stop()

    st.caption(
        "One row per physical site. Evidence records and distinct "
        "PSM IDs are reported separately."
    )
    show_table("site_page", sites, "stg_sites_page")

    options = [str(x["site_id"]) for x in sites]

    chosen_site = st.selectbox(
        "Choose a site from this page",
        options=options,
        index=0 if options else None,
    )

    manual_site = st.text_input(
        "Or enter an exact site_id",
        value="",
    ).strip()

    site_id = manual_site or chosen_site

    if site_id:
        st.subheader("Analytical events at selected site")
        st.code(str(site_id))
        events = model.events(site_id)
        show_table("site_events", events, "stg_site_events")

        event_options = [str(x["event_id"]) for x in events]
        selected_event = st.selectbox(
            "Choose analytical event",
            options=event_options,
            index=0 if event_options else None,
        )

        if selected_event:
            st.subheader("Event-level identification evidence")
            st.caption(
                "Each row preserves event_id, mapping_id, psm_id "
                "and attribution_ordinal. Multiple mappings are not "
                "counted as independent physical sites."
            )

            ev_offset = int(st.number_input(
                "Evidence page offset",
                min_value=0,
                step=50,
                value=0,
            ))
            evidence = model.evidence(selected_event, ev_offset)
            show_table("event_evidence", evidence, "stg_event_evidence")

            st.subheader("Original lineage records")
            lin_offset = int(st.number_input(
                "Lineage page offset",
                min_value=0,
                step=50,
                value=0,
            ))
            lineage = model.lineage(selected_event, lin_offset)
            show_table("event_lineage", lineage, "stg_event_lineage")

            st.subheader("Upstream PSM provenance")

            psm_ids = [r["psm_id"] for r in evidence]
            psm_rows = model.linked_rows("psm", "psm_id", psm_ids)

            if psm_rows["available"]:
                show_table(
                    "upstream_psm",
                    psm_rows["rows"],
                    "stg_upstream_psm",
                )
                if psm_rows["truncated"]:
                    st.warning("PSM lookup limited to 100 source rows.")
            else:
                st.info("Native PSM schema does not expose psm_id lookup.")

            st.subheader("Peptidoform provenance")

            pf_ids = [r["peptidoform_id"] for r in evidence]
            pf_rows = model.linked_rows(
                "peptidoform", "peptidoform_id", pf_ids
            )

            if pf_rows["available"]:
                show_table(
                    "upstream_peptidoform",
                    pf_rows["rows"],
                    "stg_peptidoforms",
                )
                if pf_rows["truncated"]:
                    st.warning("Peptidoform lookup limited to 100 rows.")
            else:
                st.info("Peptidoform lookup unavailable in native schema.")

with tab_audit:
    st.subheader("Native relationship integrity")

    if st.button("Run relationship audit"):
        with st.spinner("Checking native relationships..."):
            audit = model.atlas.relation_audit()
        st.json(audit)

        if all(value == 0 for value in audit.values()):
            st.success("All four relationship checks passed.")
        else:
            st.error("Nonzero relationship violations detected.")

    if st.button("Verify original database SHA256"):
        actual = sha256(db)

        if actual == digest:
            st.success("Original SQLite bytes unchanged.")
        else:
            st.error("Database SHA256 mismatch. Stop using this snapshot.")

    st.caption(
        "This interface does not recalculate FDR, alter SQLite, "
        "repair input records or change scientific revision."
    )
