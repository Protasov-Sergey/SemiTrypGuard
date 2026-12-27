"""Deterministic presentation adapter applied after the accepted responsive transform."""
from pathlib import Path
import ast

def transform(name,s):
    if name in ('studio_app_stage50','studio_app_universal'):
        s=s.replace('import ux_design as design','import ux_design as design\nimport product_reporting as reporting')
        if '    with st.sidebar.expander("Search protocol and mapping policy"):' in s:
            a=s.index('    with st.sidebar.expander("Search protocol and mapping policy"):'); b=s.index('    counts = overview["counts"]',a);s=s[:a]+s[b:]
        native=name=='studio_app_universal'
        s=s.replace('    if active_section == "Explore cleavage sites":','    if active_section == "Methods":\n        reporting.methods(st, context, '+('cfg' if native else 'None')+')\n        return\n\n    if active_section == "Explore cleavage sites":',1)
        s=s.replace('        visual.summary(st,design,counts,model.event_class_totals(),overview)\n        design.help_panel(st, active_section)','        from .stage41_2_ui import load_bundle\n        reporting.overview(st,model,context,counts,model.event_class_totals(),lambda ui, rows: visual.chart(ui,visual.event_svg(rows),"recorded_events"),load_bundle)')
        s=s.replace('                    design.ratio_summary(st, exploration["query_observed_to_expected_ratio"], exploration["n_query_observed_sites"], exploration["expected_query_sites_exact"])','                    design.ratio_summary(st, exploration["query_observed_to_expected_ratio"], exploration["n_query_observed_sites"], exploration["expected_query_sites_exact"])\n                    reporting.motif_chart(st,exploration)')
        # Keep widgets alive during the optional Methods visit (Streamlit cleans absent widget keys).
        s=s.replace('        reporting.methods(st, context,', '        reporting.preserve_analysis_widgets(st)\n        reporting.methods(st, context,')
        s=s.replace('                                    "Site ID": row["site_id"],\n                                    "Protein": row["accession"],\n                                    "Reference source": row["reference_source_id"],', '                                    "Protein": protein_name(row.get("accession"),row.get("description")),')
        s=s.replace('                                    "Recorded event (first 25)", list(events_by_id),','                                    "Recorded event (first 25)", list(events_by_id),\n                                    format_func=lambda k: label_for_class(events_by_id[k]["end_class"]),')
        s=s.replace('                st.write(chosen_row["accession"] or "Unknown protein accession")\n                st.write(chosen_row["description"] or "Source description unavailable")','                st.write(protein_name(chosen_row.get("accession"),chosen_row.get("description")))')
        s=s.replace('                    st.write(sv.composition_text(background["comparison_rows"]))','                    st.write(sv.composition_text(background["comparison_rows"]))\n                    reporting.comparison_chart(st,background["comparison_rows"],"background_shifts")')
        s=s.replace('                        st.write(sv.composition_text(comp["comparison_rows"]))','                        st.write(sv.composition_text(comp["comparison_rows"]))\n                        reporting.comparison_chart(st,comp["comparison_rows"],"protocol_shifts")')
        s=s.replace('                                st.markdown("**Largest positive pair differences**")','                                st.markdown("**Largest positive pair differences**")\n                                reporting.pair_chart(st,exploration["pair_rows"])')
        s=s.replace('                c1, c2, c3 = st.columns(3)\n                c1.metric("Observed complete-window sites",','                reporting.remember(st,"Protein-matched background",background)\n                c1, c2, c3 = st.columns(3)\n                c1.metric("Observed complete-window sites",')
        s=s.replace('                    m1, m2, m3, m4 = st.columns(4)\n                    m1.metric("Observed complete-window sites",','                    reporting.remember(st,"Protocol-aware background",comp)\n                    m1, m2, m3, m4 = st.columns(4)\n                    m1.metric("Observed complete-window sites",')
        s=s.replace("                    st.subheader(\n                        f'Motif detail:", "                    reporting.remember(st,\"Motif explorer\",exploration)\n                    st.subheader(\n                        f'Motif detail:")
        s=s.replace('        st.write(site["description"])','        pass  # full FASTA description remains in record and exports')
        s=s.replace('        st.write("Scientific revision:", overview["scientific_revision"])','        st.subheader("Complete recorded counts")\n        st.dataframe([{"Entity":k,"Records":v} for k,v in sorted(counts.items())],hide_index=True)\n        reporting.diagnostics(st,context,load_bundle_for_diagnostics)\n        st.write("Scientific revision:", overview["scientific_revision"])')
        s=s.replace('from .stage41_2_ui import render_known_sites','from .stage41_2_ui import render_known_sites, load_bundle as load_bundle_for_diagnostics')
    elif name=='stage41_2_ui':
        # preserve the accepted loader verbatim; new rendering is shared by both contracts
        s=s[:s.index('def render_known_sites(')]+'''def render_known_sites(st, model, digest, revision, path, expected):
    from product_reporting import render_biology
    render_biology(st, model, digest, revision, path, expected, load_bundle)
'''
    elif name=='stage39_ui':
        s=s.replace('import ux_design as design','import ux_design as design\nimport product_reporting as reporting')
        s=s.replace('            result=analyze(model,q,settings,protein,hide,sensitivity,compute=compute)','''            total=6 if sensitivity else 2
            progress=st.progress(0,text=f'Computing reference comparisons (0/{total})')
            completed=0
            def tracked_compute(cls,conf,motif):
                nonlocal completed
                value=compute(cls,conf,motif)
                completed+=1
                progress.progress(completed/total,text=f'Reference comparisons computed: {completed}/{total}')
                return value
            try:
                result=analyze(model,q,settings,protein,hide,sensitivity,compute=tracked_compute)
            finally:
                progress.empty()''')
        s=s.replace('        st.json(result[\'settings\'],expanded=False)','        reporting.table(st,result[\'settings\'])')
        s=s.replace("    st.write('Descriptive ratios; orientations are not biological replicates.')",'')
        s=s.replace("    st.caption('Initiator-M anchor (fixed to import rule): '+str(digestion['clip_nterm_m']))",'')
        s=s.replace("    st.caption('Initiator-M anchor (fixed to import rule): '+str(digestion['clip_nterm_m']))",'')
    if name in ('studio_app_stage50','studio_app_universal'):
        lines=s.splitlines(keepends=True);changes=[];tree=ast.parse(s)
        preserved=[(x.lineno,x.end_lineno) for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='download_page']
        for n in ast.walk(tree):
            if not isinstance(n,ast.With) or len(n.items)!=1 or len(n.body)!=1:continue
            if any(a<=n.lineno<=b for a,b in preserved):continue
            call=n.items[0].context_expr;body=n.body[0]
            if not isinstance(call,ast.Call) or ast.unparse(call.func)!='st.expander' or not call.args or not isinstance(call.args[0],ast.Constant) or call.args[0].value!='What is included in the export?':continue
            if not isinstance(body,ast.Expr) or not isinstance(body.value,ast.Call) or ast.unparse(body.value.func)!='st.caption' or len(body.value.args)!=1:continue
            changes.append((n.lineno-1,n.end_lineno,' '*n.col_offset+'design.method_note(st,'+ast.unparse(body.value.args[0])+')\n'))
        for a,b,replacement in sorted(changes,reverse=True):lines[a:b]=[replacement]
        s=''.join(lines)
    # Stable option-scoped selectors for both native and IdentiPy viewers.
    if name in ('studio_app_stage50','studio_app_universal'):
        s=s.replace('chosen_site = st.selectbox(\n                                "Inspect exact protein and mapped peptide evidence",',
                    'chosen_site = reporting.scoped_select(st,\n                                "Inspect exact protein and mapped peptide evidence",')
        # Indentation can differ between adapters. Match the label, not whitespace.
        import re
        s=re.sub(r'(?m)(chosen_site = )st\.selectbox\(\n( +)"Inspect exact protein and mapped peptide evidence",',
                 r'\1reporting.scoped_select(st,\n\2"Inspect exact protein and mapped peptide evidence",',s)
        s=re.sub(r'(?m)(chosen_event = )st\.selectbox\(\n( +)"Recorded event \(first 25\)",',
                 r'\1reporting.scoped_select(st,\n\2"Recorded event (first 25)",',s)
        s=s.replace('key=f"stage38_selected_event_{chosen_site}",','key="stage38_selected_event", scope=chosen_site,')
    if name=='stage39_ui':
        s=s.replace("scenario=st.selectbox('Inspect scenario',","scenario=reporting.scoped_select(st,'Inspect scenario',")
        s=s.replace("progress=st.progress(0,text=f'Computing reference comparisons (0/{total})')",
                    "progress=st.progress(0,text=f'Computing reference comparisons (0/{total}). Large studies may take several minutes.')")
        s=s.replace("value=compute(cls,conf,motif)",
                    "progress.progress(completed/total,text=f'Computing reference comparison {completed+1}/{total} ({cls}). Please wait.')\n                value=compute(cls,conf,motif)")
        s=s.replace("text=f'Reference comparisons computed: {completed}/{total}'","text=f'Reference comparisons computed: {completed}/{total}. Preparing results when all comparisons finish.'")
    return s


def visual_refinement(name,s):
    if name not in ('studio_app_stage50','studio_app_universal'):return s
    import re
    s=s.replace('def show_detail(model, selected, site):','def show_detail(model, selected, site, technical):')
    s=s.replace('show_detail(model, selected, site)','show_detail(model, selected, site, technical)')
    s=s.replace('    c1, c2, c3 = st.columns(3)\n    c1.metric("Distinct PSM IDs", selected["n_distinct_psm_ids"])\n    c2.metric("Mapping evidence rows", selected["n_evidence_records"])\n    c3.metric("Analytical events", selected["n_events"])','    st.metric("Supporting spectra (distinct PSMs)", selected["n_distinct_psm_ids"])')
    s=s.replace('with st.expander("Technical details: record identity and traceability"):', 'with technical:\n        st.markdown("**Technical details: record identity and traceability**")\n        st.write("Mapping evidence rows:", selected["n_evidence_records"], "Analytical events:", selected["n_events"])')
    s=s.replace('with st.expander("Copy exact sequence context"):', 'with technical:')
    # Keep controls and exports intact; move diagnostics to a single sibling panel.
    s=s.replace('    active_section = design.workspace_nav(st,','    reporting.preserve_analysis_widgets(st)\n    active_section = design.workspace_nav(st,')
    start=s.index('    if active_section == "Explore cleavage sites":')
    prefix,body=s[:start],s[start:]
    names=('Open by exact site ID (advanced)','Full PSM IDs, modifications and mapping details','Original records and provenance','Selection coverage and exclusions','Exact amino-acid frequencies (all observed letters)','Full source identity','Full PSM IDs and mapping attributions','Reference population and excluded windows','Exact quantities for all positions and residues','Protein contributions and opportunity counts','Excluded observed sites and explicit reasons','Complete position-level comparison','Protein-level protocol eligibility','Read-only diagnostic','Reference population and eligibility','All 400 P1|P1′ combinations','Technical details: exact source identity','Full source PSM IDs and mapping attributions','Protocol exclusions and exact position frequencies')
    for label in names:
        pattern=r'(?m)^( +)with st\.expander\((?:"|\')'+re.escape(label)+r'(?:"|\')\):$'
        body=re.sub(pattern,lambda m:m[1]+'with technical:\n'+m[1]+'    st.markdown('+repr('**'+label+'**')+')',body)
    body=body.replace('"Inspect exact protein and mapped peptide evidence"','"Inspect exact protein and mapped peptide evidence"')
    # Accessible radio label is required by browser automation.
    body=body.replace('reporting.pair_chart(st,exploration["pair_rows"])','reporting.pair_chart(st,exploration["pair_rows"])')
    return prefix+'    main_results = st.container()\n    technical = st.container() if active_section == "Known cleavage sites" else st.expander("Technical details & reproducibility", expanded=False)\n    with main_results:\n'+''.join('    '+line if line.strip() else line for line in body.splitlines(keepends=True))
