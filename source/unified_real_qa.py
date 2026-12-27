"""Read-only demo mode, real biological data, two isolated browser sessions."""
import argparse, json, os, signal, subprocess, sys, traceback
from pathlib import Path
import project_manager as pm
from browser_qa import free_ports,health
from design_browser import HEADINGS
from studio_design import NAV
from unified_context import context_for

def main():
    p=argparse.ArgumentParser();p.add_argument('--project',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--browser-executable',required=True);a=p.parse_args();a.work.mkdir();out={'status':'FAIL','sections':[]};proc=None
    try:
        c=context_for(a.project);port,_=free_ports();base=f'http://127.0.0.1:{port}';frozen={str(x):pm.sha(x) for x in [a.project/'project.json',a.project/'request.json',Path(c.db),Path(c.annotation)]}
        workspace=a.work/'must_not_exist'
        with (a.work/'demo.log').open('w') as f:proc=subprocess.Popen([sys.executable,str(pm.HERE/'launch_unified.py'),'--demo-project',str(a.project),'--workspace',str(workspace),'--port',str(port)],env=pm.clean_env(),stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        health(port,proc)
        from playwright.sync_api import sync_playwright,expect
        with sync_playwright() as pw:
            b=pw.chromium.launch(headless=True,executable_path=a.browser_executable)
            contexts=[b.new_context(viewport={'width':1600,'height':1000}) for _ in range(2)]
            pages=[]
            try:
                for ctx in contexts:
                    ctx.route('**/*',lambda route:route.continue_() if route.request.url.startswith(('http://127.0.0.1:', 'ws://127.0.0.1:', 'data:', 'blob:')) else route.abort());page=ctx.new_page();pages.append(page);page.set_default_timeout(120000);page.goto(base,wait_until='domcontentloaded');expect(page.get_by_role('heading',name='Explore the biology of proteolysis')).to_be_visible();expect(page.get_by_text('New study',exact=True)).to_have_count(0);page.get_by_role('button',name='Open example').click();expect(page.get_by_role('heading',name='Study summary',exact=True)).to_be_visible();expect(page.locator('[data-testid="stMetric"]').filter(has_text='PSMs').locator('[data-testid="stMetricValue"]')).to_have_text('115,615')
                page,other=pages;side=page.locator('[data-testid="stSidebar"]')
                for i,section in enumerate(NAV,1):
                    side.get_by_text(section,exact=True).click();expect(page.get_by_role('heading',name=HEADINGS[section],exact=True)).to_be_visible();expect(page.locator('[data-testid="stException"]')).to_have_count(0);expect(page.locator('[data-testid="stAlertContentError"]')).to_have_count(0);page.screenshot(path=str(a.work/f'{i:02d}.png'));out['sections'].append(section)
                expect(other.get_by_role('heading',name='Study summary',exact=True)).to_be_visible();out['independent_sessions']=True
                page.get_by_role('button',name='← Example home',exact=True).click();expect(page.get_by_role('heading',name='Explore the biology of proteolysis')).to_be_visible();expect(other.get_by_role('heading',name='Study summary',exact=True)).to_be_visible()
                pm.require(not workspace.exists(),'Read-only demo created a workspace');pm.require(all(pm.sha(k)==v for k,v in frozen.items()),'Demo modified a frozen study');out['status']='PASS_UNIFIED_DEMO_BROWSER'
            except BaseException:
                if pages:
                    try:pages[0].screenshot(path=str(a.work/'failure.png'));(a.work/'page.txt').write_text(pages[0].locator('body').inner_text(timeout=3000),encoding='utf-8')
                    except Exception:pass
                raise
            finally:b.close()
    except BaseException:out['failure']=traceback.format_exc();print(out['failure'],file=sys.stderr)
    finally:
        if proc is not None:
            try:os.killpg(proc.pid,signal.SIGTERM);proc.wait(timeout=15)
            except ProcessLookupError:pass
            except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=10)
        pm.write(a.work/'demo_result.json',out)
    return 0 if out['status']=='PASS_UNIFIED_DEMO_BROWSER' else 1
if __name__=='__main__':raise SystemExit(main())
