"""Local, single-user import manager; scientific components run in isolated processes."""
from __future__ import annotations
import atexit, hashlib, json, os, re, shutil, socket, sqlite3, subprocess, sys, tempfile, time, traceback, urllib.request
from pathlib import Path
from contextlib import closing

HERE=Path(__file__).resolve().parent
STAGE50=HERE/'components/stage50_import_20261212'
NATIVE=HERE/'components/stage50_1_native'
MEROPS=HERE/'components/stage50_1b_recovery'
MEROPS_QUARANTINE=HERE/'components/stage53_merops_context'
MEROPS_SHA='da2e976c7993a7c19adebf8ae2a12a237d8731bcc8cc1a83053bae4252b53af2'
FORMATS=('identipy','fragpipe','universal')
ROLE_KEYS={'fasta':'fasta','xml':'pepxml','full':'psms_full','filtered':'psms_filtered','log':'log','command':'command','members':'input_list'}

def require(c,msg):
    if not c: raise ValueError(msg)

def sha(path):
    with Path(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def read(path):
    def unique(pairs):
        d={}
        for k,v in pairs:
            require(k not in d,'Duplicate JSON key: '+k);d[k]=v
        return d
    return json.loads(Path(path).read_text(encoding='utf-8'),object_pairs_hook=unique)

def write(path,value):
    with Path(path).open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n')

def update(path,value):
    path=Path(path);fd,tmp=tempfile.mkstemp(prefix='.status-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(value,f,indent=2,ensure_ascii=False,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def source(path):
    p=Path(path).expanduser().resolve(strict=True);require(p.is_file(),'Not a regular file: '+str(p));return p

def clean_env(**extra):
    env={k:v for k,v in os.environ.items() if not k.startswith('STG_') and k!='PYTHONPATH'}
    env.update(PYTHONDONTWRITEBYTECODE='1');env.update({k:str(v) for k,v in extra.items()});return env

def run_step(project,label,args,env=None):
    log=Path(project)/(label+'.log');argv=[str(x) for x in args]
    with log.open('x',encoding='utf-8') as f:
        f.write(json.dumps(argv,ensure_ascii=False)+'\n');f.flush()
        p=subprocess.run(argv,stdout=f,stderr=subprocess.STDOUT,env=env or clean_env(),cwd=project)
    require(p.returncode==0,f'{label} failed (exit {p.returncode}); see {log.name}')

def new_project(workspace,name,fmt):
    require(fmt in FORMATS,'Unsupported format');require(isinstance(name,str) and 0<len(name.strip())<=120,'Enter a study name (1–120 characters)')
    base=Path(workspace).expanduser().resolve();base.mkdir(parents=True,exist_ok=True)
    p=Path(tempfile.mkdtemp(prefix='study_',dir=base));write(p/'project.json',{'schema':'stg-project-1','name':name.strip(),'format':fmt,'status':'PENDING','created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())});return p

def save_upload(project,role,filename,stream):
    # Browser-supplied filenames are data, not paths. Different roles preserve original basenames.
    require(re.fullmatch(r'[A-Za-z0-9_-]+',role),'Invalid upload role');require(isinstance(filename,str) and filename not in ('','.','..') and '/' not in filename and '\\' not in filename and '\x00' not in filename,'Unsafe uploaded filename')
    dest=Path(project)/'inputs'/role/filename;dest.parent.mkdir(parents=True,exist_ok=False)
    with dest.open('xb') as f:shutil.copyfileobj(stream,f,1024*1024)
    require(dest.stat().st_size>0,'Empty upload');return dest.resolve()

def single_identipy_config(project,roles,run_id,decoy_prefix):
    require(set(roles)==set(ROLE_KEYS),'All seven source documents are required');require(re.fullmatch(r'[A-Za-z0-9_-]{1,128}',run_id),'Invalid run ID');require(bool(decoy_prefix),'Explicit decoy prefix required')
    paths={k:source(v) for k,v in roles.items()};members=[v.strip() for v in paths['members'].read_text(encoding='utf-8-sig').splitlines() if v.strip()]
    require(len(members)==1 and Path(members[0]).name==paths['xml'].name,'Single-run wizard requires exactly one matching documented member; use the manifest route for shared/multiple invocations')
    cfg={'schema_version':'native-intake-2','files':[{'key':k,'path':str(v),'role':ROLE_KEYS[k]} for k,v in paths.items()], 'runs':[{'run_id':run_id,'pepxml':'xml','psms_full':'full','psms_filtered':'filtered','fasta':'fasta'}], 'invocations':[{'invocation_id':'INV1','log':'log','command':'command','input_list':'members','member_bindings':{members[0]:run_id},'missing_policy':'require_all','provenance_kind':'historical_source_documents'}], 'decoy_prefix':decoy_prefix,'allow_row_quarantine':False}
    target=Path(project)/'config.json';write(target,cfg);return target

def protocol_from_params(path):
    # Import the already accepted parser without affecting Studio's import paths.
    sys.path.insert(0,str(NATIVE))
    try:
        from stg_identification_intake import params,parse_fp_rule
        d=params(source(path));r=parse_fp_rule(d)
        return {'nocut':r['nocut'],'clip':r['clip_nterm_m'],'min_ntt':int(d['num_enzyme_termini']),'decoy_prefix':d['decoy_prefix'],'min_length':int(d['digest_min_length']),'max_length':int(d['digest_max_length']),'missed':int(d['allowed_missed_cleavage_1'])}
    finally:sys.path.pop(0)

def verify_db(db,report):
    db=source(db);require(sha(db)==report['sha256'],'Database SHA256 mismatch')
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as con:
        require(con.execute('PRAGMA quick_check').fetchone()[0]=='ok','SQLite quick_check failed');require(not con.execute('PRAGMA foreign_key_check').fetchone(),'Foreign key violation')
        meta=json.loads(con.execute("SELECT value FROM meta WHERE key='summary'").fetchone()[0]);require(meta['analysis_revision']==report['revision'],'Scientific revision mismatch')
        for table in ('psm','site','event','evidence'):
            require(con.execute('SELECT count(*) FROM '+table).fetchone()[0]==report['counts'][table],f'Count mismatch: {table}')
    require(sha(db)==report['sha256'],'Read-only verification modified database')

def record_failure(project,exc):
    p=Path(project);state=read(p/'project.json');state.update(status='FAIL',error=str(exc));update(p/'project.json',state)
    (p/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8')

def import_project(project,spec):
    p=Path(project).resolve(strict=True);state=read(p/'project.json');fmt=state['format'];require(state['status']=='PENDING','Project already attempted; create a new project')
    # Exclusive one-shot import; no silent overwrite/retry.
    with (p/'import.lock').open('x') as f:f.write('one-shot import\n')
    try:
        state['status']='RUNNING';update(p/'project.json',state);write(p/'request.json',spec)
        if fmt=='identipy':
            config=source(spec['config']);manifest=p/'manifest.json'
            run_step(p,'manifest',[sys.executable,STAGE50/'stage50_import.py','manifest','--config',config,'--out',manifest])
            run_step(p,'import',[sys.executable,STAGE50/'stage50_import.py','import','--manifest',manifest,'--out',p/'store'])
            report_path=p/'store.stage50.json';expected='PASS_IMPORT_CONTRACT'
        else:
            pr=spec['protocol'];protocol_source=spec.get('protocol_source');
            if protocol_source:
                pp=source(protocol_source['path']);require(sha(pp)==protocol_source['sha256'] and protocol_from_params(pp)==pr,'Protocol source mismatch')
            require(pr['nocut'] in ('','P') and type(pr['clip']) is bool and pr['min_ntt'] in (1,2) and bool(pr['decoy_prefix']),'Invalid protocol');require(4<=pr['min_length']<=pr['max_length']<=60 and 0<=pr['missed']<=5,'Invalid sequence-reference parameters')
            pairs=spec['runs'];require(pairs and len({r['run_id'] for r in pairs})==len(pairs),'Run IDs must be unique')
            argv=[sys.executable,NATIVE/'stg_universal_native.py','--stage50',STAGE50,'--format',fmt,'--fasta',source(spec['fasta']),'--out',p/'store','--nocut',pr['nocut'],'--clip-nterm-m','yes' if pr['clip'] else 'no','--min-ntt',pr['min_ntt'],'--decoy-prefix',pr['decoy_prefix'],'--reference-min-length',pr['min_length'],'--reference-max-length',pr['max_length'],'--reference-missed',pr['missed']]
            for r in pairs:
                require(re.fullmatch(r'[A-Za-z0-9_-]{1,128}',r['run_id']),'Invalid run ID');argv+=['--input',r['run_id']+'='+str(source(r['path']))]
            run_step(p,'import',argv);report_path=p/'store/report.json';expected='PASS_NATIVE_PRIMARY_ONLY'
        if fmt!='identipy' and protocol_source:require(sha(pp)==protocol_source['sha256'],'Protocol file changed during import')
        report=read(report_path);require(report['status']==expected,'Unexpected import status');db=p/'store/native.sqlite';require(Path(report['db']).resolve()==db.resolve(),'Importer returned unexpected DB path');verify_db(db,report)
        state.update(status='PASS',import_status=expected,request_sha256=sha(p/'request.json'),report=report_path.relative_to(p).as_posix(),report_sha256=sha(report_path),db='store/native.sqlite',db_sha256=report['sha256'],revision=report['revision'],counts={k:report['counts'][k] for k in ('psm','site','event','evidence')},constructed_fixture=report.get('constructed_fixture',False));update(p/'project.json',state);return state
    except (Exception,KeyboardInterrupt) as exc:record_failure(p,exc);raise

def demo_project(workspace):
    p=new_project(workspace,'Synthetic IdentiPy demonstration','identipy')
    try:
        run_step(p,'demo',[sys.executable,STAGE50/'stage50_demo.py',p/'demo_inputs'])
        return p,import_project(p,{'config':str(p/'demo_inputs/config.json')})
    except (Exception,KeyboardInterrupt) as exc:
        if read(p/'project.json')['status']!='FAIL':record_failure(p,exc)
        raise

def checked_project(project):
    p=Path(project).resolve(strict=True);state=read(p/'project.json');require(state['status']=='PASS' and state['format'] in FORMATS,'Study not accepted')
    require(sha(p/'request.json')==state['request_sha256'],'Import request modified');rpt=(p/state['report']).resolve(strict=True);db=(p/state['db']).resolve(strict=True);require(rpt.is_relative_to(p) and db.is_relative_to(p),'Project artifact outside workspace');require(sha(rpt)==state['report_sha256'],'Import report modified');report=read(rpt);require(report['sha256']==state['db_sha256'] and report['revision']==state['revision'],'Registry mismatch');require(sha(db)==state['db_sha256'],'Study database modified');return state,report,db

def annotate_project(project,dump):
    p=Path(project).resolve(strict=True);state,report,db=checked_project(p);dump=source(dump);require(sha(dump)==MEROPS_SHA,'Only the pinned MEROPS snapshot is supported by this candidate')
    ad=Path(tempfile.mkdtemp(prefix='merops_',dir=p));bundle=ad/'annotation.zip';common=['--db',db,'--sha256',report['sha256'],'--revision',report['revision'],'--merops-sha256',MEROPS_SHA]
    try:
        env=clean_env(PYTHONPATH=STAGE50)
        run_step(ad,'annotation',[sys.executable,MEROPS_QUARANTINE/'stg_merops_recovery.py',*common,'--merops',dump,'--output',bundle],env)
        run_step(ad,'verify',[sys.executable,MEROPS_QUARANTINE/'stg_merops_verify_recovery.py',*common,'--bundle',bundle],env)
        require(sha(db)==report['sha256'] and sha(dump)==MEROPS_SHA,'Input changed')
        state.update(annotation=bundle.relative_to(p).as_posix(),annotation_sha256=sha(bundle));update(p/'project.json',state);return state
    except (Exception,KeyboardInterrupt):
        (ad/'failure.txt').write_text(traceback.format_exc(),encoding='utf-8');raise

def viewer_spec(project):
    p=Path(project).resolve(strict=True);state,report,db=checked_project(p)
    env=clean_env(STG_STAGE50=STAGE50,STG_DB=db,STG_SQLITE_SHA=report['sha256'],STG_REVISION=report['revision'])
    from studio_design import THEME
    env.update(THEME,STG_STUDY_NAME=state['name'])
    if os.environ.get('STG_MANAGER_PORT'):env['STG_MANAGER_PORT']=os.environ['STG_MANAGER_PORT']
    if 'annotation' in state:
        bundle=(p/state['annotation']).resolve(strict=True);require(bundle.is_relative_to(p) and sha(bundle)==state['annotation_sha256'],'Annotation modified');env.update(STG_MEROPS_ANNOTATION_ZIP=str(bundle),STG_MEROPS_ANNOTATION_SHA=state['annotation_sha256'])
    app=STAGE50/'product_ui/studio_app_stage50.py' if state['format']=='identipy' else NATIVE/'universal_ui/studio_app_universal.py'
    return app,env

class Viewer:
    def __init__(self):self.proc=None;self.project=None;self.port=None;atexit.register(self.stop)
    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(timeout=10)
        self.proc=None;self.project=None;self.port=None
    def start(self,project,port):
        require(1024<=port<=65535,'Invalid viewer port');app,env=viewer_spec(project);self.stop()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',port)) # fail closed instead of taking another service's port
        log=Path(project)/'viewer.log'
        with log.open('a',encoding='utf-8') as f:
            self.proc=subprocess.Popen([sys.executable,'-m','streamlit','run',str(app),'--server.address','127.0.0.1','--server.port',str(port),'--server.headless','true','--server.fileWatcherType','none','--browser.gatherUsageStats','false'],env=env,stdout=f,stderr=subprocess.STDOUT,cwd=project)
        self.project=str(Path(project).resolve());self.port=port
        try:
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));deadline=time.monotonic()+30
            while time.monotonic()<deadline:
                require(self.proc.poll() is None,'Studio terminated; see viewer.log')
                try:
                    with opener.open(f'http://127.0.0.1:{port}/_stcore/health',timeout=1) as r:
                        if r.status==200:return
                except OSError:pass
                time.sleep(.25)
            raise RuntimeError('Studio health check timed out; see viewer.log')
        except BaseException:self.stop();raise
