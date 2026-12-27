"""Server acceptance: isolated demo and exact historical reproduction, one audit ZIP."""
import argparse, datetime, hashlib, json, os, shlex, subprocess, sys, tempfile, time, traceback, zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
DB_SHA='3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a'
MEROPS_SHA='da2e976c7993a7c19adebf8ae2a12a237d8731bcc8cc1a83053bae4252b53af2'
MANIFEST_SHA='1b6a9081660d9378a8e4e1fa61392d0e81c65b8cec73db1c178d75755b19bf68'

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def need(condition,message):
    if not condition:raise ValueError(message)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);p.add_argument('--core-python',required=True);p.add_argument('--ui-python',required=True);p.add_argument('--manifest',type=Path,required=True);p.add_argument('--demo-only',action='store_true');a=p.parse_args()
    root=a.root.resolve();logs=root/'logs';logs.mkdir(parents=True,exist_ok=True)
    audit=Path(tempfile.mkdtemp(prefix='stage50_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_',dir=logs));os.chmod(audit,0o700)
    old=root/'data/native.sqlite';merops=root/'references/MEROPS/12.6/meropsweb126.sql.gz';state={'stage':'5.0','status':'FAIL','mode':'demo_only' if a.demo_only else 'historical_reproduction','steps':[]}
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'); env.pop('PYTHONPATH',None)
    def run(label,argv,cwd=HERE):
        argv=list(map(str,argv));start=time.monotonic();entry={'step':label,'status':'FAIL','command':shlex.join(argv)};state['steps'].append(entry);print('=== '+label+' ===',flush=True)
        with (audit/(label+'.log')).open('w',encoding='utf-8') as f:r=subprocess.run(argv,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT)
        entry.update(returncode=r.returncode,seconds=round(time.monotonic()-start,3));need(r.returncode==0,label+' failed');entry['status']='PASS';print(label+': PASS',flush=True)
    try:
        if not a.demo_only:
            need(sha(old)==DB_SHA,'Frozen native DB hash mismatch');need(sha(merops)==MEROPS_SHA,'MEROPS hash mismatch');need(sha(a.manifest)==MANIFEST_SHA,'Historical input manifest differs from received handoff')
        for path in sorted(HERE.glob('RELEASE_CHECKSUMS*.sha256')):run('checksum_'+path.stem,['sha256sum','-c',path.name])
        inv=json.loads((HERE/'STAGE50_CORE_INVENTORY.json').read_text());need(len(inv)==61,'Core inventory size mismatch')
        for row in inv:
            p=HERE/'import_core'/row['path'];need(p.is_file() and p.stat().st_size==row['bytes'] and sha(p)==row['sha256'],'Core inventory mismatch: '+row['path'])
        run('core_runtime',[a.core_python,'-c','import sys,pydantic,lxml; print(sys.version,pydantic.__version__,lxml.__version__); assert sys.version_info[:2]==(3,12)'])
        run('core_checksums',[a.core_python,HERE/'import_core/verify_package.py'])
        run('core_regression',[a.core_python,'-m','unittest','discover','-s','tests','-q'],HERE/'import_core')
        run('studio_regression',[a.ui_python,'-c','import unittest; loader=unittest.TestLoader(); names=sorted(p.stem for p in __import__("pathlib").Path(".").glob("test_*.py") if p.stem!="test_stage50_import"); suite=loader.loadTestsFromNames(names); r=unittest.TextTestRunner().run(suite); raise SystemExit(not r.wasSuccessful())'])
        run('import_controls',[a.core_python,'-m','unittest','test_stage50_import','-q'])
        demo=audit/'demo';run('demo_generate',[a.core_python,HERE/'stage50_demo.py',demo]);run('demo_manifest',[a.core_python,HERE/'stage50_import.py','manifest','--config',demo/'config.json','--out',demo/'manifest.json']);run('demo_import',[a.core_python,HERE/'stage50_import.py','import','--manifest',demo/'manifest.json','--out',demo/'workspace'])
        demo_report=demo/'workspace.stage50.json'; dr=json.loads(demo_report.read_text()); demo_common=['--db',dr['db'],'--sha256',dr['sha256'],'--revision',dr['revision']]; run('demo_motif',[a.ui_python,HERE/'stage39_preflight.py',*demo_common,'--motif','A|C','--output',audit/'demo_motif.zip']); run('demo_ui',[a.ui_python,HERE/'stage50_ui_check.py',demo_report,'--apptest']);
        if not a.demo_only:
            real=audit/'real_workspace'
            run('historical_import',[a.core_python,HERE/'stage50_import.py','import','--manifest',a.manifest,'--out',real,'--expected-science',HERE/'import_core/evidence/EXPECTED_SCIENCE.json','--forensic'])
            real_report=real.with_name(real.name+'.stage50.json'); rr=json.loads(real_report.read_text()); common=['--db',rr['db'],'--sha256',rr['sha256'],'--revision',rr['revision']]
            state['historical_science']=rr['expected_science']['status']
            bundle=audit/'historical_merops.zip'; advanced=audit/'historical_motif.zip'
            run('historical_annotation',[a.ui_python,HERE/'stage41_2_merops.py',*common,'--merops',merops,'--merops-sha256',MEROPS_SHA,'--output',bundle])
            run('historical_annotation_audit',[a.ui_python,HERE/'stage41_2_verify.py',*common,'--merops-sha256',MEROPS_SHA,'--bundle',bundle])
            with zipfile.ZipFile(bundle) as z: summary=json.loads(z.read('manifest.json'))['summary']
            need((summary['target_site_count'],summary['candidate_rows'],summary['exact_sites'],summary['exact_experimental_physiological_sites'])==(3210,497,304,90),'Historical annotation baseline changed')
            state['annotation_summary']=summary
            run('historical_motif',[a.ui_python,HERE/'stage39_preflight.py',*common,'--output',advanced])
            with zipfile.ZipFile(advanced) as z: rows=json.loads(z.read('summary.json'))['records']
            base={r['event_class']:r for r in rows if r['scenario']=='baseline'}
            for cls,n,eligible,weight in [('semi_N',46,2577,10.024718220560437),('semi_C',9,629,2.2607797782418437)]:
                b=base[cls];need(b['observed_sites']==n and b['eligible_sites']==eligible and abs(b['expected_weight']-weight)<0.0001,'Historical motif baseline changed: '+cls)
            run('historical_ui',[a.ui_python,HERE/'stage50_ui_check.py',real_report,'--apptest','--annotation',bundle])
        state['status']='PASS'
    except (Exception,KeyboardInterrupt):state['failure']=traceback.format_exc();print(state['failure'],file=sys.stderr)
    finally:
        if not a.demo_only:
            try:
                state['native_sha256_after']=sha(old);state['merops_sha256_after']=sha(merops);state['manifest_sha256_after']=sha(a.manifest)
                need((state['native_sha256_after'],state['merops_sha256_after'],state['manifest_sha256_after'])==(DB_SHA,MEROPS_SHA,MANIFEST_SHA),'Frozen input changed')
            except Exception:state['status']='FAIL';state['final_inputs_error']=traceback.format_exc()
        if state['status']=='PASS':
            # This acceptance process runs under the core Python; use the validated UI interpreter for launch.
            from stage50_import import launch_command
            for report,name,port in [(audit/'demo/workspace.stage50.json','launch_demo.sh',8513)]+([] if a.demo_only else [(audit/'real_workspace.stage50.json','launch_real.sh',8514)]):
                (audit/name).write_text(launch_command(json.loads(report.read_text()),a.ui_python,port,annotation=(audit/'historical_merops.zip') if name=='launch_real.sh' else None))
        (audit/'status.json').write_text(json.dumps(state,indent=2)+'\n')
        package=audit/'stage50_audit.zip'
        # Never include historical raw files, native databases, or forensic bytes in the transferred package.
        with zipfile.ZipFile(package,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(audit.iterdir()):
                if f.is_file() and f!=package and (f.suffix in ('.log','.json','.sh') or f.name in ('demo_motif.zip','historical_merops.zip','historical_motif.zip')):
                    z.write(f,f.name)
            demo=audit/'demo'
            if demo.is_dir():
                for name in ['config.json','workspace.stage50.json','workspace.verification.json','workspace.performance.json','workspace.failure.json']:
                    f=demo/name
                    if f.is_file():z.write(f,'demo/'+name)
        with zipfile.ZipFile(package) as z:need(z.testzip() is None,'ZIP CRC failure')
        print('AUDIT_ZIP='+str(package),flush=True);print('AUDIT_SHA256='+sha(package),flush=True)
        if state['status']=='PASS':
            print('LAUNCH_DEMO=bash '+shlex.quote(str(audit/'launch_demo.sh')),flush=True)
            if not a.demo_only:print('LAUNCH_REAL=bash '+shlex.quote(str(audit/'launch_real.sh')),flush=True)
        print('STAGE 5.0 AUTOMATED ACCEPTANCE: '+state['status'],flush=True)
    return 0 if state['status']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
