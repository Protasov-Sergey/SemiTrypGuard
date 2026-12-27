import argparse, fcntl, os, signal, subprocess, sys, time, urllib.request, webbrowser
from pathlib import Path
import runpy
ROOT=Path(__file__).resolve().parent

def owns_listener(pid, port):
    """Confirm that the expected process owns the loopback listener."""
    endpoint = f"0100007F:{port:04X}"

    with open("/proc/net/tcp", encoding="ascii") as stream:
        rows = [line.split() for line in stream.readlines()[1:]]

    inodes = {
        row[9] for row in rows
        if row[1] == endpoint and row[3] == "0A"
    }

    if not inodes:
        return False

    try:
        descriptors = Path(f"/proc/{pid}/fd")
        for descriptor in descriptors.iterdir():
            try:
                target = os.readlink(descriptor)
            except OSError:
                continue

            if target.startswith("socket:[") and target[8:-1] in inodes:
                return True
    except OSError:
        return False

    return False


def main():
    p=argparse.ArgumentParser(); p.add_argument('--workspace',type=Path,default=Path.home()/'SemiTrypGuard_workspace'); p.add_argument('--port',type=int,default=8501); p.add_argument('--open-browser',action='store_true'); a=p.parse_args()
    if not 1024<=a.port<=65535:p.error('Invalid port')
    workspace = a.workspace.expanduser().resolve()

    if workspace.is_relative_to(ROOT) or ROOT.is_relative_to(workspace):
        p.error("Workspace and installation must be separate directories")

    workspace.mkdir(parents=True, exist_ok=True)
    lock=(workspace/'.linux.lock').open('a+b')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError: print('Workspace already active',file=sys.stderr);return 3
    logs=workspace/'launch_logs';logs.mkdir(exist_ok=True)
    env={k:v for k,v in os.environ.items() if not k.startswith('STG_') and k not in ('PYTHONPATH','PYTHONHOME','LD_PRELOAD','LD_LIBRARY_PATH')}
    env.update(PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')

    # Store process-local settings and temporary files outside the installation.
    private = workspace / ".stg_runtime"

    for key, name in (
        ("HOME", "home"),
        ("TMPDIR", "tmp"),
        ("TMP", "tmp"),
        ("TEMP", "tmp"),
        ("XDG_CACHE_HOME", "cache"),
        ("XDG_CONFIG_HOME", "config"),
        ("XDG_DATA_HOME", "data"),
        ("XDG_STATE_HOME", "state"),
    ):
        directory = private / name
        directory.mkdir(parents=True, exist_ok=True)

        if not directory.resolve().is_relative_to(workspace):
            raise RuntimeError("Runtime directory outside workspace")

        env[key] = str(directory)
    # Preserve the accepted application theme and launch parameters.
    theme = runpy.run_path(str(ROOT / "app" / "studio_design.py"))["THEME"]
    env.update(theme)
    env.update(
        STG_UNIFIED_MODE="local",
        STG_WORKSPACE=str(workspace),
    )

    stop=False
    def request(*_):
        nonlocal stop;stop=True
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):signal.signal(sig,request)
    url=f'http://127.0.0.1:{a.port}'; opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with (logs/f'linux_{time.time_ns()}.log').open('xb') as log:
        proc=subprocess.Popen([
            sys.executable, "-B", "-m", "streamlit", "run",
            str(ROOT / "app" / "unified_app.py"),
            "--server.address", "127.0.0.1",
            "--server.port", str(a.port),
            "--server.headless", "true",
            "--server.fileWatcherType", "none",
            "--browser.gatherUsageStats", "false",
            "--server.maxUploadSize", "200",
        ],cwd=ROOT/'app',env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            deadline=time.monotonic()+90
            while not stop and proc.poll() is None and time.monotonic()<deadline:
                if owns_listener(proc.pid, a.port):
                    try:
                        with opener.open(
                            url + "/_stcore/health", timeout=0.5
                        ) as response:
                            if (
                                response.status == 200
                                and response.read().strip() == b"ok"
                                and proc.poll() is None
                                and owns_listener(proc.pid, a.port)
                            ):
                                break
                    except OSError:
                        pass
                time.sleep(.25)
            else:return 0 if stop else 1
            print('READY '+url,flush=True)
            if a.open_browser:webbrowser.open(url)
            while not stop and proc.poll() is None:time.sleep(.25)
            return 0 if stop else proc.returncode
        finally:
            try:os.killpg(proc.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:proc.wait(timeout=15)
            except subprocess.TimeoutExpired:pass
            # Descendants may outlive the group leader.
            for _ in range(30):
                try:os.killpg(proc.pid,0)
                except ProcessLookupError:break
                time.sleep(.1)
            else:
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
            proc.wait(timeout=10)
if __name__=='__main__':raise SystemExit(main())
