"""Server-side Streamlit simulated UI check (not a browser pixel test)."""
import json, os, zipfile
from pathlib import Path
from streamlit.testing.v1 import AppTest

app=Path(__file__).with_name('studio_app_stage41_1.py')
with zipfile.ZipFile(os.environ['STG_MEROPS_ANNOTATION_ZIP']) as z:
    m=json.loads(z.read('manifest.json'))
summary=m['summary']
at=AppTest.from_file(str(app),default_timeout=180)
at.session_state['stage36_2_active_section']='Known cleavage sites'
at.run()
def check():
    if len(at.exception) or len(at.error): raise RuntimeError(f'UI error: {at.exception!r} {at.error!r}')
check()
metrics={x.label:str(x.value).replace(',','') for x in at.metric}
for label,key in [('Target sites','target_site_count'),('Exact database matches','exact_sites'),('Experimental exact sites','exact_experimental_sites'),('Experimental physiological sites','exact_experimental_physiological_sites')]:
    if metrics.get(label)!=str(summary[key]): raise RuntimeError(f'UI metric mismatch: {label}: {metrics}')
at.selectbox(key='stg411_level').set_value('All target sites').run();check()
at.selectbox(key='stg41_orientation').set_value('semi_N').run();check()
at.radio(key='stage36_2_active_section').set_value('Study summary').run();check()
at.radio(key='stage36_2_active_section').set_value('Known cleavage sites').run();check()
print(json.dumps({'status':'PASS','metrics':metrics,'checks':['annotation loaded','metric values','all sites filter','semi_N filter','navigation roundtrip'],'rendering':'simulated Streamlit, not browser visual test'},indent=2))
