"""One independent Streamlit AppTest process per scientific UI."""
import argparse,json,os
from pathlib import Path
import project_manager as pm

def main():
    p=argparse.ArgumentParser();p.add_argument('project',type=Path);a=p.parse_args();state=pm.read(a.project/'project.json');app,env=pm.viewer_spec(a.project)
    for k in list(os.environ):
        if k.startswith('STG_'):os.environ.pop(k)
    os.environ.update({k:v for k,v in env.items() if k.startswith('STG_')})
    from streamlit.testing.v1 import AppTest
    at=AppTest.from_file(str(app),default_timeout=180);at.session_state['stage36_2_active_section']='Study summary';at.run()
    pm.require(not at.exception and not at.error,str(at.exception)+str(at.error));metrics={m.label:str(m.value).replace(',','') for m in at.metric}
    for label,table in [('PSMs','psm'),('Physical sites','site'),('Analytical events','event'),('Evidence records','evidence')]:pm.require(metrics.get(label)==str(state['counts'][table]),'Viewer count mismatch: '+label)
    at.radio(key='stage36_2_active_section').set_value('Known cleavage sites').run();pm.require(not at.exception and not at.error,str(at.exception)+str(at.error))
    pm.require(pm.sha(a.project/state['db'])==state['db_sha256'],'Viewer modified database')
    print(json.dumps({'status':'PASS','format':state['format'],'counts':state['counts'],'sections':['Study summary','Known cleavage sites'],'database_unchanged':True}))
if __name__=='__main__':main()
