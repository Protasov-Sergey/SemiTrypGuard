#!/usr/bin/env python3
"""Resume Stage 5.0.1B after verified native PASS, without repeating searches/imports."""
import argparse, hashlib, json, os, shlex, subprocess, sys, tempfile, time, traceback, zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
DB_SHA='3465c11b4a91323403e430de609af23be37e2efc55a7bbdd0ccf781194f9665a'
REV='5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd'
MEROPS_SHA='da2e976c7993a7c19adebf8ae2a12a237d8731bcc8cc1a83053bae4252b53af2'
def sha(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def req(ok,msg):
    if not ok: raise ValueError(msg)
def read(p):return json.loads(Path(p).read_text())
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True,type=Path);p.add_argument('--previous',required=True,type=Path);a=p.parse_args()
    root=a.root.resolve();prev=a.previous.resolve();logs=root/'logs';logs.mkdir(parents=True,exist_ok=True)
    audit=Path(tempfile.mkdtemp(prefix='stage50_1b_recovery_',dir=logs));state={'stage':'5.0.1B-recovery','status':'FAIL','steps':[],'previous_audit':str(prev),'reused_native_import':False};print('AUDIT_DIR='+str(audit),flush=True)
    stage50=root/'releases/stage50_import_20261212';native=root/'releases/stage50_1_native';intake=root/'releases/stage50_1_intake';merops=root/'references/MEROPS/12.6/meropsweb126.sql.gz';old=root/'data/native.sqlite';archive=prev/'stage50_1b_audit.zip';py=sys.executable;frozen={};rr=None
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1');env.pop('PYTHONPATH',None);env['STG_STAGE50']=str(stage50)
    patch_env=dict(env,PYTHONPATH=str(stage50))
    def run(label,argv,cwd=HERE,patched=False):
        argv=list(map(str,argv));step={'step':label,'status':'FAIL','command':shlex.join(argv)};state['steps'].append(step);print('=== '+label+' ===',flush=True);start=time.monotonic();log=audit/(label+'.log')
        with log.open('w') as f:r=subprocess.run(argv,cwd=cwd,env=patch_env if patched else env,stdout=f,stderr=subprocess.STDOUT)
        step.update(returncode=r.returncode,seconds=round(time.monotonic()-start,3))
        if r.returncode: print(log.read_text(errors='replace')[-6000:],file=sys.stderr,flush=True)
        req(r.returncode==0,label+' failed');step['status']='PASS';print(label+': PASS',flush=True)
    def check_frozen():
        req(bool(frozen),'No frozen inputs registered')
        for path,h in frozen.items():req(sha(path)==h,'Frozen input mismatch: '+str(path))
    try:
        req(prev.is_relative_to(logs.resolve()),'Previous run is outside logs')
        exp=read(HERE/'EXPECTED_PREVIOUS.json');req(sha(archive)==exp['audit_sha256'],'Previous audit SHA256 mismatch')
        with zipfile.ZipFile(archive) as z:
            req(z.testzip() is None and len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(exp['members']),'Previous audit inventory')
            for n,h in exp['members'].items():req(digest(z.read(n))==h,'Previous member mismatch: '+n)
            status=json.loads(z.read('status.json'));r=json.loads(z.read('real/native_acceptance.json'))
            req(status['status']=='FAIL' and status['steps'][-1]['step']=='fragpipe_annotation' and status['steps'][-1]['status']=='FAIL','Unexpected previous failure')
            req(all(s['status']=='PASS' for s in status['steps'][:-1]) and status['frozen_inputs_unchanged'],'Previous acceptance incomplete')
            req('Unsupported MEROPS context residue' in z.read('fragpipe_annotation.log').decode(),'Previous failure not the expected decoder failure')
            for n in ('real/native_acceptance.json','real/direct/report.json','real/universal/report.json','real/control/report.json','real/direct/advanced.zip','real/normalized/report.json'):
                req(sha(prev/n)==exp['members'][n],'Previous server artifact changed: '+n)
        req(r['status']=='PASS_NATIVE_PRIMARY_ONLY' and r['local_native_reference_match'] and r['intake_report_exact_match'],'Prior native acceptance not passed')
        d,u,c=[r[k] for k in ('direct','universal','control')];req(d['revision']==u['revision'] and d['proof']==u['proof'] and d['counts']==u['counts'],'Prior native equivalence failed');req(d['counts']['psm']==106567 and d['semi_sites']==1310 and c['counts']['psm']==52886 and c['semi_sites']==0,'Unexpected counts')
        frozen={old:DB_SHA,merops:MEROPS_SHA,archive:exp['audit_sha256']}
        for n in ('direct','universal','control'):
            record=r[n];path=Path(record['db']);req(path.resolve()==(prev/'real'/n/'native.sqlite').resolve(),'Unexpected database path: '+n);frozen[path]=record['sha256']
        for n,h in exp['stage50_files'].items():frozen[stage50/n]=h
        for record in (d,u,c):
            for path,h in record['input_hashes'].items(): frozen[Path(path)]=h
        norm=read(prev/'real/normalized/report.json');fas=list((prev/'real/source').glob('*.fas'));req(len(fas)==1,'Expected one FASTA');frozen[fas[0]]=norm['fasta_sha256']
        source_candidates=list((root/'validation/fragpipe/PXD017865_semi_1w_1mmp4').glob('recovery_*/fragpipe_validation_audit.tar.gz'));source=next((x for x in source_candidates if sha(x)==norm['recovery_sha256']),None);req(source is not None,'Original FragPipe recovery archive missing');frozen[source]=norm['recovery_sha256']
        check_frozen();state['reused_native_import']=True;state['previous_audit_sha256']=exp['audit_sha256'];state['verified_native_proof']=d['proof'];rr=d
        run('recovery_checksums',['sha256sum','-c','SHA256SUMS'])
        run('native_release_checksums',['sha256sum','-c','SHA256SUMS'],native)
        run('intake_release_checksums',['sha256sum','-c','SHA256SUMS'],intake)
        for f in sorted(stage50.glob('RELEASE_CHECKSUMS*.sha256')):run('parent_'+f.stem,['sha256sum','-c',f.name],stage50)
        run('context_regression',[py,'-m','unittest','-v','test_context_recovery'],patched=True)
        # Historical accepted dataset: no changes in any scientific export table.
        historical=audit/'historical_merops.zip';oldcommon=['--db',old,'--sha256',DB_SHA,'--revision',REV];margs=['--merops',merops,'--merops-sha256',MEROPS_SHA]
        run('historical_annotation',[py,HERE/'stg_merops_recovery.py',*oldcommon,*margs,'--output',historical],patched=True)
        run('historical_independent',[py,HERE/'stg_merops_verify_recovery.py',*oldcommon,'--merops-sha256',MEROPS_SHA,'--bundle',historical],patched=True)
        expected=read(HERE/'EXPECTED_HISTORICAL.json')
        with zipfile.ZipFile(historical) as z:
            req(json.loads(z.read('manifest.json'))['summary']==expected['summary'],'Historical summary changed')
            req({n:digest(z.read(n)) for n in z.namelist() if n!='manifest.json'}==expected['table_sha256'],'Historical export table changed')
        state['historical_scientific_tables_unchanged']=True
        common=['--db',rr['db'],'--sha256',rr['sha256'],'--revision',rr['revision']];annotation=audit/'fragpipe_merops.zip'
        run('fragpipe_annotation',[py,HERE/'stg_merops_recovery.py',*common,*margs,'--output',annotation],patched=True)
        run('fragpipe_annotation_audit',[py,HERE/'stg_merops_verify_recovery.py',*common,'--merops-sha256',MEROPS_SHA,'--bundle',annotation],patched=True)
        with zipfile.ZipFile(annotation) as z:
            summary=json.loads(z.read('manifest.json'))['summary'];req(summary['site_count']==rr['semi_sites'],'Annotation site denominator mismatch');state['annotation_summary']=summary
        run('streamlit_smoke',[py,native/'stage50_1b_ui_check.py','--stage50',stage50,'--report',prev/'real/direct/report.json','--annotation',annotation]);check_frozen()
        state['status']='PASS_NATIVE_PRIMARY_ONLY'
    except (Exception,KeyboardInterrupt):state['failure']=traceback.format_exc();print(state['failure'],file=sys.stderr,flush=True)
    finally:
        try:check_frozen();state['frozen_inputs_unchanged']=True
        except Exception:state['status']='FAIL';state['frozen_inputs_unchanged']=False;state['frozen_inputs_error']=traceback.format_exc()
        if state['status']=='PASS_NATIVE_PRIMARY_ONLY':
            q=shlex.quote;variables={'STG_STAGE50':stage50,'STG_DB':rr['db'],'STG_SQLITE_SHA':rr['sha256'],'STG_REVISION':rr['revision'],'STG_MEROPS_ANNOTATION_ZIP':annotation,'STG_MEROPS_ANNOTATION_SHA':sha(annotation)}
            (audit/'launch.sh').write_text('#!/usr/bin/env bash\nset -euo pipefail\n'+''.join('export '+k+'='+q(str(v))+'\n' for k,v in variables.items())+'exec '+q(py)+' -m streamlit run '+q(str(native/'universal_ui/studio_app_universal.py'))+' --server.address 127.0.0.1 --server.port 8515 --server.headless true --server.fileWatcherType none --browser.gatherUsageStats false\n')
        (audit/'status.json').write_text(json.dumps(state,indent=2)+'\n');bundle=audit/'stage50_1b_recovery_audit.zip'
        with zipfile.ZipFile(bundle,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(audit.iterdir()):
                if f!=bundle and f.is_file():z.write(f,f.name)
        print('AUDIT_ZIP='+str(bundle),flush=True);print('AUDIT_SHA256='+sha(bundle),flush=True)
        if state['status']=='PASS_NATIVE_PRIMARY_ONLY':print('LAUNCH_COMMAND=bash '+shlex.quote(str(audit/'launch.sh')),flush=True)
        print('STAGE 5.0.1B RECOVERY: '+state['status'],flush=True)
    return 0 if state['status']=='PASS_NATIVE_PRIMARY_ONLY' else 1
if __name__=='__main__':raise SystemExit(main())
