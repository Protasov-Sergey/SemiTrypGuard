"""Streaming native import and single-rename audited workspace publication."""
import os,sys,json,csv,sqlite3,tempfile,shutil,time,platform,ctypes,errno
from pathlib import Path
from .common import *
from .adapters import IdentiPyAdapter,ScavagerAdapter
from .lineage import build_lineage
from . import VERSION

LIMITATIONS=[
 'Historical search FASTA byte identity and original mzML hashes are unverified.',
 'IdentiPy 0.3.9.18 is source-declared; historical Scavager version and exact correction algorithm are unverified.',
 'Only f01 per plex supplied. Other 23 invocation members per plex and union confidence tables are external/unavailable.',
 'Search min_number_termini=2 conflicts with observed one-tryptic-boundary records; no comprehensive semispecific-search claim.',
 'FASTA checks cover reported protein attributions only, not exhaustive proteome uniqueness or cleavage biology.',
 'Identification q/PEP retain upstream PSM scope; no physical-site FDR, differential q, or protease-activity claim.',
 'Reporter tokens are raw/scaled source observations only; no sample/patient design, abundance matrix or group contrasts are synthesized.',
]

def audit_row(db,source,unit,locator,disposition,entity=None,reason='PARSED',detail=''):
 db.execute('INSERT INTO audit VALUES(?,?,?,?,?,?,?)',(source,unit,locator,disposition,entity,reason,detail))

def diagnostic(db,source,locator,code,severity,detail):
 did='D:'+digest(dump([source,locator,code,detail]).encode());db.execute('INSERT OR IGNORE INTO diagnostic VALUES(?,?,?,?,?,?)',(did,source,locator,code,severity,detail))

def read_fasta(db,path,source,decoy_prefix,audit):
 accession=None;parts=[];description='';ids={};line=0
 def emit():
  if accession is None:return
  seq=''.join(parts)
  if not seq or not seq.isalpha() or not seq.isupper():raise NativeError('INVALID_FASTA','invalid sequence '+accession)
  if accession in ids:raise NativeError('DUPLICATE_FASTA_ACCESSION',accession)
  pid='PROT:'+digest((source+'|'+accession).encode());ids[accession]=pid
  db.execute('INSERT INTO protein VALUES(?,?,?,?,?,?)',(pid,source,accession,seq,int(accession.startswith(decoy_prefix)),description));audit(source,'protein_record','record/'+str(len(ids)),'retained',pid,'FASTA_RECORD_PARSED')
 with open(path,encoding='utf-8') as f:
  for raw in f:
   line+=1;s=raw.strip()
   if not s:continue
   if s.startswith('>'):
    emit();header=s[1:].split(' ',1);accession=header[0];description=header[1] if len(header)>1 else '';parts=[]
   elif accession is None:raise NativeError('INVALID_FASTA','sequence before header')
   else:parts.append(s)
 emit()
 if not ids:raise NativeError('EMPTY_FASTA','no protein records')
 return ids

def publish_directory(stage,out):
 # Linux renameat2 NOREPLACE and Windows rename both reject an existing destination atomically.
 if os.name=='nt':os.rename(stage,out);return
 if sys.platform.startswith('linux'):
  libc=ctypes.CDLL(None,use_errno=True);fn=getattr(libc,'renameat2',None)
  if fn is None:raise NativeError('ATOMIC_UNAVAILABLE','renameat2 unavailable; no unsafe fallback')
  fn.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint];fn.restype=ctypes.c_int
  if fn(-100,os.fsencode(stage),-100,os.fsencode(out),1)!=0:raise OSError(ctypes.get_errno(),os.strerror(ctypes.get_errno()))
  return
 raise NativeError('ATOMIC_UNAVAILABLE','unsupported platform atomic-directory commit')

def table_tsv(db,path,query):
 cur=db.execute(query)
 with open(path,'w',encoding='utf-8',newline='') as f:
  w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow([x[0] for x in cur.description]);w.writerows(cur)

def preserve_failure_audit(db,stage,out):
 # These are processed dispositions, not a claim that the input was exhausted.
 # Stream before the transaction/staging area is discarded. Never overwrite.
 target=out.with_name(out.name+'.failure.audit.tsv')
 fd,name=tempfile.mkstemp(prefix='.'+out.name+'-failure-',dir=out.parent)
 os.close(fd);temporary=Path(name)
 try:
  if db is not None:
   try:table_tsv(db,temporary,'SELECT * FROM audit ORDER BY source_id,unit,source_locator')
   except sqlite3.Error:
    if stage is None or not (stage/'IMPORT_AUDIT_LEDGER.tsv').exists():raise
    shutil.copyfile(stage/'IMPORT_AUDIT_LEDGER.tsv',temporary)
  elif stage is not None and (stage/'IMPORT_AUDIT_LEDGER.tsv').exists():
   shutil.copyfile(stage/'IMPORT_AUDIT_LEDGER.tsv',temporary)
  else:return None
  with temporary.open('r+b') as f:os.fsync(f.fileno())
  os.link(temporary,target)
  return dict(path=target.name,sha256=hashfile(target),scope='processed_rows_only_input_exhaustion_unknown')
 finally:temporary.unlink(missing_ok=True)

def logical_revision(db,codehash):
 h=__import__('hashlib').sha256(codehash.encode())
 tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
 for name in tables:
  if name=='meta':continue
  cols=[x[1] for x in db.execute('PRAGMA table_info('+name+')')]
  h.update(name.encode());h.update(dump(cols).encode())
  for row in db.execute('SELECT * FROM '+name+' ORDER BY '+','.join(str(i+1) for i in range(len(cols)))):
   h.update(dump([{'blob_sha256':digest(x)} if isinstance(x,bytes) else x for x in row]).encode()+b'\n')
 return h.hexdigest()

def _validate_rc2(db):
 if list(db.execute('PRAGMA foreign_key_check')):raise NativeError('FOREIGN_KEY','store foreign keys failed')
 if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise NativeError('INTEGRITY','SQLite integrity failed')
 # Composite evidence checks beyond SQLite's simple FKs.
 bad=db.execute('''SELECT count(*) FROM evidence ev JOIN event e USING(event_id) JOIN site s USING(site_id) JOIN mapping m USING(mapping_id) JOIN psm p USING(psm_id) JOIN protein pr ON pr.protein_id=m.protein_id JOIN attribution a ON a.psm_id=ev.psm_id AND a.ordinal=ev.attribution_ordinal
 WHERE m.peptidoform_id!=p.peptidoform_id OR m.protein_id!=s.protein_id OR pr.is_decoy=1 OR p.filtered!=1 OR s.reference_source_id!=m.reference_source_id
 OR (e.end_class='semi_N' AND s.bond0!=m.start1-1) OR (e.end_class='semi_C' AND s.bond0!=m.end1)
 OR (e.end_class='fully_tryptic_control' AND (m.left_tryptic!=1 OR m.right_tryptic!=1 OR s.bond0 NOT IN (m.start1-1,m.end1))) OR a.protein_id!=m.protein_id''').fetchone()[0]
 if bad:raise NativeError('EVIDENCE_CONTRACT','invalid physical evidence join')
 bad_scope=db.execute("""SELECT count(*) FROM confidence c JOIN psm p USING(psm_id) JOIN fdr_family f USING(family_id) JOIN validation_run v USING(validation_run_id) JOIN source src ON src.source_id=c.source_id
 WHERE v.scope!='per_fraction' OR v.run_id IS NULL OR v.run_id!=p.run_id OR src.run_id IS NULL OR src.run_id!=p.run_id OR src.role!='psms_full' OR NOT EXISTS (SELECT 1 FROM scv_row r WHERE r.source_id=c.source_id AND r.psm_id=c.psm_id AND r.scope='full' AND c.source_locator='row/'||r.row_number)""").fetchone()[0]
 if bad_scope:raise NativeError('CONFIDENCE_SCOPE_CONTRACT','PSM confidence must match its full source, run and per-fraction family')
 invalid_sites=db.execute("SELECT count(*) FROM site s JOIN protein p USING(protein_id) WHERE s.bond0>length(p.sequence) OR s.reference_source_id!=p.source_id").fetchone()[0]
 if invalid_sites:raise NativeError('SITE_REFERENCE_CONTRACT','invalid FASTA/bond reference')
 bad_geometry=db.execute("""SELECT count(*) FROM evidence ev JOIN event e USING(event_id) JOIN site s USING(site_id) JOIN mapping m USING(mapping_id) JOIN protein pr ON pr.protein_id=m.protein_id JOIN attribution a ON a.psm_id=ev.psm_id AND a.ordinal=ev.attribution_ordinal
 WHERE (e.end_class='semi_N' AND (m.left_tryptic!=0 OR m.right_tryptic!=1)) OR (e.end_class='semi_C' AND (m.left_tryptic!=1 OR m.right_tryptic!=0)) OR (e.end_class='native_terminus_control' AND s.bond0 NOT IN (0,length(pr.sequence)))
 OR e.end_class NOT IN ('semi_N','semi_C','fully_tryptic_control','native_terminus_control')
 OR a.reported_ntt!=m.left_tryptic+m.right_tryptic
 OR a.prev_aa!=CASE WHEN m.start1=1 THEN '-' ELSE substr(pr.sequence,m.start1-1,1) END
 OR a.next_aa!=CASE WHEN m.end1=length(pr.sequence) THEN '-' ELSE substr(pr.sequence,m.end1+1,1) END
 OR m.reference_source_id!=pr.source_id""").fetchone()[0]
 if bad_geometry:raise NativeError('EVIDENCE_GEOMETRY_CONTRACT','reported flanks/ntt and verified geometry must agree')

 from foundation_contract.geometry import trypsin_boundaries
 for m in db.execute('SELECT m.*,pr.sequence AS protein_sequence,pf.sequence AS peptide_sequence FROM mapping m JOIN protein pr USING(protein_id) JOIN peptidoform pf USING(peptidoform_id)'):
  if m['protein_sequence'][m['start1']-1:m['end1']]!=m['peptide_sequence'] or tuple(map(int,trypsin_boundaries(m['protein_sequence'],m['start1'],m['end1'])))!=(m['left_tryptic'],m['right_tryptic']):raise NativeError('MAPPING_GEOMETRY_CONTRACT','sequence or digestion mismatch')
 missing=db.execute("SELECT count(*) FROM psm p LEFT JOIN audit a ON a.source_id=p.source_id AND a.source_locator=p.source_locator AND a.unit='psm_hit' AND a.entity_id=p.psm_id AND a.disposition='retained' WHERE a.source_id IS NULL").fetchone()[0]
 if missing:raise NativeError('AUDIT_LINEAGE','unaccounted PSM')


def validate_store(db):
 _validate_rc2(db)
 from .persistence import validate_membership
 validate_membership(db)

def compact_store(db,stage):
 from .lifecycle import record
 record('writer_before_compaction',stage/'native.sqlite',db)
 target=stage/'native.compacted.sqlite'
 db.execute('VACUUM INTO ?',(str(target),)).fetchall();record('vacuum_into_complete',stage/'native.sqlite',db,compacted_path=str(target));db.close()
 record('writer_closed',stage/'native.sqlite',db)
 os.replace(target,stage/'native.sqlite')
 record('compacted_replaced',stage/'native.sqlite')

def import_native(manifest,out):
 from .pipeline import import_native as run
 return run(manifest,out)
