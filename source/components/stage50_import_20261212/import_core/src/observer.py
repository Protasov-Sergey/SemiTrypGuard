"""Bounded passive observer. Delegates original export/compact; never retries/repairs."""
import contextlib,hashlib,json,os,sqlite3,time,threading,traceback,tempfile,shutil
from pathlib import Path
from stage22_harness_frozen import logical_digest,error

def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def file_state(path):
 result={}
 for suffix in ['', '-journal','-wal','-shm']:
  p=Path(str(path)+suffix)
  try:
   st=p.stat()
   with p.open('rb') as f:h=f.read(100)
   result[suffix or 'database']={'bytes':st.st_size,'inode':st.st_ino,'device':st.st_dev,'mtime_ns':st.st_mtime_ns,'header_hex':h.hex(),'header_pages':int.from_bytes(h[28:32],'big') if h[:16]==b'SQLite format 3\0' else None}
  except FileNotFoundError:result[suffix or 'database']=None
 return result

def fd_observations(path):
 """Best effort readable procfs only. Missing access is explicit, not no-writer proof."""
 target=str(Path(path).resolve());seen=[];denied=[]
 for proc in Path('/proc').iterdir():
  if not proc.name.isdigit():continue
  try: descriptors=list((proc/'fd').iterdir())
  except OSError as e:denied.append({'pid':int(proc.name),'error':type(e).__name__});continue
  for fd in descriptors:
   try:
    link=os.readlink(fd)
    if target not in link:continue
    st=fd.stat();info=(proc/'fdinfo'/fd.name).read_text();seen.append({'pid':int(proc.name),'fd':fd.name,'target':link,'inode':st.st_ino,'device':st.st_dev,'fdinfo':info})
   except OSError:pass
 return {'visible_matching_fds':seen,'inaccessible_processes':denied,'scope':'best effort procfs; no syscall attribution; access denied is not absence'}

class Observer:
 def __init__(self,root,on_failure=None):
  self.on_failure=on_failure
  self.root=Path(root);self.root.mkdir(parents=True,exist_ok=False);self.path=self.root/'events.jsonl';self.restores=[];self.commit_number=0;self.stage=None;self.sql=[];self.phase='initial';self.stop=threading.Event();self.thread=None;self.snapshots={}
 def log(self,event,**details):
  record={'utc':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),'monotonic_ns':time.monotonic_ns(),'pid':os.getpid(),'thread':threading.get_native_id(),'event':event,**details}
  with self.path.open('a') as f:f.write(json.dumps(record,ensure_ascii=False)+'\n');f.flush()
 def capture(self,event,path,db=None,backup=False):
  try:return self._capture(event,path,db,backup)
  except Exception as e:
   r={'event':event,'status':'PROBE_ERROR','error':error(e),'traceback':traceback.format_exc()};self.snapshots[event]=r
   try:(self.root/(event+'.json')).write_text(json.dumps(r,indent=2))
   except OSError:pass
   return r
 def _capture(self,event,path,db=None,backup=False):
  p=Path(path);r={'event':event,'path':str(p),'files_before':file_state(p),'fds':fd_observations(p),'writer_in_transaction':None if db is None else db.in_transaction,'free_bytes':shutil.disk_usage(p.parent).free};c=None
  try:
   if db is not None and db.in_transaction:raise RuntimeError('snapshot forbidden during writer transaction')
   c=sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;c.execute('PRAGMA query_only=ON');c.execute('PRAGMA foreign_keys=ON');c.execute('BEGIN');c.execute('SELECT count(*) FROM sqlite_master').fetchone()
   r['pragmas']={k:c.execute('PRAGMA '+k).fetchone()[0] for k in ['page_count','page_size','journal_mode','query_only']}
   r['integrity']=[list(x) for x in c.execute('PRAGMA integrity_check')];r['foreign_keys']=[list(x) for x in c.execute('PRAGMA foreign_key_check')]
   r['logical']=logical_digest(c);r['schema_sha256']=hashlib.sha256(json.dumps([list(x) for x in c.execute('SELECT type,name,tbl_name,rootpage,sql FROM sqlite_master ORDER BY type,name')],separators=(',',':')).encode()).hexdigest()
   try:
    from native_studio.importer import validate_store
    validate_store(c);r['domain']='PASS'
   except Exception as e:r['domain']='FAIL';r['domain_error']=error(e)
   summary=c.execute("SELECT value FROM meta WHERE key='summary'").fetchone()
   if summary:
    r['summary']=json.loads(summary[0]);r['summary_counts_agree']=all(r['logical']['counts'].get(k)==v for k,v in r['summary']['counts'].items() if k in r['logical']['counts'])
   if backup:
    if shutil.disk_usage(p.parent).free < p.stat().st_size+300*1024**2:raise RuntimeError('diagnostic backup disk reserve unavailable')
    fd,name=tempfile.mkstemp(prefix='stg23-consistent-',suffix='.sqlite',dir=p.parent);os.close(fd);q=Path(name)
    try:
     dest=sqlite3.connect(q)
     try:c.backup(dest)
     finally:dest.close()
     # Destination is closed; hash is of a consistent backup, never a live writer.
     br=sqlite3.connect(q.as_uri()+'?mode=ro',uri=True);br.row_factory=sqlite3.Row
     try:r['backup']={'sha256':sha(q),'bytes':q.stat().st_size,'logical':logical_digest(br),'integrity':[list(x) for x in br.execute('PRAGMA integrity_check')],'construction':'SQLite backup from explicit established read transaction; closed destination hashed','retention':'temporary bytes removed after recorded digest; hashes/counts retained'}
     finally:br.close()
     if r['backup']['logical']!=r['logical']:raise RuntimeError('backup/source logical mismatch')
    except BaseException:
     # Preserve incomplete diagnostic temporaries before their normal deletion.
     keep=bool(self.on_failure) and not self.on_failure(p.parent,'boundary_backup_failure',__import__('sys').exc_info())
     if not keep:q.unlink(missing_ok=True)
     raise
    else:q.unlink(missing_ok=True)
   c.rollback();c.close();c=None;r['status']='OBSERVED'
  except Exception as e:r['status']='PROBE_ERROR';r['error']=error(e);r['traceback']=traceback.format_exc()
  finally:
   if c is not None:c.close()
  r['files_after']=file_state(p);r['raw_file_sha_claim']='none; source raw hash not claimed atomic against unobservable external writers'
  self.snapshots[event]=r;(self.root/(event+'.json')).write_text(json.dumps(r,indent=2));self.log('boundary',name=event,status=r['status'],domain=r.get('domain'),counts=r.get('logical',{}).get('counts'));return r
 def patch(self,module,name,factory):
  old=getattr(module,name);setattr(module,name,factory(old));self.restores.append((module,name,old))
 def __enter__(self):
  from native_studio import profiling,pipeline,lifecycle
  def commit(old):
   def run(db):
    n=self.commit_number+1;self.log('commit_call',number=n,in_transaction=db.in_transaction)
    result=old(db);self.commit_number=n
    profile=profiling.ACTIVE.get();p=profile.database_path;self.stage=Path(p).parent
    self.log('commit_return',number=n,in_transaction=db.in_transaction,files=file_state(p),page_count=db.execute('PRAGMA page_count').fetchone()[0])
    if n==3:self.capture('after_final_commit',p,db,backup=True)
    return result
   return run
  self.patch(profiling.ConnectionProxy,'commit',commit)
  def export(old):
   def run(db,stage,*a,**kw):
    path=Path(stage)/'native.sqlite';self.phase='tsv_export';self.capture('before_export',path,db)
    self.sql=[];db.set_trace_callback(lambda sql:self.sql.append({'monotonic_ns':time.monotonic_ns(),'sql':sql}))
    def sample():
     previous=None
     while not self.stop.is_set():
      current=file_state(path)
      if current!=previous:self.log('export_file_change',files=current,fds=fd_observations(path));previous=current
      self.stop.wait(.05)
    self.thread=threading.Thread(target=sample,daemon=True);self.thread.start()
    try:return old(db,stage,*a,**kw)
    except BaseException:
     if self.on_failure:self.on_failure(stage,'export_exception',__import__('sys').exc_info())
     raise
    finally:
     self.stop.set();self.thread.join()
     try:
      db.set_trace_callback(None);(self.root/'EXPORT_SQL.json').write_text(json.dumps(self.sql,indent=2));self.capture('after_export_before_vacuum',path,db,backup=True)
     except Exception as e:
      self.snapshots['after_export_before_vacuum']={'status':'PROBE_ERROR','error':error(e),'traceback':traceback.format_exc()}
     self.phase='post_export'
   return run
  self.patch(pipeline,'export_tables',export)
  def record(old):
   def run(name,path=None,db=None,**detail):
    result=old(name,path,db,**detail)
    self.log('lifecycle',name=name,path=str(path) if path else None)
    if name=='vacuum_into_complete':self.capture('after_vacuum_before_close',detail['compacted_path'])
    if name=='writer_closed':self.log('writer_closed',files=file_state(path),fds=fd_observations(path))
    if name=='compacted_replaced':self.capture('after_replace',path)
    return result
   return run
  self.patch(lifecycle,'record',record)
  return self
 def __exit__(self,*exc):
  self.stop.set()
  if self.thread:self.thread.join()
  for module,name,old in reversed(self.restores):setattr(module,name,old)
  self.log('observer_exit',error=error(exc[1]) if exc[1] else None)
