"""External persistent-host controller; diagnostic success is separate from import."""
import argparse,importlib.metadata,json,os,platform,shutil,sqlite3,subprocess,sys,time,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
from diagnostic_policy import frozen_core,source_hashes,expected_hashes,published_hashes,sha
PERSISTENT_FS={'ext2','ext3','ext4','ext2/ext3','xfs','btrfs','zfs','f2fs'}

def main(argv=None):
 p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True);p.add_argument('--work-root',type=Path,required=True);p.add_argument('--mode',choices=['original','observed'],required=True);p.add_argument('--trace',action='store_true');p.add_argument('--forensic',action='store_true');p.add_argument('--min-free-gib',type=float,default=10);p.add_argument('--expected-science',type=Path);a=p.parse_args(argv)
 root=a.work_root.resolve();root.mkdir(parents=True,exist_ok=True);out=root/a.mode;logs=root/(a.mode+'_logs');pkg=Path(__file__).resolve().parent;boundary=root/(a.mode+'_boundaries');forensic=root/(a.mode+'_forensics')
 for path in [out,logs,boundary,forensic]:
  if path.exists():raise FileExistsError('Fresh output/log/forensic paths required: '+str(path))
 logs.mkdir();result={'mode':a.mode,'status':'PREFLIGHT_FAILED','diagnostics_status':'NOT_RUN','import_status':'NOT_RUN','g3_b':'OPEN','trace_requested':a.trace,'forensic_requested':a.forensic};start=time.perf_counter();exitcode=2
 try:
  fs=subprocess.check_output(['findmnt','-n','-T',str(root),'-o','FSTYPE'],text=True).strip()
  if fs not in PERSISTENT_FS:raise RuntimeError('Persistent local filesystem required; observed '+fs)
  if a.min_free_gib<4:raise ValueError('minimum reserve cannot be below 4 GiB; default/recommended is 10 GiB')
  free=shutil.disk_usage(root).free
  if free<a.min_free_gib*1024**3:raise RuntimeError('insufficient free space: '+str(free)+' bytes')
  if sys.version_info[:2]!=(3,12):raise RuntimeError('Python 3.12 required')
  guards={'core':frozen_core(pkg),'sources_before':source_hashes(a.manifest)}
  if any(x['status']!='PASS' for x in guards.values()):raise ValueError('source/core expected hash preflight failed')
  policy_path=a.expected_science or pkg/'evidence/EXPECTED_SCIENCE.json';policy=json.loads(policy_path.read_text())
  info={'python':sys.version,'executable':sys.executable,'sqlite':sqlite3.sqlite_version,'platform':platform.platform(),'dependencies':{k:importlib.metadata.version(k) for k in ['pydantic','lxml']},'filesystem':fs,'mountinfo':Path('/proc/self/mountinfo').read_text(),'free_bytes':free,'min_free_gib':a.min_free_gib,'expected_policy_sha256':sha(policy_path),'manifest_sha256':sha(a.manifest),'guards':guards}
  (logs/'ENVIRONMENT.json').write_text(json.dumps(info,indent=2));env=os.environ.copy();env['PYTHONPATH']=str(pkg/'src')
  if a.mode=='original' and not a.forensic:
   cmd=[sys.executable,'-m','native_studio.cli','import','--manifest',str(a.manifest.resolve()),'--out',str(out)]
  else:
   cmd=[sys.executable,str(pkg/('run_observed.py' if a.mode=='observed' else 'run_original.py')),'--manifest',str(a.manifest.resolve()),'--out',str(out),'--log-dir',str(boundary),'--expected-science',str(policy_path.resolve())]
   if a.forensic:cmd+=['--forensic','--forensic-dir',str(forensic)]
  if a.trace:
   tool=shutil.which('strace')
   if tool is None:raise RuntimeError('strace missing; explicit --trace requested; no fallback')
   probe=subprocess.run([tool,'-o',str(logs/'ptrace_probe.log'),'-e','trace=close','true'],capture_output=True,text=True)
   (logs/'PTRACE_PROBE.json').write_text(json.dumps({'returncode':probe.returncode,'stderr':probe.stderr},indent=2))
   if probe.returncode:raise RuntimeError('ptrace unavailable; no imports started and no silent fallback; retain probe and explicitly choose new untraced paths if needed')
   cmd=[tool,'-ff','-ttt','-T','-yy','-s','96','-o',str(logs/'syscall'),'-e','trace=openat,pwrite64,write,ftruncate,truncate,fsync,fdatasync,rename,renameat,renameat2,unlink,unlinkat,close',*cmd]
  (logs/'COMMAND.json').write_text(json.dumps(cmd,indent=2))
  with (logs/'stdout.log').open('w') as stdout,(logs/'stderr.log').open('w') as stderr:child=subprocess.run(cmd,env=env,stdout=stdout,stderr=stderr)
  result['returncode']=child.returncode;result['published']=out.exists();child_path=boundary/'RUN_RESULT.json';driver=json.loads(child_path.read_text()) if child_path.exists() else None
  result['driver_status']=driver.get('status') if driver else None;result['import_status']=driver.get('import_status') if driver else 'COMPLETED' if child.returncode==0 else 'FAILED'
  result['diagnostics_status']=driver.get('diagnostics_status','INCOMPLETE') if driver else 'NOT_APPLICABLE_ORIGINAL_CONTROL' if a.mode=='original' else 'INCOMPLETE'
  may_verify=(out/'native.sqlite').is_file() and (child.returncode==0 or bool(driver and driver.get('import_completed')))
  independent={};expected={'status':'INCOMPLETE'}
  if may_verify:
   vr=subprocess.run([sys.executable,str(pkg/'verify_independent.py'),'--db',str(out/'native.sqlite'),'--out',str(logs/'independent.json')],env=env,capture_output=True,text=True)
   result['independent_returncode']=vr.returncode;result['independent_stdout']=vr.stdout;result['independent_stderr']=vr.stderr
   if (logs/'independent.json').exists():independent=json.loads((logs/'independent.json').read_text())
   expected=expected_hashes(independent,policy);guards['sources_after']=source_hashes(a.manifest);guards['published_artifacts']=published_hashes(out);guards['core_after']=frozen_core(pkg)
  result['expected_scientific_hashes']=expected;result['guards']=guards
  ordinary_checks=may_verify and result.get('independent_returncode')==0 and independent.get('status')=='PASS' and expected.get('status')=='PASS' and len(guards)==5 and all(x['status']=='PASS' for x in guards.values())
  if a.mode=='observed':
   same_post_close=bool(driver) and driver.get('post_close',{}).get('sha256_after')==independent.get('sha256_after') and driver.get('post_close',{}).get('full_logical_digest')==independent.get('full_logical_digest')
   result['driver_independent_hashes_agree']=same_post_close
   if ordinary_checks and child.returncode==0 and result['diagnostics_status']=='COMPLETE_PASS' and driver.get('status')=='DIAGNOSTIC_COMPLETE_PASS' and same_post_close:result['status']='DIAGNOSTIC_COMPLETE_PASS';exitcode=0
   elif result['diagnostics_status']=='INCOMPLETE' and driver and driver.get('import_completed'):result['status']='IMPORTED_DIAGNOSTICS_INCOMPLETE';exitcode=4
   else:result['status']='FAIL';exitcode=1
  else:
   result['diagnostics_status']='NOT_APPLICABLE_ORIGINAL_CONTROL'
   result['status']='ORIGINAL_CONTROL_VERIFIED' if ordinary_checks and child.returncode==0 else 'FAIL';exitcode=0 if result['status']=='ORIGINAL_CONTROL_VERIFIED' else 1
 except BaseException as e:
  result['error']={'type':type(e).__name__,'message':str(e)};result['traceback']=traceback.format_exc()
  if result.get('returncode') is not None:result['status']='FAIL';exitcode=1
 result['wall_seconds']=time.perf_counter()-start;result['free_bytes_after']=shutil.disk_usage(root).free;result['exitcode']=exitcode
 (logs/'RESULT.json').write_text(json.dumps(result,indent=2));print(json.dumps({k:result[k] for k in ['mode','status','diagnostics_status','import_status','g3_b','exitcode']}));return exitcode

if __name__=='__main__':raise SystemExit(main())
