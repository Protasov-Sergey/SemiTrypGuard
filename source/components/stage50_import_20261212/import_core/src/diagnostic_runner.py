"""Original/observer wrappers. Opt-in failure hooks; original compact untouched."""
import contextlib,json,resource,time,traceback
from pathlib import Path
from diagnostic_policy import completeness,expected_hashes,frozen_core,source_hashes,published_hashes,sha
from stage22_harness_frozen import verify_database,error
from forensic_mode import ForensicMode
from observer import Observer

def run(manifest,out,log_dir,mode='observed',forensic=False,forensic_dir=None,expected_science=None):
 package=Path(__file__).resolve().parent.parent;manifest=Path(manifest).resolve();out=Path(out).resolve();logs=Path(log_dir).resolve()
 if logs.exists():raise FileExistsError(logs)
 policy_path=Path(expected_science) if expected_science else package/'evidence/EXPECTED_SCIENCE.json';policy=json.loads(policy_path.read_text())
 r={'mode':mode,'status':'FAIL','import_status':'NOT_RUN','import_completed':False,'published':False,'post_close':{},'expected_scientific_hashes':{},'guards':{},'expected_policy_sha256':sha(policy_path),'g3_b':'OPEN'};start=time.perf_counter();observer=None;retention=None
 try:
  r['guards']['core']=frozen_core(package);r['guards']['sources_before']=source_hashes(manifest)
  if any(v['status']!='PASS' for v in r['guards'].values()):raise ValueError('source/core expected hash preflight failed')
  with contextlib.ExitStack() as stack:
   if forensic:retention=stack.enter_context(ForensicMode(out,forensic_dir or logs.with_name(logs.name+'.forensics')))
   if mode=='observed':observer=stack.enter_context(Observer(logs,on_failure=retention.note_exception if retention else None))
   else:logs.mkdir(parents=True,exist_ok=False)
   from native_studio.pipeline import import_native
   result=import_native(manifest,out)
  r['import_completed']=True;r['import_status']=result.status;r['result']=result.model_dump(mode='json')
  r['post_close']=verify_database(out/'native.sqlite');r['expected_scientific_hashes']=expected_hashes(r['post_close'],policy)
  r['guards']['sources_after']=source_hashes(manifest);r['guards']['published_artifacts']=published_hashes(out)
 except BaseException as e:r['error']=error(e);r['traceback']=traceback.format_exc();r['import_status']='COMPLETED_WITH_DIAGNOSTIC_ERROR' if r['import_completed'] else 'FAILED'
 r['published']=out.exists()
 if mode=='observed':
  r['diagnostics']=completeness(observer.snapshots if observer else {},r['post_close'],r['expected_scientific_hashes'],r['guards'],r['import_completed'],observer.sql if observer else None)
  r['diagnostics_status']=r['diagnostics']['status'];r['status']='DIAGNOSTIC_COMPLETE_PASS' if r['diagnostics_status']=='COMPLETE_PASS' else 'IMPORTED_DIAGNOSTICS_INCOMPLETE' if r['import_completed'] and r['diagnostics_status']=='INCOMPLETE' else 'FAIL'
 else:
  r['diagnostics_status']='NOT_APPLICABLE_ORIGINAL_CONTROL'
  passed=r['import_completed'] and r['post_close'].get('status')=='PASS' and r['expected_scientific_hashes'].get('status')=='PASS' and len(r['guards'])==4 and all(v['status']=='PASS' for v in r['guards'].values())
  r['status']='ORIGINAL_CONTROL_VERIFIED' if passed else 'FAIL'
 if retention:r['forensic']={'enabled':True,'path':str(retention.root),'captures':len(retention.captures),'all_captures_complete':all(x.get('complete') for x in retention.captures),'errors':retention.errors,'source_stage_retained_if_copy_incomplete':True}
 else:r['forensic']={'enabled':False}
 r['wall_seconds']=time.perf_counter()-start;r['peak_rss_kib']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
 logs.mkdir(parents=True,exist_ok=True);(logs/'RUN_RESULT.json').write_text(json.dumps(r,indent=2))
 return r

def cli(mode):
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--manifest',required=True,type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--log-dir',required=True,type=Path);p.add_argument('--forensic',action='store_true');p.add_argument('--forensic-dir',type=Path);p.add_argument('--expected-science',type=Path);a=p.parse_args()
 if a.forensic_dir and not a.forensic:p.error('--forensic-dir requires --forensic')
 r=run(a.manifest,a.out,a.log_dir,mode,a.forensic,a.forensic_dir,a.expected_science)
 print(json.dumps({k:r[k] for k in ['mode','status','import_status','diagnostics_status','published','g3_b','wall_seconds']}))
 return 0 if r['status'] in ['DIAGNOSTIC_COMPLETE_PASS','ORIGINAL_CONTROL_VERIFIED'] else 4 if r['status']=='IMPORTED_DIAGNOSTICS_INCOMPLETE' else 1
