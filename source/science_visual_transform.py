"""Deterministic adapters; original namespace readers and exports stay frozen."""
import re

def transform(name,s):
    if name in ('studio_app_stage50','studio_app_universal'):
        s=s.replace('import ux_design as design','import ux_design as design\nimport science_visual as sv',1)
        # Wrap existing validated logo generators without replacing their numerical logic.
        for f in ('frequency_logo_svg','profile_logo_svg'):
            # wrap the call itself, preserving args via balanced AST source offsets
            s=wrap_calls(s,f,'sv.logo')
        s=s.replace('composition_heatmap_svg(background)','sv.composition_svg(background)').replace('protocol_heatmap_svg(comp)','sv.composition_svg(comp, protocol=True)').replace('protocol_heatmap_svg(baseline_comp)','sv.composition_svg(baseline_comp, protocol=True)').replace('pair_difference_svg(exploration)','sv.pair_svg(exploration)')
        s=s.replace('"n_selected_source_scoped_proteins": exploration["n_source_scoped_proteins"],','"n_selected_source_scoped_proteins": exploration["n_source_scoped_proteins"],\n                            "filters": exploration["filters"],')
        s=s.replace('st.subheader("Largest descriptive frequency differences")','st.subheader("Largest descriptive frequency differences")\n                    st.write(sv.composition_text(background["comparison_rows"]))')
        s=s.replace('st.subheader("Largest descriptive changes")','st.subheader("Largest descriptive changes")\n                        st.write(sv.composition_text(comp["comparison_rows"]))')
        a=s.index('        visual = protein_track_html(');b=s.index('        if track["truncated"]:',a)
        s=s[:a]+'''        protein_svg = sv.protein_svg(track["sites"], site["sequence_length"], site["site_id"], site["bond0"], site["cleavage_pair"])
        if protein_svg:
            st.image(protein_svg, use_container_width=True)
            st.download_button("Download protein map (SVG)", protein_svg, file_name="protein_map.svg", mime="image/svg+xml", key="protein_map_"+site["site_id"])
'''+s[b:]
        s=s.replace('        st.code(f"…{left} | {right}…", language=None)','''        context_svg = sv.context_svg(left, right)
        if context_svg:
            st.image(context_svg, use_container_width=True)
            st.download_button("Download sequence context (SVG)", context_svg, file_name="sequence_context.svg", mime="image/svg+xml", key="sequence_context_"+site["site_id"])
        with st.expander("Copy exact sequence context"):
            st.code(f"…{left} | {right}…", language=None)''')
        s=s.replace('st.warning("Constructed synthetic fixture: not experimental data or measured confidence.")','design.note(st, "Synthetic example · not experimental data or measured confidence.")')
        s=s.replace('st.subheader("A · Observed sequence profile (inspected motif)")','st.subheader("A · Observed sequence profile (inspected motif)")')
        return s
    if name=='stage39_ui':
        s=s.replace('import ux_design as design','import ux_design as design\nimport science_visual as sv',1)
        s=wrap_calls(s,'profile_logo_svg','sv.logo')
        s=s.replace("    st.caption('O/E = observed matching sites / exact expected weight; undefined values are not zero.')","    st.write(sv.reference_text(tables['summary']))\n    st.caption('O/E = observed matching sites / exact expected weight; undefined values are not zero.')")
        return s
    if name=='stage41_2_ui':
        s=s.replace('import ux_design as design','import ux_design as design\nimport science_visual as sv',1)
        s=s.replace("    with st.expander('Accession mapping diagnostics',expanded=False):","    st.write(sv.coverage_text(summary))\n    with st.expander('Accession mapping diagnostics',expanded=False):")
        return s
    return s

def wrap_calls(s,name,outer):
    import ast
    data=s.encode('utf-8');lines=data.splitlines(keepends=True);offset=[0]
    for l in lines:offset.append(offset[-1]+len(l))
    nodes=[n for n in ast.walk(ast.parse(s)) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id==name]
    for n in sorted(nodes,key=lambda n:(n.lineno,n.col_offset),reverse=True):
        a=offset[n.lineno-1]+n.col_offset;b=offset[n.end_lineno-1]+n.end_col_offset
        data=data[:a]+outer.encode()+b'('+data[a:b]+b')'+data[b:]
    return data.decode('utf-8')
