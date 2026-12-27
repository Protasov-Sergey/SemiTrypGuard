"""Deterministic presentation-only transformation for both generated viewers."""
import ast
import textwrap


def replace_once(s,a,b):
    if s.count(a)!=1:raise ValueError(f'Expected unique presentation anchor: {a[:90]} ({s.count(a)})')
    return s.replace(a,b,1)


def plot_calls(s,keys):
    lines=s.splitlines(keepends=True);nodes=[]
    for node in ast.walk(ast.parse(s)):
        if isinstance(node,ast.Expr) and isinstance(node.value,ast.Call) and ast.unparse(node.value.func)=='st.image':nodes.append(node)
    nodes.sort(key=lambda n:n.lineno)
    if len(nodes)!=len(keys):raise ValueError('Unexpected plot call count')
    for n,key in reversed(list(zip(nodes,keys))):
        c=n.value;arg=ast.get_source_segment(s,c.args[0]);indent=' '*n.col_offset
        lines[n.lineno-1:n.end_lineno]=[indent+f'design.plot(st, {arg}, {key})\n']
    return ''.join(lines)


def fold_caption(s,prefix,label):
    lines=s.splitlines(keepends=True);nodes=[]
    for n in ast.walk(ast.parse(s)):
        if not isinstance(n,ast.Expr) or not isinstance(n.value,ast.Call) or ast.unparse(n.value.func)!='st.caption':continue
        a=n.value.args[0];value=a.value if isinstance(a,ast.Constant) else a.values[0].value if isinstance(a,ast.JoinedStr) and isinstance(a.values[0],ast.Constant) else ''
        if isinstance(value,str) and value.startswith(prefix):nodes.append(n)
    if len(nodes)!=1:raise ValueError(f'Caption anchor {prefix}: {len(nodes)}')
    n=nodes[0];indent=' '*n.col_offset
    lines[n.lineno-1:n.end_lineno]=[indent+f'with st.expander({label!r}):\n',textwrap.indent(''.join(lines[n.lineno-1:n.end_lineno]),'    ')]
    return ''.join(lines)


def wrap(s,a,b,head):
    start=s.index(a);end=s.index(b,start);return s[:start]+head+textwrap.indent(s[start:end],'    ')+s[end:]


def transform(name,s):
    if name in ('studio_app_stage50','studio_app_universal'):
        s=plot_calls(s,[repr(k) for k in ('protein','context','sequence_logo','background','protocol','observed','reference','position','pair')])
        # Fold coordinate metadata into the existing record identity panel.
        s=replace_once(s,'    st.caption(f"Full protein reference: {accession}")\n','')
        s=replace_once(s,'    with st.expander("Record identity and traceability"):\n','    with st.expander("Technical details: record identity and traceability"):\n        st.write("Full protein reference:", accession)\n')
        # Preserve the original count interpretation together with record identity.
        count_start=s.index('    st.caption(\n        "PSM count is identification support')
        count_end=s.index('\n\n',count_start)
        count_detail=s[count_start:count_end]+'\n'
        s=s[:count_start]+'    design.caution(st, "PSMs are identification support, not independent biological replicates.")'+s[count_end:]
        anchor='    with st.expander("Technical details: record identity and traceability"):\n'
        s=replace_once(s,anchor,anchor+textwrap.indent(count_detail,'    '))
        # One disclosure for the full selection/coverage explanation; show the denominator on the main surface.
        start=s.index('        st.caption(\n            f\'{catalog["n_candidate_sites_before_motif"]')
        end=s.index('\n        if catalog["n_full_window_sites"]:',start)
        block=s[start:end];block=block.replace('            with st.expander("Sequence-context coverage and exclusions"):\n','')
        # Removing the nested expander requires dedenting its body by one level.
        block=block.replace('                st.dataframe(\n                    [{"Recorded status": name, "Sites": number}\n                     for name, number in status.items()],\n                    hide_index=True, use_container_width=True,\n                )','            st.dataframe(\n                [{"Recorded status": name, "Sites": number}\n                 for name, number in status.items()],\n                hide_index=True, use_container_width=True,\n            )')
        s=s[:start]+'        design.caution(st, "Frequency logo: complete P4–P4′ windows only. Partial and terminal sites remain in the full export.")\n        with st.expander("Selection coverage and exclusions"):\n'+textwrap.indent(block,'    ')+s[end:]
        # Dynamic long denominator prose retained, one inline essential statement.
        # First f-string starts with a formatted value, so select exact source anchor.
        a=s.index('                st.caption(\n                    f\'{background["n_all_internal_bond_opportunities"]')
        b=s.index('                svg = sv.composition_svg(background)',a)
        s=s[:a]+'                with st.expander("Reference population and excluded windows"):\n'+textwrap.indent(s[a:b],'    ')+s[b:]
        # Units and statistical restriction already in plot/guide, but retain explicit inline caution.
        s=fold_caption(s,'Observed frequency minus expected sequence-eligible','How the frequency difference is calculated')
        # Keep one clear page-level caution; the exact scope-specific details remain expandable.
        old='        st.write("Descriptive reference; not a test of protease activity.")\n'
        if s.count(old)!=3:raise ValueError('Unexpected reference warnings')
        s=s.replace(old,'        design.caution(st, "Protein-matched sequence reference: not a significance test, MS observability model, or evidence of protease activity.")\n',1)
        s=s.replace(old,'        design.caution(st, "Sequence-eligibility reference: not measured MS observability or evidence of protease activity. Settings are assumptions.")\n',1)
        # Motif result already has a visible O/E interpretation and inferential limitation.
        s=s.replace(old,'',1)
        # Move long technical identifiers, not the underlying records.
        s=fold_caption(s,'Site ID: ','Technical details: exact source identity')
        # Horizontal paired logos only on wide screens; narrow CSS stacks them.
        a=s.index('                        st.subheader("Observed sequence profile")');b=s.index('                        st.subheader("Protocol-aware reference profile")',a);c=s.index('\n                    elif result_view == "Motif landscape":',b)
        first=s[a:b].rstrip()+'\n';second=s[b:c].rstrip()+'\n'
        s=s[:a]+'                        with st.container(key="stg_profile_pair"):\n                            left, right = st.columns(2)\n                            with left:\n'+textwrap.indent(first,'        ')+'                            with right:\n'+textwrap.indent(second,'        ')+s[c:]
        # Use a second-level view; full ZIP remains outside both views.
        a=s.index('                        st.subheader("Position differences in the unrestricted background")');b=s.index('                        st.subheader("Joint P1/P1′ pairs in the unrestricted background")',a);c=s.index('\n                    else:\n                        matching = exploration',b)
        first=s[a:b].rstrip()+'\n';second=s[b:c].rstrip()+'\n'
        s=s[:a]+'                        landscape_view = st.radio("Landscape view", ["Position differences", "Joint P1/P1′ pairs"], horizontal=True, key="stg_landscape_view")\n                        if landscape_view == "Position differences":\n'+textwrap.indent(first,'    ')+'                        else:\n'+textwrap.indent(second,'    ')+s[c:]
        return s
    if name=='stage39_ui':
        s=plot_calls(s,["'sensitivity_'+label.lower()"])
        # Keep critical interpretation visible; longer details in a single existing panel.
        s=replace_once(s,"    st.caption('O/E = observed matching sites / exact expected weight; undefined values are not zero.')\n", "    design.caution(st, 'O/E is descriptive; undefined ratios are not zero. Orientations are not biological replicates.')\n")
        s=replace_once(s,"    st.caption('Changes may reflect different eligible site populations and reference weights. Shared physical sites are counted once in the union, not as independent replication.')\n",'')
        s=replace_once(s,"    with st.expander('Complete scenario tables and committed settings'):\n", "    with st.expander('Complete scenario tables and committed settings'):\n        st.write('O/E = observed matching sites / exact expected weight; undefined values are not zero.')\n        st.write('Changes may reflect different eligible site populations and reference weights. Shared physical sites are counted once in the union, not as independent replication.')\n")
        a=s.index('        a,b=st.columns(2)');b=s.index("    elif result_view == 'Pair analysis':",a)
        s=s[:a]+'        with st.container(key="stg_profile_pair"):\n'+textwrap.indent(s[a:b],'    ')+s[b:]
        return s
    if name=='stage41_2_ui':
        s=replace_once(s,"    st.write('Known cleavage annotations do not establish protease activity in this sample.')", "    design.caution(st, 'Known cleavage annotations do not establish protease activity in this sample.')")
        s=replace_once(s,"        st.write('Full site ID:',sid)","        with st.expander('Technical details: exact site identity'):\n            st.write('Full site ID:',sid)")
        return s
    return s
