"""One-command internal release acceptance; no deployment or GitHub mutations."""
import argparse, datetime, json, os, platform, shlex, subprocess, sys, tempfile, time, traceback, zipfile
from pathlib import Path
from native_reader import sha256

HERE=Path(__file__).resolve().parent
DB_SHA='3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a'
REV='5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd'
MEROPS_SHA='da2e976c7993a7c19adebf8ae2a12a237d8731bcc8cc1a83053bae4252b53af2'

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);a=p.parse_args()
    root=a.root.resolve(); logs=root/'logs'; logs.mkdir(parents=True,exist_ok=True)
    audit=Path(tempfile.mkdtemp(prefix='stage41_2_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_',dir=logs))
    db=root/'data/native.sqlite'; merops=root/'references/MEROPS/12.6/meropsweb126.sql.gz'
    bundle=audit/'stg_stage41_2_known_sites.zip'; advanced=audit/'stage39_preflight.zip'
    state={'stage':'4.1.2','status':'FAIL','steps':[], 'python':sys.version,'platform':platform.platform(),'native_sha256_expected':DB_SHA,'merops_sha256_expected':MEROPS_SHA,'revision':REV}
    common=['--db',str(db),'--sha256',DB_SHA,'--revision',REV]
    py=sys.executable; env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
    def run(label,argv,extra_env=None):
        start=time.monotonic(); entry={'step':label,'status':'FAIL','command':shlex.join(argv)};state['steps'].append(entry)
        print('===',label,'===',flush=True)
        with (audit/(label+'.log')).open('w',encoding='utf-8') as log:
            proc=subprocess.run(argv,cwd=HERE,env=extra_env or env,stdout=log,stderr=subprocess.STDOUT)
        entry.update(returncode=proc.returncode,seconds=round(time.monotonic()-start,3))
        if proc.returncode: raise RuntimeError(f'{label} failed; see {label}.log')
        entry['status']='PASS';print(label+': PASS',flush=True)
    try:
        for path,expected in [(db,DB_SHA),(merops,MEROPS_SHA)]:
            if sha256(path)!=expected: raise ValueError(f'Input checksum mismatch: {path}')
        state['initial_inputs']='PASS'
        manifests=sorted(HERE.glob('RELEASE_CHECKSUMS*.sha256'))
        if len(manifests)!=7: raise ValueError(f'Expected seven release manifests, got {len(manifests)}')
        for path in manifests: run('checksum_'+path.stem,['sha256sum','-c',path.name])
        run('regression',[py,'-m','unittest','discover','-p','test_*.py','-q'])
        run('annotation',[py,'-u',str(HERE/'stage41_2_merops.py'),*common,'--merops',str(merops),'--merops-sha256',MEROPS_SHA,'--output',str(bundle)])
        run('independent_export',[py,str(HERE/'stage41_2_verify.py'),*common,'--merops-sha256',MEROPS_SHA,'--bundle',str(bundle)])
        run('stage39_regression_real',[py,str(HERE/'stage39_preflight.py'),*common,'--output',str(advanced)])
        with zipfile.ZipFile(advanced) as z:
            rows=json.loads(z.read('summary.json'))['records']
            baselines={r['event_class']:r for r in rows if r['scenario']=='baseline'}
            for cls,n,eligible,weight in [('semi_N',46,2577,10.024718220560437),('semi_C',9,629,2.2607797782418437)]:
                r=baselines[cls]
                if r['observed_sites']!=n or r['eligible_sites']!=eligible or abs(r['expected_weight']-weight)>0.0001:
                    raise ValueError(f'Stage 3.9 frozen real-data baseline changed: {cls}')
        state['stage39_frozen_baselines']='PASS'
        with zipfile.ZipFile(bundle) as z: m=json.loads(z.read('manifest.json'))
        state['annotation_summary']=m['summary'];state['accession_diagnostics']=m['accession_diagnostics'];state['annotation_sha256']=sha256(bundle)
        smoke_env=dict(env,STG_DB=str(db),STG_SQLITE_SHA=DB_SHA,STG_REVISION=REV,STG_MEROPS_ANNOTATION_ZIP=str(bundle),STG_MEROPS_ANNOTATION_SHA=state['annotation_sha256'])
        run('streamlit_smoke',[py,str(HERE/'stage41_2_smoke.py')],smoke_env)
        state['status']='PASS'
    except (Exception,KeyboardInterrupt):
        state['failure']=traceback.format_exc();print(state['failure'],file=sys.stderr)
    finally:
        try:
            state['native_sha256_after']=sha256(db);state['merops_sha256_after']=sha256(merops)
            if (state['native_sha256_after'],state['merops_sha256_after'])!=(DB_SHA,MEROPS_SHA):
                state['status']='FAIL';state['final_inputs']='FAIL'
            else: state['final_inputs']='PASS'
        except Exception:
            state['status']='FAIL';state['final_inputs']='FAIL';state['final_hash_error']=traceback.format_exc()
        if state['status']=='PASS':
            cmd=[py,'-m','streamlit','run',str(HERE/'studio_app_stage41_2.py'),'--server.address','127.0.0.1','--server.port','8512','--server.headless','true','--server.fileWatcherType','none','--browser.gatherUsageStats','false']
            launch=audit/'launch.sh'; launch.write_text('#!/usr/bin/env bash\nset -euo pipefail\n'+''.join('export '+k+'='+shlex.quote(smoke_env[k])+'\n' for k in ('STG_DB','STG_SQLITE_SHA','STG_REVISION','STG_MEROPS_ANNOTATION_ZIP','STG_MEROPS_ANNOTATION_SHA'))+'exec '+shlex.join(cmd)+'\n')
        (audit/'status.json').write_text(json.dumps(state,indent=2,ensure_ascii=False)+'\n')
        package=audit/'stage41_2_audit.zip'
        with zipfile.ZipFile(package,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for path in sorted(audit.iterdir()):
                if path.is_file() and path!=package: z.write(path,path.name)
        with zipfile.ZipFile(package) as z:
            if z.testzip() is not None: raise RuntimeError('Audit ZIP CRC failure')
        print('AUDIT_ZIP='+str(package),flush=True)
        print('AUDIT_SHA256='+sha256(package),flush=True)
        if state['status']=='PASS': print('LAUNCH_COMMAND=bash '+shlex.quote(str(audit/'launch.sh')),flush=True)
        print('STAGE 4.1.2 AUTOMATED ACCEPTANCE: '+state['status'],flush=True)
    return 0 if state['status']=='PASS' else 1

if __name__=='__main__': raise SystemExit(main())
