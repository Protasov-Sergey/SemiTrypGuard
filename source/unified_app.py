"""One Streamlit entry point. Local intake or fixed read-only demonstration."""
from pathlib import Path
import os
import streamlit as st
import ux_design as design
from unified_context import context_for,local_project,switch

st.set_page_config(page_title='SemiTrypGuard',layout='wide',initial_sidebar_state='expanded')
mode=os.environ.get('STG_UNIFIED_MODE','local')
if mode not in ('local','demo'):st.error('Invalid launch mode.');st.stop()

def select(study_id=None):
    switch(st.session_state,study_id)
    if study_id is None and mode=='local':st.session_state['manager_page']='My studies'
    st.rerun()

def open_view(context):
    if st.sidebar.button('← Studies' if mode=='local' else '← Example home',key='unified_return'):select()
    st.session_state['stg63_study_identifier']=Path(context.project).name
    st.session_state['stg63_study_name']=context.name
    if context.format=='identipy':
        from unified_identipy.studio_app_stage50 import render
    else:
        from unified_native.studio_app_universal import render
    render(context)

if mode=='demo':
    # A deployment administrator selects exactly one trusted, verified project.
    # No UI input can change its filesystem location or invoke imports/annotations.
    if 'STG_DEMO_PROJECT' not in os.environ:st.error('No demonstration configured.');st.stop()
    try:context=context_for(os.environ['STG_DEMO_PROJECT'])
    except Exception:st.error('The verified demonstration is unavailable.');st.stop()
    if st.session_state.get('unified_study')=='demo':open_view(context)
    else:
        design.apply(st);design.kicker(st,'Interactive demonstration');st.title('Explore the biology of proteolysis');st.caption('A read-only example. No experimental files are uploaded to this service.');st.subheader(design.display_study_name(context.name))
        st.write('Explore cleavage sites, motifs, reference models, known MEROPS sites and the underlying identification evidence.')
        for col,title,body in zip(st.columns(3),('Discover','Compare','Trace'),('Explore recorded cleavage motifs.','Test sequence-reference assumptions.','Inspect known sites and peptide evidence.')):
            with col:
                st.subheader(title);st.caption(body)
        if st.button('Open example',type='primary'):select('demo')
        st.caption('For your own data, use the local edition. Identification evidence does not establish protease activity.')
else:
    workspace=Path(os.environ['STG_WORKSPACE']).resolve();workspace.mkdir(parents=True,exist_ok=True)
    selected=st.session_state.get('unified_study')
    if selected:
        try:context=context_for(local_project(workspace,selected))
        except Exception as exc:
            st.error('Cannot open this verified study.');st.caption(str(exc))
            if st.button('Return to studies'):select()
            st.stop()
        open_view(context)
    else:
        from unified_manager import render
        render(workspace,select)
