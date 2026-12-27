"""Streamlit workspace; calculations remain in the read-only analysis module."""
from dataclasses import asdict
import streamlit as st
import ux_design as design
import product_reporting as reporting
import science_visual as sv
import stage60c_presentation as visual
from .stage35_reader import parse_motif
from .stage37_reader import ProtocolSettings
from .stage38_presentation import profile_logo_svg
from .stage36_presentation import svg_for_streamlit
from .stage39_analysis import analyze, export_zip, rank_pairs


def render_advanced(model, scope, compute, reference_defaults, digestion):
    st.header('Advanced motif analysis & sensitivity')
    design.help_panel(st, 'Advanced motif analysis', 'Compare both recorded orientations with their own unrestricted, protein-matched sequence reference.')

    protein, hide = scope
    st.write('Protein scope:', protein or 'All proteins', ' | Hide explicit decoys:', hide)
    defaults = dict(query='F|S', min_length=reference_defaults['min_length'], max_length=reference_defaults['max_length'], max_missed_cleavages=reference_defaults['max_missed_cleavages'], allow_preproline=digestion['nocut']=='', require_nontryptic_boundary=True, match_tryptic_proximity=True, sensitivity=True)

    saved = st.session_state.get('stage39_committed', defaults)
    for k,v in saved.items():
        st.session_state.setdefault('stage39_input_'+k,v)
    with st.form('stage39_settings'):
        query=st.text_input('Motif (e.g. F|S, F|X, F|!S, AF|S)', key='stage39_input_query')
        with st.expander('Sequence-eligibility assumptions',expanded=False):
            a,b,c=st.columns(3)
            lo=a.number_input('Minimum length',4,60,key='stage39_input_min_length')
            hi=b.number_input('Maximum length',4,60,key='stage39_input_max_length')
            missed=c.number_input('Maximum missed cleavages',0,5,key='stage39_input_max_missed_cleavages')
            pre=st.checkbox('Permit K/R before P',key='stage39_input_allow_preproline')
            non=st.checkbox('Require nontryptic boundary',key='stage39_input_require_nontryptic_boundary')
            prox=st.checkbox('Match tryptic proximity',key='stage39_input_match_tryptic_proximity')
        sensitivity=st.checkbox('Include two one-factor sensitivity scenarios (K/R before P, proximity)',key='stage39_input_sensitivity')
        submit=st.form_submit_button('Compute advanced analysis',type='primary',use_container_width=True)
    if submit:
        try:
            q=parse_motif(query)
            if q is None: raise ValueError('Enter a motif with a cleavage bond.')
            settings=ProtocolSettings(int(lo),int(hi),int(missed),pre,non,prox,digestion['clip_nterm_m'])
            config=dict(query=q,**asdict(settings),sensitivity=sensitivity)
            total=6 if sensitivity else 2
            progress=st.progress(0,text=f'Computing reference comparisons (0/{total}). Large studies may take several minutes.')
            completed=0
            def tracked_compute(cls,conf,motif):
                nonlocal completed
                progress.progress(completed/total,text=f'Computing reference comparison {completed+1}/{total} ({cls}). Please wait.')
                value=compute(cls,conf,motif)
                completed+=1
                progress.progress(completed/total,text=f'Reference comparisons computed: {completed}/{total}. Preparing results when all comparisons finish.')
                return value
            try:
                result=analyze(model,q,settings,protein,hide,sensitivity,compute=tracked_compute)
            finally:
                progress.empty()
        except Exception as exc:
            st.error(f'Analysis not committed: {exc}')
        else:
            st.session_state['stage39_committed']=config
            st.session_state['stage39_result']=(scope,result)
    record=st.session_state.get('stage39_result')
    if record is None or record[0]!=scope:
        st.info('Compute for the current protein scope. Previous results are not applied to a new scope.')
        return
    result=record[1]; tables=result['tables']; q=result['query']
    st.caption(f'Applied motif: {q}. Results use committed settings, not unsubmitted edits.')
    st.subheader('Orientation comparison and protocol sensitivity')
    visual.chart(st,visual.sensitivity_svg(tables['summary']),'reference_sensitivity')
    st.write(sv.reference_text(tables['summary']))
    design.caution(st, 'O/E is descriptive; undefined ratios are not zero. Orientations are not biological replicates.')
    design.table(st,'Numerical comparison',[{k:r[k] for k in ('scenario','event_class','eligible_sites','observed_sites','expected_weight','observed_expected_ratio')} for r in tables['summary']],hide_index=True,use_container_width=True)
    with st.expander('Complete scenario tables and committed settings'):
        st.write('O/E = observed matching sites / exact expected weight; undefined values are not zero.')
        st.write('Changes may reflect different eligible site populations and reference weights. Shared physical sites are counted once in the union, not as independent replication.')
        reporting.table(st,result['settings'])
        st.dataframe(tables['summary'],hide_index=True,use_container_width=True)
        st.dataframe(tables['orientation_overlap'],hide_index=True,use_container_width=True)
    scenario=reporting.scoped_select(st,'Inspect scenario',list(dict.fromkeys(r['scenario'] for r in tables['summary'])),key='stage39_scenario')
    cls=st.radio('Recorded orientation',('semi_N','semi_C'),horizontal=True,key='stage39_orientation')
    r=result['results'][(scenario,cls)]
    result_view=design.result_view(st,'ux_sensitivity_result_view',['Sequence profiles','Pair analysis','Support & exclusions'])
    if result_view == 'Sequence profiles':
        st.subheader('Motif-conditioned profiles')
        with st.container(key="stg_profile_pair"):
            a,b=st.columns(2)
            for col,rows,n,obs,label in ((a,r['observed_profile'],r['n_query_observed_sites'],True,'Observed'),(b,r['reference_profile'],r['expected_query_sites_exact'],False,'Reference')):
                with col:
                    st.metric(label+(' matching sites' if obs else ' matching weight'),n if obs else f'{n:.3f}')
                    svg=sv.logo(profile_logo_svg(rows,n,label+'; '+q,observed=obs))
                    if svg:
                        design.plot(st, svg_for_streamlit(svg), 'sensitivity_'+label.lower())
                        st.download_button('Download '+label+' SVG',svg,file_name=f'{label}_{cls}.svg',mime='image/svg+xml',key='stage39_svg_'+label)
                    else: st.info('No matching support.')
    elif result_view == 'Pair analysis':
        st.subheader('Rank joint pairs in the unrestricted baseline')
        a,b,c=st.columns(3)
        minimum=int(a.number_input('Minimum observed sites',min_value=0,value=3,step=1,key='stage39_min_rank'))
        min_e=float(b.number_input('Minimum expected weight',min_value=0.0,value=0.0,step=0.5,key='stage39_min_e'))
        metric=c.selectbox('Rank by',('difference_percentage_points','observed_sites','observed_to_expected_ratio','absolute_difference'),key='stage39_rank_metric')
        design.table(st,'View ranked pair table',rank_pairs(r['pair_rows'],minimum,metric,min_e),hide_index=True,use_container_width=True)
        st.caption('Ranking filters affect display only; all 400 pairs are exported. Undefined ratios remain undefined.')
        st.subheader('Conditional pair analysis')
        side=st.radio('Fix residue at',('P1','P1_prime'),horizontal=True,key='stage39_side')
        residue=st.selectbox('Fixed residue',list('ACDEFGHIKLMNPQRSTVWY'),index=4,key='stage39_residue')
        cond=[x for x in tables['conditional_pairs'] if x['scenario']==scenario and x['event_class']==cls and x['conditioned_on']==side and x['fixed_residue']==residue]
        design.table(st,'View conditional frequencies',cond,hide_index=True,use_container_width=True)
        st.caption('Conditional frequencies are normalized by the fixed-residue marginal in each population. They are not interaction tests. Longer motifs are supported in the motif inspection above; this table covers P1/P1′ pairs.')
    else:
        st.subheader('Observed support concentration')
        for name,label in (('protein_contributions','Exact source-scoped proteins'),('window_contributions','Identical local P4–P4′ windows')):
            st.write(label)
            design.table(st,'View '+label,[x for x in tables[name] if x['scenario']==scenario and x['event_class']==cls],hide_index=True,use_container_width=True)
        st.caption('Identical windows can flag repeated contexts, not proven homology or independent evidence. No sites are removed or merged.')
        with st.expander('Full matching site IDs and exclusions'):
            st.dataframe(r['matching_sites'],hide_index=True,use_container_width=True)
            st.dataframe(r['excluded_sites'],hide_index=True,use_container_width=True)
    st.download_button('Download complete advanced analysis (ZIP)',export_zip(model,result),file_name='stg_stage39_advanced.zip',mime='application/zip',key='stage39_export')
