"""Check imported workspace with the product presentation overlay."""
import argparse,json,sys,os
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'product_ui'))
from stage38_viewmodel import MotifExplorerViewModel
p=argparse.ArgumentParser();p.add_argument('report');p.add_argument('--apptest',action='store_true');p.add_argument('--annotation',type=Path);a=p.parse_args()
r=json.loads(Path(a.report).read_text());m=MotifExplorerViewModel(r['db'],r['sha256'],r['revision']);overview=m.overview()
assert overview['constructed_fixture']==r['constructed_fixture']
assert overview['run_ids']==r['runs'] and overview['dataset_scope']==', '.join(r['runs'])
for k in ('psm','site','event','evidence'):assert overview['counts'][k]==r['counts'][k]
assert json.loads(m.export_json('scope_check',[]))['dataset']==overview['dataset_scope']
if a.apptest:
 from streamlit.testing.v1 import AppTest
 os.environ.update(STG_DB=r['db'],STG_SQLITE_SHA=r['sha256'],STG_REVISION=r['revision']);os.environ.pop('STG_MEROPS_ANNOTATION_ZIP',None);os.environ.pop('STG_MEROPS_ANNOTATION_SHA',None)
 if a.annotation:
  from native_reader import sha256
  os.environ.update(STG_MEROPS_ANNOTATION_ZIP=str(a.annotation),STG_MEROPS_ANNOTATION_SHA=sha256(a.annotation))
 at=AppTest.from_file(str(ROOT/'product_ui'/'studio_app_stage50.py'),default_timeout=180)
 at.session_state['stage36_2_active_section']='Study summary';at.run()
 assert not at.exception and not at.error,(at.exception,at.error)
 for section in ['Known cleavage sites','Study summary']:
  at.radio(key='stage36_2_active_section').set_value(section).run();assert not at.exception and not at.error,(at.exception,at.error)
  if section=='Known cleavage sites' and a.annotation:
   import zipfile
   with zipfile.ZipFile(a.annotation) as z:summary=json.loads(z.read('manifest.json'))['summary']
   metrics={x.label:str(x.value).replace(',','') for x in at.metric}
   assert metrics['Exact database matches']==str(summary['exact_sites'])
print(json.dumps(dict(status='PASS',runs=r['runs'],counts={k:overview['counts'][k] for k in ('psm','site','event','evidence')},apptest=a.apptest)))
