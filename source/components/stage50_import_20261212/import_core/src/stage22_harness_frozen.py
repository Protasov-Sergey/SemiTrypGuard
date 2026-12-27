"""Opt-in observational harness. Never retries, repairs, or weakens native checks."""
import contextlib,datetime,errno,hashlib,json,os,shutil,sqlite3,sys,time,traceback
try:
 import resource
except ImportError:
 if sys.platform != "win32":raise
 resource=None
from pathlib import Path

def sha(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def error(e):return {'type':type(e).__name__,'message':str(e),'project_code':getattr(e,'code',None),'sqlite_extended_code':getattr(e,'sqlite_errorcode',None),'sqlite_primary_code':getattr(e,'sqlite_errorcode',0)&255 if getattr(e,'sqlite_errorcode',None) is not None else None,'sqlite_name':getattr(e,'sqlite_errorname',None)}

def files(path):
 p=Path(path);result=[]
 for n in ['native.sqlite','native.compacted.sqlite']:
  for suffix in ['','-journal','-wal','-shm']:
   f=p/(n+suffix)
   if not f.exists():continue
   s=f.stat()
   with f.open('rb') as rd:h=rd.read(100)
   result.append({'name':f.name,'bytes':s.st_size,'inode':s.st_ino,'device':s.st_dev,'mode':oct(s.st_mode),'mtime_ns':s.st_mtime_ns,'header_100_hex':h.hex(),'page_size':int.from_bytes(h[16:18],'big') if h[:16]==b'SQLite format 3\0' else None,'header_page_count':int.from_bytes(h[28:32],'big') if h[:16]==b'SQLite format 3\0' else None})
 return result

class Harness:
 def __init__(self,out,journal,retain=False,fault=None):
  self.out=Path(out).resolve();self.path=Path(journal).resolve();self.path.parent.mkdir(parents=True,exist_ok=True);self.retain=retain;self.fault=fault;self.injected=False;self.restores=[];self.stage=None;self.preserved=False
  if self.path.exists():raise FileExistsError(self.path)
  self.record('harness_start',retain_failed_candidate=retain,fault=fault,sqlite=sqlite3.sqlite_version,python=sys.version)
 def record(self,event,db=None,stage=None,**detail):
  stage=Path(stage) if stage else self.stage;row={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'monotonic':time.monotonic(),'pid':os.getpid(),'event':event,**detail}
  if stage:self.stage=stage;row['stage']=str(stage);row['files']=files(stage)
  if db is not None:
   try:row['in_transaction']=db.in_transaction;row['pragmas']={k:db.execute('PRAGMA '+k).fetchone()[0] for k in ['journal_mode','synchronous','foreign_keys','temp_store','cache_size','query_only','page_size','page_count','locking_mode','wal_autocheckpoint']}
   except Exception as e:row['connection_observation_error']=error(e)
  with self.path.open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
 def inject(self,point):
  if self.fault==point and not self.injected:
   self.injected=True;self.record('fault_injected',point=point);raise OSError(errno.EIO,'STAGE22_INJECTED_'+point)
 def preserve(self,stage,exception=None):
  if not self.retain or self.preserved or stage is None:return
  stage=Path(stage);dest=self.path.parent/(self.path.stem+'_forensic');dest.mkdir(exist_ok=False);copied=[]
  for item in files(stage):
   p=stage/item['name'];q=dest/p.name
   before=sha(p);shutil.copyfile(p,q)
   with q.open('r+b') as f:os.fsync(f.fileno())
   after=sha(p);copy=sha(q);copied.append({**item,'source_sha256_before':before,'source_sha256_after':after,'copy_sha256':copy,'stable_exact':before==after==copy})
  self.preserved=True
  meta={'role':'REJECTED_FORENSIC_ONLY_NOT_ACCEPTED','writer_may_be_open':True,'exception':exception,'files':copied,'atomic_snapshot_claim':False,'note':'Database/companions copied while import execution is paused; writer transaction may still be active. Never repair or treat these as a committed result.'}
  (dest/'FORENSIC_MANIFEST.json').write_text(json.dumps(meta,indent=2));self.record('failed_candidate_preserved',files_copied=len(copied),manifest=str(dest/'FORENSIC_MANIFEST.json'))
 def wrap(self,module,name,fn):
  old=getattr(module,name);setattr(module,name,fn(old));self.restores.append((module,name,old))
 def __enter__(self):
  import native_studio.pipeline as p
  from native_studio import importer as core,profiling
  def compact(old):
   def call(db,stage):
    stage=Path(stage);self.record('before_vacuum',db,stage);target=stage/'native.compacted.sqlite'
    self.inject('vacuum');db.execute('VACUUM INTO ?',(str(target),)).fetchall();self.record('vacuum_complete',db,stage)
    db.close();self.record('writer_closed',stage=stage);self.inject('close')
    expected=sha(target);self.record('before_compacted_replace',stage=stage,candidate_sha256=expected)
    os.replace(target,stage/'native.sqlite');self.record('after_compacted_replace',stage=stage,actual_sha256=sha(stage/'native.sqlite'),expected_sha256=expected)
   return call
  self.wrap(core,'compact_store',compact)
  def verify(old):
   def call(path,*args):
    self.record('before_readonly_verify',stage=Path(path).parent,sha256=sha(path));self.inject('reopen')
    if self.fault=='digest' and not self.injected:self.injected=True;args=(args[0],'0'*64,*args[2:])
    if self.fault=='metadata' and not self.injected:self.injected=True;args=(*args[:-1],'0'*64)
    try:r=old(path,*args)
    except BaseException as e:self.record('readonly_verify_failed',exception=error(e));self.preserve(Path(path).parent,error(e));raise
    self.record('readonly_verify_passed',sha256=sha(path));return r
   return call
  self.wrap(p,'verify_persisted',verify)
  def retain(old):
   def call(db,stage,out):
    self.record('import_exception_before_cleanup',db,stage);self.preserve(stage)
    return old(db,stage,out)
   return call
  self.wrap(core,'preserve_failure_audit',retain)
  def commit(old):
   def call(db):
    self.record('before_commit',db);self.inject('commit');r=old(db);self.record('after_commit',db);return r
   return call
  self.wrap(profiling.ConnectionProxy,'commit',commit)
  def fsync(old):
   def call(profile,fd):
    if profile.active and profile.active.get('name')=='artifact_fsync':self.inject('fsync')
    return old(profile,fd)
   return call
  self.wrap(profiling.Profile,'fsync',fsync)
  def publish(old):
   def call(stage,out):
    # Observation only: unchanged NOREPLACE publication, no new acceptance path.
    self.record('before_atomic_publish',stage=stage,source_sha256=sha(Path(stage)/'native.sqlite'));self.inject('publication')
    r=old(stage,out);self.record('after_atomic_publish',stage=out,published_sha256=sha(Path(out)/'native.sqlite'));return r
   return call
  self.wrap(core,'publish_directory',publish)
  return self
 def __exit__(self,*exc):
  self.record('harness_end',exception=error(exc[1]) if exc[1] else None,published=self.out.exists(),fault_triggered=self.injected)
  for module,name,old in reversed(self.restores):setattr(module,name,old)

def logical_digest(c):
 # Independent schema/ALL-table digest, including metadata and source lineage.
 h=hashlib.sha256();counts={};per_table={}
 for (table,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
  name='"'+table.replace('"','""')+'"';cols=[r[1] for r in c.execute('PRAGMA table_info('+name+')')];th=hashlib.sha256();n=0
  th.update(json.dumps(cols,ensure_ascii=False,separators=(',',':')).encode())
  for row in c.execute('SELECT * FROM '+name+' ORDER BY '+','.join(str(i+1) for i in range(len(cols)))):
   values=[{'blob_sha256':hashlib.sha256(v).hexdigest()} if isinstance(v,bytes) else v for v in row];th.update(json.dumps(values,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()+b'\n');n+=1
  counts[table]=n;per_table[table]=th.hexdigest();h.update(table.encode()+b'\0'+str(n).encode()+b'\0'+th.digest())
 return {'sha256':h.hexdigest(),'counts':counts,'table_sha256':per_table}

def verify_database(path,expected_sha=None,native=True):
 path=Path(path).resolve();start=time.perf_counter();before=sha(path);r={'path':str(path),'sha256_before':before,'sqlite':sqlite3.sqlite_version,'pid':os.getpid(),'checks':{},'mode':'mode=ro; immutable NOT used; no repair'}
 if expected_sha is not None and before!=expected_sha:raise ValueError('Frozen database SHA mismatch')
 c=None
 try:
  c=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA query_only=ON');c.execute('PRAGMA temp_store=FILE');c.execute('PRAGMA cache_size=-16384')
  r['pragmas']={k:c.execute('PRAGMA '+k).fetchone()[0] for k in ['page_size','page_count','journal_mode','locking_mode','synchronous','foreign_keys','query_only','temp_store']}
  for check in ['quick_check','integrity_check','foreign_key_check']:
   rows=[tuple(v) for v in c.execute('PRAGMA '+check)];r['checks'][check]=rows
   if rows!=([('ok',)] if check!='foreign_key_check' else []):raise ValueError(check+' failed')
  if native:
   sm=json.loads(c.execute("SELECT value FROM meta WHERE key='summary'").fetchone()[0]);params=json.loads(c.execute("SELECT value FROM meta WHERE key='parameters'").fetchone()[0]);r['revision']=sm['analysis_revision'];r['core_code_sha256']=sm['code_sha256'];r['parameter_sha256']=sm['parameter_sha256'];r['parameters_json_sha256']=hashlib.sha256(json.dumps(params,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
   if r['parameter_sha256']!=r['parameters_json_sha256']:raise ValueError('Parameter hash mismatch')
   r['source_lineage']={'invocation_members':c.execute('SELECT count(*) FROM invocation_member').fetchone()[0],'invocations':c.execute('SELECT count(*) FROM validation_invocation').fetchone()[0],'observed_members':c.execute("SELECT count(*) FROM invocation_member WHERE availability='observed'").fetchone()[0],'per_fraction_psm_families':c.execute("SELECT count(*) FROM fdr_family WHERE entity_level='psm' AND scope LIKE 'single_fraction:%'").fetchone()[0]}
  r['full_logical_digest']=logical_digest(c);c.close();c=None
  if native:
   from native_studio.persistence import verify_persisted
   verify_persisted(path,sm['counts'],sm['analysis_revision'],sm['code_sha256'],sm['parameter_sha256']);r['separate_native_verifier']='PASS'
  r['status']='PASS'
 except BaseException as e:r['status']='FAIL';r['error']=error(e);r['traceback']=traceback.format_exc()
 finally:
  if c is not None:c.close()
 r['sha256_after']=sha(path);r['bytes_unchanged']=r['sha256_after']==before
 if not r['bytes_unchanged']:r['status']='FAIL'
 r['wall_seconds']=time.perf_counter()-start;r['peak_rss_kib_linux']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if resource is not None else None;return r
