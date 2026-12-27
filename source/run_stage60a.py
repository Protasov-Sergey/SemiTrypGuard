"""Design-shell acceptance using an accepted runtime; no search/reimport of real data."""
import argparse,hashlib,json,os,shlex,subprocess,sys,tempfile,time,traceback,zipfile
from pathlib import Path
import project_manager as pm
from run_acceptance import verify_package

PRIOR='stage53_merops_recovery_hfbke9l3'
PRIOR_SHA='c2e88902c8f2129ffef368b348a758034c92ce046f099e8a27e8b6678d974ebe'
BROWSER_DIR='stage51b_recovery_ppxiuoxt'
BROWSER_SHA='b573fa849b3faf9240d842b14653201ed70ffc2afe71027d2a45ae2f1a74bf20'

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True,type=Path);p.add_argument('--port',type=int,default=8518);p.add_argument('--viewer-port',type=int,default=8519);a=p.parse_args();root=a.root.resolve();logs=root/'logs';logs.mkdir(parents=True,exist_ok=True);audit=Path(tempfile.mkdtemp(prefix='stage60a_',dir=logs));print('AUDIT_DIR='+str(audit),flush=True);state={'status':'FAIL','steps':[],'stage':'6.0A'}
    env=pm.clean_env();env['PYTHONNOUSERSITE']='1'
    for k in ('PYTHONHOME','LD_LIBRARY_PATH','LD_PRELOAD'):env.pop(k,None)
    py=sys.executable;frozen={}
    def run(label,argv,cwd=pm.HERE,extra=None):
        argv=list(map(str,argv));step={'name':label,'status':'FAIL','argv':argv};state['steps'].append(step);print('=== '+label+' ===',flush=True);start=time.monotonic();e=dict(env);e.update(extra or {})
        with (audit/(label+'.log')).open('w') as f:r=subprocess.run(argv,cwd=cwd,env=e,stdout=f,stderr=subprocess.STDOUT)
        step.update(returncode=r.returncode,seconds=round(time.monotonic()-start,3));
        if r.returncode:print((audit/(label+'.log')).read_text(errors='replace')[-6000:],file=sys.stderr)
        pm.require(r.returncode==0,label+' failed');step['status']='PASS';print(label+': PASS',flush=True)
    def freeze(path,expected=None):
        path=Path(path);digest=pm.sha(path);pm.require(expected is None or digest==expected,'Frozen input mismatch: '+str(path));frozen[str(path)]=digest
    def baseline():
        original=root/'releases/stage51_product_candidate';patch=root/'releases/stage53_merops_context';changes=pm.read(pm.HERE/'BASELINE_CHANGES.json');orig_members={}
        for line in (original/'SHA256SUMS').read_text().splitlines():
            h,name=line.split('  ',1);orig_members[name]=h;freeze(original/name,h)
            if name in changes['changed']:
                pm.require(changes['changed'][name]['before']==h and pm.sha(pm.HERE/name)==changes['changed'][name]['after'],'Unexpected change: '+name)
            else:pm.require(pm.sha(pm.HERE/name)==h,'Non-presentation component changed: '+name)
        pm.require(set(changes['changed'])<=set(orig_members),'Invalid change list')
        for name in ('stg_merops_context_recovery.py','stg_merops_recovery.py','stg_merops_verify_recovery.py','test_noncanonical.py'):
            freeze(patch/name);pm.require(pm.sha(patch/name)==pm.sha(pm.MEROPS_QUARANTINE/name),'Integrated quarantine differs from accepted recovery')
        return len(orig_members)-len(changes['changed'])
    try:
        pm.require(1024<=a.port<=65535 and 1024<=a.viewer_port<=65535 and a.port!=a.viewer_port,'Invalid ports')
        state['package_members']=verify_package();state['unchanged_baseline_files']=baseline()
        prior=logs/PRIOR/'stage53_merops_recovery_audit.zip';freeze(prior,PRIOR_SHA)
        with zipfile.ZipFile(prior) as z:
            old=json.loads(z.read('status.json'));pm.require(z.testzip() is None and old['status']=='PASS_BIO_MEROPS_QUARANTINE' and old['registry_attached'] and len(old['steps'])==10 and all(s['status']=='PASS' for s in old['steps']),'Prior MEROPS checkpoint not accepted');accepted=json.loads(z.read('project_after.json'))
        project=root/'data/studies/study_5hn30i6i';registry,report,db=pm.checked_project(project);pm.require(registry==accepted,'Biological registry differs from accepted record');freeze(project/'project.json');freeze(project/'request.json',registry['request_sha256']);freeze(project/registry['report'],registry['report_sha256']);freeze(db,registry['db_sha256']);annotation=project/registry['annotation'];freeze(annotation,registry['annotation_sha256']);state['biology']={'name':registry['name'],'revision':registry['revision'],'counts':registry['counts']}
        browser_prior=logs/BROWSER_DIR/'stage51b_browser_recovery_audit.tar.gz';freeze(browser_prior,BROWSER_SHA);wrapper=logs/BROWSER_DIR/'chromium_wrapper.sh';freeze(wrapper);tools=logs/'stage51b_pjUTd99l/browser_tools';cache=logs/'stage51b_pjUTd99l/browser_cache';pm.require((tools/'playwright').is_dir() and os.access(wrapper,os.X_OK),'Accepted browser QA runtime missing')
        state['preflight_passed']=True
        run('environment',[py,'-c','''import sys,importlib.metadata as m
from packaging.utils import canonicalize_name
from pathlib import Path
assert sys.version_info[:3]==(3,12,13)
wanted={canonicalize_name(k):v for k,v in (s.split('==',1) for s in Path(sys.argv[1]).read_text().splitlines() if s and not s.startswith('#'))}
actual={canonicalize_name(d.metadata['Name']):d.version for d in m.distributions()}
assert wanted==actual,(wanted,actual)
print('Exact versions:',len(wanted))''',pm.HERE/'requirements-linux64-py312.txt']);run('pip_check',[py,'-m','pip','check'])
        run('presentation_tests',[py,'-m','unittest','-v','test_studio_design'])
        run('quarantine_tests',[py,'-m','unittest','-v','test_noncanonical'],pm.MEROPS_QUARANTINE,{'PYTHONPATH':str(pm.STAGE50)})
        run('product_regression',[py,pm.HERE/'run_acceptance.py','--audit-root',audit/'regression','--workspace',audit/'unused_workspace','--port',a.port,'--viewer-port',a.viewer_port])
        run('biology_known_sites',[py,pm.HERE/'real_known_sites_check.py','--stage50',pm.STAGE50,'--native',pm.NATIVE,'--report',project/registry['report'],'--annotation',annotation])
        browser_env={'PYTHONPATH':str(tools),'PLAYWRIGHT_BROWSERS_PATH':str(cache)}
        run('browser_import_regression',[py,pm.HERE/'browser_qa.py','--package',pm.HERE,'--work',audit/'browser_import','--browser-executable',wrapper],extra=browser_env)
        run('real_ui_capture',[py,pm.HERE/'design_browser.py','--project',project,'--work',audit/'real_ui','--browser-executable',wrapper],extra=browser_env)
        pm.require(verify_package()==state['package_members'],'Release changed during QA');pm.require(all(pm.sha(k)==v for k,v in frozen.items()),'Frozen inputs changed during QA');state['frozen_inputs_unchanged']=True
        state['status']='PASS_DESIGN_SHELL_CANDIDATE'
    except (Exception,KeyboardInterrupt):state['failure']=traceback.format_exc();print(state['failure'],file=sys.stderr)
    finally:
        if state['status']=='PASS_DESIGN_SHELL_CANDIDATE':
            command=[py,pm.HERE/'launch.py','--workspace',root/'data/studies','--port',a.port,'--viewer-port',a.viewer_port];(audit/'launch.sh').write_text('#!/usr/bin/env bash\nset -euo pipefail\nexec '+shlex.join(map(str,command))+'\n')
        pm.write(audit/'status.json',state);bundle=audit/'stage60a_audit.zip'
        with zipfile.ZipFile(bundle,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(audit.rglob('*')):
                if f.is_file() and not f.is_symlink() and f!=bundle and f.suffix in ('.log','.json','.png','.txt','.sh','.zip') and f.stat().st_size<=20*1024**2:z.write(f,f.relative_to(audit).as_posix())
        print('AUDIT_ZIP='+str(bundle),flush=True);print('AUDIT_SHA256='+pm.sha(bundle),flush=True)
        if state['status']=='PASS_DESIGN_SHELL_CANDIDATE':print('LAUNCH_COMMAND=bash '+shlex.quote(str(audit/'launch.sh')),flush=True)
        print('STAGE 6.0A: '+state['status'],flush=True)
    return 0 if state['status']=='PASS_DESIGN_SHELL_CANDIDATE' else 1
if __name__=='__main__':raise SystemExit(main())
