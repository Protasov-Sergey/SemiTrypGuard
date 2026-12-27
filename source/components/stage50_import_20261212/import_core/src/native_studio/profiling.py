"""Observational profiling through a proxy, without subclassing SQLite connections."""
import contextlib,contextvars,json,os,time,threading,platform,sys,stat
from pathlib import Path
from collections import defaultdict
ACTIVE=contextvars.ContextVar('native_profile',default=None)
def rss_bytes():
 if sys.platform.startswith('linux'):
  try:
   for line in Path('/proc/self/status').read_text().splitlines():
    if line.startswith('VmRSS:'):return int(line.split()[1])*1024
  except OSError:pass
 try:
  import psutil
  return psutil.Process().memory_info().rss
 except Exception:
  try:
   import resource
   return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024))
  except (ImportError,OSError):return 0
class Profile:
 def __init__(self,path):
  self.path=Path(path);self.start=time.perf_counter();self.cpu=time.process_time();self.phases=[];self.active=None;self.sql=defaultdict(lambda:[0,0.]);self.parsing=defaultdict(lambda:[0,0.]);self.io=defaultdict(lambda:[0,0.]);self.status='running';self.peak=rss_bytes();self.stop=threading.Event()
  self.database_path=None;self.lifecycle=[];self.disk_peak_visible=0;self.disk_peak_unlinked=0;self.disk_peak_combined=0;self.disk_samples=0;self.disk_errors=0
  def sample():
   last=0.
   while not self.stop.is_set():
    self.peak=max(self.peak,rss_bytes())
    if time.perf_counter()-last>=.25:self.sample_disk();last=time.perf_counter()
    self.stop.wait(.05)
  self.thread=threading.Thread(target=sample,daemon=True);self.thread.start()
 def write(self):
  records=lambda data:{k:dict(calls=v[0],wall_seconds=v[1]) for k,v in sorted(data.items())}
  obj=dict(schema_version='native-phase-profile-2',status=self.status,actual_platform=platform.platform(),python=platform.python_version(),cpu_count=os.cpu_count(),active_phase=self.active,phases=self.phases,sqlite_nested_api=records(self.sql),parser_nested_next=records(self.parsing),nested_io=records(self.io),elapsed_seconds=time.perf_counter()-self.start,cpu_seconds=time.process_time()-self.cpu,peak_sampled_rss_mib=self.peak/2**20,rss_available=self.peak>0,notes=['Sequential phase wall times include nested parser/SQLite work; do not add nested timings to phases.','RSS sampled every 50ms; Linux /proc/self, otherwise psutil/resource fallback; excludes page cache and GUI.','A running journal or staging/lock is not a published import.'])
  obj['lifecycle']=self.lifecycle
  obj['disk_sampling']=dict(peak_visible_workspace_bytes=self.disk_peak_visible,peak_unlinked_open_regular_bytes=self.disk_peak_unlinked,peak_combined_workspace_and_unlinked_bytes=self.disk_peak_combined,samples=self.disk_samples,errors=self.disk_errors,interval_seconds=.25,scope='Current output/staging files plus process-owned unlinked absolute-path regular descriptors. Immutable inputs/environment excluded; logical file sizes, not allocated physical blocks. Sampled lower bound, not exact instantaneous peak; non-Linux unlinked descriptor accounting unavailable.',unlinked_descriptor_accounting=sys.platform.startswith('linux'))
  temp=self.path.with_name(self.path.name+'.tmp');temp.write_text(json.dumps(obj,indent=2)+'\n');os.replace(temp,self.path)
 @contextlib.contextmanager
 def phase(self,name,**detail):
  from .lifecycle import record
  record(name+':begin')
  self.active=dict(name=name,detail=detail);self.write();w=time.perf_counter();c=time.process_time()
  try:yield
  finally:self.phases.append(dict(name=name,detail=detail,wall_seconds=time.perf_counter()-w,cpu_seconds=time.process_time()-c));self.active=None;record(name+':end');self.write()
 def fsync(self,fd):
  start=time.perf_counter()
  try:os.fsync(fd)
  finally:self.io['fsync'][0]+=1;self.io['fsync'][1]+=time.perf_counter()-start
 def sample_disk(self):
  visible=0;unlinked=0;name=self.path.name.removesuffix('.performance.json')
  try:
   roots=[p for p in self.path.parent.iterdir() if p.name==name or p.name.startswith('.'+name+'-pending-')]
   for root in roots:
    for p in root.rglob('*'):
     try:
      if p.is_file():visible+=p.stat().st_size
     except OSError:pass
   if sys.platform.startswith('linux'):
    for fd in Path('/proc/self/fd').iterdir():
     try:
      target=os.readlink(fd);s=fd.stat()
      if target.startswith('/') and target.endswith(' (deleted)') and stat.S_ISREG(s.st_mode):unlinked+=s.st_size
     except OSError:pass
   self.disk_peak_visible=max(self.disk_peak_visible,visible);self.disk_peak_unlinked=max(self.disk_peak_unlinked,unlinked);self.disk_peak_combined=max(self.disk_peak_combined,visible+unlinked);self.disk_samples+=1
  except OSError:self.disk_errors+=1
 def finish(self,status):self.status=status;self.stop.set();self.thread.join();self.sample_disk();self.write()
def timed_iter(iterable,name):
 it=iter(iterable)
 while True:
  p=ACTIVE.get();t=time.perf_counter()
  try:v=next(it)
  except StopIteration:return
  finally:
   if p:p.parsing[name][0]+=1;p.parsing[name][1]+=time.perf_counter()-t
  yield v
def measured(name,call,*args):
 p=ACTIVE.get();t=time.perf_counter()
 try:return call(*args)
 finally:
  if p:p.sql[name][0]+=1;p.sql[name][1]+=time.perf_counter()-t
class CursorProxy:
 def __init__(self,cursor):self.cursor=cursor
 def __getattr__(self,key):return getattr(self.cursor,key)
 def __iter__(self):return self
 def __next__(self):return measured('FETCH',next,self.cursor)
 def fetchone(self):return measured('FETCH',self.cursor.fetchone)
 def fetchall(self):return measured('FETCH',self.cursor.fetchall)
class ConnectionProxy:
 def __init__(self,connection):self.connection=connection
 def __getattr__(self,key):return getattr(self.connection,key)
 def execute(self,sql,parameters=()):return CursorProxy(measured(sql.split(None,1)[0].upper(),self.connection.execute,sql,parameters))
 def executescript(self,sql):return CursorProxy(measured('SCRIPT',self.connection.executescript,sql))
 def commit(self):return measured('COMMIT',self.connection.commit)
 def close(self):return self.connection.close()
 def __enter__(self):self.connection.__enter__();return self
 def __exit__(self,*args):return self.connection.__exit__(*args)
