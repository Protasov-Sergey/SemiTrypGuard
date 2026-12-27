#!/usr/bin/env python3
"""Resume only Stage 6.0B demo browser QA. Never modify the accepted release or study."""
import argparse, hashlib, json, os, shlex, signal, subprocess, sys, tempfile, time, traceback, zipfile
from pathlib import Path
from urllib.parse import urlsplit

PRIOR_SHA = 'f4fdab8c99b0922e392522e656a08914086c2c0fc811e7429760380aba6795a5'
PACKAGE_MANIFEST_SHA = '2f7cabe40be544e2e7ace5488d0a5c76bc926b2823894ee960c98ea8032fa679'
EXPECTED_PROJECT = {
    'project.json': 'b1406f8ccce2f634f3f5bfd5e66bfd130213b8b894dc2dd9c17b865b7d55a413',
    'request.json': 'd99d140262743fabf5e5635cf0467729164b26babdce93d2946a863db934651a',
    'store/report.json': '107d950057a58d82afbc35d109a6722c28d13146fc49d04237ac01686f7b983b',
    'store/native.sqlite': 'f53512554b9c04aa7cfe2578a5555616ffa1ee3d02558cf978ed4f517eacd3da',
    'merops_context_v2_ux3c_fdp/annotation.zip': 'ccd8496e0e02b7a02f74cdbd4ae14e62aa9070a89db0eae3462ab95ab3f64f8c',
}
REVISION = '17fe1a6c8374525665e5dacdb057ef9b27c1a45c387a873e242f69e58b3c614a'
PASS_STEPS = ['environment','pip_check','namespace_tests','biological_reproduction','browser_import_and_switch']
BROWSER_STEPS = ['manager_http','browser_identipy','browser_fragpipe','browser_universal','browser_scientific_equivalence','unified_universal','unified_identipy','unified_fragpipe','unified_switch_back','browser_input_and_database_integrity']
TIMEOUT = 600000
sys.dont_write_bytecode = True

def require(c, msg):
    if not c: raise RuntimeError(msg)

def sha(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def write(p, data):
    Path(p).write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')

def check_previous(path):
    require(sha(path)==PRIOR_SHA, 'Previous audit checksum mismatch')
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None, 'Previous audit damaged')
        s=json.loads(z.read('status.json'))
        require(s['status']=='FAIL' and s['stage']=='6.0B' and s['biology_revision']==REVISION and s['package_members']==317 and s['baseline_files_unchanged']==239, 'Unexpected prior checkpoint')
        require([(v['name'],v['status'],v['returncode']) for v in s['steps']]==[(n,'PASS',0) for n in PASS_STEPS]+[('read_only_demo_two_sessions','FAIL',1)], 'Unexpected prior steps')
        b=json.loads(z.read('browser_import/browser_result.json'))
        require(b['status']=='PASS_BROWSER_SYNTHETIC' and [(v['step'],v['status']) for v in b['steps']]==[(n,'PASS') for n in BROWSER_STEPS], 'Prior browser import not accepted')
        q=json.loads(z.read('biological_reproduction.log'))
        require(q['status']=='PASS_BIOLOGICAL_REPRODUCTION' and q['reference']['semi_N']['observed']==54 and q['reference']['semi_C']['observed']==86, 'Prior science not accepted')
        require('timeout 5000ms' in z.read('read_only_demo_two_sessions.log').decode() and 'Checking the study...' in z.read('demo/page.txt').decode(), 'Unexpected failure type')
    return {'sha256':PRIOR_SHA,'accepted_steps':PASS_STEPS,'browser_steps':BROWSER_STEPS}

def allowed(url,port):
    s=urlsplit(url)
    return s.scheme in ('data','blob') or (s.scheme in ('http','ws') and s.netloc==f'127.0.0.1:{port}')

def browser_qa(pm, project, work, wrapper):
    from browser_qa import free_ports, health
    from design_browser import HEADINGS
    from studio_design import NAV
    from playwright.sync_api import sync_playwright, expect
    work.mkdir(); workspace=work/'must_not_exist'; port,_=free_ports(); base=f'http://127.0.0.1:{port}'
    result={'status':'FAIL','expect_timeout_ms':TIMEOUT,'sections':[],'sessions':[],'blocked_external_requests':0}
    proc=None; pages=[]
    def errors(page):
        for selector in ('[data-testid="stException"]','[data-testid="stAlertContentError"]'):
            require(page.locator(selector).count()==0, 'Streamlit error: '+page.locator('body').inner_text(timeout=3000)[-6000:])
    def ready(page):
        expect(page.locator('[data-testid="stStatusWidget"]')).to_be_hidden(timeout=TIMEOUT)
        errors(page)
        page.evaluate('() => document.fonts.ready.then(() => true)')
    def heading(page, label):
        expect(page.get_by_role('heading',name=label,exact=True)).to_be_visible(timeout=TIMEOUT)
        ready(page)
    def metric(page,label,value):
        loc=page.locator('[data-testid="stMetric"]').filter(has_text=label).locator('[data-testid="stMetricValue"]')
        expect(loc).to_have_text(value,timeout=TIMEOUT)
    def home(page):
        heading(page,'Explore the biology of proteolysis')
        expect(page.get_by_text('New study',exact=True)).to_have_count(0,timeout=TIMEOUT)
        expect(page.locator('input[type="file"]')).to_have_count(0,timeout=TIMEOUT)
    def summary(page):
        heading(page,'Study summary')
        for label,value in [('PSMs','115,615'),('Physical sites','63,780'),('Analytical events','64,077'),('Evidence records','115,345')]:metric(page,label,value)
        expect(page.get_by_role('heading',name='Explore the biology of proteolysis',exact=True)).to_have_count(0,timeout=TIMEOUT)
        expect(page.locator('input[type="file"]')).to_have_count(0,timeout=TIMEOUT)
    def navigate(page,section):
        start=time.monotonic();page.locator('[data-testid="stSidebar"]').get_by_text(section,exact=True).click(timeout=TIMEOUT)
        heading(page,HEADINGS[section]);return round(time.monotonic()-start,3)
    def route_handler(route):
        if allowed(route.request.url,port):route.continue_()
        else:result['blocked_external_requests']+=1;route.abort()
    try:
        with (work/'demo.log').open('w',encoding='utf-8') as f:
            proc=subprocess.Popen([sys.executable,str(pm.HERE/'launch_unified.py'),'--demo-project',str(project),'--workspace',str(workspace),'--port',str(port)],env=pm.clean_env(),cwd=pm.HERE,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        health(port,proc)
        with sync_playwright() as pw:
            b=pw.chromium.launch(headless=True,executable_path=str(wrapper))
            try:
                for i in range(2):
                    ctx=b.new_context(viewport={'width':1600,'height':1000},device_scale_factor=1)
                    ctx.route('**/*',route_handler)
                    p=ctx.new_page();pages.append(p);p.set_default_timeout(TIMEOUT);p.goto(base,wait_until='domcontentloaded',timeout=TIMEOUT);home(p)
                    p.screenshot(path=str(work/f'home_{i+1}.png'))
                    t=time.monotonic();p.get_by_role('button',name='Open example',exact=True).click(timeout=TIMEOUT);summary(p)
                    result['sessions'].append({'session':i+1,'summary':'PASS','seconds':round(time.monotonic()-t,3)});print('Session',i+1,'summary PASS',flush=True)
                page,other=pages
                for i,section in enumerate(NAV,1):
                    seconds=navigate(page,section)
                    if section=='Known cleavage sites':
                        metric(page,'Exact database matches','943');metric(page,'Experimental physiological sites','336')
                        field=page.get_by_role('textbox',name='Filter accession (substring)',exact=True)
                        field.fill('Q13464');field.press('Enter')
                        expect(page.get_by_text('1 physical sites match the filters.',exact=True)).to_be_visible(timeout=TIMEOUT)
                        expect(page.get_by_text('sp|Q13464|ROCK1_HUMAN · 1113 · D|G',exact=True)).to_be_visible(timeout=TIMEOUT);ready(page)
                        result['rock1']='PASS';print('ROCK1 PASS',flush=True)
                    page.screenshot(path=str(work/f'{i:02d}_{section.lower().replace(" ","_").replace("&","and")}.png'))
                    result['sections'].append({'section':section,'seconds':seconds});print(section,'PASS',flush=True)
                # Capture computed views, not merely their unsubmitted forms.
                result['computed_views']=[]
                def compute(section,button,ready_text,filename):
                    navigate(page,section)
                    page.get_by_role('button',name=button,exact=True).click(timeout=TIMEOUT)
                    expect(page.get_by_text(ready_text,exact=True)).to_be_visible(timeout=TIMEOUT);ready(page)
                    page.get_by_text(ready_text,exact=True).scroll_into_view_if_needed();page.screenshot(path=str(work/filename))
                    result['computed_views'].append(section)
                compute('Background comparison','Compute protein-matched opportunity reference','Largest descriptive frequency differences','10_computed_background.png')
                compute('Protocol-aware background','Compute sequence-eligibility reference','Largest descriptive changes','11_computed_protocol.png')
                navigate(page,'Motif explorer')
                # Determine the existing form's button from its fixed UI label.
                page.get_by_role('button',name='Compute motif landscape',exact=True).click(timeout=TIMEOUT)
                field=page.get_by_role('textbox',name='Inspect a specific bond-anchored motif',exact=True);expect(field).to_be_visible(timeout=TIMEOUT);field.fill('DXXD|X')
                page.get_by_role('button',name='Inspect this motif',exact=True).click(timeout=TIMEOUT)
                heading(page,'A · Observed sequence profile (inspected motif)');page.get_by_role('heading',name='A · Observed sequence profile (inspected motif)',exact=True).scroll_into_view_if_needed();page.screenshot(path=str(work/'12_computed_motif.png'));result['computed_views'].append('Motif explorer')
                navigate(page,'Advanced motif analysis')
                field=page.get_by_role('textbox',name='Motif (e.g. F|S, F|X, F|!S, AF|S)',exact=True);field.fill('DXXD|X')
                page.get_by_role('button',name='Compute advanced analysis',exact=True).click(timeout=TIMEOUT)
                heading(page,'Orientation comparison and protocol sensitivity')
                page.get_by_role('heading',name='Orientation comparison and protocol sensitivity',exact=True).scroll_into_view_if_needed();page.screenshot(path=str(work/'13_computed_advanced.png'))
                with page.expect_download(timeout=TIMEOUT) as dl:
                    page.get_by_role('button',name='Download complete advanced analysis (ZIP)',exact=True).click(timeout=TIMEOUT)
                export=work/'advanced_DXXD.zip';dl.value.save_as(str(export))
                with page.expect_download(timeout=TIMEOUT) as dl:
                    page.get_by_role('button',name='Download chart (SVG)',exact=True).click(timeout=TIMEOUT)
                svg=work/'reference_sensitivity.svg';dl.value.save_as(str(svg))
                from stage60c_presentation import sensitivity_svg
                import math
                with zipfile.ZipFile(export) as z:
                    require(z.testzip() is None,'Advanced export damaged');m=json.loads(z.read('manifest.json'));rows=json.loads(z.read('summary.json'))['records']
                    require(m['query']=='DXXD|X' and m['scientific_revision']==REVISION and m['source_sqlite_sha256']==EXPECTED_PROJECT['store/native.sqlite'] and len(rows)==6,'Wrong advanced export scope')
                    for cls,n,obs,exp in [('semi_N',5281,54,24.260839453634414),('semi_C',2447,86,11.707172977466628)]:
                        r=next(r for r in rows if r['scenario']=='baseline' and r['event_class']==cls)
                        require(r['eligible_sites']==n and r['observed_sites']==obs and math.isclose(r['expected_weight'],exp,rel_tol=1e-10),'Biological result changed: '+str(r))
                    require(svg.read_bytes()==sensitivity_svg(rows).encode('utf-8'),'SVG does not match committed export')
                result['computed_views'].append('Advanced motif analysis');result['advanced_export_verified']=True
                navigate(page,'Provenance & QC')
                summary(other)
                navigate(other,'Cleavage motifs')
                heading(page,HEADINGS['Provenance & QC'])
                page.get_by_role('button',name='← Example home',exact=True).click(timeout=TIMEOUT);home(page)
                heading(other,HEADINGS['Cleavage motifs'])
                page.get_by_role('button',name='Open example',exact=True).click(timeout=TIMEOUT);summary(page)
                heading(other,HEADINGS['Cleavage motifs'])
                result['independent_sessions']=True
                require(not workspace.exists(),'Read-only demo created a workspace')
                result['status']='PASS_UNIFIED_DEMO_BROWSER'
            except BaseException:
                for i,p in enumerate(pages,1):
                    try:p.screenshot(path=str(work/f'failure_{i}.png'));(work/f'page_{i}.txt').write_text(p.locator('body').inner_text(timeout=3000),encoding='utf-8')
                    except Exception:pass
                raise
            finally:b.close()
    except BaseException:result['failure']=traceback.format_exc();print(result['failure'],file=sys.stderr)
    finally:
        if proc is not None:
            try:os.killpg(proc.pid,signal.SIGTERM);proc.wait(timeout=15)
            except ProcessLookupError:pass
            except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=10)
        write(work/'demo_result.json',result)
    require(result['status']=='PASS_UNIFIED_DEMO_BROWSER','Browser demo QA failed; see demo logs')
    return result
