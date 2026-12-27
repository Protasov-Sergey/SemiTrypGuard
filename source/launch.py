#!/usr/bin/env python3
"""Single-user Linux/WSL launcher. No external servers, no shell execution."""
import argparse,os,subprocess,sys
from pathlib import Path
from project_manager import HERE,clean_env
from studio_design import THEME

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',type=Path,default=Path.home()/'SemiTrypGuard_workspace');p.add_argument('--port',type=int,default=8501);p.add_argument('--viewer-port',type=int,default=8502);p.add_argument('--max-upload-mb',type=int,default=200);a=p.parse_args()
    if not (1024<=a.port<=65535 and 1024<=a.viewer_port<=65535 and a.port!=a.viewer_port and 1<=a.max_upload_mb<=2048):p.error('Invalid ports or upload limit')
    env=clean_env(STG_WORKSPACE=a.workspace.expanduser().resolve(),STG_VIEWER_PORT=a.viewer_port,STG_MANAGER_PORT=a.port)
    env.update(THEME)
    print(f'Manager: http://127.0.0.1:{a.port}\nStudio: http://127.0.0.1:{a.viewer_port}\nWorkspace: {a.workspace}',flush=True)
    return subprocess.call([sys.executable,'-m','streamlit','run',str(HERE/'manager_app.py'),'--server.address','127.0.0.1','--server.port',str(a.port),'--server.headless','true','--server.fileWatcherType','none','--browser.gatherUsageStats','false','--server.maxUploadSize',str(a.max_upload_mb)],env=env)
if __name__=='__main__':raise SystemExit(main())
