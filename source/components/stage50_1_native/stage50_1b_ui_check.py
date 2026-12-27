"""Server Streamlit AppTest for the new native-compatible contract."""
import argparse,json,os,sys,zipfile
from pathlib import Path
from stg_identification_intake import sha,req

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage50',required=True,type=Path);p.add_argument('--report',required=True,type=Path);p.add_argument('--annotation',required=True,type=Path);a=p.parse_args();r=json.loads(a.report.read_text());here=Path(__file__).resolve().parent
    os.environ.update(STG_STAGE50=str(a.stage50.resolve()),STG_DB=r['db'],STG_SQLITE_SHA=r['sha256'],STG_REVISION=r['revision'],STG_MEROPS_ANNOTATION_ZIP=str(a.annotation.resolve()),STG_MEROPS_ANNOTATION_SHA=sha(a.annotation))
    from streamlit.testing.v1 import AppTest
    at=AppTest.from_file(str(here/'universal_ui/studio_app_universal.py'),default_timeout=240)
    at.session_state['stage36_2_active_section']='Study summary';at.run();req(not at.exception and not at.error,'Initial UI error: '+str(at.exception)+str(at.error));checks=[]
    metrics={m.label:str(m.value).replace(',','') for m in at.metric};req(metrics.get('PSMs')==str(r['counts']['psm']) and metrics.get('Physical sites')==str(r['counts']['site']),'Overview metric mismatch')
    for sec in ['Explore cleavage sites','Cleavage motifs','Background comparison','Protocol-aware background','Motif explorer','Advanced motif analysis','Known cleavage sites','Provenance & QC','Study summary']:
        at.radio(key='stage36_2_active_section').set_value(sec).run();req(not at.exception and not at.error,sec+' UI error: '+str(at.exception)+str(at.error));checks.append(sec)
        if sec=='Protocol-aware background':
            req(at.number_input(key='stage37_max_length').value==50 and at.checkbox(key='stage37_preproline').value,'Protocol defaults incorrect')
        if sec=='Motif explorer':
            req(at.number_input(key='stage38_max_length').value==50 and at.checkbox(key='stage38_preproline').value,'Explorer defaults incorrect')
        if sec=='Advanced motif analysis':
            req(at.number_input(key='stage39_input_max_length').value==50 and at.checkbox(key='stage39_input_allow_preproline').value,'Advanced defaults incorrect')
            at.checkbox(key='stage39_input_sensitivity').set_value(False)
            b=next(x for x in at.button if x.label=='Compute advanced analysis');b.click().run();req(not at.exception and not at.error,'Advanced calculation failed: '+str(at.exception)+str(at.error))
            result=at.session_state['stage39_result'][1];req(result['settings']['allow_initiator_m_clip'] and result['settings']['allow_preproline'] and result['settings']['max_length']==50,'Advanced calculation lost protocol settings')
        if sec=='Known cleavage sites':
            with zipfile.ZipFile(a.annotation) as z:summary=json.loads(z.read('manifest.json'))['summary']
            metrics={m.label:str(m.value).replace(',','') for m in at.metric};req(metrics.get('Target sites')==str(r['semi_sites']) and metrics.get('Exact database matches')==str(summary['exact_sites']),'MEROPS UI mismatch')
    req(sha(r['db'])==r['sha256'],'UI modified DB');print(json.dumps({'status':'PASS','sections':checks,'advanced_calculation':True,'sqlite_unchanged':True}))
if __name__=='__main__':main()
