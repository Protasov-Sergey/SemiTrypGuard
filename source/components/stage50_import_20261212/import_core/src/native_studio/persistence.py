"""Domain/membership checks and independent post-close verification."""
import sqlite3,json,contextlib
from .common import NativeError,digest,dump
def validate_membership(db):
 if db.execute('SELECT count(*) FROM (SELECT psm_id,ordinal FROM attribution EXCEPT SELECT psm_id,attribution_ordinal FROM lineage)').fetchone()[0]:raise NativeError('NATIVE_LINEAGE_COMPLETENESS','every attribution requires a lineage disposition')
 if not db.execute("SELECT 1 FROM sqlite_master WHERE name='invocation_member'").fetchone():return
 for inv in db.execute('SELECT * FROM validation_invocation'):
  iid=inv['invocation_id'];members=list(db.execute('SELECT * FROM invocation_member WHERE invocation_id=?',(iid,)));expected=json.loads(inv['member_paths_json'])
  if sorted(m['path_hint'] for m in members)!=sorted(expected):raise NativeError('INVOCATION_MEMBERSHIP','documented population differs')
  missing=sorted(m['path_hint'] for m in members if m['availability']=='external_unavailable')
  if missing!=sorted(x[0] for x in db.execute('SELECT path_hint FROM external_member WHERE invocation_id=?',(iid,))):raise NativeError('MISSING_FRACTION_ACCOUNTING','external population differs')
  unions=list(db.execute("SELECT * FROM validation_run WHERE invocation_id=? AND scope='union'",(iid,)))
  if len(unions)!=1 or unions[0]['declared_inputs']!=len(members) or unions[0]['observed_inputs']!=len(members)-len(missing):raise NativeError('UNION_FAMILY_POPULATION','one honest union population per invocation required')
 for r in db.execute('SELECT * FROM run'):
  ms=list(db.execute("SELECT * FROM invocation_member WHERE run_id=? AND source_id=? AND availability='observed'",(r['run_id'],r['source_id'])));vs=list(db.execute("SELECT * FROM validation_run WHERE run_id=? AND scope='per_fraction'",(r['run_id'],)))
  if len(ms)!=1 or len(vs)!=1 or ms[0]['invocation_id']!=vs[0]['invocation_id']:raise NativeError('RUN_INVOCATION_SCOPE','one matching observed/per-fraction membership required')
 for f in db.execute('SELECT f.*,v.scope AS validation_scope,v.run_id,v.declared_inputs FROM fdr_family f JOIN validation_run v USING(validation_run_id)'):
  expected='single_fraction:'+f['run_id'] if f['validation_scope']=='per_fraction' else 'declared_'+str(f['declared_inputs'])+'_members'
  if f['scope']!=expected or (f['validation_scope']=='union' and f['entity_level']!='psm'):raise NativeError('FAMILY_SCOPE_LABEL','family population disagrees with validation scope')
 bad=db.execute("SELECT count(*) FROM confidence c JOIN psm p USING(psm_id) WHERE NOT EXISTS (SELECT 1 FROM source_usage u WHERE u.source_id=c.source_id AND u.run_id=p.run_id AND u.role='psms_full')").fetchone()[0]
 if bad:raise NativeError('CONFIDENCE_SCOPE_CONTRACT','full source usage must belong to original run')
 bad=db.execute("SELECT count(*) FROM run_reference r JOIN source s ON s.source_id=r.reference_source_id WHERE s.sha256!=r.supplied_reference_sha256 OR NOT EXISTS (SELECT 1 FROM source_usage u WHERE u.run_id=r.run_id AND u.source_id=r.reference_source_id AND u.role='fasta')").fetchone()[0]
 bad+=db.execute('SELECT count(*) FROM evidence e JOIN psm p USING(psm_id) JOIN mapping m USING(mapping_id) JOIN run_reference r USING(run_id) WHERE m.reference_source_id!=r.reference_source_id').fetchone()[0]
 if bad or db.execute('SELECT count(*) FROM run_reference').fetchone()[0]!=db.execute('SELECT count(*) FROM run').fetchone()[0]:raise NativeError('FASTA_RUN_BINDING','supplied reference/run binding mismatch')
 bad=db.execute("""SELECT count(*) FROM union_confidence c JOIN psm p USING(psm_id) JOIN fdr_family f USING(family_id) JOIN validation_run v USING(validation_run_id) WHERE v.scope!='union' OR f.entity_level!='psm' OR NOT EXISTS (SELECT 1 FROM invocation_member m WHERE m.invocation_id=v.invocation_id AND m.path_hint=c.member_path AND m.run_id=p.run_id AND m.source_id=p.source_id AND m.availability='observed') OR NOT EXISTS (SELECT 1 FROM source_usage u WHERE u.invocation_id=v.invocation_id AND u.source_id=c.source_id AND u.role='union_psms')""").fetchone()[0]
 if bad:raise NativeError('UNION_CONFIDENCE_SCOPE','union confidence outside original population')

@contextlib.contextmanager
def readonly_connection(path):
 from .lifecycle import record
 record('readonly_before_open',path)
 db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True);last=[None]
 db.set_trace_callback(lambda sql:last.__setitem__(0,sql[:500]))
 try:
  yield db
 except BaseException as e:
  record('readonly_verification_error',path,db,error_type=type(e).__name__,sqlite_errorcode=getattr(e,'sqlite_errorcode',None),sqlite_errorname=getattr(e,'sqlite_errorname',None),message=str(e),last_traced_statement=last[0])
  raise
 finally:
  db.close();record('readonly_closed',path,db)

def verify_persisted(path,counts,revision,codehash,parameter_hash):
 from . import importer as core
 from .lifecycle import record
 with readonly_connection(path) as db:
  db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA temp_store=FILE')
  record('readonly_opened',path,db)
  core.validate_store(db)
  for name in ['psm','peptidoform','protein','attribution','confidence','mapping','site','event','evidence','diagnostic','auxiliary_entity','lineage','union_confidence']:
   if db.execute('SELECT count(*) FROM '+name).fetchone()[0]!=counts[name]:raise NativeError('PERSISTENCE_COUNT_MISMATCH',name)
  parameters=json.loads(db.execute("SELECT value FROM meta WHERE key='parameters'").fetchone()[0])
  if digest(dump(parameters).encode())!=parameter_hash:raise NativeError('PERSISTENCE_PARAMETER_MISMATCH','input contract changed')
  if core.logical_revision(db,digest(dump([codehash,parameter_hash]).encode()))!=revision:raise NativeError('PERSISTENCE_DATA_MISMATCH','reopened data differs from calculated revision')
  meta=json.loads(db.execute("SELECT value FROM meta WHERE key='summary'").fetchone()[0])
  if meta['analysis_revision']!=revision:raise NativeError('PERSISTENCE_REVISION_MISMATCH','summary differs')
  record('readonly_verified',path,db)
