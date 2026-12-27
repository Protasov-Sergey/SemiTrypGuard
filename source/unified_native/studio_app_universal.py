"""Stage 3.9: interactive joint motifs, matched references, and evidence drilldown.

The deployment/runtime is still the controlled local Streamlit prototype.
This file deliberately does not implement uploads, users or remote execution.
"""

import sys
from pathlib import Path
# Product provenance overlay precedes frozen UI modules.
import os
import hashlib
import json
import os

import ux_design as design
import product_reporting as reporting
import science_visual as sv
import stage60c_presentation as visual
import streamlit as st
from .stage39_ui import render_advanced
from .stage41_2_ui import render_known_sites, load_bundle as load_bundle_for_diagnostics

from .stage38_viewmodel import MotifExplorerViewModel
from .stage37_reader import ProtocolSettings
from .stage37_presentation import protocol_heatmap_svg
from .stage38_presentation import (
    pair_difference_svg, profile_logo_svg, ranked_pairs,
)
from .stage35_reader import parse_motif
from .stage34_presentation import label_for_class, protein_track_html
from .stage34_1_presentation import (
    evidence_detail_rows, evidence_table_rows, protein_name, site_table_rows,
)
from .stage35_presentation import frequency_logo_svg, motif_site_table_rows
from .stage36_presentation import (
    composition_heatmap_svg, svg_for_streamlit, top_composition_shifts,
)
from .stage36_2_state import (
    SECTIONS, background_request_is_current, profile_signature,
    remember_background_request, starting_motif_filters, submit_motif_profile,
)
from .native_reader import sha256




@st.cache_resource(show_spinner="Checking the study...")
def open_model(db, digest, revision):
    # The SHA256 verification is costly for the full DB, so instantiate once
    # per distinct path/hash/revision, not on every widget interaction.
    return MotifExplorerViewModel(db, digest, revision)


def native_config(model):
    with model.atlas.connect() as con:
        d = json.loads(con.execute("SELECT value FROM meta WHERE key='summary'").fetchone()[0])
    if d.get("import_contract") != "universal-native-1":
        raise ValueError("Expected universal-native-1; use the original Studio for historical stores")
    return d["parameters"]


@st.cache_data(show_spinner="Building a site-weighted motif profile...")
def cached_motif_catalog(db, digest, revision, event_class, protein_query,
                         motif, hide_decoys):
    model = open_model(db, digest, revision)
    return model.motif_catalog(
        event_class=event_class, protein_query=protein_query,
        motif=motif, hide_decoys=hide_decoys,
    )


@st.cache_data(show_spinner="Enumerating source-scoped background opportunities...")
def cached_opportunity_comparison(db, digest, revision, event_class,
                                  protein_query, motif, hide_decoys):
    model = open_model(db, digest, revision)
    catalog = cached_motif_catalog(
        db, digest, revision, event_class, protein_query, motif, hide_decoys,
    )
    return model.opportunity_comparison(catalog)



@st.cache_data(show_spinner="Enumerating trypsin-constrained sequence opportunities...")
def cached_protocol_comparison(db, digest, revision, event_class, protein_query,
                               motif, hide_decoys, min_len, max_len, missed,
                               preproline, require_nontryptic, proximity):
    model = open_model(db, digest, revision)
    catalog = cached_motif_catalog(
        db, digest, revision, event_class, protein_query, motif, hide_decoys,
    )
    settings = ProtocolSettings(
        min_length=min_len, max_length=max_len,
        max_missed_cleavages=missed, allow_preproline=preproline,
        require_nontryptic_boundary=require_nontryptic,
        match_tryptic_proximity=proximity,
        allow_initiator_m_clip=native_config(model)["digestion"]["clip_nterm_m"],
    )
    return model.protocol_comparison(catalog, settings)


@st.cache_data(show_spinner="Comparing observed motifs with theoretical opportunities...")
def cached_motif_explorer(db, digest, revision, event_class, protein_query,
                          hide_decoys, min_len, max_len, missed, preproline,
                          require_nontryptic, proximity, inspected_motif):
    model = open_model(db, digest, revision)
    # Deliberately do NOT apply the inspected motif to the baseline.
    # Conditioning F|S on F|S would force its frequency to 100% on both sides.
    catalog = cached_motif_catalog(
        db, digest, revision, event_class, protein_query, None, hide_decoys,
    )
    settings = ProtocolSettings(
        min_length=min_len, max_length=max_len,
        max_missed_cleavages=missed, allow_preproline=preproline,
        require_nontryptic_boundary=require_nontryptic,
        match_tryptic_proximity=proximity,
        allow_initiator_m_clip=native_config(model)["digestion"]["clip_nterm_m"],
    )
    # The Stage 3.7 unrestricted baseline is expensive to regenerate.
    # Cache it independently of the newly inspected motif.
    baseline = cached_protocol_comparison(
        db, digest, revision, event_class, protein_query, None,
        hide_decoys, min_len, max_len, missed, preproline,
        require_nontryptic, proximity,
    )
    return model.explore_motifs(catalog, settings, inspected_motif, baseline)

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
    with st.expander("What is included in the export?"):
        st.caption(
            "Downloads contain the current results page only. The ZIP includes "
            "both CSV and JSON; JSON records the study's source hash, "
            "scientific revision, and the active view filters."
        )


def show_detail(model, selected, site, technical):
    """Make biological coordinates primary; retain technical IDs in detail."""
    accession = site["accession"] or "Unresolved protein reference"
    pos = site["bond0"]
    st.subheader(protein_name(site.get("accession"), site.get("description")))
    st.write(f"Cleavage bond {pos}")
    if site.get("description"):
        pass  # full FASTA description remains in record and exports
    if site.get("is_decoy") == 1:
        st.warning("This protein is marked as a decoy in the source reference.")
    elif site.get("is_decoy") is None:
        st.caption("Target/decoy status is unavailable for this reference.")

    st.metric("Supporting spectra (distinct PSMs)", selected["n_distinct_psm_ids"])
    design.caution(st, "PSMs are identification support, not independent biological replicates.")

    if site["context_status"] == "sequence_located":
        st.markdown("**Recorded sites across this protein**")
        track = model.protein_track(site["site_id"])
        protein_svg = sv.protein_svg(track["sites"], site["sequence_length"], site["site_id"], site["bond0"], site["cleavage_pair"])
        if protein_svg:
            design.plot(st, protein_svg, 'protein')
            st.download_button("Download protein map (SVG)", protein_svg, file_name="protein_map.svg", mime="image/svg+xml", key="protein_map_"+site["site_id"])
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
        context_svg = sv.context_svg(left, right)
        if context_svg:
            design.plot(st, context_svg, 'context')
            st.download_button("Download sequence context (SVG)", context_svg, file_name="sequence_context.svg", mime="image/svg+xml", key="sequence_context_"+site["site_id"])
        with technical:
            st.code(f"…{left} | {right}…", language=None)
        st.caption(
            f'P1|P1′ = {site["cleavage_pair"]}; bond0 = {pos}; '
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

    with technical:
        st.markdown("**Technical details: record identity and traceability**")
        st.write("Mapping evidence rows:", selected["n_evidence_records"], "Analytical events:", selected["n_events"])
        st.caption(
            "PSM count is identification support, not a count of independent "
            "biological replicates. Evidence rows can share a PSM. On a filtered "
            "results page these counts refer to the selected event class; an "
            "advanced exact-ID lookup reports all classes."
        )
        st.write("Full protein reference:", accession)
        st.write("Site ID:", site["site_id"])
        st.write("Internal protein ID:", site["protein_id"])
        st.write("Reference source ID:", site["reference_source_id"])
        st.write("Site coordinate (bond0):", site["bond0"])
        st.write("Sequence context status:", site["context_status"])


def render(context):
    db = context.db
    digest = context.digest
    revision = context.revision

    design.apply(st)
    design.kicker(st,design.display_study_name(context.name))

    if not all((db, digest, revision)):
        st.error(
            "This study is not configured. Ask the person maintaining the "
            "installation to connect a verified native dataset."
        )
        st.stop()

    try:
        model = open_model(db, digest, revision)
        overview = model.overview()
        cfg = native_config(model)
    except Exception as exc:
        st.error("The verified study could not be opened. No data were changed.")
        with st.expander("Technical diagnostic for the administrator"):
            st.exception(exc)
        st.stop()



    if overview.get("constructed_fixture"):
        design.note(st, "Synthetic example. Not experimental data or measured confidence.")

    counts = overview["counts"]

    motif_classes = [row["end_class"] for row in model.event_class_totals()]
    if "stage35_filters" not in st.session_state:
        st.session_state["stage35_filters"] = starting_motif_filters(motif_classes)
    motif_filters = st.session_state["stage35_filters"]

    # The prior st.tabs() had no tracked active state and could jump back to the
    # first tab during reruns triggered by form submissions and long computations.
    # Horizontal radio is supported by older Streamlit builds and its stable key
    # keeps the selected workspace on every rerun, including background builds.
    reporting.preserve_analysis_widgets(st)
    active_section = design.workspace_nav(st,
        SECTIONS[:3] + ("Protocol-aware background", "Motif explorer", "Advanced motif analysis", "Known cleavage sites") + SECTIONS[3:],
        None,
    )

    if active_section == "Methods":
        reporting.preserve_analysis_widgets(st)
        reporting.methods(st, context, cfg)
        return

    main_results = st.container()
    technical = st.container() if active_section == "Known cleavage sites" else st.expander("Technical details & reproducibility", expanded=False)
    with main_results:
        if active_section == "Explore cleavage sites":
            st.header("Find and inspect a cleavage site")
            design.help_panel(st, active_section, "Start with a protein name/accession or an observed peptide. "
                "Choose a site to inspect its sequence, mapped evidence and "
                "original records. No programming knowledge is required.", details=['Table names are shortened for readability. Downloads retain full accessions, source descriptions and all original identifiers.', 'Event class is the recorded source classification; it is not a validated protease-specificity label.', "PSM IDs are shortened only in this table. Full IDs and ProForma annotations are available below and in both download formats. 'Not recorded' is not equivalent to an unmodified peptide."])

            available_classes = [r["end_class"] for r in model.event_class_totals()]
            if "stage34_filters" not in st.session_state:
                st.session_state["stage34_filters"] = {
                    "protein_query": None, "peptide_fragment": None,
                    "bond0": None, "hide_decoys": True,
                    "event_class": "semi_N" if "semi_N" in available_classes else None,
                }
            if "stage34_page" not in st.session_state:
                st.session_state["stage34_page"] = 1
            current_search = st.session_state["stage34_filters"]
            for state_key, initial in (
                ("stage36_2_search_protein", current_search["protein_query"] or ""),
                ("stage36_2_search_peptide", current_search["peptide_fragment"] or ""),
                ("stage36_2_search_bond", "" if current_search["bond0"] is None
                 else str(current_search["bond0"])),
                ("stage36_2_search_class", current_search["event_class"]),
                ("stage36_2_search_decoys", current_search["hide_decoys"]),
            ):
                if state_key not in st.session_state:
                    st.session_state[state_key] = initial

            with st.form("stage34_site_search"):
                col_a, col_b, col_c = st.columns([2, 2, 1])
                protein_query = col_a.text_input(
                    "Protein accession or name", placeholder="e.g. P12345 or KLK7",
                    key="stage36_2_search_protein",
                )
                fragment = col_b.text_input(
                    "Observed peptide contains", placeholder="e.g. PEPTIDE",
                    key="stage36_2_search_peptide",
                )
                bond_text = col_c.text_input(
                    "Bond position (optional)", placeholder="e.g. 231",
                    key="stage36_2_search_bond",
                )
                class_options = [None] + available_classes
                col_class, col_decoys = st.columns([2, 2])
                event_class = col_class.selectbox(
                    "Event class", class_options,
                    key="stage36_2_search_class",
                    format_func=lambda name: (
                        "All recorded classes" if name is None else label_for_class(name)
                    ),
                )
                hide_decoys = col_decoys.checkbox(
                    "Hide explicitly marked decoys",
                    help="Unknown target/decoy status remains visible and labelled.",
                    key="stage36_2_search_decoys",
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
                    f"{matched_site_count:,} matching physical sites. "
                    "25 sites per page; counts respect the selected event class. "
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
                display_rows = site_table_rows(sites)
                st.dataframe(display_rows, hide_index=True, use_container_width=True)
                pass  # moved to page guide
                download_page(
                    model, "annotated_site_page", sites,
                    f"stg_stage34_1_sites_page_{page}",
                    {**filters, "page": page, "total_matching_sites": matched_site_count},
                )

                by_id = {row["site_id"]: row for row in sites}
                site_id = st.selectbox(
                    "Select a site to inspect", options=list(by_id),
                    format_func=lambda key: (
                        f'{protein_name(by_id[key].get("accession"), by_id[key].get("description"))} '
                        f'/ bond {by_id[key]["bond0"]} '
                        f' / {by_id[key]["n_distinct_psm_ids"]} PSM IDs'
                    ),
                )
                with technical:
                    st.markdown('**Open by exact site ID (advanced)**')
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
                        show_detail(model, selected, site, technical)

                    if st.checkbox("Show peptide and spectrum evidence", key="ux_site_evidence"):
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
                                    f'{label_for_class(event_by_id[key]["end_class"])}; '
                                    f'{event_by_id[key]["n_distinct_psm_ids"]} PSM IDs; '
                                    f'{event_by_id[key]["n_evidence_records"]} evidence rows'
                                ),
                            )
                            event = event_by_id[event_id]
                            pass  # moved to page guide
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
                                st.dataframe(
                                    evidence_table_rows(evidence), hide_index=True,
                                    use_container_width=True,
                                )
                                pass  # moved to page guide
                                with technical:
                                    st.markdown('**Full PSM IDs, modifications and mapping details**')
                                    st.dataframe(
                                        evidence_detail_rows(evidence), hide_index=True,
                                        use_container_width=True,
                                    )
                                    selected_psm = st.selectbox("Inspect reported identification", list(dict.fromkeys(x["psm_id"] for x in evidence)), key="u_psm_"+event_id)
                                    with model.atlas.connect() as con:
                                        row = con.execute("SELECT normalized_json,primary_status,derived_ntt,upstream_source_verified FROM universal_identification WHERE psm_id=?",(selected_psm,)).fetchone()
                                        alternatives = [dict(x) for x in con.execute("SELECT accession,mapping_status,occurrences_json FROM universal_alternative WHERE psm_id=? ORDER BY ordinal",(selected_psm,))]
                                    if row:
                                        st.json({**dict(row), "normalized_json":json.loads(row["normalized_json"])}, expanded=False)
                                    st.caption("Reported alternative occurrences, not promoted to sites.")
                                    st.dataframe(alternatives, hide_index=True)
                                download_page(
                                    model, "event_evidence_page", evidence,
                                    "stg_stage34_1_evidence_"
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

                            with technical:
                                st.markdown('**Original records and provenance**')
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

        if active_section == "Cleavage motifs":
            st.header("Explore recorded cleavage motifs")
            design.help_panel(st, active_section, "A descriptive, site-weighted view of amino acids around observed "
                "peptide boundaries. Each physical site is counted once for the "
                "selected recorded class. No protease is assigned.", details=['Motif notation: F|S = exact pair; F|X = F followed by any residue; F|!F = F followed by any residue **except F**. The `|` cleavage-bond marker is required. For a one-sided search use `F|` or `|S`.', 'Frequency-scaled sequence logo: letter height is proportional to its fraction among complete P4–P4′ windows. This is not an information-content logo, an enrichment test or evidence of specific protease activity.'])
            current = st.session_state["stage35_filters"]
            # Stable widget identities: do not feed the changing committed profile as
            # `value=` to anonymous text_input widgets. That causes every-second-submit
            # behavior on some Streamlit versions when a default changes on rerun.
            for state_key, initial in (
                ("stage36_2_form_class", current.get("event_class")),
                ("stage36_2_form_motif", current.get("motif") or ""),
                ("stage36_2_form_protein", current.get("protein_query") or ""),
                ("stage36_2_form_decoys", current.get("hide_decoys", True)),
            ):
                if state_key not in st.session_state:
                    st.session_state[state_key] = initial
            with st.form("stage35_motif_search"):
                col_a, col_b = st.columns(2)
                class_values = [None] + motif_classes
                motif_class = col_a.selectbox(
                    "Recorded event class", class_values,
                    key="stage36_2_form_class",
                    format_func=lambda cls: (
                        "All recorded classes (deduplicated sites)" if cls is None
                        else label_for_class(cls)
                    ),
                )
                motif_pattern = col_b.text_input(
                    "Bond-anchored motif (optional)",
                    key="stage36_2_form_motif", placeholder="e.g. F|S, F|X, F|!F",
                    help="Use | for the recorded cleavage bond. X means any single "
                         "existing amino acid (including F in F|X). !F explicitly "
                         "means any amino acid except F. At most four residue "
                         "positions on each side.",
                )
                col_protein, col_decoy = st.columns(2)
                motif_protein = col_protein.text_input(
                    "Protein accession or gene (optional)",
                    key="stage36_2_form_protein",
                    placeholder="e.g. KLK7",
                )
                motif_hide_decoys = col_decoy.checkbox(
                    "Hide explicitly marked decoys",
                    key="stage36_2_form_decoys",
                )
                motif_submit = st.form_submit_button(
                    "Build motif profile", type="primary", use_container_width=True,
                )
            pass  # moved to page guide
            if motif_submit:
                try:
                    submit_motif_profile(
                        st.session_state, event_class=motif_class,
                        motif=motif_pattern, protein_query=motif_protein,
                        hide_decoys=motif_hide_decoys,
                    )
                except ValueError as exc:
                    st.error(f"Invalid motif: {exc}. The previous valid profile is retained.")
                else:
                    pass  # applied filters are displayed below
            motif_filters = st.session_state["stage35_filters"]
            st.caption(
                "Applied profile: "
                f'{motif_filters["event_class"] or "all classes"}; '
                f'motif {motif_filters["motif"] or "unrestricted"}; '
                f'protein {motif_filters["protein_query"] or "all"}. '
                ""
            )
            try:
                catalog = cached_motif_catalog(
                    db, digest, revision, motif_filters["event_class"],
                    motif_filters["protein_query"], motif_filters["motif"],
                    motif_filters["hide_decoys"],
                )
            except Exception as exc:
                st.error(f"The motif profile could not be built: {exc}")
                st.stop()

            c1, c2, c3 = st.columns(3)
            c1.metric("Selected physical sites", catalog["n_selected_distinct_physical_sites"])
            c2.metric("Complete P4–P4′ windows", catalog["n_full_window_sites"])
            c3.metric("Source-scoped proteins", catalog["n_distinct_source_scoped_proteins"])
            design.caution(st, "Frequency logo: complete P4–P4′ windows only. Partial and terminal sites remain in the full export.")
            with technical:
                st.markdown('**Selection coverage and exclusions**')
                st.caption(
                    f'{catalog["n_candidate_sites_before_motif"]:,} candidate sites before motif matching. '
                    "The logo uses only sites with all four residues on both sides; "
                    "partial and terminal contexts remain available below."
                )
                status = catalog["context_status_counts"]
                if any(key != "sequence_located" for key in status):
                    st.dataframe(
                        [{"Recorded status": name, "Sites": number}
                         for name, number in status.items()],
                        hide_index=True, use_container_width=True,
                    )
                st.caption(
                    f'{catalog["n_partial_window_sites"]} sites have partial internal windows; '
                    f'{catalog["n_terminal_boundary_sites"]} are at native protein boundaries. '
                    "These are excluded from the complete-window logo."
                )

            if catalog["n_full_window_sites"]:
                logo = sv.logo(frequency_logo_svg(
                    catalog["frequencies"], catalog["n_full_window_sites"],
                ))
                # Native SVG images follow the container's aspect ratio. The former
                # fixed-height iframe cropped the 0-axis and P-position labels at
                # some browser widths and print scales.
                design.plot(st, logo, 'sequence_logo')
                pass  # moved to page guide
                st.download_button(
                    "Download sequence logo (SVG)", data=logo,
                    file_name="stg_stage35_1_sequence_logo.svg",
                    mime="image/svg+xml", key="stage35_1_logo_svg",
                )
                with technical:
                    st.markdown('**Exact amino-acid frequencies (all observed letters)**')
                    st.dataframe(
                        catalog["frequencies"], hide_index=True,
                        use_container_width=True,
                    )
            else:
                st.info(
                    "No complete eight-residue windows matched. Sites and context "
                    "statuses are still available below. Broaden the motif filter "
                    "or choose another event class."
                )

            if catalog["records"]:
                st.download_button(
                    "Download motif sites + position frequencies (CSV + JSON ZIP)",
                    data=model.export_motif_zip(catalog),
                    file_name="stg_stage35_motif_profile.zip",
                    mime="application/zip", key="stage35_export",
                )
                design.method_note(st,'The ZIP contains four files: full matching site IDs and position-frequency tables in CSV and JSON, with the source SHA256, revision, scope and all active filters.')
                if st.checkbox("Show matching site and evidence", key="ux_profile_evidence"):
                    st.subheader("Inspect a matching site")
                    per_page = 25
                    n_pages = max(1, (len(catalog["records"]) + per_page - 1) // per_page)
                    if "stage35_page" not in st.session_state:
                        st.session_state["stage35_page"] = 1
                    st.session_state["stage35_page"] = min(
                        st.session_state["stage35_page"], n_pages,
                    )
                    result_page = int(st.number_input(
                        "Motif results page", min_value=1, max_value=n_pages,
                        step=1, key="stage35_page",
                    ))
                    this_page = catalog["records"][
                        (result_page - 1) * per_page:result_page * per_page
                    ]
                    design.table(st, "View matching sites table",
                        motif_site_table_rows(this_page), hide_index=True, use_container_width=True)
                    keyed = {row["site_id"]: row for row in this_page}
                    chosen_site = st.selectbox(
                        "Inspect a matching site and its original peptide evidence",
                        options=list(keyed),
                        format_func=lambda key: (
                            f'{keyed[key]["accession"] or "Unknown reference"} '
                            f'/ bond {keyed[key]["bond0"]}; '
                            f'{keyed[key]["window_P4_P4p"] or keyed[key]["context_status"]}'
                        ),
                    )
                    chosen_row = keyed[chosen_site]
                    st.markdown("**Recorded protein and peptide context**")
                    st.write(protein_name(chosen_row.get("accession"),chosen_row.get("description")))
                    st.code(chosen_row["window_P4_P4p"] or chosen_row["context_status"], language=None)
                    with technical:
                        st.markdown('**Full source identity**')
                        st.write("Site ID:", chosen_site)
                        st.write("Protein ID:", chosen_row["protein_id"])
                        st.write("Reference source ID:", chosen_row["reference_source_id"])
                        st.write("Bond coordinate (bond0):", chosen_row["bond0"])
                    n_linked = model.count_events_for_site(
                        chosen_site, event_class=motif_filters["event_class"],
                    )
                    event_page = int(st.number_input(
                        "Matching analytical events page", min_value=1,
                        max_value=max(1, (n_linked + 24) // 25), step=1,
                        key=f"stage35_event_page_{chosen_site}",
                    ))
                    linked_events = model.events_for_site(
                        chosen_site, event_class=motif_filters["event_class"],
                        limit=25, offset=(event_page - 1) * 25,
                    )
                    if linked_events:
                        event_by_id = {row["event_id"]: row for row in linked_events}
                        selected_event = st.selectbox(
                            "Inspect recorded event", options=list(event_by_id),
                            format_func=lambda key: (
                                f'{label_for_class(event_by_id[key]["end_class"])}; '
                                f'{event_by_id[key]["n_distinct_psm_ids"]} PSM IDs'
                            ),
                            key=f"stage35_event_{chosen_site}",
                        )
                        n_evidence = event_by_id[selected_event]["n_evidence_records"]
                        ev_page = int(st.number_input(
                            "Peptide evidence page", min_value=1,
                            max_value=max(1, (n_evidence + 49) // 50), step=1,
                            key=f"stage35_evidence_page_{selected_event}",
                        ))
                        linked_evidence = model.event_evidence_display(
                            selected_event, offset=(ev_page - 1) * 50,
                        )
                        st.dataframe(
                            evidence_table_rows(linked_evidence), hide_index=True,
                            use_container_width=True,
                        )
                        with technical:
                            st.markdown('**Full PSM IDs and mapping attributions**')
                            st.dataframe(
                                evidence_detail_rows(linked_evidence), hide_index=True,
                                use_container_width=True,
                            )
                        st.caption(
                            f"Showing evidence page {ev_page} of "
                            f"{max(1, (n_evidence + 49) // 50)}. "
                            "The primary cleavage-site tab also offers native lineage "
                            "and upstream source-record inspection."
                        )
                    else:
                        st.info("No event rows found for the selected class and site.")
            else:
                st.info("No recorded sites match the motif filter.")

        if active_section == "Background comparison":
            st.header("Observed motifs vs protein-matched opportunities")
            design.help_panel(st, active_section, "Compare the observed P4–P4′ composition with all eligible internal "
                "bond windows in the same source-scoped proteins. For each protein, "
                "the expected contribution is weighted by that protein's number of "
                "selected complete-window sites. Active motif constraints are applied "
                "to the reference windows as well as the observed sites.", details=['Composition-only descriptive reference. Uniform internal bonds do not model trypsin cleavage, MS peptide observability, sampling, or protease specificity. Differences are not p-values or evidence for endogenous proteolysis.', 'This comparison is retained for the active filters across workspace switches. Recompute only after changing filters.', 'Each cell is the observed residue frequency minus its exact protein-matched opportunity frequency, in percentage points. Plum is relatively more frequent; bronze is less. Fixed positions in a searched motif will normally be zero.'])
            design.caution(st, "Protein-matched sequence reference: not a significance test, MS observability model, or evidence of protease activity.")
            active = profile_signature(motif_filters)
            visual.scope(st,"Active motif profile", {
                "Recorded class": motif_filters["event_class"] or "All classes",
                "Motif": motif_filters["motif"] or "Unrestricted",
                "Protein search": motif_filters["protein_query"] or "All proteins",
                "Hide decoys": motif_filters["hide_decoys"],
            })
            if st.button(
                "Compute protein-matched opportunity reference",
                type="primary", key="stage36_build_background",
            ):
                remember_background_request(st.session_state, motif_filters)

            if not background_request_is_current(st.session_state, motif_filters):
                st.info(
                    "Build the reference for the current motif filters. If you edit "
                    "the motif above, compute again to refresh the comparison."
                )
            else:
                try:
                    background = cached_opportunity_comparison(
                        db, digest, revision, *active,
                    )
                except Exception as exc:
                    st.error(f"Could not compute a matched opportunity reference: {exc}")
                else:
                    pass  # moved to page guide
                    reporting.remember(st,"Protein-matched background",background)
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Observed complete-window sites",
                              background["n_observed_complete_sites"])
                    c2.metric("Matched source-scoped proteins",
                              background["n_selected_source_scoped_proteins"])
                    c3.metric("Motif-eligible background bonds",
                              f'{background["n_motif_constrained_opportunities"]:,}')
                    with technical:
                        st.markdown('**Reference population and excluded windows**')
                        st.caption(
                            f'{background["n_all_internal_bond_opportunities"]:,} '
                            "total complete-window internal bonds before motif matching. "
                            f'{background["n_observed_partial_or_terminal_excluded"]:,} '
                            "partial or terminal observed windows excluded from both sides. "
                            "Expected residue counts are calculated exactly; no random "
                            "sampling, pseudocounts or hypothesis tests are used."
                        )
                    svg = sv.composition_svg(background)
                    if svg:
                        design.plot(st, svg_for_streamlit(svg), 'background')
                        pass  # moved to page guide
                        st.download_button(
                            "Download comparison heatmap (SVG)", svg,
                            file_name="stg_stage36_composition_difference.svg",
                            mime="image/svg+xml", key="stage36_heatmap_svg",
                        )
                        st.subheader("Largest descriptive frequency differences")
                        st.write(sv.composition_text(background["comparison_rows"]))
                        reporting.comparison_chart(st,background["comparison_rows"],"background_shifts")
                        with st.expander('View largest composition changes'):
                            st.dataframe(
                                top_composition_shifts(background["comparison_rows"]),
                                hide_index=True, use_container_width=True,
                            )
                        with technical:
                            st.markdown('**Exact quantities for all positions and residues**')
                            st.dataframe(
                                background["comparison_rows"],
                                hide_index=True, use_container_width=True,
                            )
                        with technical:
                            st.markdown('**Protein contributions and opportunity counts**')
                            st.dataframe(
                                background["opportunity_proteins"],
                                hide_index=True, use_container_width=True,
                            )
                        st.download_button(
                            "Download comparison + contributing sites + provenance (ZIP)",
                            model.export_opportunity_zip(background),
                            file_name="stg_stage36_opportunity_comparison.zip",
                            mime="application/zip", key="stage36_export",
                        )
                        design.method_note(st,'Seven files: position comparison, protein opportunities and full selected site IDs in CSV/JSON, plus the methods and source-hash manifest. Ratios are undefined where reference probability is zero; no smoothing is hidden.')
                    else:
                        st.info("No complete windows to compare under these filters.")


        if active_section == "Protocol-aware background":
            st.header("Protocol-aware sequence opportunity reference")
            design.help_panel(st, active_section, "A sensitivity analysis of theoretical semi-tryptic peptide availability. "
                "For each recorded site, look for at least one peptide of the selected "
                "length and missed-cleavage limits that reaches a predicted tryptic "
                "partner terminus. Reference bonds are matched within the exact "
                "protein and to the active motif.", details=['This is a sequence-eligibility proxy, not an empirical MS peptide observability model, a calibrated null test, or evidence of protease activity. The assumed digestion parameters are illustrative and must not be reported as verified experimental settings.', 'The result is preserved while navigating in this browser session. Changing motif filters or digestion settings invalidates it until recalculated.'])
            design.caution(st, "Sequence-eligibility reference: not measured MS observability or evidence of protease activity. Settings are assumptions.")
            if motif_filters["event_class"] not in ("semi_N", "semi_C"):
                st.info(
                    "Select a single Semi-tryptic N terminus or Semi-tryptic C "
                    "terminus class under Cleavage motifs first. Control and "
                    "combined classes have no defined orientation in this model."
                )
            else:
                visual.scope(st,"Applied motif filters", {
                    "Class": motif_filters["event_class"],
                    "Motif": motif_filters["motif"] or "Unrestricted",
                    "Protein": motif_filters["protein_query"] or "All",
                    "Hide decoys": motif_filters["hide_decoys"],
                })
                defaults = {
                    "stage37_min_length": cfg["reference_defaults"]["min_length"],
                    "stage37_max_length": cfg["reference_defaults"]["max_length"],
                    "stage37_missed": cfg["reference_defaults"]["max_missed_cleavages"],
                    "stage37_preproline": cfg["digestion"]["nocut"] == "",
                    "stage37_nontryptic": True,
                    "stage37_proximity": True,
                }
                for name, value in defaults.items():
                    if name not in st.session_state:
                        st.session_state[name] = value
                with st.form("stage37_protocol_settings"):
                    a, b, c = st.columns(3)
                    min_len = int(a.number_input(
                        "Minimum peptide length", min_value=4, max_value=60, step=1,
                        key="stage37_min_length",
                    ))
                    max_len = int(b.number_input(
                        "Maximum peptide length", min_value=4, max_value=60, step=1,
                        key="stage37_max_length",
                    ))
                    missed = int(c.number_input(
                        "Maximum missed cleavages", min_value=0, max_value=5, step=1,
                        key="stage37_missed",
                    ))
                    left, right = st.columns(2)
                    require_nontryptic = left.checkbox(
                        "Require a nontryptic candidate boundary",
                        key="stage37_nontryptic",
                        help="Exclude K/R|not-P at the proposed semi-tryptic boundary.",
                    )
                    proximity = right.checkbox(
                        "Also match proximity to tryptic bonds",
                        key="stage37_proximity",
                        help="Match distance bin 0, 1, 2–3, 4+ or no predicted cut "
                             "within the same source-scoped protein.",
                    )
                    preproline = st.checkbox(
                        "Sensitivity: allow K/R|P as a predicted tryptic cut",
                        key="stage37_preproline",
                        help="Alternative cleavage rule, not a claim that K/R|P "
                             "was observed as a trypsin product.",
                    )
                    build_protocol = st.form_submit_button(
                        "Compute sequence-eligibility reference", type="primary",
                        use_container_width=True,
                    )
                config = (min_len, max_len, missed, preproline,
                          require_nontryptic, proximity)
                signature = (profile_signature(motif_filters), config)
                if build_protocol:
                    try:
                        ProtocolSettings(
                            min_length=min_len, max_length=max_len,
                            max_missed_cleavages=missed, allow_preproline=preproline,
                            require_nontryptic_boundary=require_nontryptic,
                            match_tryptic_proximity=proximity,
                        )
                    except ValueError as exc:
                        st.error(f"Invalid protocol constraints: {exc}")
                    else:
                        st.session_state["stage37_request"] = signature
                if st.session_state.get("stage37_request") != signature:
                    st.info("Compute the reference for the current motif and digestion settings.")
                else:
                    try:
                        comp = cached_protocol_comparison(
                            db, digest, revision, *profile_signature(motif_filters),
                            *config,
                        )
                    except Exception as exc:
                        st.error(f"Protocol-aware comparison could not be calculated: {exc}")
                    else:
                        pass  # moved to page guide
                        reporting.remember(st,"Protocol-aware background",comp)
                        m1, m2, m3, m4 = st.columns(4)
                        m1.metric("Observed complete-window sites", comp[
                            "n_observed_complete_sites_before_eligibility"])
                        m2.metric("Sequence-eligible observed sites", comp[
                            "n_observed_complete_sites"])
                        m3.metric("Observed sites excluded", comp[
                            "n_observed_excluded_by_protocol"])
                        m4.metric("Eligible reference bonds", comp[
                            "n_effective_matched_opportunities"])
                        st.caption(
                            f'{comp["n_selected_source_scoped_proteins"]:,} source-scoped '
                            "proteins contribute to the matched comparison. The "
                            "frequency denominator is eligible observed sites, NOT "
                            "all original observed sites."
                        )
                        with technical:
                            st.markdown('**Excluded observed sites and explicit reasons**')
                            st.write(comp["excluded_reasons"])
                            st.dataframe(comp["excluded_full_sites"],
                                         hide_index=True, use_container_width=True)
                        graph = sv.composition_svg(comp, protocol=True)
                        if graph:
                            design.plot(st, svg_for_streamlit(graph), 'protocol')
                            with st.expander('How the frequency difference is calculated'):
                                st.caption(
                                    "Observed frequency minus expected sequence-eligible "
                                    "opportunity frequency (percentage points), conditioned "
                                    "on active motif and selected within-protein strata. "
                                    "No p-values or protease assignments."
                                )
                            st.download_button(
                                "Download protocol-aware heatmap (SVG)", graph,
                                file_name="stg_stage37_protocol_comparison.svg",
                                mime="image/svg+xml", key="stage37_svg",
                            )
                            st.subheader("Largest descriptive changes")
                            st.write(sv.composition_text(comp["comparison_rows"]))
                            reporting.comparison_chart(st,comp["comparison_rows"],"protocol_shifts")
                            with st.expander('View largest composition changes'):
                                st.dataframe(top_composition_shifts(comp["comparison_rows"]),
                                             hide_index=True, use_container_width=True)
                        else:
                            st.info("No eligible observed sites under these assumptions.")
                        with technical:
                            st.markdown('**Complete position-level comparison**')
                            st.dataframe(comp["comparison_rows"],
                                         hide_index=True, use_container_width=True)
                        with technical:
                            st.markdown('**Protein-level protocol eligibility**')
                            st.dataframe(comp["opportunity_proteins"],
                                         hide_index=True, use_container_width=True)
                        st.download_button(
                            "Download comparison, eligible/excluded sites and provenance (ZIP)",
                            model.export_protocol_zip(comp),
                            file_name="stg_stage37_protocol_comparison.zip",
                            mime="application/zip", key="stage37_zip",
                        )
                        design.method_note(st,'Nine files: four tables in CSV/JSON plus a manifest with source hash, filters, sequence assumptions and interpretation limitations.')

        if active_section == "Motif explorer":
            st.header("Observed cleavage motifs vs protocol-aware reference")
            design.help_panel(st, active_section, "Explore joint P1|P1′ pairs and longer bond-anchored patterns. "
                "A motif is applied AFTER building the unrestricted protein-matched "
                "reference; it never selects its own expected denominator.", details=['Sequence eligibility is an illustrative sensitivity model, not MS detectability or a calibrated statistical null. Differences are descriptive only: no p-values, FDR or protease assignments.', 'The search motif from Cleavage motifs is a suggestion for inspection only. Protocol-aware background uses its own motif-conditioned comparison; this page uses an unrestricted discovery denominator.', 'Expected site counts are fractional reference weights, not detected peptides. Ratios have no p-value or evidence of protease activity.', '17 files: eight complete tables as CSV and JSON plus a manifest with source SHA256, revision, search scope, sequence assumptions, and limitations.', 'The P4–P4′ difference map below is for the **unrestricted baseline**, not the inspected motif. The joint motif results below quantify the inspected combination itself.', 'Each cell compares the frequency of an actual P1|P1′ amino-acid pair with the exact, source-protein-weighted reference frequency. These are co-occurring pairs, not independent position marginals.', 'The display-only count floor is ≥3 observed sites; all 400 P1|P1′ combinations, including zero counts, remain in the export. Ranking is descriptive.', 'Evidence preview is bounded. For complete event pagination and native lineage, open Explore cleavage sites; full matching site IDs are in the export.'])
            if motif_filters["event_class"] not in ("semi_N", "semi_C"):
                st.info(
                    "In Sequence profile, choose semi_N or semi_C, "
                    "then return here. Other event classes have no defined partner direction."
                )
            else:
                visual.scope(st,"Discovery reference scope", {
                    "Recorded class": motif_filters["event_class"],
                    "Source protein filter": motif_filters["protein_query"] or "All proteins",
                    "Hide explicit decoys": motif_filters["hide_decoys"],
                    "Baseline motif": "Unrestricted (intentional)",
                    "Motif selected on Cleavage motifs page": (
                        motif_filters["motif"] or "None"
                    ),
                })
                pass  # moved to page guide
                # Streamlit may discard widget-bound keys while another workspace
                # is selected. Durable committed settings live under a non-widget key.
                saved = st.session_state.get(
                    "stage38_saved_config", (cfg["reference_defaults"]["min_length"], cfg["reference_defaults"]["max_length"], cfg["reference_defaults"]["max_missed_cleavages"], cfg["digestion"]["nocut"] == "", True, True),
                )
                defaults = {
                    "stage38_min_length": saved[0], "stage38_max_length": saved[1],
                    "stage38_missed": saved[2], "stage38_preproline": saved[3],
                    "stage38_nontryptic": saved[4], "stage38_proximity": saved[5],
                }
                for name, default in defaults.items():
                    if name not in st.session_state:
                        st.session_state[name] = default
                with st.form("stage38_reference_settings"):
                    with st.expander("Sequence-eligibility assumptions", expanded=False):
                        a, b, c = st.columns(3)
                        min_len = int(a.number_input(
                            "Minimum peptide length", min_value=4, max_value=60,
                            step=1, key="stage38_min_length",
                        ))
                        max_len = int(b.number_input(
                            "Maximum peptide length", min_value=4, max_value=60,
                            step=1, key="stage38_max_length",
                        ))
                        missed = int(c.number_input(
                            "Maximum missed cleavages", min_value=0, max_value=5,
                            step=1, key="stage38_missed",
                        ))
                        x, y = st.columns(2)
                        require_nontryptic = x.checkbox(
                            "Require a nontryptic candidate boundary",
                            key="stage38_nontryptic",
                        )
                        proximity = y.checkbox(
                            "Match distance to predicted tryptic cuts",
                            key="stage38_proximity",
                        )
                        preproline = st.checkbox(
                            "Sensitivity: permit K/R|P as a tryptic cut",
                            key="stage38_preproline",
                        )
                    build_landscape = st.form_submit_button(
                        "Compute motif landscape", type="primary",
                        use_container_width=True,
                    )
                config = (min_len, max_len, missed, preproline,
                          require_nontryptic, proximity)
                reference_signature = (
                    motif_filters["event_class"], motif_filters["protein_query"],
                    motif_filters["hide_decoys"], config,
                )
                if build_landscape:
                    try:
                        ProtocolSettings(
                            min_length=min_len, max_length=max_len,
                            max_missed_cleavages=missed, allow_preproline=preproline,
                            require_nontryptic_boundary=require_nontryptic,
                            match_tryptic_proximity=proximity,
                        )
                    except ValueError as exc:
                        st.error(f"Invalid sequence settings: {exc}")
                    else:
                        st.session_state["stage38_saved_config"] = config
                        st.session_state["stage38_reference_signature"] = reference_signature
                if st.session_state.get("stage38_reference_signature") != reference_signature:
                    st.info(
                        "Compute the motif landscape for this recorded class, protein "
                        "scope and sequence settings. Changing any of them invalidates "
                        "the previous result."
                    )
                else:
                    if "stage38_query_text" not in st.session_state:
                        st.session_state["stage38_query_text"] = (
                            st.session_state.get("stage38_committed_query")
                            or motif_filters["motif"] or "F|S"
                        )
                    with st.form("stage38_motif_inspection"):
                        query_text = st.text_input(
                            "Inspect a specific bond-anchored motif",
                            key="stage38_query_text", placeholder="e.g. F|S, V|S, F|X, F|!F",
                            help=(
                                "F|S exact; F|X wildcard including F|F; F|!F excludes "
                                "F at P1′; F| and |S are one-sided. P4–P4′ supported."
                            ),
                        )
                        inspect_clicked = st.form_submit_button(
                            "Inspect this motif", type="primary",
                            use_container_width=True,
                        )
                    if inspect_clicked:
                        try:
                            normalized = parse_motif(query_text)
                        except ValueError as exc:
                            st.error(f"Invalid motif: {exc}. Previous valid result retained.")
                        else:
                            st.session_state["stage38_committed_query"] = normalized
                            # A newly committed motif has a different site/event
                            # option universe; do not carry an invalid old selection.
                            st.session_state.pop("stage38_selected_site", None)
                            st.success(
                                f'Inspection updated: {normalized or "unrestricted"}. '
                                "The baseline denominator did not change."
                            )
                    query = st.session_state.get("stage38_committed_query")
                    st.caption(
                        f'**Applied inspected motif:** {query or "Unrestricted"}; '
                        "One count per physical site."
                    )
                    try:
                        exploration = cached_motif_explorer(
                            db, digest, revision,
                            motif_filters["event_class"], motif_filters["protein_query"],
                            motif_filters["hide_decoys"], *config, query,
                        )
                    except Exception as exc:
                        st.error(f"Motif exploration could not be calculated: {exc}")
                        with technical:
                            st.markdown('**Read-only diagnostic**')
                            st.exception(exc)
                    else:
                        reporting.remember(st,"Motif explorer",exploration)
                        st.subheader(
                            f'Motif detail: {exploration["inspected_motif"] or "unrestricted"}'
                        )
                        q1, q2, q3, q4 = st.columns(4)
                        q1.metric("Observed sites",
                                  exploration["n_query_observed_sites"])
                        q2.metric("Expected weight",
                                  f'{exploration["expected_query_sites_exact"]:.3f}')
                        q3.metric("Observed − expected (pp)",
                                  f'{exploration["query_difference_percentage_points"]:+.3f}'
                                  if exploration["query_difference_percentage_points"] is not None
                                  else "Undefined")
                        q4.metric("Observed / expected",
                                  f'{exploration["query_observed_to_expected_ratio"]:.3f}'
                                  if exploration["query_observed_to_expected_ratio"] is not None
                                  else "Undefined")
                        pass  # moved to page guide
                        design.ratio_summary(st, exploration["query_observed_to_expected_ratio"], exploration["n_query_observed_sites"], exploration["expected_query_sites_exact"])
                        reporting.motif_chart(st,exploration)
                        st.download_button(
                            "Download full motif analysis, site IDs and provenance (ZIP)",
                            model.export_explorer_zip(exploration),
                            file_name="stg_stage38_motif_explorer.zip",
                            mime="application/zip", key="stage38_export",
                        )
                        pass  # moved to page guide
                        with technical:
                            st.markdown('**Reference population and eligibility**')
                            m1, m2, m3, m4 = st.columns(4)
                            m1.metric("Sequence-eligible observed sites",
                                      exploration["n_eligible_observed_sites"])
                            m2.metric("Excluded observed sites",
                                      exploration["n_excluded_observed_sites"])
                            m3.metric("Matched reference bonds",
                                      f'{exploration["n_reference_bonds"]:,}')
                            m4.metric("Contributing source-scoped proteins",
                                      exploration["n_source_scoped_proteins"])
                            st.caption(
                                f'{exploration["n_full_window_sites_before_eligibility"]:,} '
                                "complete recorded P4–P4′ windows before protocol "
                                "eligibility. The denominator for motif prevalence is "
                                f'{exploration["n_eligible_observed_sites"]:,} eligible sites.'
                            )
                        result_view = design.result_view(st, "ux_motif_result_view", ["Sequence profiles", "Motif landscape", "Sites & evidence"])
                        if result_view == "Sequence profiles":
                            with st.container(key="stg_profile_pair"):
                                left, right = st.columns(2)
                                with left:
                                    st.subheader("Observed sequence profile")
                                    st.caption(f'Matching sites: {exploration["n_query_observed_sites"]:,}')
                                    observed_logo = sv.logo(profile_logo_svg(
                                        exploration["observed_profile"],
                                        exploration["n_query_observed_sites"],
                                        "Observed motif-conditioned P4–P4′ profile",
                                        observed=True,
                                    ))
                                    if observed_logo:
                                        design.plot(st, svg_for_streamlit(observed_logo), 'observed')
                                        st.download_button(
                                            "Download observed profile (SVG)", observed_logo,
                                            file_name="stg_stage38_observed_profile.svg",
                                            mime="image/svg+xml", key="stage38_observed_svg",
                                        )
                                    else:
                                        st.info("No eligible observed sites match the inspected motif.")
                                with right:
                                    st.subheader("Protocol-aware reference profile")
                                    st.caption(f'Matching reference weight: {exploration["expected_query_sites_exact"]:.3f}')
                                    expected_logo = sv.logo(profile_logo_svg(
                                        exploration["reference_profile"],
                                        exploration["expected_query_sites_exact"],
                                        "Expected profile among motif-matched sequence opportunities",
                                        observed=False,
                                    ))
                                    if expected_logo:
                                        design.plot(st, svg_for_streamlit(expected_logo), 'reference')
                                        st.download_button(
                                            "Download reference profile (SVG)", expected_logo,
                                            file_name="stg_stage38_reference_profile.svg",
                                            mime="image/svg+xml", key="stage38_reference_svg",
                                        )
                                    else:
                                        st.info("No matching protocol-aware reference opportunities.")

                        elif result_view == "Motif landscape":
                            landscape_view = st.radio("Landscape view", ["Position differences", "Joint P1/P1′ pairs"], horizontal=True, key="stg_landscape_view")
                            if landscape_view == "Position differences":
                                st.subheader("Position differences in the unrestricted background")
                                pass  # moved to page guide
                                baseline_comp = {
                                    "comparison_rows": exploration["position_rows"],
                                    "n_observed_complete_sites": exploration["n_eligible_observed_sites"],
                                    "n_selected_source_scoped_proteins": exploration["n_source_scoped_proteins"],
                                    "filters": exploration["filters"],
                                }
                                diff_svg = sv.composition_svg(baseline_comp, protocol=True)
                                if diff_svg:
                                    design.plot(st, svg_for_streamlit(diff_svg), 'position')
                                    st.download_button(
                                        "Download baseline difference heatmap (SVG)", diff_svg,
                                        file_name="stg_stage38_position_difference.svg",
                                        mime="image/svg+xml", key="stage38_position_svg",
                                    )
                            else:
                                st.subheader("Joint P1/P1′ pairs in the unrestricted background")
                                pass  # moved to page guide
                                pair_svg = sv.pair_svg(exploration)
                                if pair_svg:
                                    design.plot(st, svg_for_streamlit(pair_svg), 'pair')
                                    st.download_button(
                                        "Download joint-pair landscape (SVG)", pair_svg,
                                        file_name="stg_stage38_joint_pairs.svg",
                                        mime="image/svg+xml", key="stage38_pair_svg",
                                    )
                                    st.markdown("**Largest positive pair differences**")
                                    reporting.pair_chart(st,exploration["pair_rows"])
                                    with st.expander('View largest pair differences'):
                                        st.dataframe(
                                            ranked_pairs(exploration["pair_rows"], minimum_observed=3),
                                            hide_index=True, use_container_width=True,
                                        )
                                    pass  # moved to page guide
                                    with technical:
                                        st.markdown('**All 400 P1|P1′ combinations**')
                                        st.dataframe(exploration["pair_rows"],
                                                     hide_index=True, use_container_width=True)

                        else:
                            matching = exploration["matching_sites"]
                            if matching:
                                st.dataframe(
                                    [{
                                        "Protein": protein_name(row.get("accession"),row.get("description")),
                                        "Bond": row["bond0"],
                                        "P4|P4′": row["window_P4_P4p"],
                                    } for row in matching[:100]],
                                    hide_index=True, use_container_width=True,
                                )
                                st.caption(
                                    f'Showing up to 100 of {len(matching):,} matching sites. '
                                    "The export includes all complete site IDs."
                                )
                                selected_lookup = {row["site_id"]: row for row in matching}
                                chosen_site = reporting.scoped_select(st,
                                    "Inspect exact protein and mapped peptide evidence",
                                    options=list(selected_lookup),
                                    format_func=lambda key: (
                                        f'{selected_lookup[key]["accession"] or "Unknown"}'
                                        f' / bond {selected_lookup[key]["bond0"]}'
                                    ),
                                    key="stage38_selected_site",
                                )
                                chosen = selected_lookup[chosen_site]
                                st.code(chosen["window_P4_P4p"], language=None)
                                with technical:
                                    st.markdown('**Technical details: exact source identity**')
                                    st.caption(
                                        f'Site ID: {chosen_site}; protein ID: {chosen["protein_id"]}'
                                        f'; reference source: {chosen["reference_source_id"]}'
                                    )
                                events = model.events_for_site(
                                    chosen_site, event_class=motif_filters["event_class"],
                                    limit=25, offset=0,
                                )
                                if events:
                                    events_by_id = {item["event_id"]: item for item in events}
                                    chosen_event = reporting.scoped_select(st,
                                        "Recorded event (first 25)", list(events_by_id),
                                        format_func=lambda k: label_for_class(events_by_id[k]["end_class"]),
                                        key="stage38_selected_event", scope=chosen_site,
                                    )
                                    evidence = model.event_evidence_display(
                                        chosen_event, offset=0,
                                    )
                                    st.dataframe(
                                        evidence_table_rows(evidence), hide_index=True,
                                        use_container_width=True,
                                    )
                                    with technical:
                                        st.markdown('**Full source PSM IDs and mapping attributions**')
                                        st.dataframe(
                                            evidence_detail_rows(evidence),
                                            hide_index=True, use_container_width=True,
                                        )
                                    pass  # moved to page guide
                            else:
                                st.info("No selected eligible physical sites match this motif.")
                            with technical:
                                st.markdown('**Protocol exclusions and exact position frequencies**')
                                st.dataframe(exploration["excluded_sites"],
                                             hide_index=True, use_container_width=True)
                                st.dataframe(exploration["position_rows"],
                                             hide_index=True, use_container_width=True)

        if active_section == "Advanced motif analysis":
            scope = (motif_filters["protein_query"], motif_filters["hide_decoys"])
            def advanced_compute(cls, settings, query):
                return cached_motif_explorer(db, digest, revision, cls, scope[0], scope[1],
                    settings.min_length, settings.max_length, settings.max_missed_cleavages,
                    settings.allow_preproline, settings.require_nontryptic_boundary,
                    settings.match_tryptic_proximity, query)
            render_advanced(model, scope, advanced_compute, cfg["reference_defaults"], cfg["digestion"])

        if active_section == "Known cleavage sites":
            render_known_sites(st, model, digest, revision, context.annotation, context.annotation_digest)

        if active_section == "Study summary":
            from .stage41_2_ui import load_bundle
            reporting.overview(st,model,context,counts,model.event_class_totals(),lambda ui, rows: visual.chart(ui,visual.event_svg(rows),"recorded_events"),load_bundle)

        if active_section == "Provenance & QC":
            st.header("Source provenance and read-only checks")
            design.help_panel(st, active_section)
            st.json(cfg, expanded=False)
            with model.atlas.connect() as con:
                qc = [dict(x) for x in con.execute("SELECT primary_status,COUNT(*) AS n FROM universal_identification GROUP BY primary_status ORDER BY primary_status")]
                alt = [dict(x) for x in con.execute("SELECT mapping_status,COUNT(*) AS n FROM universal_alternative GROUP BY mapping_status ORDER BY mapping_status")]
            st.subheader("Primary mapping QC"); st.dataframe(qc, hide_index=True)
            st.subheader("Alternative mapping QC (not site evidence)"); st.dataframe(alt, hide_index=True)
            st.subheader("Complete recorded counts")
            st.dataframe([{"Entity":k,"Records":v} for k,v in sorted(counts.items())],hide_index=True)
            reporting.diagnostics(st,context,load_bundle_for_diagnostics)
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
                    st.success("Study file passed its integrity check.")
                else:
                    st.error("SQLite SHA256 mismatch: stop using this dataset.")

            st.caption(
                "Analysis does not modify the source study. "
                "The full-file hash check is on demand to keep navigation responsive."
            )
