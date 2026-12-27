"""AppTest through the user-facing forms. Small constructed fixtures only."""
import argparse,json,os,socket,sys
from pathlib import Path
import project_manager as pm

def main():
    a=argparse.ArgumentParser();a.add_argument('work',type=Path);q=a.parse_args();root=q.work.resolve();root.mkdir(parents=True,exist_ok=False);workspace=root/'studies'
    with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    os.environ.update(STG_WORKSPACE=str(workspace),STG_VIEWER_PORT=str(port))
    sys.path.insert(0,str(pm.NATIVE))
    from test_universal_native import row,write
    from stg_identification_intake import normalized_fp,sha
    sys.path.pop(0)
    fa=root/'demo.fasta';fa.write_text('>sp|P12345|ENTRY\nMAACDEKPLK\n');fp=root/'psm.tsv';write(fp,[row()],fmt='fragpipe');u=root/'universal.tsv';write(u,list(normalized_fp(fp,'r',sha(fp))))
    param=root/'fragger.params';param.write_text('search_enzyme_sense_1=C\nsearch_enzyme_name_2=null\nsearch_enzyme_cut_2=\nsearch_enzyme_cut_1=KR\nsearch_enzyme_nocut_1=\nclip_nTerm_M=0\nnum_enzyme_termini=1\ndecoy_prefix=rev_\ndigest_min_length=4\ndigest_max_length=30\nallowed_missed_cleavage_1=2\n')
    from streamlit.testing.v1 import AppTest
    at=AppTest.from_file(str(pm.HERE/'manager_app.py'),default_timeout=240)
    def run():
        at.run();pm.require(not at.exception and not at.error,str(at.exception)+str(at.error))
    run();at.radio(key='manager_page').set_value('Demonstration');run();at.button(key='demo_button').click();run()
    at.radio(key='manager_page').set_value('New study');run()
    # Inspect the single-run IdentiPy wizard without mislabeling constructed data as historical.
    pm.require(len(at.text_input)>=9,'IdentiPy source-document fields missing')
    at.radio(key='mode').set_value('Browser upload');run();at.radio(key='mode').set_value('Local file paths');run()
    at.radio(key='fmt').set_value('FragPipe psm.tsv');run();at.text_input(key='name').set_value('Constructed FragPipe test');at.text_input(key='u_fasta').set_value(str(fa));at.text_input(key='rid_0').set_value('r');at.text_input(key='psm_0').set_value(str(fp));at.text_input(key='params_file').set_value(str(param));at.checkbox(key='confirmed').check();run();at.button(key='import_button').click();run()
    at.radio(key='fmt').set_value('Universal TSV v1');run();at.text_input(key='name').set_value('Constructed Universal TSV test');at.text_input(key='u_fasta').set_value(str(fa));at.text_input(key='rid_0').set_value('r');at.text_input(key='psm_0').set_value(str(u));at.selectbox(key='nocut').set_value('Allowed');at.selectbox(key='clip').set_value('Not allowed');at.selectbox(key='ntt').set_value(1);at.text_input(key='u_decoy').set_value('rev_');at.number_input(key='mn').set_value(4);at.checkbox(key='confirmed').check();run();at.button(key='import_button').click();run()
    states={}
    for p in workspace.glob('study_*'):
        state=pm.read(p/'project.json');pm.require(state['status']=='PASS','Unexpected failed GUI project');states[state['format']]=(p,state)
    pm.require(set(states)==set(pm.FORMATS),'Not all three GUI paths produced studies');pm.require(states['fragpipe'][1]['revision']==states['universal'][1]['revision'],'GUI import scientific revision mismatch');pm.require(states['identipy'][1]['constructed_fixture'],'Demonstration provenance lost')
    at.radio(key='manager_page').set_value('My studies');run();at.selectbox(key='study').set_value(states['identipy'][0].name);run();at.button(key='open_viewer').click();run();pm.require(any('Open Studio in a new tab' in m.value for m in at.markdown),'Viewer link missing after health check');at.button(key='stop_viewer').click();run()
    report={'status':'PASS','project_paths':{k:str(v[0]) for k,v in states.items()},'counts':{k:v[1]['counts'] for k,v in states.items()},'equivalent_direct_and_tsv':True,'viewer_health_and_stop':True,'upload_widgets_rendered':True,'upload_bytes_not_tested_in_browser':True}
    pm.write(root/'ui_result.json',report);print(json.dumps(report,indent=2))
if __name__=='__main__':main()
