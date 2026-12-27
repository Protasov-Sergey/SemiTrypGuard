"""Visual checkpoint; immutable scientific baseline and real computed browser views."""
import argparse, hashlib, json, os, shlex, subprocess, sys, tempfile, time, traceback, zipfile
from pathlib import Path
import project_manager as pm
from run_acceptance import verify_package
from stage60c_browser import EXPECTED_PROJECT, REVISION, browser_qa

PREVIOUS_SHA='3408637104fac1706feec24cc1a897900e83dfd20ed2bf54c2c28e5030ed61f3'
BASELINE_MANIFEST_SHA='2f7cabe40be544e2e7ace5488d0a5c76bc926b2823894ee960c98ea8032fa679'
CHANGED={'UNIFIED_PROVENANCE.json','build_unified_namespaces.py','studio_design.py','unified_app.py','unified_identipy/studio_app_stage50.py','unified_native/studio_app_universal.py','unified_identipy/stage39_ui.py','unified_native/stage39_ui.py','unified_identipy/stage41_2_ui.py','unified_native/stage41_2_ui.py'}

def previous(path):
    pm.require(pm.sha(path)==PREVIOUS_SHA,'Previous audit hash mismatch')
    with zipfile.ZipFile(path) as z:
        s=json.loads(z.read('status.json'));b=json.loads(z.read('demo/demo_result.json'))
        pm.require(z.testzip() is None and s['status']=='PASS_UNIFIED_LOCAL_AND_DEMO_CANDIDATE' and s['frozen_inputs_unchanged'] and s['biology_revision']==REVISION and s['package_members']==317 and len(s['steps'])==5 and all(x['status']=='PASS' for x in s['steps']) and b==s['browser'] and len(b['sections'])==9 and b['independent_sessions'] and b['rock1']=='PASS','Prior checkpoint not accepted')
    return s

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',required=True,type=Path);p.add_argument('--port',type=int,default=8522);a=p.parse_args();root=a.root.resolve();logs=root/'logs';logs.mkdir(parents=True,exist_ok=True);audit=Path(tempfile.mkdtemp(prefix='stage60c_',dir=logs));print('AUDIT_DIR='+str(audit),flush=True)
    state={'status':'FAIL','stage':'6.0C visual candidate','steps':[]};frozen={}
    def freeze(path,expected=None):
        path=Path(path);h=pm.sha(path);pm.require(expected is None or expected==h,'Checksum mismatch: '+str(path));frozen[str(path)]=h
    def step(name,fn):
        row={'name':name,'status':'FAIL'};state['steps'].append(row);start=time.monotonic();print('=== '+name+' ===',flush=True)
        try:r=fn();row['status']='PASS';print(name+': PASS',flush=True);return r
        finally:row['seconds']=round(time.monotonic()-start,3)
    def run(name,args,extra=None):
        def execute():
            env=pm.clean_env();env.update(extra or {});env['PYTHONNOUSERSITE']='1'
            for k in ('LD_LIBRARY_PATH','LD_PRELOAD','PYTHONHOME'):env.pop(k,None)
            with (audit/(name+'.log')).open('w',encoding='utf-8') as f:r=subprocess.run(list(map(str,args)),cwd=pm.HERE,env=env,stdout=f,stderr=subprocess.STDOUT)
            if r.returncode:print((audit/(name+'.log')).read_text(errors='replace')[-6000:],file=sys.stderr)
            pm.require(r.returncode==0,name+' failed')
        return step(name,execute)
    try:
        pm.require(1024<=a.port<=65534,'Invalid port')
        candidates=[x for x in logs.glob('stage60b_recovery_*/stage60b_recovery_audit.zip') if pm.sha(x)==PREVIOUS_SHA];pm.require(bool(candidates),'Exact accepted recovery audit missing');prior=sorted(candidates)[0];step('previous_checkpoint',lambda:previous(prior));freeze(prior,PREVIOUS_SHA)
        def integrity():
            n=verify_package();base=root/'releases/stage60b_unified_candidate';freeze(base/'SHA256SUMS',BASELINE_MANIFEST_SHA);freeze(pm.HERE/'SHA256SUMS');changed=set();total=0
            for row in (base/'SHA256SUMS').read_text().splitlines():
                h,name=row.split('  ',1);freeze(base/name,h);total+=1
                if pm.sha(pm.HERE/name)!=h:changed.add(name)
            pm.require(total==317 and changed==CHANGED,'Unexpected baseline changes: '+str(sorted(changed)))
            for row in (pm.HERE/'SHA256SUMS').read_text().splitlines():
                h,name=row.split('  ',1);freeze(pm.HERE/name,h)
            state.update(package_members=n,baseline_unchanged=total-len(changed),changed_ui_files=sorted(changed));return n
        step('package_integrity',integrity)
        project=root/'data/studies/study_5hn30i6i'
        def data_integrity():
            for n,h in EXPECTED_PROJECT.items():freeze(project/n,h)
            from unified_context import context_for
            c=context_for(project);pm.require(c.revision==REVISION and c.digest==EXPECTED_PROJECT['store/native.sqlite'],'Wrong study');return c
        c=step('study_integrity',data_integrity);state['biology_revision']=c.revision
        py=sys.executable
        run('environment',[py,'-c','''import sys,importlib.metadata as m
from packaging.utils import canonicalize_name
from pathlib import Path
assert sys.version_info[:3]==(3,12,13)
wanted={canonicalize_name(k):v for k,v in (s.split('==',1) for s in Path(sys.argv[1]).read_text().splitlines() if s and not s.startswith('#'))}
actual={canonicalize_name(d.metadata['Name']):d.version for d in m.distributions()}
assert wanted==actual and len(wanted)==45,(wanted,actual)
print('Exact versions:',len(wanted))''',pm.HERE/'requirements-linux64-py312.txt'])
        run('pip_check',[py,'-m','pip','check']);run('presentation_and_namespace_tests',[py,'-m','unittest','-v','test_unified','test_studio_design','test_stage60c','test_project_manager'])
        wrapper=logs/'stage51b_recovery_ppxiuoxt/chromium_wrapper.sh';tools=logs/'stage51b_pjUTd99l/browser_tools';cache=logs/'stage51b_pjUTd99l/browser_cache';freeze(wrapper);pm.require(os.access(wrapper,os.X_OK) and (tools/'playwright').is_dir() and cache.is_dir(),'Accepted browser runtime missing')
        run('local_browser_import_and_switch',[py,pm.HERE/'unified_browser_qa.py','--package',pm.HERE,'--work',audit/'browser_import','--browser-executable',wrapper],{'PYTHONPATH':str(tools),'PLAYWRIGHT_BROWSERS_PATH':str(cache)})
        sys.path.insert(0,str(tools));os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(cache)
        state['browser']=step('computed_demo_views',lambda:browser_qa(pm,project,audit/'demo',wrapper))
        b=state['browser'];pm.require(len(b['sections'])==9 and len(b['computed_views'])==4 and b['advanced_export_verified'] and b['independent_sessions'] and b['rock1']=='PASS','Incomplete browser proof')
        state['status']='PASS_VISUAL_COMPUTED_CANDIDATE'
    except BaseException:state['failure']=traceback.format_exc();print(state['failure'],file=sys.stderr)
    finally:
        try:
            changed=[k for k,v in frozen.items() if not Path(k).is_file() or pm.sha(k)!=v];state['frozen_inputs_unchanged']=not changed;state['changed_frozen_inputs']=changed
            if changed:state['status']='FAIL'
        except BaseException:state['status']='FAIL';state['final_integrity_failure']=traceback.format_exc()
        if state['status']=='PASS_VISUAL_COMPUTED_CANDIDATE':
            for name,args in [('launch_local.sh',['--workspace',root/'data/studies','--port',a.port]),('launch_demo.sh',['--demo-project',root/'data/studies/study_5hn30i6i','--port',a.port+1])]:
                (audit/name).write_text('#!/usr/bin/env bash\nset -euo pipefail\nexec '+shlex.join(list(map(str,[sys.executable,pm.HERE/'launch_unified.py',*args])))+'\n')
        pm.write(audit/'status.json',state);bundle=audit/'stage60c_audit.zip'
        with zipfile.ZipFile(bundle,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(audit.rglob('*')):
                if f.is_file() and not f.is_symlink() and f!=bundle and f.suffix in ('.log','.json','.png','.txt','.sh','.zip','.svg') and f.stat().st_size<=50*1024**2:z.write(f,f.relative_to(audit).as_posix())
        print('AUDIT_ZIP='+str(bundle),flush=True);print('AUDIT_SHA256='+pm.sha(bundle),flush=True)
        if state['status']=='PASS_VISUAL_COMPUTED_CANDIDATE':
            print('LAUNCH_LOCAL=bash '+shlex.quote(str(audit/'launch_local.sh')),flush=True);print('LAUNCH_DEMO=bash '+shlex.quote(str(audit/'launch_demo.sh')),flush=True)
        print('STAGE 6.0C: '+state['status'],flush=True)
    return 0 if state['status']=='PASS_VISUAL_COMPUTED_CANDIDATE' else 1
if __name__=='__main__':raise SystemExit(main())
