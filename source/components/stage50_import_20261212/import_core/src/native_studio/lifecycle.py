"""Observational SQLite/filesystem lifecycle evidence; never retries failed verification."""
import os,sqlite3,stat,sys
from pathlib import Path

def state(path,db=None):
 r={'sqlite_version':sqlite3.sqlite_version,'db_path':str(path) if path else None}
 if path:
  p=Path(path)
  try:
   s=p.stat();r['file']={'bytes':s.st_size,'mode':stat.S_IMODE(s.st_mode),'inode':s.st_ino,'device':s.st_dev}
  except OSError as e:r['file']={'error':type(e).__name__}
  try:
   v=os.statvfs(p.parent);r['filesystem']={k:getattr(v,k,None) for k in ['f_bsize','f_frsize','f_blocks','f_bavail','f_flag','f_fsid']}
  except (AttributeError,OSError):r['filesystem']={'statvfs':'unavailable'}
  if sys.platform.startswith('linux'):
   try:
    entries=Path('/proc/self/mountinfo').read_text().splitlines();matches=[]
    for line in entries:
     fields=line.split();mount=fields[4].replace('\\040',' ')
     if str(p).startswith(mount.rstrip('/')+'/'):
      tail=fields[fields.index('-')+1:];matches.append((len(mount),{'mount':mount,'mount_options':fields[5],'filesystem_type':tail[0]}))
    if matches:r['mount']=max(matches,key=lambda x:x[0])[1]
   except (OSError,ValueError,IndexError):pass
 try:
  fds=list(Path('/proc/self/fd').iterdir());r['fd_count']=len(fds);r['db_fds']=[]
  if path:
   for f in fds:
    try:
     target=os.readlink(f)
     if str(path) in target:r['db_fds'].append({'fd':f.name,'target':target})
    except OSError:pass
 except OSError:r['fd_count']=None
 if db is not None:
  try:
   r['in_transaction']=db.in_transaction
   r['pragmas']={k:db.execute('PRAGMA '+k).fetchone()[0] for k in ['journal_mode','synchronous','foreign_keys','temp_store','cache_size','query_only','page_size','page_count']}
  except sqlite3.Error as e:r['connection_state']=str(e)
 return r

def record(name,path=None,db=None,**detail):
 from .profiling import ACTIVE
 p=ACTIVE.get()
 if p is None:return
 try:p.lifecycle.append(dict(event=name,**state(path or p.database_path,db),**detail));p.write()
 except (OSError,ValueError,sqlite3.Error) as e:
  p.lifecycle.append({'event':name,'instrumentation_error':str(e)})
