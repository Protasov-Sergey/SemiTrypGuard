"""Deterministic UI-only adapter, applied after namespace construction."""

def once(s,a,b):
    if s.count(a)!=1:raise ValueError('Expected single UI anchor: '+a[:120])
    return s.replace(a,b,1)

def transform(name,s):
    if name in ('studio_app_stage50','studio_app_universal'):
        s=once(s,'import studio_design as design','import studio_design as design\nimport stage60c_presentation as visual')
        s=once(s,'    design.kicker(st,"Analytical workspace")\n    st.title("SemiTrypGuard Studio")\n    st.caption(context.name)','    st.caption("SemiTrypGuard Studio")\n    design.kicker(st,context.name)')
        s=once(s,'    design.note(st,\n        "Identification-only study. A recorded boundary is not proof of "\n        "endogenous proteolysis or of a particular protease\'s activity. "\n        "Calibrated event-level inference is not available."\n    )','    st.sidebar.caption("Identification only · not proof of endogenous proteolysis or protease activity. No calibrated event-level inference.")')
        if name=='studio_app_universal':
            old='    with st.expander("Search protocol and mapping policy"):';s=once(s,old,'    with st.sidebar.expander("Search protocol and mapping policy"):')
        for label in ('Active motif profile','Applied motif filters','Discovery reference scope'):
            s=once(s,'st.write("**'+label+':**", {','visual.scope(st,"'+label+'", {')
        start=s.index('    if active_section == "Study summary":');end=s.index('    if active_section == "Provenance & QC":',start)
        s=s[:start]+'    if active_section == "Study summary":\n        visual.summary(st,design,counts,model.event_class_totals(),overview)\n\n'+s[end:]
        return s
    if name=='stage39_ui':
        s=once(s,'import streamlit as st','import streamlit as st\nimport stage60c_presentation as visual')
        s=once(s,"    st.json(result['settings'],expanded=False)\n    st.subheader('Orientation comparison and protocol sensitivity')\n    st.dataframe(tables['summary'],hide_index=True,use_container_width=True)\n    st.dataframe(tables['orientation_overlap'],hide_index=True,use_container_width=True)","    st.subheader('Orientation comparison and protocol sensitivity')\n    visual.chart(st,visual.sensitivity_svg(tables['summary']),'reference_sensitivity')\n    st.caption('O/E = observed matching sites / exact expected weight; undefined values are not zero.')\n    st.dataframe([{k:r[k] for k in ('scenario','event_class','eligible_sites','observed_sites','expected_weight','observed_expected_ratio')} for r in tables['summary']],hide_index=True,use_container_width=True)\n    with st.expander('Complete scenario tables and committed settings'):\n        st.json(result['settings'],expanded=False)\n        st.dataframe(tables['summary'],hide_index=True,use_container_width=True)\n        st.dataframe(tables['orientation_overlap'],hide_index=True,use_container_width=True)")
        return s
    if name=='stage41_2_ui':
        start=s.index("    st.dataframe([{'Orientation'");end=s.index('    a,b,c=st.columns(3)',start)
        block=s[start:end];s=s[:start]+block[block.index("    with st.expander('Accession mapping diagnostics'"):block.index("    st.caption(f'MEROPS source:")]+"    with st.expander('Annotation coverage and mapping status'):\n"+''.join('    '+x for x in (block[:block.index("    with st.expander('Accession mapping diagnostics'")]+block[block.index("    st.caption(f'MEROPS source:"):block.index("    with st.expander('Protease codes")]).splitlines(keepends=True))+block[block.index("    with st.expander('Protease codes"):]+s[end:]
        return s
    return s
