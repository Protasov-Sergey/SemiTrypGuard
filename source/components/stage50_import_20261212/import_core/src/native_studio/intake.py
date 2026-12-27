"""Bounded extraction of the supplied kit; no archived commands are executed."""
import zipfile,tarfile,stat,shutil,json
from pathlib import Path,PurePosixPath
from .common import NativeError,hashfile

def safe_relative(name):
 p=PurePosixPath(name)
 if p.is_absolute() or '..' in p.parts or '\\' in name or (p.parts and ':' in p.parts[0]):raise NativeError('UNSAFE_ARCHIVE_PATH',name)
 return Path(*p.parts)

def unpack_tar(path,directory):
 with tarfile.open(path) as t:
  members=t.getmembers()
  if len(members)>500 or sum(m.size for m in members)>600*1024**2:raise NativeError('ARCHIVE_LIMIT','tar limits')
  for m in members:
   rel=safe_relative(m.name)
   if not (m.isdir() or m.isfile()):raise NativeError('UNSAFE_ARCHIVE_MEMBER',m.name)
   if m.isfile():
    target=directory/rel;target.parent.mkdir(parents=True,exist_ok=True)
    with t.extractfile(m) as source,open(target,'xb') as dest:shutil.copyfileobj(source,dest,1<<20)

def kit_manifest(kit,directory):
 directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(kit) as z:
  members=z.infolist()
  if len(members)>1000 or sum(x.file_size for x in members)>300*1024**2:raise NativeError('ARCHIVE_LIMIT','kit limits')
  paths={}
  for m in members:
   rel=safe_relative(m.filename)
   if stat.S_ISLNK(m.external_attr>>16):raise NativeError('UNSAFE_ARCHIVE_MEMBER',m.filename)
   if m.is_dir():continue
   if m.filename in paths:raise NativeError('DUPLICATE_ARCHIVE_MEMBER',m.filename)
   paths[m.filename]=m
  roots={PurePosixPath(n).parts[0] for n in paths}
  if len(roots)!=1:raise NativeError('UNSUPPORTED_KIT','one root required')
  root=next(iter(roots));manifest=z.read(root+'/SHA256SUMS.txt').decode()
  for line in manifest.splitlines():
   h,name=line.split(None,1);name=name.lstrip('*');member=root+'/'+name
   if member not in paths:raise NativeError('KIT_MANIFEST_MISSING',name)
   from hashlib import sha256
   with z.open(member) as f:
    digest=sha256()
    for block in iter(lambda:f.read(1<<20),b''):digest.update(block)
   if digest.hexdigest()!=h:raise NativeError('HASH_MISMATCH',name)
  for basename in ['SemiTrypGuard_native_intake.tar.gz','SemiTrypGuard_native_origin_v2.tar.gz']:
   member=root+'/archives/'+basename;target=directory/basename
   with z.open(member) as src,open(target,'xb') as dst:shutil.copyfileobj(src,dst,1<<20)
   unpack_tar(target,directory/'data')
 origin=directory/'data/SemiTrypGuard_native_origin_v2';intake=directory/'data/SemiTrypGuard_native_intake'
 for line in (origin/'SHA256SUMS.txt').read_text().splitlines():
  h,name=line.split(None,1);path=origin/safe_relative(name)
  if hashfile(path)!=h:raise NativeError('HASH_MISMATCH','origin/'+name)
 entries=[]
 def add(key,path,role,run=None):entries.append(dict(key=key,path=str(path.resolve()),sha256=hashfile(path),role=role,run_id=run))
 add('supplied_fasta',next((origin/'FASTA').glob('*.fasta')),'fasta')
 for plex in ['B1S1','B1S2']:
  rid=plex+'_f01';o=origin/plex;i=intake/plex
  add(rid+'_xml',next(o.glob('*.pep.xml')),'pepxml',rid)
  for suffix,role in [('PSMs_full','psms_full'),('PSMs','psms_filtered'),('peptides','peptide'),('proteins','protein'),('protein_groups','protein_group')]:add(rid+'_'+role,next(i.glob('*_'+suffix+'.tsv')),role,rid)
  for n,role in [(plex+'.scavager.log','log'),('scavager_command.txt','command'),('input_identifications.txt','input_list'),('DONE','done')]:add(rid+'_'+role,(i if n=='DONE' else o)/n,role,rid)
 path=directory/'native_manifest.json';path.write_text(json.dumps(dict(schema_version='native-intake-1',files=entries,decoy_prefix='DECOY_',allow_row_quarantine=False),indent=2)+'\n')
 (directory/'KIT_SOURCE.json').write_text(json.dumps(dict(sha256=hashfile(kit),name=Path(kit).name),indent=2))
 return path
