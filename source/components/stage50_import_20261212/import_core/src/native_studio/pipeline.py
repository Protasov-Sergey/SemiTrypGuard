"""One staged multi-source import. Reported confidence and physical evidence stay separate."""
import os,json,sqlite3,tempfile,shutil,platform,shlex,importlib.metadata
from pathlib import Path
from .common import *
from .manifest import load_request
from .profiling import ACTIVE,Profile
from .persistence import verify_persisted
from .union import import_union
from .export_tables import export_tables
from . import importer as core,VERSION
LIMITATIONS=[
 'Historical search FASTA byte identity, original mzML/configuration and historical Scavager version/correction algorithm remain unverified.',
 'Invocation membership and confidence scopes are explicit. Missing fractions and real union files remain unavailable; full 48-fraction acceptance is pending.',
 'Union transport uses an explicit column contract; compatibility with unsupplied historical union output is not validated. No q is fitted.',
 'Search min_number_termini=2 conflicts with one-tryptic-boundary records; comprehensive semispecific search-space provenance is unresolved.',
 'FASTA checks cover reported attributions only, not exhaustive proteome uniqueness, endogenous cleavage or site-level FDR.',
 'Raw/scaled reporters are source observations only; sample/channel design and quantitative matrix are not synthesized.',
 'No differential backend, event q or biological atlas re-analysis is performed.'
]
TABLES=['psm','peptidoform','protein','attribution','confidence','mapping','site','event','evidence','diagnostic','auxiliary_entity','lineage','union_confidence']
def metadata(path):
 if path.stat().st_size>16*1024**2:raise NativeError('METADATA_SIZE_LIMIT','metadata document exceeds 16MiB')
 return path.read_text()
def cleanup(stage):
 def retry(function,path,error):
  if not isinstance(error,PermissionError):raise error
  os.chmod(path,0o700 if os.path.isdir(path) else 0o600);function(path)
 shutil.rmtree(stage,onexc=retry)
def import_native(manifest,out):
 manifest=Path(manifest).resolve();out=Path(out).resolve();out.parent.mkdir(parents=True,exist_ok=True)
 if out.exists():raise NativeError('OUTPUT_EXISTS','refusing overwrite')
 request,legacy=load_request(manifest);specs=sorted(request.files,key=lambda s:s.key);bykey={s.key:s for s in specs};runs={r.run_id:r for r in request.runs}
 originals={s.key:(s.path if s.path.is_absolute() else manifest.parent/s.path).resolve() for s in specs}
 stage=None;db=None;owned=False;profile=None;token=None;result=None;lock=out.with_name(out.name+'.lock')
 try:
  fd=os.open(lock,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);owned=True;os.write(fd,str(os.getpid()).encode());os.close(fd)
  if out.exists():raise NativeError('OUTPUT_EXISTS','refusing overwrite')
  profile=Profile(out.with_name(out.name+'.performance.json'));token=ACTIVE.set(profile)
  stage=Path(tempfile.mkdtemp(prefix='.'+out.name+'-pending-',dir=out.parent));paths={};snapshots={}
  with profile.phase('snapshot_copy_hash_fsync'):
   for s in specs:
    if s.sha256 in snapshots:
     if hashfile(originals[s.key])!=s.sha256:raise NativeError('HASH_MISMATCH',s.key)
     paths[s.key]=snapshots[s.sha256];continue
    target=stage/'source_snapshots'/s.key/originals[s.key].name;target.parent.mkdir(parents=True,exist_ok=True);h=__import__('hashlib').sha256()
    with originals[s.key].open('rb') as src,target.open('xb') as dst:
     for b in iter(lambda:src.read(1<<20),b''):h.update(b);dst.write(b)
     dst.flush();profile.fsync(dst.fileno())
    if h.hexdigest()!=s.sha256:raise NativeError('HASH_MISMATCH',s.key)
    target.chmod(0o444);paths[s.key]=target;snapshots[s.sha256]=target
  sources={s.key:sid(s.sha256) for s in specs};owners={};roles={}
  for r in request.runs:
   for key in [r.pepxml,r.psms_full,r.psms_filtered,*r.auxiliary]:
    if bykey[key].role!='done':owners.setdefault(bykey[key].sha256,set()).add(r.run_id)
  for s in specs:roles.setdefault(s.sha256,set()).add(s.role)
  with profile.phase('sqlite_schema_and_registry'):
   profile.database_path=stage/'native.sqlite';db=connect(profile.database_path);db.executescript(Path(__file__).with_name('schema.sql').read_text());db.execute('PRAGMA journal_mode=DELETE');db.execute('PRAGMA synchronous=FULL');seen=set()
   for s in specs:
    if s.sha256 not in seen:
     owner=owners.get(s.sha256,set());rid=next(iter(owner)) if len(owner)==1 else None
     primary='psms_full' if 'psms_full' in roles[s.sha256] else sorted(roles[s.sha256])[0]
     db.execute('INSERT INTO source VALUES(?,?,?,?,?,?,?,?)',(sources[s.key],s.sha256,paths[s.key].stat().st_size,primary,rid,originals[s.key].name,originals[s.key].name,'verified_at_ingest'));seen.add(s.sha256)
    db.execute('INSERT INTO source_alias VALUES(?,?,?,?)',(s.key,sources[s.key],s.role,originals[s.key].name))
  audit=lambda *a:core.audit_row(db,*a);diag=lambda *a:core.diagnostic(db,*a);fa=bykey[sorted(request.runs,key=lambda r:r.run_id)[0].fasta]
  with profile.phase('fasta_parse_store'):proteins=core.read_fasta(db,paths[fa.key],sources[fa.key],request.decoy_prefix,audit)
  for r in sorted(request.runs,key=lambda r:r.run_id):
   with profile.phase('pepxml_parse_store',run_id=r.run_id):core.IdentiPyAdapter(db,sources[r.pepxml],r.run_id,proteins,audit,diag).import_file(paths[r.pepxml])
   db.execute('INSERT INTO run_reference VALUES(?,?,?,?)',(r.run_id,sources[r.fasta],r.supplied_reference_sha256,'unverified'))
   for key in [r.pepxml,r.psms_full,r.psms_filtered,r.fasta,*r.auxiliary]:
    if bykey[key].role!='done':db.execute('INSERT OR IGNORE INTO source_usage VALUES(?,?,?,?,?,?)',(sources[key],'run',r.run_id,bykey[key].role,r.run_id,None))
  assigned={};resolved={}
  with profile.phase('shared_invocation_metadata'):
   for inv in sorted(request.invocations,key=lambda i:i.invocation_id):
    members=[x.strip() for x in metadata(paths[inv.input_list]).splitlines() if x.strip()]
    if not members or len(set(members))!=len(members):raise NativeError('INPUT_MEMBERSHIP','empty/duplicate documented members')
    bindings=inv.member_bindings
    if legacy:
     bindings={}
     for name,rid in inv.member_bindings.items():
      matching=[m for m in members if Path(m).name==name]
      if len(matching)!=1:raise NativeError('BASENAME_COLLISION','legacy binding is ambiguous; use exact v2 paths')
      bindings[matching[0]]=rid
    if any(m not in members for m in bindings):raise NativeError('INPUT_MEMBERSHIP','observed run outside documented population')
    if inv.missing_policy=='require_all' and set(bindings)!=set(members):raise NativeError('MISSING_FRACTIONS','complete invocation requires all documented members')
    log=metadata(paths[inv.log]);command=metadata(paths[inv.command])
    if 'Default target-decoy filtering, 1% PSM FDR' not in log or 'Using the corrected q-values for union.' not in log:raise NativeError('VALIDATION_SCOPE_UNVERIFIED','required per-file/union log evidence absent')
    if ' -p '+request.decoy_prefix+' ' not in command+' ':raise NativeError('DECOY_POLICY_MISMATCH','prefix differs')
    if not all(Path(m).name in log and Path(m).name in command for m in members):raise NativeError('VALIDATION_MEMBERSHIP_MISMATCH','input/log/command inventories differ')
    tokens=shlex.split(command)
    if tokens.count('-db')!=1 or tokens.index('-db')+1>=len(tokens):raise NativeError('FASTA_SEARCH_PATH_MISMATCH','missing/ambiguous search database')
    declared=tokens[tokens.index('-db')+1]
    for rid in bindings.values():
     if db.execute('SELECT search_fasta_path FROM run WHERE run_id=?',(rid,)).fetchone()[0]!=declared:raise NativeError('FASTA_SEARCH_PATH_MISMATCH','XML and validation declare different search references')
    iid='INV:'+inv.invocation_id;resolved[inv.invocation_id]=bindings
    db.execute('INSERT INTO validation_invocation VALUES(?,?,?,?,?,?)',(iid,sources[inv.log],sources[inv.command],dump(members),None,'historical_algorithm_version_unverified' if inv.provenance_kind=='historical_source_documents' else 'constructed_fixture_not_historical_evidence'))
    db.execute('INSERT INTO invocation_detail VALUES(?,?,?,?)',(iid,inv.provenance_kind,sources[inv.input_list],'contract_transport_supplied' if inv.union else 'output_unavailable_no_union_q_imported'))
    done=[key for rid in bindings.values() for key in runs[rid].auxiliary if bykey[key].role=='done']
    for key in [inv.log,inv.command,inv.input_list,*done]+([inv.union.source] if inv.union else []):db.execute('INSERT OR IGNORE INTO source_usage VALUES(?,?,?,?,?,?)',(sources[key],'invocation',iid,bykey[key].role,None,iid))
    for member in members:
     rid=bindings.get(member);src=sources[runs[rid].pepxml] if rid else None
     db.execute('INSERT INTO invocation_member VALUES(?,?,?,?,?)',(iid,member,rid,src,'observed' if rid else 'external_unavailable'))
     if rid:assigned[rid]=inv
     else:db.execute('INSERT INTO external_member VALUES(?,?,?,?)',(iid,member,'external_unavailable',None))
    union='VAL:'+inv.invocation_id+':union';db.execute('INSERT INTO validation_run VALUES(?,?,?,?,?,?,?)',(union,iid,None,'union',len(bindings),len(members),'contract_transport_supplied' if inv.union else 'union_output_unavailable'))
    db.execute('INSERT INTO fdr_family VALUES(?,?,?,?,?)',('FDR:'+inv.invocation_id+':union:psm',union,'psm','declared_'+str(len(members))+'_members','reported_union_contract_no_recalculation' if inv.union else 'corrected_q_union_log_only_no_confidence_imported'))
   seen=set()
   for s in specs:
    if s.role in ['log','command','input_list','done'] and s.sha256 not in seen:audit(sources[s.key],'metadata','document','retained',sources[s.key],'SOURCE_PROVENANCE_RETAINED');seen.add(s.sha256)
  for r in sorted(request.runs,key=lambda r:r.run_id):
   rid=r.run_id;inv=assigned[rid]
   with profile.phase('per_fraction_tsv_parse_store',run_id=rid):
    per='VAL:'+rid+':fraction';db.execute('INSERT INTO validation_run VALUES(?,?,?,?,?,?,?)',(per,'INV:'+inv.invocation_id,rid,'per_fraction',1,1,'this_fraction_observed'))
    for level in ['psm','peptide','protein','protein_group']:db.execute('INSERT INTO fdr_family VALUES(?,?,?,?,?)',('FDR:'+rid+':fraction:'+level,per,level,'single_fraction:'+rid,'reported_per_file_q_no_recalculation'))
    for key,scope in [(r.psms_full,'full'),(r.psms_filtered,'filtered')]:
     def scoped(source,unit,*a,scope=scope):return audit(source,scope+'_validation_row' if unit=='validation_row' else unit,*a)
     core.ScavagerAdapter(db,sources[key],rid,scope,'FDR:'+rid+':fraction:psm',scoped,diag,request.allow_row_quarantine).import_file(paths[key])
    missing=db.execute('SELECT count(*) FROM psm p LEFT JOIN confidence c USING(psm_id) WHERE p.run_id=? AND c.psm_id IS NULL',(rid,)).fetchone()[0]
    if missing and not request.allow_row_quarantine:raise NativeError('INCOMPLETE_FULL_COVERAGE',rid)
    for key in r.auxiliary:
     s=bykey[key]
     if s.role=='done':continue
     for n,row in rows(paths[key]):
      eid='AUX:'+digest((sources[key]+'|'+s.role+'|row/'+str(n)).encode());family='FDR:'+rid+':fraction:'+s.role
      db.execute('INSERT INTO auxiliary_entity VALUES(?,?,?,?,?,?,?,?)',(eid,sources[key],'row/'+str(n),s.role,family,numeric(row.get('q'),True),numeric(row.get('q_uncorrected'),True),pack(row)));audit(sources[key],'auxiliary_'+s.role,'row/'+str(n),'retained',eid,'AUXILIARY_LEVEL_PRESERVED')
    ntt1=db.execute('SELECT count(DISTINCT p.psm_id) FROM psm p JOIN attribution a USING(psm_id) WHERE p.run_id=? AND p.filtered=1 AND a.reported_ntt=1',(rid,)).fetchone()[0]
    md=json.loads(db.execute('SELECT metadata_json FROM run WHERE run_id=?',(rid,)).fetchone()[0]);minimum=md.get('enzymatic_search_constraint',[{}])[0].get('min_number_termini')
    if minimum=='2' and ntt1:
     db.execute('UPDATE run SET digestion_conflict=1 WHERE run_id=?',(rid,));diag(sources[r.pepxml],'search_summary','SEARCH_TERMINI_CONTRADICTION','warning',dump(dict(min_number_termini=minimum,filtered_psms_with_any_ntt1=ntt1,cause='unresolved; original config/CLI missing')))
    db.commit()
  for inv in request.invocations:
   if inv.union:
    with profile.phase('union_contract_parse_store',invocation_id=inv.invocation_id):import_union(db,paths[inv.union.source],inv.union,'INV:'+inv.invocation_id,sources[inv.union.source],'FDR:'+inv.invocation_id+':union:psm',audit,diag,request.allow_row_quarantine)
  with profile.phase('fasta_mapping_lineage'):geometry=core.build_lineage(db,sources[fa.key],diag,request.mapping_cache_entries)
  with profile.phase('source_rehash'):
   for sha,path in snapshots.items():
    if hashfile(path)!=sha:raise NativeError('SOURCE_CHANGED_DURING_IMPORT','snapshot '+sha)
   for s in specs:
    if hashfile(originals[s.key])!=s.sha256:raise NativeError('SOURCE_CHANGED_DURING_IMPORT',s.key)
  for path in snapshots.values():path.chmod(0o600)
  shutil.rmtree(stage/'source_snapshots')
  with profile.phase('sqlite_domain_validation'):core.validate_store(db)
  counts={name:db.execute('SELECT count(*) FROM '+name).fetchone()[0] for name in TABLES};counts.update(geometry);counts['filtered_psms']=db.execute('SELECT count(*) FROM psm WHERE filtered=1').fetchone()[0];counts['validation_invocations']=len(request.invocations)
  runtime={n:importlib.metadata.version(n) for n in ['pydantic','lxml']};runtime['python']=platform.python_version();db.execute('INSERT INTO meta VALUES(?,?)',('runtime',dump(runtime)));db.execute('INSERT INTO meta VALUES(?,?)',('payload_codec',dump('zlib-json-v1')))
  import foundation_contract
  files={p.name:hashfile(p) for p in sorted(Path(__file__).parent.glob('*')) if p.suffix in ['.py','.sql']};files.update({'foundation_contract/'+p.name:hashfile(p) for p in sorted(Path(foundation_contract.__file__).parent.glob('*.py'))});codehash=digest(dump(files).encode())
  normalized=dict(schema_version='native-intake-2',files=[dict(key=s.key,sha256=s.sha256,role=s.role,filename=originals[s.key].name) for s in specs],runs=[{**r.model_dump(mode='json'),'auxiliary':sorted(r.auxiliary)} for r in sorted(request.runs,key=lambda r:r.run_id)],invocations=[{**i.model_dump(mode='json'),'member_bindings':resolved[i.invocation_id]} for i in sorted(request.invocations,key=lambda i:i.invocation_id)],decoy_prefix=request.decoy_prefix,allow_row_quarantine=request.allow_row_quarantine,mapping_cache_entries=request.mapping_cache_entries)
  parameter_hash=digest(dump(normalized).encode());db.execute('INSERT INTO meta VALUES(?,?)',('parameters',dump(normalized)));(stage/'IMPORT_PARAMETERS.json').write_text(json.dumps(normalized,sort_keys=True,indent=2,ensure_ascii=False)+'\n')
  with profile.phase('logical_hashing_and_metadata'):
   revision=core.logical_revision(db,digest(dump([codehash,parameter_hash]).encode()));sm=dict(counts=counts,limitations=LIMITATIONS,analysis_revision=revision,adapter_version=VERSION,code_sha256=codehash,parameter_sha256=parameter_hash,quantification_status='not_available',reporter_status='source_observations_only_no_sample_design');db.execute('INSERT INTO meta VALUES(?,?)',('summary',dump(sm)));db.commit()
  with profile.phase('tsv_export'):ledgers,public=export_tables(db,stage,specs,sources)
  with profile.phase('sqlite_vacuum_into'):core.compact_store(db,stage)
  db=None
  with profile.phase('persistence_reopen_validation'):verify_persisted(stage/'native.sqlite',counts,revision,codehash,parameter_hash)
  with profile.phase('artifact_hashing'):artifacts={name:hashfile(stage/name) for name in public}
  result=NativeImportResult(schema_version='native-store-2',status='accepted_subset',analysis_revision=revision,source_ledgers=ledgers,artifacts=artifacts,limitations=LIMITATIONS,counts=counts)
  (stage/'IMPORT_RESULT.json').write_text(result.model_dump_json(indent=2)+'\n');names=public+['IMPORT_RESULT.json'];(stage/'SHA256SUMS.txt').write_text(''.join(hashfile(stage/n)+'  '+n+'\n' for n in sorted(names)))
  with profile.phase('artifact_fsync'):
   for name in names+['SHA256SUMS.txt']:
    with (stage/name).open('r+b') as f:profile.fsync(f.fileno())
  with profile.phase('atomic_publication'):core.publish_directory(stage,out)
  stage=None;return result
 except BaseException as e:
  from .lifecycle import record
  record('import_rejected',error_type=type(e).__name__,sqlite_errorcode=getattr(e,'sqlite_errorcode',None),sqlite_errorname=getattr(e,'sqlite_errorname',None),message=str(e))
  if owned:
   failure=dict(status='failed',parse_complete=False,analysis_revision=None,error_code=getattr(e,'code',type(e).__name__),message=str(e),sqlite_errorcode=getattr(e,'sqlite_errorcode',None),sqlite_errorname=getattr(e,'sqlite_errorname',None))
   if db is not None:
    try:failure['processed_row_counts']=[dict(r) for r in db.execute('SELECT source_id,unit,disposition,count(*) AS n FROM audit GROUP BY source_id,unit,disposition')]
    except sqlite3.Error:pass
   try:failure['processed_audit_ledger']=core.preserve_failure_audit(db,stage,out)
   except (OSError,sqlite3.Error) as error:failure['audit_preservation_error']=str(error)
   from foundation_contract.atomic import atomic_create
   f=out.with_name(out.name+'.failure.json')
   if not f.exists():atomic_create(f,(dump(failure)+'\n').encode())
  raise
 finally:
  if profile:profile.finish('published' if result is not None and stage is None else 'failed')
  if token is not None:ACTIVE.reset(token)
  if db is not None:db.close()
  if stage is not None:
   try:cleanup(stage)
   except OSError as error:
    from foundation_contract.atomic import atomic_create
    f=out.with_name(out.name+'.cleanup.failure.json')
    if not f.exists():atomic_create(f,(dump(dict(status='cleanup_failed',analysis_revision=None,message=str(error),stage=stage.name))+'\n').encode())
  if owned:lock.unlink(missing_ok=True)
