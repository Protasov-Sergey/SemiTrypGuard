"""Windows UI acceptance. Test only an isolated scratch workspace."""
import argparse, json, os, sys, subprocess, traceback
from pathlib import Path
from streamlit.testing.v1 import AppTest
import project_manager as pm
from test_project_manager import ManagerTests

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from windows_launcher import server_args, server_env, free_port, wait_ready, stop_process

def need(ok,msg):
    if not ok:raise AssertionError(msg)
def check(at,label):
    need(not at.exception,label+': '+str([x.message for x in at.exception]))
    return at
def run(at,label):return check(at.run(),label)
def heads(at):return [x.value for seq in [at.header,at.subheader,at.title] for x in seq]
def expect_heading(at,text):need(text in heads(at),'Missing heading '+text+'; actual '+str(heads(at)))

def main():
    p=argparse.ArgumentParser();p.add_argument('--audit',type=Path,required=True);a=p.parse_args();a.audit.mkdir(parents=True,exist_ok=True)
    scratch=a.audit/'ui scratch test';scratch.mkdir();workspace=scratch/'studies';workspace.mkdir();state={'status':'FAIL','checks':[]};proc=None
    def mark(label):state['checks'].append(label);print(label+': PASS',flush=True)
    env=server_env(HERE,workspace);os.environ.update(env)
    # Exercise actual Streamlit widget lifecycle before importing any study.
    # The previous smoke test never mounted an export before navigating away.
    # AppTest runs without opening a native dialog. File picking is a manual Windows check.
    try:
        fixture_script = scratch/'state_preflight.py'
        fixture_script.write_text("import sys\nsys.path.insert(0, "+repr(str(HERE))+")\nimport streamlit as st\nfrom product_reporting import preserve_analysis_widgets\npreserve_analysis_widgets(st)\nview=st.radio('Page',['Profile','Biology','Methods'],key='test_page')\nif view=='Profile':\n    st.number_input('Length',4,60,7,key='stage38_min_length')\n    st.download_button('SVG',b'x',key='stage35_1_logo_svg')\nelif view=='Biology':\n    st.download_button('Audit',b'x',key='stg41_export')\n",encoding='utf-8')
        probe=check(AppTest.from_file(str(fixture_script)).run(),'state preflight profile')
        probe.number_input(key='stage38_min_length').set_value(9);run(probe,'state preflight input')
        for view in ('Biology','Methods','Profile','Biology','Profile'):
            probe.radio(key='test_page').set_value(view);run(probe,'state preflight '+view)
        need(probe.number_input(key='stage38_min_length').value==9,'Input lost across navigation');mark('export_widget_navigation_preflight')
        port=free_port();url=f'http://127.0.0.1:{port}'
        with (a.audit/'ux_server.log').open('wb') as log:
            proc=subprocess.Popen(server_args(HERE,port),cwd=HERE,env=env,stdout=log,stderr=subprocess.STDOUT)
            try:wait_ready(proc,url,60);mark('loopback_server')
            finally:stop_process(proc);proc=None
        at=check(AppTest.from_file(str(HERE/'unified_app.py'),default_timeout=120).run(),'home')
        need(any(b.label=='Start new study' for b in at.button),'Home action missing');mark('home')
        at.radio(key='manager_page').set_value('New study');run(at,'new study')
        expect_heading(at,'New study');at.radio(key='mode').set_value('Local file paths');run(at,'local paths')
        for k in ['id_fasta','id_xml','id_full','id_filtered','id_log','id_command','id_members']:need(at.text_input(key=k) is not None,'Missing '+k)
        need(at.button(key='import_button').proto.disabled,'Incomplete import must be disabled');mark('identipy_required_documents')
        # Synthetic FragPipe file and protocol from the accepted fixture contract.
        fixture=ManagerTests();fixture.root=scratch;fixture.workspace=workspace
        fasta,fp,u,pr=fixture.inputs()
        params=scratch/'fragger.params';params.write_text('search_enzyme_sense_1=C\nsearch_enzyme_name_2=null\nsearch_enzyme_cut_2=\nsearch_enzyme_cut_1=KR\nsearch_enzyme_nocut_1=\nclip_nTerm_M=0\nnum_enzyme_termini=1\ndecoy_prefix=rev_\ndigest_min_length=4\ndigest_max_length=30\nallowed_missed_cleavage_1=2\n')
        at.radio(key='fmt').set_value('FragPipe psm.tsv');run(at,'fragpipe format')
        at.text_input(key='name').set_value('UX FragPipe synthetic');at.text_input(key='u_fasta').set_value(str(fasta));at.text_input(key='psm_0').set_value(str(fp));at.text_input(key='params_file').set_value(str(params));run(at,'fragpipe preview')
        expect_heading(at,'Review your study');ck=next(x for x in at.checkbox if x.key and x.key.startswith('confirmed_'))
        need(not ck.proto.disabled,'Valid inputs not recognized');ck.check();run(at,'confirm inputs');need(not at.button(key='import_button').proto.disabled,'Confirmed import disabled');mark('fragpipe_params_review')
        at.button(key='import_button').click();run(at,'fragpipe import')
        projects=[(p,pm.read(p/'project.json')) for p in workspace.glob('study_*')]
        need(len(projects)==1 and projects[0][1]['status']=='PASS' and projects[0][1]['counts']=={'psm':1,'site':1,'event':1,'evidence':1},'FragPipe import mismatch');mark('fragpipe_local_path_import')
        next(b for b in at.button if b.label=='Open imported study').click();run(at,'open native');expect_heading(at,'Study summary')
        at.radio(key='ux_group').set_value('Motifs & reference');run(at,'motif group');expect_heading(at,'Explore recorded cleavage motifs')
        for section in ['Motif explorer','Background comparison','Protocol-aware background','Advanced motif analysis']:
            at.radio(key='ux_section_2').set_value(section);run(at,section)
        mark('all_five_motif_workspaces')
        at.radio(key='ux_group').set_value('Cleavage sites');run(at,'cleavage sites');expect_heading(at,'Find and inspect a cleavage site')
        at.radio(key='ux_group').set_value('Biological evidence');run(at,'known sites');expect_heading(at,'Known cleavage sites (MEROPS)');need(any('No MEROPS annotation yet' in x.value for x in at.info),'Missing MEROPS empty-state instructions');mark('merops_empty_state')
        at.button(key='ux_methods').click();run(at,'methods');expect_heading(at,'Methods');need(not at.get('json'),'Raw JSON in Methods');at.button(key='ux_methods_return').click();run(at,'return from methods');expect_heading(at,'Known cleavage sites (MEROPS)');mark('methods_page');at.button(key='ux_qc').click();run(at,'details');expect_heading(at,'Source provenance and read-only checks');at.button(key='ux_qc_return').click();run(at,'return to biology');expect_heading(at,'Known cleavage sites (MEROPS)');mark('qc_disclosure')
        at.button(key='unified_return').click();run(at,'return to studies');expect_heading(at,'My studies')
        at.radio(key='manager_page').set_value('Demonstration');run(at,'demo page');at.button(key='demo_button').click();run(at,'demo import');before=set(workspace.glob('study_*'));at.button(key='demo_button').click();run(at,'demo reuse');need(set(workspace.glob('study_*'))==before,'Tutorial duplicated');mark('tutorial_reuse')
        next(b for b in at.button if b.label=='Open demonstration').click();run(at,'open identipy');expect_heading(at,'Study summary');mark('identipy_demo_open')
        at.radio(key='ux_group').set_value('Motifs & reference');run(at,'identipy motifs');expect_heading(at,'Explore recorded cleavage motifs');mark('identipy_motif_page')
        state['status']='PASS_UX_APPTEST_CANDIDATE'
    except BaseException:state['failure']=traceback.format_exc();print(state['failure'],file=sys.stderr)
    finally:
        if proc is not None:stop_process(proc)
        (a.audit/'ux_smoke.json').write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
    return 0 if state['status']=='PASS_UX_APPTEST_CANDIDATE' else 1
if __name__=='__main__':raise SystemExit(main())
