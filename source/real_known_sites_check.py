"""Focused app test of annotation attachment candidate, before registry update."""
import argparse,hashlib,json,os,zipfile
from pathlib import Path

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def req(ok,msg):
    if not ok:raise ValueError(msg)
def main():
    p=argparse.ArgumentParser();
    for key in ('stage50','native','report','annotation'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();r=json.loads(a.report.read_text());db=r['db'];digest=r['sha256'];zsha=sha(a.annotation)
    os.environ.update(STG_STAGE50=str(a.stage50),STG_DB=db,STG_SQLITE_SHA=digest,STG_REVISION=r['revision'],STG_MEROPS_ANNOTATION_ZIP=str(a.annotation),STG_MEROPS_ANNOTATION_SHA=zsha)
    from streamlit.testing.v1 import AppTest
    at=AppTest.from_file(str(a.native/'universal_ui/studio_app_universal.py'),default_timeout=240);at.session_state['stage36_2_active_section']='Study summary';at.run();req(not at.exception and not at.error,'Study summary failed: '+str(at.exception)+str(at.error))
    metrics={m.label:str(m.value).replace(',','') for m in at.metric};req(metrics.get('PSMs')==str(r['counts']['psm']),'PSM count mismatch')
    at.radio(key='stage36_2_active_section').set_value('Known cleavage sites').run();req(not at.exception and not at.error,'Known sites failed: '+str(at.exception)+str(at.error))
    with zipfile.ZipFile(a.annotation) as z:
        summary=json.loads(z.read('manifest.json'))['summary'];sites=json.loads(z.read('sites.json'))
    metrics={m.label:str(m.value).replace(',','') for m in at.metric}
    for label,key in [('Target sites','target_site_count'),('Exact database matches','exact_sites'),('Experimental exact sites','exact_experimental_sites'),('Experimental physiological sites','exact_experimental_physiological_sites')]:req(metrics.get(label)==str(summary[key]),'MEROPS metric mismatch: '+label)
    at.selectbox(key='stg411_level').set_value('All target sites');at.text_input(key='stg41_protein').set_value('Q13464');at.run();req(not at.exception and not at.error,'ROCK1 filter failed: '+str(at.exception)+str(at.error))
    rock=[s['site_id'] for s in sites if s['uniprot_accession']=='Q13464' and s['bond0']==1113];req(len(rock)>=1,'ROCK1 site missing');at.selectbox(key='stg41_site').set_value(rock[0]).run();req(not at.exception and not at.error,'ROCK1 selection failed: '+str(at.exception)+str(at.error))
    req(any('1113' in str(c.value) for c in at.code),'ROCK1 coordinate not rendered');req(sha(db)==digest and sha(a.annotation)==zsha,'UI modified scientific artifact')
    print(json.dumps({'status':'PASS','rock1_site':rock[0],'metrics':metrics,'sqlite_unchanged':True}))
if __name__=='__main__':main()
