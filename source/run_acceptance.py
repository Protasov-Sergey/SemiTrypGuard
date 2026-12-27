"""Single audit of a relocated package, without historical inputs or live databases."""
import argparse,importlib.metadata,json,os,platform,shlex,subprocess,sys,tempfile,time,traceback,zipfile
from pathlib import Path
import project_manager as pm

def verify_package():
    rows=(pm.HERE/'SHA256SUMS').read_text().splitlines();seen=set()
    for line in rows:
        digest,name=line.split('  ',1);p=pm.HERE/name
        pm.require(name not in seen and p.resolve().is_relative_to(pm.HERE) and p.is_file() and not p.is_symlink(),'Invalid package member: '+name);seen.add(name);pm.require(pm.sha(p)==digest,'Package checksum mismatch: '+name)
    return len(seen)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--audit-root',required=True,type=Path);p.add_argument('--workspace',required=True,type=Path);p.add_argument('--port',type=int,default=8516);p.add_argument('--viewer-port',type=int,default=8517);a=p.parse_args();a.audit_root.mkdir(parents=True,exist_ok=True);audit=Path(tempfile.mkdtemp(prefix='stage51a_',dir=a.audit_root.resolve()));state={'stage':'5.1A','status':'FAIL','steps':[]};print('AUDIT_DIR='+str(audit),flush=True)
    env=pm.clean_env();py=sys.executable
    def run(label,argv,cwd=pm.HERE,extra=None):
        argv=list(map(str,argv));step={'step':label,'status':'FAIL','command':shlex.join(argv)};state['steps'].append(step);print('=== '+label+' ===',flush=True);start=time.monotonic();log=audit/(label+'.log');e=dict(env);e.update(extra or {})
        with log.open('w') as f:r=subprocess.run(argv,cwd=cwd,env=e,stdout=f,stderr=subprocess.STDOUT)
        step.update(returncode=r.returncode,seconds=round(time.monotonic()-start,3));
        if r.returncode:print(log.read_text(errors='replace')[-6000:],file=sys.stderr,flush=True)
        pm.require(r.returncode==0,label+' failed');step['status']='PASS';print(label+': PASS',flush=True)
    try:
        pm.require(1024<=a.port<=65535 and 1024<=a.viewer_port<=65535 and a.port!=a.viewer_port,'Invalid ports')
        state['package_members']=verify_package();print('Package files verified:',state['package_members'],flush=True)
        versions={'python':sys.version,'platform':platform.platform(),'executable':sys.executable,'packages':{d.metadata['Name']:d.version for d in importlib.metadata.distributions() if d.metadata['Name']}}
        pm.write(audit/'environment.json',versions);pm.require(sys.version_info[:2]==(3,12),'Server acceptance requires Python 3.12')
        run('dependency_preflight',[py,'-c','import streamlit, pydantic, lxml, pandas; from streamlit.testing.v1 import AppTest; print(streamlit.__version__,pydantic.__version__,lxml.__version__,pandas.__version__)'])
        run('core_regression',[py,'-m','unittest','discover','-s','tests','-q'],pm.STAGE50/'import_core')
        run('studio_and_import_regression',[py,'-m','unittest','discover','-p','test_*.py','-q'],pm.STAGE50)
        run('universal_regression',[py,'-m','unittest','-v','test_identification_intake','test_universal_native','test_universal_protocol'],pm.NATIVE,{'STG_STAGE50':str(pm.STAGE50)})
        run('merops_context_regression',[py,'-m','unittest','-v','test_context_recovery'],pm.MEROPS,{'PYTHONPATH':str(pm.STAGE50)})
        run('manager_regression',[py,'-m','unittest','-v','test_project_manager'])
        run('manager_apptest',[py,pm.HERE/'manager_ui_smoke.py',audit/'gui_test'])
        gui=pm.read(audit/'gui_test/ui_result.json');pm.write(audit/'gui_result.json',gui)
        for fmt,path in sorted(gui['project_paths'].items()):run('viewer_'+fmt,[py,pm.HERE/'viewer_smoke.py',path])
        state['package_members_after']=verify_package();pm.require(state['package_members_after']==state['package_members'],'Source inventory changed');state['status']='PASS_PRODUCT_CANDIDATE'
    except (Exception,KeyboardInterrupt):state['failure']=traceback.format_exc();print(state['failure'],file=sys.stderr,flush=True)
    finally:
        if state['status']=='PASS_PRODUCT_CANDIDATE':
            args=[py,pm.HERE/'launch.py','--workspace',a.workspace.resolve(),'--port',a.port,'--viewer-port',a.viewer_port]
            (audit/'launch.sh').write_text('#!/usr/bin/env bash\nset -euo pipefail\nexec '+shlex.join(map(str,args))+'\n')
        pm.write(audit/'status.json',state);bundle=audit/'stage51a_audit.zip'
        with zipfile.ZipFile(bundle,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for f in sorted(audit.iterdir()):
                if f.is_file() and f!=bundle:z.write(f,f.name)
            # Include synthetic GUI diagnostics, not SQLite or source inputs.
            if (audit/'gui_test').is_dir():
                for f in sorted((audit/'gui_test').rglob('*')):
                    if f.is_file() and not f.is_symlink() and f.stat().st_size<=2*1024**2 and (f.suffix=='.log' or f.name in ('project.json','request.json','report.json','failure.txt','ui_result.json','store.stage50.json')):
                        z.write(f,f.relative_to(audit).as_posix())
        print('AUDIT_ZIP='+str(bundle),flush=True);print('AUDIT_SHA256='+pm.sha(bundle),flush=True)
        if state['status']=='PASS_PRODUCT_CANDIDATE':print('LAUNCH_COMMAND=bash '+shlex.quote(str(audit/'launch.sh')),flush=True)
        print('STAGE 5.1A: '+state['status'],flush=True)
    return 0 if state['status']=='PASS_PRODUCT_CANDIDATE' else 1
if __name__=='__main__':raise SystemExit(main())
