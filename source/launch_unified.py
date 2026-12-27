"""Local cross-platform launcher; optional trusted read-only demo mode."""
import argparse, os, subprocess, sys, threading, time, urllib.request, webbrowser, socket
from pathlib import Path
from project_manager import HERE,clean_env
from studio_design import THEME

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',type=Path,default=Path.home()/'SemiTrypGuard_workspace');p.add_argument('--port',type=int,default=8501);p.add_argument('--demo-project',type=Path);p.add_argument('--open-browser',action='store_true');p.add_argument('--max-upload-mb',type=int,default=200);a=p.parse_args()
    if not (1024<=a.port<=65535 and 1<=a.max_upload_mb<=2048):p.error('Invalid port or upload limit')
    with socket.socket() as sock:sock.bind(('127.0.0.1',a.port))
    env=clean_env(STG_UNIFIED_MODE='demo' if a.demo_project else 'local',STG_WORKSPACE=a.workspace.expanduser().resolve());env.update(THEME)
    if a.demo_project:env['STG_DEMO_PROJECT']=str(a.demo_project.resolve(strict=True))
    url=f'http://127.0.0.1:{a.port}';print(url,flush=True)
    proc=subprocess.Popen([sys.executable,'-m','streamlit','run',str(HERE/'unified_app.py'),'--server.address','127.0.0.1','--server.port',str(a.port),'--server.headless','true','--server.fileWatcherType','none','--browser.gatherUsageStats','false','--server.maxUploadSize',str(a.max_upload_mb)],env=env,cwd=HERE)
    if a.open_browser:
        def browse():
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));deadline=time.monotonic()+60
            while proc.poll() is None and time.monotonic()<deadline:
                try:
                    with opener.open(url+'/_stcore/health',timeout=1) as r:
                        if r.status==200:webbrowser.open(url);return
                except OSError:pass
                time.sleep(.25)
        threading.Thread(target=browse,daemon=True).start()
    try:return proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        try:proc.wait(timeout=10)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
        return 0
if __name__=='__main__':raise SystemExit(main())
