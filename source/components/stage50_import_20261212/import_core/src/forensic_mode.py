"""Opt-in raw failure retention BEFORE unchanged core cleanup; no SQLite recovery."""
import hashlib,json,os,stat,sys,traceback
from pathlib import Path
from stage22_harness_frozen import error

def write_private(path,text):
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(text);f.flush();os.fsync(f.fileno())

class ForensicMode:
 def __init__(self,out,root):
  self.out=Path(out).resolve();self.root=Path(root).resolve()
  if self.root==self.out or self.out in self.root.parents:raise ValueError('forensic directory must be outside output')
  self.root.mkdir(parents=True,exist_ok=False,mode=0o700);self.restores=[];self.captures=[];self.original_traceback=None;self.original_exception=None;self.original_is_native=False;self.errors=[]
 def valid_stage(self,stage):
  stage=Path(stage)
  if stage.is_symlink() or stage.parent.resolve()!=self.out.parent or not stage.name.startswith('.'+self.out.name+'-pending-'):raise ValueError('forensic stage outside owned pending namespace')
  return stage
 def _copy_file(self,src,dst):
  fd=os.open(src,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
  try:
   before=os.fstat(fd)
   if not stat.S_ISREG(before.st_mode):raise ValueError('not regular file')
   h=hashlib.sha256();copied=0;dst.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
   target=os.open(dst,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
   with os.fdopen(target,'wb') as output:
    while True:
     b=os.read(fd,1024*1024)
     if not b:break
     output.write(b);h.update(b);copied+=len(b)
    output.flush();os.fsync(output.fileno())
   after=os.fstat(fd)
   with dst.open('rb') as f:destination_sha=hashlib.file_digest(f,'sha256').hexdigest()
   stable=(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)
   return {'bytes_copied':copied,'source_inode':before.st_ino,'source_device':before.st_dev,'source_bytes_before':before.st_size,'source_bytes_after':after.st_size,'sha256_as_read':h.hexdigest(),'copy_sha256':destination_sha,'copy_verified':destination_sha==h.hexdigest(),'source_stable_observed':stable,'atomic_snapshot_claim':False}
  finally:os.close(fd)
 def _copy_open_unlinked(self,dest,entry):
  # Linux SQLite temporary files may already be unlinked but still open.
  # pread leaves the pipeline's shared descriptor offset unchanged.
  fdroot=Path('/proc/self/fd')
  if not fdroot.exists():
   entry['open_unlinked_scope']='procfs unavailable';return
  entry['open_unlinked_scope']='current process regular unlinked descriptors; attribution not assumed'
  for item in list(fdroot.iterdir()):
   try:
    target=os.readlink(item)
    if not target.endswith(' (deleted)'):continue
    original=int(item.name);before=os.fstat(original)
    if not stat.S_ISREG(before.st_mode):continue
    duplicate=os.dup(original);output=dest/'open_unlinked'/(item.name+'.raw');output.parent.mkdir(exist_ok=True,mode=0o700);h=hashlib.sha256();offset=0
    try:
     fd=os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
     with os.fdopen(fd,'wb') as f:
      while True:
       chunk=os.pread(duplicate,1024*1024,offset)
       if not chunk:break
       f.write(chunk);h.update(chunk);offset+=len(chunk)
      f.flush();os.fsync(f.fileno())
     after=os.fstat(duplicate)
     with output.open('rb') as f:copied=hashlib.file_digest(f,'sha256').hexdigest()
     stable=(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)
     entry['files'].append({'path':'open_unlinked/'+output.name,'source_fd':original,'source_target':target,'source_inode':before.st_ino,'bytes_copied':offset,'sha256_as_read':h.hexdigest(),'copy_sha256':copied,'copy_verified':copied==h.hexdigest(),'source_stable_observed':stable,'atomic_snapshot_claim':False})
    finally:os.close(duplicate)
   except FileNotFoundError:continue
   except BaseException as e:entry['errors'].append({'fd':item.name,'error':repr(e)})
 def capture(self,stage,point,exc_info=None):
  """Copy raw bytes/companions/temporaries recursively; never open SQLite RW."""
  info=exc_info or sys.exc_info();text=''.join(traceback.format_exception(*info)) if info[0] is not None else self.original_traceback
  native_point=point in ['export_exception','before_writer_close','caller_exception']
  if text and (self.original_traceback is None or (native_point and not self.original_is_native)):
   self.original_traceback=text;self.original_exception=error(info[1]) if info[1] is not None else None;self.original_is_native=native_point
  entry={'point':point,'role':'REJECTED_FORENSIC_ONLY','atomic_snapshot_claim':False,'stage':str(stage) if stage else None,'original_exception':self.original_exception,'current_exception':error(info[1]) if info[1] is not None else None,'writer_may_be_open':point!='before_automatic_cleanup','files':[],'errors':[]};dest=None
  try:
   number=len(self.captures)+1;dest=self.root/(str(number).zfill(3)+'_'+point);dest.mkdir(mode=0o700)
   write_private(dest/'ORIGINAL_TRACEBACK.txt',self.original_traceback or 'No active exception traceback available; not fabricated.\n')
   write_private(dest/'CURRENT_TRACEBACK.txt',text or 'No current traceback available.\n')
   if stage is not None:
    stage=self.valid_stage(stage)
    if self.root==stage or stage in self.root.parents:raise ValueError('forensic destination inside candidate')
    def walk(directory):
     for item in sorted(os.scandir(directory),key=lambda x:x.name):
      source=Path(item.path);rel=source.relative_to(stage)
      if item.is_symlink():entry['errors'].append({'path':str(rel),'error':'symlink not followed'});continue
      if item.is_dir(follow_symlinks=False):walk(source)
      elif item.is_file(follow_symlinks=False):
       try:entry['files'].append({'path':str(rel),**self._copy_file(source,dest/'candidate'/rel)})
       except BaseException as e:entry['errors'].append({'path':str(rel),'error':repr(e)})
      else:entry['errors'].append({'path':str(rel),'error':'nonregular entry not copied'})
    walk(stage)
    self._copy_open_unlinked(dest,entry)
   entry['complete']=not entry['errors'] and all(x['copy_verified'] and x['source_stable_observed'] for x in entry['files'])
   write_private(dest/'FORENSIC_MANIFEST.json',json.dumps(entry,indent=2))
  except BaseException as e:entry['complete']=False;entry['errors'].append({'error':repr(e)})
  self.captures.append(entry);return entry['complete']
 def note_exception(self,stage,point='natural_exception',exc_info=None):
  # Cannot replace the original failure with a retention exception.
  return self.capture(stage,point,exc_info)
 def _stage_from_exception(self):
  from native_studio import pipeline
  tb=sys.exc_info()[2]
  while tb:
   frame=tb.tb_frame
   if frame.f_code.co_filename==pipeline.__file__ and frame.f_locals.get('out')==self.out:
    stage=frame.f_locals.get('stage')
    if stage is not None:return self.valid_stage(stage)
   tb=tb.tb_next
  return None
 def __enter__(self):
  from native_studio import lifecycle,pipeline
  record=lifecycle.record;cleanup=pipeline.cleanup
  def observed_record(name,path=None,db=None,**detail):
   if name=='import_rejected':
    try:self.capture(self._stage_from_exception(),'before_writer_close',sys.exc_info())
    except BaseException as e:self.errors.append(repr(e))
   return record(name,path,db,**detail)
  def retained_cleanup(stage):
   # Called by unchanged native finally after writer close. If retention fails,
   # leave original staging in place; do not delete the only forensic evidence.
   complete=self.capture(stage,'before_automatic_cleanup',sys.exc_info())
   if complete:return cleanup(stage)
   self.errors.append('cleanup suppressed; raw staging retained at '+str(stage));return None
  lifecycle.record=observed_record;pipeline.cleanup=retained_cleanup
  self.restores=[(lifecycle,'record',record),(pipeline,'cleanup',cleanup)];return self
 def __exit__(self,*exc):
  for module,name,old in reversed(self.restores):setattr(module,name,old)
  if exc[1] is not None and self.original_traceback is None:
   self.capture(None,'caller_exception',exc)
  try:write_private(self.root/'FORENSIC_SESSION.json',json.dumps({'mode':'opt-in raw retention only','captures':self.captures,'errors':self.errors,'repair_attempted':False,'original_compact_replaced':False,'limitations':['SIGKILL/power loss cannot be intercepted','raw copies are not committed snapshots; source may be active','incomplete copy suppresses core cleanup; inspect preserved staging']},indent=2))
  except BaseException as e:self.errors.append(repr(e))
  return False
