"""Deterministic presentation-only overlay on the Stage 6.0C namespace adapter."""
import ast


def _previous_transform(name,s):
    if name in ('studio_app_stage50','studio_app_universal'):
        s=s.replace('import studio_design as design','import ux_design as design')
        s=s.replace('    st.caption("SemiTrypGuard Studio")\n','')
        s=s.replace('    st.sidebar.caption("Identification only · not proof of endogenous proteolysis or protease activity. No calibrated event-level inference.")','')
        if '    if active_section == "Explore cleavage sites":' not in s:raise ValueError('Missing entry')
        # Put concise explanations directly after the page heading. Preserve original
        # method introductions in the same disclosure, not in duplicated banners.
        lines=s.splitlines(keepends=True);repls=[]
        for node in ast.walk(ast.parse(s)):
            if not (isinstance(node,ast.If) and isinstance(node.test,ast.Compare) and isinstance(node.test.left,ast.Name) and node.test.left.id=='active_section'):continue
            body=node.body
            if not body or not isinstance(body[0],ast.Expr) or not isinstance(body[0].value,ast.Call) or ast.unparse(body[0].value.func)!='st.header':continue
            a=body[0].end_lineno
            if len(body)>1 and isinstance(body[1],ast.Expr) and isinstance(body[1].value,ast.Call) and ast.unparse(body[1].value.func)=='st.caption':
                q=body[1]; text=ast.get_source_segment(s,q.value.args[0]);repls.append((q.lineno-1,q.end_lineno,f'        design.help_panel(st, active_section, {text})\n'))
            else:repls.append((a,a,'        design.help_panel(st, active_section)\n'))
        for a,b,body in sorted(repls,reverse=True):lines[a:b]=[body]
        s=''.join(lines)
        # Scientific scope, counts and limitations are retained; only table placement changes.
        s=s.replace('            st.subheader("Matching recorded sites")','            st.subheader("Inspect a matching site")')
        s=s.replace('            st.dataframe(\n                motif_site_table_rows(this_page), hide_index=True,\n                use_container_width=True,\n            )','            design.table(st, "View matching sites table",\n                motif_site_table_rows(this_page), hide_index=True, use_container_width=True)')
        # The repeated explanatory captions below remain available with the results.
        # Fold the complete export provenance description, without changing its wording.
        s=s.replace('        visual.summary(st,design,counts,model.event_class_totals(),overview)','        visual.summary(st,design,counts,model.event_class_totals(),overview)\n        design.help_panel(st, active_section)')
        s=s.replace('Stage 3.7 continues to use its own motif-conditioned comparison;', 'Protocol-aware background uses its own motif-conditioned comparison;')
        s=s.replace('The development UI does not write to the native SQLite database.', 'Analysis does not modify the source study.')
        s=s.replace('SQLite SHA256 matches the expected frozen bytes.', 'Study file passed its integrity check.')
        s=s.replace('D · Joint P1|P1′ motif landscape (unrestricted baseline)', 'Motif landscape · pairs across the cut')
        # Fold optional large tables, keeping the complete export and visible summary.
        lines=s.splitlines(keepends=True);repls=[]
        for node in ast.walk(ast.parse(s)):
            if not isinstance(node,ast.Expr) or not isinstance(node.value,ast.Call):continue
            call=node.value;fn=ast.unparse(call.func)
            if fn=='st.dataframe' and call.args:
                arg=ast.unparse(call.args[0]);label=None
                if arg.startswith('ranked_pairs('):label='View largest pair differences'
                elif arg.startswith('top_composition_shifts('):label='View largest composition changes'
                if label:
                    indent=' '*(len(lines[node.lineno-1])-len(lines[node.lineno-1].lstrip()))
                    repls.append((node.lineno-1,node.end_lineno,indent+f'with st.expander({label!r}):\n'+''.join('    '+v for v in lines[node.lineno-1:node.end_lineno])))
            if fn=='st.caption' and call.args and isinstance(call.args[0],ast.Constant) and isinstance(call.args[0].value,str):
                text=call.args[0].value
                if text.startswith(('The ZIP contains four files:', 'Seven files: position comparison', 'Nine files: four tables', 'Downloads contain the current results page only.')):
                    indent=' '*(len(lines[node.lineno-1])-len(lines[node.lineno-1].lstrip()))
                    repls.append((node.lineno-1,node.end_lineno,indent+'with st.expander("What is included in the export?"):\n'+''.join('    '+v for v in lines[node.lineno-1:node.end_lineno])))
        for a,b,body in sorted(repls,reverse=True):lines[a:b]=[body]
        return ''.join(lines)
    if name=='stage39_ui':
        s=s.replace('import streamlit as st','import streamlit as st\nimport ux_design as design')
        s=s.replace("    st.caption('Compare both recorded orientations with their own unrestricted, protein-matched sequence reference.')","    design.help_panel(st, 'Advanced motif analysis', 'Compare both recorded orientations with their own unrestricted, protein-matched sequence reference.')")
        s=s.replace("    st.dataframe(rank_pairs(r['pair_rows'],minimum,metric,min_e),hide_index=True,use_container_width=True)","    design.table(st,'View ranked pair table',rank_pairs(r['pair_rows'],minimum,metric,min_e),hide_index=True,use_container_width=True)")
        s=s.replace('    st.dataframe(cond,hide_index=True,use_container_width=True)',"    design.table(st,'View conditional frequencies',cond,hide_index=True,use_container_width=True)")
        s=s.replace("        st.dataframe([x for x in tables[name] if x['scenario']==scenario and x['event_class']==cls],hide_index=True,use_container_width=True)","        design.table(st,'View '+label,[x for x in tables[name] if x['scenario']==scenario and x['event_class']==cls],hide_index=True,use_container_width=True)")
        return s
    if name=='stage41_2_ui':
        s=s.replace('from pathlib import Path','from pathlib import Path\nimport ux_design as design')
        s=s.replace("    st.header('Known cleavage sites · MEROPS')","    st.header('Known cleavage sites · MEROPS')\n    design.help_panel(st, 'Known cleavage sites')")
        s=s.replace("st.info('No verified annotation bundle configured. Generate the Stage 4.1.2 bundle first; other workspaces remain available.')","st.info('No MEROPS annotation yet. Return to My studies, open Known sites · MEROPS, select the verified MEROPS 12.6 dump and compute the annotation. In online demonstration mode the maintainer must supply the annotation.')")
        # Do not expand accession diagnostics on an empty result: expose filters first.
        s=s.replace('expanded=not summary[\'exact_sites\']','expanded=False')
        return s
    return s


def transform(name,s):
    from ux_polish import transform as polish
    return polish(name,_previous_transform(name,s))

_previous_science_transform = transform
def transform(name,s):
    from science_visual_transform import transform as scientific_visual
    return scientific_visual(name,_previous_science_transform(name,s))
