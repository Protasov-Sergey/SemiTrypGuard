"""Presentation-only transformations. Keep the frozen calculations and exports."""
import ast, textwrap

# Move method detail into one page-level disclosure. Dynamic scope/denominators remain visible.
DETAIL_PREFIXES=(
 'Motif notation:', 'Frequency-scaled sequence logo:',
 'Composition-only descriptive reference.', 'This comparison is retained',
 'Each cell is the observed residue frequency', 'This is a sequence-eligibility',
 'The result is preserved while navigating', 'Each cell is the observed frequency',
 'Sequence eligibility is an illustrative', 'The search motif from Cleavage motifs',
 'The P4–P4′ difference map below', 'Each cell compares the frequency of an actual',
 'The display-only count floor', 'Expected site counts are fractional',
 '17 files: eight complete tables', 'Table names are shortened for readability.',
 'Event class is the recorded source classification;', 'PSM IDs are shortened only',
 'Evidence preview is bounded.', 'Showing evidence page',
)
WARN_PREFIXES=('Composition-only descriptive reference.','This is a sequence-eligibility','Sequence eligibility is an illustrative')

def group(text,start,end,tab):
    a=text.index(start);b=text.index(end,a);return text[:a]+'                    with '+tab+':\n'+textwrap.indent(text[a:b],'    ')+text[b:]

def motif_layout(s):
    a=s.index('                    st.subheader("A · Observed sequence profile')
    b=s.index('                    st.subheader("C · Amino-acid composition differences")',a)
    c=s.index('                    st.subheader(\n                        f\'Motif detail',b)
    d=s.index('                    matching = exploration["matching_sites"]',c)
    e=s.index('                    st.download_button(\n                        "Download full motif analysis',d)
    profiles=s[a:b];landscape=s[b:c];headline=s[c:d];evidence=s[d:e]
    landscape=landscape.replace('C · Amino-acid composition differences','Unrestricted background · position differences').replace('Motif landscape · pairs across the cut','Unrestricted background · joint P1/P1′ pairs')
    # The complete download remains available regardless of the visible subview.
    export_end=s.index('\n    if active_section == "Advanced motif analysis":',e)
    export=s[e:export_end]
    p=s.rfind('                    m1, m2, m3, m4 = st.columns(4)',0,a)
    baseline=s[p:a]
    baseline='                    with st.expander("Reference population and eligibility"):\n'+textwrap.indent(baseline,'    ')

    # Full result ZIP and the main question precede secondary figures.
    headline=headline.replace('Matching observed physical sites','Observed sites').replace('Expected site-weight equivalents','Expected weight').replace('Observed/expected','Observed / expected')
    return (s[:p]+headline+'                    design.ratio_summary(st, exploration["query_observed_to_expected_ratio"], exploration["n_query_observed_sites"], exploration["expected_query_sites_exact"])\n'
        +export+baseline
        +'                    result_view = design.result_view(st, "ux_motif_result_view", ["Sequence profiles", "Motif landscape", "Sites & evidence"])\n'
        +'                    if result_view == "Sequence profiles":\n'+textwrap.indent(profiles,'    ')
        +'                    elif result_view == "Motif landscape":\n'+textwrap.indent(landscape,'    ')
        +'                    else:\n'+textwrap.indent(evidence,'    ')+s[export_end:])

def fold_page_notes(s):
    tree=ast.parse(s);lines=s.splitlines(keepends=True);changes=[]
    for node in ast.walk(tree):
        if not (isinstance(node,ast.If) and isinstance(node.test,ast.Compare) and isinstance(node.test.left,ast.Name) and node.test.left.id=='active_section'):continue
        help_node=next((x for x in node.body if isinstance(x,ast.Expr) and isinstance(x.value,ast.Call) and ast.unparse(x.value.func)=='design.help_panel'),None)
        if help_node is None:continue
        notes=[]
        for n in ast.walk(node):
            if not isinstance(n,ast.Expr) or not isinstance(n.value,ast.Call):continue
            c=n.value
            if ast.unparse(c.func) not in ('st.caption','st.warning') or not c.args or not isinstance(c.args[0],ast.Constant) or not isinstance(c.args[0].value,str):continue
            t=c.args[0].value
            if not t.startswith(DETAIL_PREFIXES):continue
            # Retain exact wording in the single page help. Keep one terse visible caution for inferential modules.
            notes.append(t);indent=' '*(len(lines[n.lineno-1])-len(lines[n.lineno-1].lstrip()))
            replacement=indent+'st.write("Descriptive reference; not a test of protease activity.")\n' if ast.unparse(c.func)=='st.warning' else indent+'pass  # moved to page guide\n'
            changes.append((n.lineno-1,n.end_lineno,replacement))
        if notes:
            h=help_node.value;args=[ast.get_source_segment(s,x) for x in h.args];replacement='        design.help_panel('+', '.join(args)+', details='+repr(notes)+')\n'
            changes.append((help_node.lineno-1,help_node.end_lineno,replacement))
    for a,b,v in sorted(changes,reverse=True):lines[a:b]=[v]
    return ''.join(lines)

def transform(name,s):
    if name in ('studio_app_stage50','studio_app_universal'):
        s=motif_layout(s)
        s=fold_page_notes(s)
        s=s.replace('with st.expander("Sequence-eligibility assumptions", expanded=True):','with st.expander("Sequence-eligibility assumptions", expanded=False):')
        s=s.replace('                    st.success("Motif profile updated from the submitted fields.")','                    pass  # applied filters are displayed below')
        s=s.replace('            st.success("Motif profile updated from the submitted fields.")','            pass  # applied filters are displayed below')
        # Condense scope wording, retain values. All exact IDs and tables stay available.
        s=s.replace('"These are the filters used for the results below."','""')
        s=s.replace('"Under Cleavage motifs first choose exactly semi_N or semi_C, "','"In Sequence profile, choose semi_N or semi_C, "')
        s=s.replace('"Evidence preview is bounded. For complete event "','"Evidence preview is bounded. For complete event "')
        s=s.replace('"Matching recorded sites"','"Matching sites"')
        s=s.replace('"One observed physical site counts once. Select a motif above "\n                    "and click once to update the results."','"One count per physical site."')
        # Profile inspection: hide the secondary evidence block by default, while leaving its widgets and export intact.
        start=s.index('            st.subheader("Inspect a matching site")')
        end=s.index('\n        else:\n            st.info("No recorded sites match the motif filter.")',start)
        s=s[:start]+'            if st.checkbox("Show matching site and evidence", key="ux_profile_evidence"):\n'+textwrap.indent(s[start:end],'    ')+s[end:]
        # In the cleavage view keep the protein track as the primary output; events/evidence remain one click away.
        start=s.index('                n_events = model.count_events_for_site(')
        end=s.index('\n    if active_section == "Cleavage motifs":',start)
        s=s[:start]+'                if st.checkbox("Show peptide and spectrum evidence", key="ux_site_evidence"):\n'+textwrap.indent(s[start:end],'    ')+s[end:]

        return s
    if name=='stage39_ui':
        # Keep explicit scenario settings and export accessible; render one supplementary view.
        a=s.index("    scenario=st.selectbox('Inspect scenario'");b=s.index("    st.subheader('Rank joint pairs",a);c=s.index("    st.subheader('Observed support concentration')",b);d=s.index("    st.download_button('Download complete advanced analysis",c)
        # Shared controls remain outside result subviews.
        k=s.index("    st.subheader('Motif-conditioned profiles')",a)
        s=s[:k]+"    result_view=design.result_view(st,'ux_sensitivity_result_view',['Sequence profiles','Pair analysis','Support & exclusions'])\n"+"    if result_view == 'Sequence profiles':\n"+textwrap.indent(s[k:b],'    ')+"    elif result_view == 'Pair analysis':\n"+textwrap.indent(s[b:c],'    ')+"    else:\n"+textwrap.indent(s[c:d],'    ')+s[d:]
        s=s.replace("    st.warning('Descriptive only. No p-values, protease assignment or calibrated MS observability. Orientations are not independent biological replicates.')","    st.write('Descriptive ratios; orientations are not biological replicates.')")
        s=s.replace("    st.dataframe([{k:r[k] for k in ('scenario','event_class','eligible_sites','observed_sites','expected_weight','observed_expected_ratio')} for r in tables['summary']],hide_index=True,use_container_width=True)","    design.table(st,'Numerical comparison',[{k:r[k] for k in ('scenario','event_class','eligible_sites','observed_sites','expected_weight','observed_expected_ratio')} for r in tables['summary']],hide_index=True,use_container_width=True)")
        return s
    if name=='stage41_2_ui':
        s=s.replace("    st.warning('External recorded cleavages are not proof of protease activity in this study. No p-values or causal assignments.')","    st.write('Known cleavage annotations do not establish protease activity in this sample.')")
        s=s.replace("        st.info('No MEROPS annotation yet. Return to My studies, open Known sites · MEROPS, select the verified MEROPS 12.6 dump and compute the annotation. In online demonstration mode the maintainer must supply the annotation.')", "        with st.container(border=True):\n            st.subheader('Connect biological evidence')\n            st.info('No MEROPS annotation yet.')\n            st.write('In My studies, open Known sites · MEROPS, select the reference dump and compute the annotation. Online examples require a prepared annotation.')")
        return s
    return s
