"""Capture real UI, with all traffic confined to loopback. No writes to study."""
import argparse,json,os,signal,subprocess,sys,traceback
from pathlib import Path
import project_manager as pm
from browser_qa import free_ports,health
from studio_design import NAV
HEADINGS={'Study summary':'Study summary','Explore cleavage sites':'Find and inspect a cleavage site','Cleavage motifs':'Explore recorded cleavage motifs','Motif explorer':'Observed cleavage motifs vs protocol-aware reference','Background comparison':'Observed motifs vs protein-matched opportunities','Protocol-aware background':'Protocol-aware sequence opportunity reference','Advanced motif analysis':'Advanced motif analysis & sensitivity','Known cleavage sites':'Known cleavage sites · MEROPS','Provenance & QC':'Source provenance and read-only checks'}

def main():
    p=argparse.ArgumentParser();p.add_argument('--project',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--browser-executable',required=True);a=p.parse_args();work=a.work.resolve();work.mkdir();state={'status':'FAIL','sections':[]};proc=[]
    try:
        project=a.project.resolve();registry,report,db=pm.checked_project(project);app,env=pm.viewer_spec(project);mp,vp=free_ports();env['STG_MANAGER_PORT']=str(mp)
        def start(args,e,label,port):
            with (work/(label+'.log')).open('w') as f: child=subprocess.Popen(args,env=e,cwd=work,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
            proc.append(child);health(port,child)
        start([sys.executable,str(pm.HERE/'launch.py'),'--workspace',str(project.parent),'--port',str(mp),'--viewer-port',str(vp)],pm.clean_env(),'manager',mp)
        start([sys.executable,'-m','streamlit','run',str(app),'--server.address','127.0.0.1','--server.port',str(vp),'--server.headless','true','--server.fileWatcherType','none','--browser.gatherUsageStats','false'],env,'studio',vp)
        from playwright.sync_api import sync_playwright,expect
        with sync_playwright() as pw:
            b=pw.chromium.launch(headless=True,executable_path=a.browser_executable);ctx=b.new_context(viewport={'width':1600,'height':1000},device_scale_factor=1);ctx.route('**/*',lambda route:route.continue_() if route.request.url.startswith(('http://127.0.0.1:','ws://127.0.0.1:','data:','blob:')) else route.abort());page=ctx.new_page();page.set_default_timeout(120000)
            def ready(page):
                expect(page.locator('[data-testid="stException"]')).to_have_count(0);expect(page.locator('[data-testid="stStatusWidget"]')).to_be_hidden(timeout=120000)
                page.evaluate('() => document.fonts.ready.then(() => true)');page.wait_for_timeout(300)
            try:
                page.goto(f'http://127.0.0.1:{mp}',wait_until='domcontentloaded');expect(page.get_by_text('SemiTrypGuard · Studies',exact=True)).to_be_visible();ready(page);page.locator('[data-testid="stSelectbox"]').filter(has_text='Study').locator('[data-baseweb="select"]').click();page.get_by_role('option').filter(has_text=registry['name']).click();expect(page.get_by_role('heading',name=registry['name'],exact=True)).to_be_visible();ready(page);page.screenshot(path=str(work/'00_manager.png'),full_page=False)
                page.goto(f'http://127.0.0.1:{vp}',wait_until='domcontentloaded');expect(page.get_by_text('SemiTrypGuard Studio',exact=True)).to_be_visible();sidebar=page.locator('[data-testid="stSidebar"]');expect(sidebar).to_be_visible()
                for i,section in enumerate(NAV,1):
                    sidebar.get_by_text(section,exact=True).click();expect(page.get_by_role('heading',name=HEADINGS[section],exact=True)).to_be_visible(timeout=120000);ready(page)
                    # No error alerts, as distinct from explanatory warnings.
                    errors=page.locator('[data-testid="stAlert"] [data-testid="stAlertContentError"]');expect(errors).to_have_count(0)
                    page.screenshot(path=str(work/f'{i:02d}_{section.lower().replace(" ","_").replace("&","and")}.png'),full_page=False);state['sections'].append(section);print(section+': captured',flush=True)
                state['status']='PASS_REAL_UI_CAPTURE'
            except BaseException:
                try:page.screenshot(path=str(work/'failure.png'),full_page=False);(work/'page.txt').write_text(page.locator('body').inner_text(timeout=3000))
                except Exception:pass
                raise
            finally:b.close()
        pm.require(pm.sha(db)==registry['db_sha256'],'Database changed')
    except BaseException:state.update(status='FAIL',failure=traceback.format_exc());print(state['failure'],file=sys.stderr)
    finally:
        for child in reversed(proc):
            try:os.killpg(child.pid,signal.SIGTERM);child.wait(timeout=15)
            except ProcessLookupError:pass
            except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait(timeout=10)
        pm.write(work/'capture_result.json',state)
    return 0 if state['status']=='PASS_REAL_UI_CAPTURE' else 1
if __name__=='__main__':raise SystemExit(main())
