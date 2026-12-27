"""Real loopback-browser QA. All inputs in this test are constructed, not experimental.
No production workspace or existing viewer is touched.
"""
import argparse, hashlib, json, os, signal, socket, subprocess, sys, time, traceback, urllib.request
from pathlib import Path


def require(c, message):
    if not c: raise RuntimeError(message)


def sha(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def fixture(package, root):
    sys.path.insert(0,str(package))
    import project_manager as pm
    sys.path.insert(0,str(pm.STAGE50))
    from stage50_demo import generate
    sys.path.pop(0)
    generate(root/'identipy')
    sys.path.insert(0,str(pm.NATIVE))
    from test_universal_native import row,write
    from stg_identification_intake import normalized_fp
    sys.path.pop(0)
    fa=root/'demo.fasta';fa.write_text('>sp|P12345|ENTRY\nMAACDEKPLK\n')
    fp=root/'psm.tsv';write(fp,[row()],fmt='fragpipe')
    u=root/'universal.tsv';write(u,list(normalized_fp(fp,'r',sha(fp))))
    pp=root/'fragger.params';pp.write_text('search_enzyme_sense_1=C\nsearch_enzyme_name_2=null\nsearch_enzyme_cut_2=\nsearch_enzyme_cut_1=KR\nsearch_enzyme_nocut_1=\nclip_nTerm_M=0\nnum_enzyme_termini=1\ndecoy_prefix=rev_\ndigest_min_length=4\ndigest_max_length=30\nallowed_missed_cleavage_1=2\n')
    return fa,fp,u,pp


def free_ports():
    with socket.socket() as a,socket.socket() as b:
        a.bind(('127.0.0.1',0));b.bind(('127.0.0.1',0));return a.getsockname()[1],b.getsockname()[1]


def health(port,proc):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({})); deadline=time.monotonic()+40
    while time.monotonic()<deadline:
        require(proc.poll() is None,'Manager process exited')
        try:
            with opener.open(f'http://127.0.0.1:{port}/_stcore/health',timeout=1) as r:
                if r.status==200:return
        except OSError:pass
        time.sleep(.25)
    raise RuntimeError('Manager health timeout')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--package',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--browser-executable',default=None);a=p.parse_args()
    package=a.package.resolve();work=a.work.resolve();work.mkdir(parents=True,exist_ok=False)
    root=work/'fixture';root.mkdir();workspace=work/'studies'
    result={'status':'FAIL','fixture':'constructed QA only; not experimental evidence','steps':[]};proc=None
    def record(label,**kw):result['steps'].append({'step':label,'status':'PASS',**kw});print(label+': PASS',flush=True)
    try:
        fa,fp,u,pp=fixture(package,root);source_hashes={str(f):sha(f) for f in root.rglob('*') if f.is_file()}
        port,viewer_port=free_ports();base=f'http://127.0.0.1:{port}'
        env={k:v for k,v in os.environ.items() if not k.startswith('STG_') and k!='PYTHONPATH'};env['PYTHONDONTWRITEBYTECODE']='1'
        with (work/'manager.log').open('w') as log:
            proc=subprocess.Popen([sys.executable,str(package/'launch_unified.py'),'--workspace',str(workspace),'--port',str(port)],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        health(port,proc);record('manager_http')
        from playwright.sync_api import sync_playwright,expect
        with sync_playwright() as pw:
            opts={'headless':True}
            if a.browser_executable:opts['executable_path']=a.browser_executable
            browser=pw.chromium.launch(**opts)
            context=browser.new_context(viewport={'width':1450,'height':1000});page=context.new_page();page.set_default_timeout(30000)
            # Keep all browser traffic local. No external URLs are required by the app.
            context.route('**/*',lambda route:route.continue_() if route.request.url.startswith(('http://127.0.0.1:', 'ws://127.0.0.1:', 'data:', 'blob:')) else route.abort())
            def text(s):return page.get_by_text(s,exact=True)
            def radio(s):text(s).click()
            def widget(testid,label):return page.locator(f'[data-testid="{testid}"]').filter(has_text=label)
            def input_value(label,v):
                field=widget('stTextInput',label).locator('input');field.fill(v);field.press('Tab');expect(field).to_have_value(v)
            def upload(label,f):
                w=widget('stFileUploader',label);expect(w).to_be_visible();w.locator('input[type=file]').set_input_files(str(f));expect(w.get_by_text(f.name,exact=True)).to_be_visible(timeout=60000)
            def choose(label,v):
                w=widget('stSelectbox',label);w.locator('[data-baseweb="select"]').click();page.get_by_role('option',name=v,exact=True).click();expect(w).to_contain_text(v)
            def snapshots():return {x.name for x in workspace.glob('study_*')}
            def verify_new(before,fmt,expected,files=None):
                deadline=time.monotonic()+180
                while time.monotonic()<deadline:
                    new=[x for x in workspace.glob('study_*') if x.name not in before and (x/'project.json').exists()]
                    if len(new)==1:
                        state=json.loads((new[0]/'project.json').read_text());
                        if state['status'] in ('PASS','FAIL'):break
                    time.sleep(.2)
                else:raise RuntimeError('No terminal project state')
                require(state['status']=='PASS',str(state));require(state['format']==fmt and state['counts']==expected,'Unexpected import counts: '+str(state))
                require(sha(new[0]/state['db'])==state['db_sha256'],'Database hash mismatch')
                if files:
                    for role,f in files.items():require(sha(new[0]/'inputs'/role/f.name)==sha(f),'Uploaded bytes differ: '+role)
                record('browser_'+fmt,project=new[0].name,counts=state['counts'],revision=state['revision'],db_sha256=state['db_sha256'],uploaded_roles=sorted(files or {}),constructed_fixture_flag=state.get('constructed_fixture'))
                page.screenshot(path=str(work/(fmt+'.png')),full_page=True);return new[0],state
            def submit():
                page.get_by_text('I confirm that these files and protocol settings belong to the same search workflow and I have checked their provenance.',exact=True).click()
                button=page.get_by_role('button',name='Validate and import',exact=True);expect(button).to_be_enabled();button.click();expect(text('Study imported and independently checked. Open My studies to analyze it.')).to_be_visible(timeout=180000)
            def fresh_form(fmt,name):
                # New session resets any cached widget values from a previous study.
                page.goto(base,wait_until='domcontentloaded');expect(text('SemiTrypGuard · Studies')).to_be_visible();radio('New study');expect(widget('stTextInput','Study name')).to_be_visible();radio(fmt);input_value('Study name',name)
            try:
                small={'psm':1,'site':1,'event':1,'evidence':1};idcounts={'psm':4,'site':3,'event':3,'evidence':3}
                fresh_form('IdentiPy + Scavager','Synthetic browser QA IdentiPy');before=snapshots();idfiles={'fasta':root/'identipy/demo.fasta','xml':root/'identipy/demo.pep.xml','full':root/'identipy/full.tsv','filtered':root/'identipy/filtered.tsv','log':root/'identipy/validation.log','command':root/'identipy/command.txt','members':root/'identipy/inputs.txt'}
                for role,label in [('fasta','Search FASTA'),('xml','IdentiPy pepXML'),('full','Scavager full PSM TSV'),('filtered','Scavager filtered PSM TSV'),('log','Original Scavager validation log'),('command','Original validation command text'),('members','Original input-identification list')]:upload(label,idfiles[role])
                input_value('Run ID','DEMO_01');submit();idp,ids=verify_new(before,'identipy',idcounts,idfiles)
                fresh_form('FragPipe psm.tsv','Synthetic browser QA FragPipe');before=snapshots();input_value('Run ID 1','r');upload('Search FASTA',fa);upload('PSM table 1',fp);upload('Effective MSFragger parameters (shared by all runs)',pp);submit();fpp,fps=verify_new(before,'fragpipe',small,{'fasta':fa,'run_0':fp,'params':pp})
                fresh_form('Universal TSV v1','Synthetic browser QA Universal TSV');before=snapshots();input_value('Run ID 1','r');upload('Search FASTA',fa);upload('PSM table 1',u);choose('Cleavage before proline','Allowed');choose('Initiator methionine clipping','Not allowed');choose('Minimum enzymatic termini','1');input_value('Decoy prefix','rev_');field=widget('stNumberInput','Reference minimum length').locator('input');field.fill('4');field.press('Tab');expect(field).to_have_value('4');submit();up,us=verify_new(before,'universal',small,{'fasta':fa,'run_0':u});require(fps['revision']==us['revision'],'Browser import science mismatch');record('browser_scientific_equivalence')
                radio('My studies')
                def open_study(name,expected):
                    w=widget('stSelectbox','Study');w.locator('[data-baseweb="select"]').click();page.get_by_role('option').filter(has_text=name).click();page.get_by_role('button',name='Open analytical Studio',exact=True).click()
                    expect(page.get_by_text('SemiTrypGuard Studio',exact=True)).to_be_visible(timeout=60000)
                    for label,value in zip(('PSMs','Physical sites','Analytical events','Evidence records'),expected):
                        expect(page.locator('[data-testid="stMetric"]').filter(has_text=label).locator('[data-testid="stMetricValue"]')).to_have_text(str(value),timeout=60000)
                    require(page.url.startswith(base),'Unexpected navigation to another server')
                    page.locator('[data-testid="stSidebar"]').get_by_text('Protocol-aware background',exact=True).click()
                    expect(page.get_by_role('heading',name='Protocol-aware sequence opportunity reference')).to_be_visible(timeout=60000)
                    page.get_by_role('button',name='← Studies',exact=True).click();expect(text('SemiTrypGuard · Studies')).to_be_visible()
                open_study('Synthetic browser QA Universal TSV',[1,1,1,1]);record('unified_universal')
                open_study('Synthetic browser QA IdentiPy',[4,3,3,3]);record('unified_identipy')
                open_study('Synthetic browser QA FragPipe',[1,1,1,1]);record('unified_fragpipe')
                open_study('Synthetic browser QA IdentiPy',[4,3,3,3]);record('unified_switch_back')
                for path,state in [(idp,ids),(fpp,fps),(up,us)]:require(sha(path/state['db'])==state['db_sha256'],'Viewer modified database')
                require(all(sha(f)==h for f,h in source_hashes.items()),'Fixture changed');record('browser_input_and_database_integrity');result['status']='PASS_BROWSER_SYNTHETIC'
            except BaseException:
                try:page.screenshot(path=str(work/'failure.png'),full_page=True);(work/'page.txt').write_text(page.locator('body').inner_text(timeout=3000),encoding='utf-8')
                except Exception:pass
                raise
            finally:browser.close()
    except BaseException:result['failure']=traceback.format_exc();print(result['failure'],file=sys.stderr)
    finally:
        if proc is not None:
            try:os.killpg(proc.pid,signal.SIGTERM);proc.wait(timeout=15)
            except ProcessLookupError:pass
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=10)
        (work/'browser_result.json').write_text(json.dumps(result,indent=2)+'\n');print(result['status'],flush=True)
    return 0 if result['status']=='PASS_BROWSER_SYNTHETIC' else 1
if __name__=='__main__':raise SystemExit(main())
