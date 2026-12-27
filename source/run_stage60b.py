"""Acceptance of the unified application; preserves Stage 6.0A and real studies."""
import argparse,json,os,shlex,subprocess,sys,tempfile,time,traceback,zipfile
from pathlib import Path
import project_manager as pm
from run_acceptance import verify_package
from unified_context import context_for
PRIOR_DIR='stage60a_bj4c8edo';PRIOR_SHA='53152467919b2998f583d3e724901fbfc383dfe5e9289631221fda67a744cf20'

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True,type=Path);p.add_argument('--port',type=int,default=8520);a=p.parse_args();root=a.root.resolve();logs=root/'logs';logs.mkdir(parents=True,exist_ok=True);audit=Path(tempfile.mkdtemp(prefix='stage60b_',dir=logs));print('AUDIT_DIR='+str(audit),flush=True);state={'status':'FAIL','stage':'6.0B','steps':[]};frozen={}
    env=pm.clean_env();env['PYTHONNOUSERSITE']='1'
    for key in ('PYTHONHOME','LD_LIBRARY_PATH','LD_PRELOAD'):env.pop(key,None)
    def freeze(path,expected=None):
        path=Path(path);digest=pm.sha(path);pm.require(expected is None or digest==expected,'Frozen input mismatch: '+str(path));frozen[str(path)]=digest
    def run(label,argv,extra=None):
        args=list(map(str,argv));step={'name':label,'status':'FAIL','argv':args};state['steps'].append(step);print('=== '+label+' ===',flush=True);start=time.monotonic();e=dict(env);e.update(extra or {})
        with (audit/(label+'.log')).open('w',encoding='utf-8') as f:r=subprocess.run(args,cwd=pm.HERE,env=e,stdout=f,stderr=subprocess.STDOUT)
        step.update(returncode=r.returncode,seconds=round(time.monotonic()-start,3));
        if r.returncode:print((audit/(label+'.log')).read_text(errors='replace')[-6000:],file=sys.stderr)
        pm.require(r.returncode==0,label+' failed');step['status']='PASS';print(label+': PASS',flush=True)
    try:
        pm.require(1024<=a.port<=65534,'Invalid port');state['package_members']=verify_package()
        original=root/'releases/stage60a_design_candidate';freeze(original/'SHA256SUMS');n=0
        for line in (original/'SHA256SUMS').read_text().splitlines():
            h,name=line.split('  ',1);freeze(original/name,h);pm.require(pm.sha(pm.HERE/name)==h,'Baseline member differs: '+name);n+=1
        pm.require(n==239,'Unexpected number of baseline members');state['baseline_files_unchanged']=n
        prior=logs/PRIOR_DIR/'stage60a_audit.zip';freeze(prior,PRIOR_SHA)
        with zipfile.ZipFile(prior) as z:
            old=json.loads(z.read('status.json'));pm.require(z.testzip() is None and old['status']=='PASS_DESIGN_SHELL_CANDIDATE' and old['frozen_inputs_unchanged'] and len(old['steps'])==8 and all(s['status']=='PASS' for s in old['steps']),'Prior acceptance missing')
        project=root/'data/studies/study_5hn30i6i';c=context_for(project);state['biology_revision']=c.revision;pm.require(c.revision==old['biology']['revision'],'Biology revision differs');registry=pm.read(project/'project.json');freeze(project/'project.json');freeze(project/'request.json',registry['request_sha256']);freeze(project/registry['report'],registry['report_sha256']);freeze(c.db,c.digest);freeze(c.annotation,c.annotation_digest)
        wrapper=logs/'stage51b_recovery_ppxiuoxt/chromium_wrapper.sh';tools=logs/'stage51b_pjUTd99l/browser_tools';cache=logs/'stage51b_pjUTd99l/browser_cache';freeze(wrapper);pm.require((tools/'playwright').is_dir() and os.access(wrapper,os.X_OK),'Accepted browser QA runtime missing');browser_env={'PYTHONPATH':str(tools),'PLAYWRIGHT_BROWSERS_PATH':str(cache)};py=sys.executable
        run('environment',[py,'-c','''import sys,importlib.metadata as m
from packaging.utils import canonicalize_name
from pathlib import Path
assert sys.version_info[:3]==(3,12,13)
wanted={canonicalize_name(k):v for k,v in (s.split('==',1) for s in Path(sys.argv[1]).read_text().splitlines() if s and not s.startswith('#'))}
actual={canonicalize_name(d.metadata['Name']):d.version for d in m.distributions()}
assert wanted==actual,(wanted,actual)
print('Exact versions:',len(wanted))''',pm.HERE/'requirements-linux64-py312.txt'])
        run('pip_check',[py,'-m','pip','check']);run('namespace_tests',[py,'-m','unittest','-v','test_unified'])
        run('biological_reproduction',[py,pm.HERE/'unified_science_check.py','--project',project])
        run('browser_import_and_switch',[py,pm.HERE/'unified_browser_qa.py','--package',pm.HERE,'--work',audit/'browser_import','--browser-executable',wrapper],browser_env)
        run('read_only_demo_two_sessions',[py,pm.HERE/'unified_real_qa.py','--project',project,'--work',audit/'demo','--browser-executable',wrapper],browser_env)
        pm.require(verify_package()==state['package_members'] and all(pm.sha(k)==v for k,v in frozen.items()),'Release or frozen inputs changed');state['frozen_inputs_unchanged']=True;state['status']='PASS_UNIFIED_LOCAL_AND_DEMO_CANDIDATE'
    except (Exception,KeyboardInterrupt):state['failure']=traceback.format_exc();print(state['failure'],file=sys.stderr)
    finally:
        if state['status']=='PASS_UNIFIED_LOCAL_AND_DEMO_CANDIDATE':
            for name,args in [('launch_local.sh',['--workspace',root/'data/studies','--port',a.port]),('launch_demo.sh',['--demo-project',root/'data/studies/study_5hn30i6i','--port',a.port+1])]:
                (audit/name).write_text('#!/usr/bin/env bash\nset -euo pipefail\nexec '+shlex.join(list(map(str,[sys.executable,pm.HERE/'launch_unified.py',*args])))+'\n')
        pm.write(audit/'status.json',state);bundle=audit/'stage60b_audit.zip'
        with zipfile.ZipFile(bundle,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(audit.rglob('*')):
                if f.is_file() and not f.is_symlink() and f!=bundle and f.suffix in ('.log','.json','.png','.txt','.sh','.zip') and f.stat().st_size<=20*1024**2:z.write(f,f.relative_to(audit).as_posix())
        print('AUDIT_ZIP='+str(bundle),flush=True);print('AUDIT_SHA256='+pm.sha(bundle),flush=True)
        if state['status']=='PASS_UNIFIED_LOCAL_AND_DEMO_CANDIDATE':print('LAUNCH_LOCAL=bash '+shlex.quote(str(audit/'launch_local.sh')),flush=True);print('LAUNCH_DEMO=bash '+shlex.quote(str(audit/'launch_demo.sh')),flush=True)
        print('STAGE 6.0B: '+state['status'],flush=True)
    return 0 if state['status']=='PASS_UNIFIED_LOCAL_AND_DEMO_CANDIDATE' else 1
if __name__=='__main__':raise SystemExit(main())
