"""Verified original archive intake. No format inference or scientific acceptance."""
import csv,gzip,hashlib,json,os,shutil,tarfile,tempfile,unicodedata
from pathlib import Path,PurePosixPath,PureWindowsPath
from .common import NativeError,hashfile

def relative(name):
 p=PurePosixPath(name)
 if not p.parts or p.is_absolute() or '..' in p.parts or '\\' in name or PureWindowsPath(name).drive or any(':' in x or x.rstrip(' .')!=x for x in p.parts):raise NativeError('UNSAFE_ARCHIVE_PATH',name)
 return Path(*p.parts)

def inspect_tar(path,expected_sha256,expected_members=None,max_bytes=2*1024**3,max_members=100):
 if hashfile(path)!=expected_sha256:raise NativeError('HASH_MISMATCH','original TAR archive')
 n=0
 with gzip.open(path,'rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):
   n+=len(b)
   if n>max_bytes+max_members*2048+65536:raise NativeError('ARCHIVE_LIMIT','uncompressed gzip limit')
 with tarfile.open(path,'r:gz') as t:
  members=t.getmembers()
  if len(members)>max_members or sum(m.size for m in members)>max_bytes:raise NativeError('ARCHIVE_LIMIT','TAR member limits')
  seen=set();files=set();rows=[]
  for m in members:
   rel=relative(m.name);key=unicodedata.normalize('NFC',rel.as_posix()).casefold()
   if key in seen:raise NativeError('DUPLICATE_ARCHIVE_MEMBER',m.name)
   seen.add(key)
   if not (m.isfile() or m.isdir()):raise NativeError('UNSAFE_ARCHIVE_MEMBER',m.name)
   if m.isfile():files.add(key)
   rows.append(dict(name=m.name,bytes=m.size,kind='file' if m.isfile() else 'directory'))
  for m in members:
   if any(unicodedata.normalize('NFC',p.as_posix()).casefold() in files for p in relative(m.name).parents if str(p)!='.'):raise NativeError('ARCHIVE_PATH_CONFLICT',m.name)
  if expected_members is not None and sorted((relative(m.name).as_posix(),m.isdir()) for m in members)!=sorted((relative(n).as_posix(),n.endswith('/')) for n in expected_members):raise NativeError('ARCHIVE_MEMBERSHIP','server inventory differs')
 return dict(sha256=expected_sha256,compressed_bytes=Path(path).stat().st_size,gzip_uncompressed_bytes=n,members=rows,gzip_crc='PASS',member_safety='PASS')

def extract_verified(path,out,expected_sha256,expected_members=None):
 from .importer import publish_directory
 out=Path(out).resolve()
 if out.exists():raise NativeError('OUTPUT_EXISTS','original intake output exists')
 info=inspect_tar(path,expected_sha256,expected_members);out.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='.'+out.name+'-pending-',dir=out.parent) as tmp:
  stage=Path(tmp)
  with tarfile.open(path,'r:gz') as t:
   for m in t.getmembers():
    p=stage/relative(m.name)
    if m.isdir():p.mkdir(parents=True,exist_ok=True);continue
    p.parent.mkdir(parents=True,exist_ok=True)
    with t.extractfile(m) as src,p.open('xb') as dst:shutil.copyfileobj(src,dst,1<<20);dst.flush();os.fsync(dst.fileno())
  if hashfile(path)!=expected_sha256:raise NativeError('SOURCE_CHANGED_DURING_IMPORT','original TAR changed')
  publish_directory(stage,out)
 return info

def attest_files(root,server_rows):
 root=Path(root);sums=root/'SHA256SUMS.txt';records=[];names=set()
 for line in sums.read_text().splitlines():
  sha,name=line.split('  ',1);rel=relative(name);p=root/rel
  if str(rel) in names:raise NativeError('DUPLICATE_MANIFEST_PATH',name)
  names.add(str(rel))
  if hashfile(p)!=sha:raise NativeError('HASH_MISMATCH',name)
  records.append(dict(path=rel.as_posix(),sha256=sha,bytes=p.stat().st_size,internal_match=True))
 actual={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
 if actual!=names|{'SHA256SUMS.txt'}:raise NativeError('ARCHIVE_UNATTESTED_FILE','every original file requires a manifest disposition')
 for row in server_rows:
  matches=[p for p in root.rglob(row['basename']) if p.is_file()]
  if len(matches)!=1:raise NativeError('SERVER_INVENTORY_AMBIGUITY',row['basename'])
  p=matches[0]
  if p.stat().st_size!=int(row['bytes']) or hashfile(p)!=row['sha256']:raise NativeError('SERVER_INVENTORY_MISMATCH',row['basename'])
 return dict(internal_files=records,server_primary_files_verified=len(server_rows))
