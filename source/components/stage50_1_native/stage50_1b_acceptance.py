#!/usr/bin/env python3
"""One server run, compact audit ZIP on PASS or failure; all scientific inputs read-only."""
import argparse,json,os,shlex,subprocess,sys,tempfile,time,traceback,zipfile
from pathlib import Path
from stg_identification_intake import sha,req
HERE=Path(__file__).resolve().parent
DB_SHA='3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a'
MEROPS_SHA='da2e976c7993a7c19adebf8ae2a12a237d8731bcc8cc1a83053bae4252b53af2'

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True,type=Path);p.add_argument('--core-python',required=True);p.add_argument('--ui-python',required=True);p.add_argument('--recovery',type=Path);a=p.parse_args();root=a.root.resolve();stage50=root/'releases/stage50_import_20261212';intake=root/'releases/stage50_1_intake';logs=root/'logs';logs.mkdir(exist_ok=True,parents=True);audit=Path(tempfile.mkdtemp(prefix='stage50_1b_',dir=logs));state={'stage':'5.0.1B','status':'FAIL','steps':[]};old=root/'data/native.sqlite';merops=root/'references/MEROPS/12.6/meropsweb126.sql.gz';source=None;env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1');env.pop('PYTHONPATH',None);env['STG_STAGE50']=str(stage50)
    def run(label,argv,cwd=HERE):
        argv=list(map(str,argv));e={'step':label,'status':'FAIL','command':shlex.join(argv)};state['steps'].append(e);print('=== '+label+' ===',flush=True);start=time.monotonic()
        with (audit/(label+'.log')).open('w') as f:r=subprocess.run(argv,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT)
        e.update(returncode=r.returncode,seconds=round(time.monotonic()-start,3));req(r.returncode==0,label+' failed');e['status']='PASS';print(label+': PASS',flush=True)
    def frozen():
        req(sha(old)==DB_SHA,'Historical SQLite hash changed');req(sha(merops)==MEROPS_SHA,'MEROPS hash changed')
        if source: req(sha(source)==expected['recovery_sha256'],'Recovery archive changed')
    try:
        expected=json.loads((HERE/'EXPECTED_REAL_INTAKE.json').read_text());source=a.recovery.resolve() if a.recovery else None
        if source is None:
            for f in sorted((root/'validation/fragpipe/PXD017865_semi_1w_1mmp4').glob('recovery_*/fragpipe_validation_audit.tar.gz')):
                if sha(f)==expected['recovery_sha256']:source=f;break
        req(source is not None,'Accepted recovery archive not located');frozen();run('new_checksums',['sha256sum','-c','SHA256SUMS'])
        req(sha(HERE/'stg_identification_intake.py')==sha(intake/'stg_identification_intake.py'),'Accepted intake code changed')
        req(sha(HERE/'EXPECTED_REAL_INTAKE.json')==sha(intake/'EXPECTED_REAL_INTAKE.json'),'Accepted intake reference changed')
        run('intake_checksums',['sha256sum','-c','SHA256SUMS'],intake)
        for mf in sorted(stage50.glob('RELEASE_CHECKSUMS*.sha256')):run('parent_'+mf.stem,['sha256sum','-c',mf.name],stage50)
        run('core_checksums',[a.core_python,stage50/'import_core/verify_package.py'])
        run('old_studio_regression',[a.ui_python,'-c','import unittest; from pathlib import Path; names=sorted(p.stem for p in Path(".").glob("test_*.py") if p.stem!="test_stage50_import"); r=unittest.TextTestRunner().run(unittest.TestLoader().loadTestsFromNames(names));raise SystemExit(not r.wasSuccessful())'],stage50)
        run('old_import_regression',[a.core_python,'-m','unittest','test_stage50_import','-q'],stage50)
        run('new_regression',[a.ui_python,'-m','unittest','-v','test_identification_intake','test_universal_native','test_universal_protocol'])
        real=audit/'real';run('real_native',[a.ui_python,HERE/'stage50_1b_real.py','--stage50',stage50,'--archive',source,'--out',real]);result=json.loads((real/'native_acceptance.json').read_text());req(result['status']=='PASS_NATIVE_PRIMARY_ONLY','Real native not accepted');rr=result['direct'];common=['--db',rr['db'],'--sha256',rr['sha256'],'--revision',rr['revision']];annotation=audit/'fragpipe_merops.zip';run('fragpipe_annotation',[a.ui_python,stage50/'stage41_2_merops.py',*common,'--merops',merops,'--merops-sha256',MEROPS_SHA,'--output',annotation]);run('fragpipe_annotation_audit',[a.ui_python,stage50/'stage41_2_verify.py',*common,'--merops-sha256',MEROPS_SHA,'--bundle',annotation]);run('streamlit_smoke',[a.ui_python,HERE/'stage50_1b_ui_check.py','--stage50',stage50,'--report',real/'direct/report.json','--annotation',annotation]);frozen()
        # Never publish a launch script until every gate, including browser AppTest, succeeded.
        for key in ('direct','universal','control'):
            rr0=result[key];req(sha(rr0['db'])==rr0['sha256'],'New DB changed: '+key)
        with zipfile.ZipFile(annotation) as z:state['annotation_summary']=json.loads(z.read('manifest.json'))['summary']
        state['status']='PASS_NATIVE_PRIMARY_ONLY'
    except (Exception,KeyboardInterrupt):state['failure']=traceback.format_exc();print(state['failure'],file=sys.stderr)
    finally:
        try:frozen();state['frozen_inputs_unchanged']=True
        except Exception:state['status']='FAIL';state['frozen_inputs_error']=traceback.format_exc()
        if state['status']=='PASS_NATIVE_PRIMARY_ONLY':
            q=shlex.quote;rr=result['direct'];variables={'STG_STAGE50':stage50,'STG_DB':rr['db'],'STG_SQLITE_SHA':rr['sha256'],'STG_REVISION':rr['revision'],'STG_MEROPS_ANNOTATION_ZIP':annotation,'STG_MEROPS_ANNOTATION_SHA':sha(annotation)}
            (audit/'launch.sh').write_text('#!/usr/bin/env bash\nset -euo pipefail\n'+''.join('export '+k+'='+q(str(v))+'\n' for k,v in variables.items())+'exec '+q(a.ui_python)+' -m streamlit run '+q(str(HERE/'universal_ui/studio_app_universal.py'))+' --server.address 127.0.0.1 --server.port 8515 --server.headless true --server.fileWatcherType none --browser.gatherUsageStats false\n')
        (audit/'status.json').write_text(json.dumps(state,indent=2)+'\n');bundle=audit/'stage50_1b_audit.zip'
        with zipfile.ZipFile(bundle,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(audit.iterdir()):
                if f.is_file() and (f.suffix in ('.log','.json','.sh') or f.name=='fragpipe_merops.zip'):z.write(f,f.name)
            for name in ('real/native_acceptance.json','real/normalized/report.json','real/direct/report.json','real/universal/report.json','real/control/report.json','real/direct/advanced.zip'):
                f=audit/name
                if f.is_file():z.write(f,name)
        print('AUDIT_ZIP='+str(bundle),flush=True);print('AUDIT_SHA256='+sha(bundle),flush=True)
        if state['status']=='PASS_NATIVE_PRIMARY_ONLY':print('LAUNCH_COMMAND=bash '+shlex.quote(str(audit/'launch.sh')),flush=True)
        print('STAGE 5.0.1B: '+state['status'],flush=True)
    return 0 if state['status']=='PASS_NATIVE_PRIMARY_ONLY' else 1
if __name__=='__main__':raise SystemExit(main())
