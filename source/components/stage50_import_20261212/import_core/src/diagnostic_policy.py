"""Run-local diagnostic completeness. No statistical or scientific transformations."""
import hashlib,json,re
from pathlib import Path
HEX=re.compile(r'^[0-9a-f]{64}$')
BOUNDARIES=('after_final_commit','before_export','after_export_before_vacuum','after_vacuum_before_close','after_replace')
BACKUPS=('after_final_commit','after_export_before_vacuum')

def sha(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

# Historical hashes remain unchanged; only these exact I/O portability revisions are accepted.
PORTABLE_IO_OVERRIDES = {'stage22/src/native_studio/pipeline.py': {'historical': 'ed53f6216cf36a08f8568cee642facc83699559bb8be0107830d439950c6c03e', 'portable': 'e6ca54b453c6eaafc16bb2cc3e5b1e7cd78fc4a14d5b13cadd80ed020daeedc3'}, 'stage22/src/native_studio/importer.py': {'historical': '758aa4140da200bc3e579ae43af607c69f29d1ef8a48f31aece74ee860f5c7d4', 'portable': 'a22b8746c819f939f8146f9eee5760d5b11813329ce2dcf3264d572433d50494'}, 'stage22/src/native_studio/streaming.py': {'historical': '0964194256d48fa390ab579cb5dc60462e7fea2691793b81708f6d33405f4207', 'portable': 'a15619d2f110e7ae4b4c29534401f4898e2dbf8b2e2febb6f130719384d8a002'}}
def frozen_core(package):
 package=Path(package);rows=json.loads((package/'evidence/FROZEN_CODE_HASHES.json').read_text());checks={};overrides={}
 for old,expected in rows.items():
  rel=Path(old).relative_to('stage22/src');p=package/'src'/rel
  if old in PORTABLE_IO_OVERRIDES:
   entry=PORTABLE_IO_OVERRIDES[old];overrides[old]=entry
   checks[str(rel)]=expected==entry['historical'] and p.is_file() and sha(p)==entry['portable']
  else:checks[str(rel)]=p.is_file() and sha(p)==expected
 return {'status':'PASS' if len(checks)==28 and all(checks.values()) and overrides==PORTABLE_IO_OVERRIDES else 'FAIL','checks':checks,'contract':'portable_io_v1','historical_unchanged':25,'portable_overrides':overrides}

def source_hashes(manifest):
 manifest=Path(manifest).resolve();rows=[]
 for row in json.loads(manifest.read_text())['files']:
  p=Path(row['path']);p=p if p.is_absolute() else manifest.parent/p
  actual=sha(p);rows.append({'key':row['key'],'expected':row['sha256'],'actual':actual,'matches':actual==row['sha256']})
 return {'status':'PASS' if rows and all(x['matches'] for x in rows) else 'FAIL','files':rows}

def expected_hashes(verification,policy):
 if verification.get('status')!='PASS':return {'status':'INCOMPLETE','checks':{},'reason':'post-close verification missing or failed'}
 logical=verification.get('full_logical_digest',{});checks={}
 for k in ['revision','core_code_sha256','parameter_sha256']:
  expected=policy['analysis_revision'] if k=='revision' else policy[k]
  checks[k]=verification.get(k)==expected
 checks['nonmeta_table_set']=set(logical.get('table_sha256',{}))-{'meta'}==set(policy['table_sha256'])
 for t,h in policy['table_sha256'].items():
  checks['table:'+t]=logical.get('table_sha256',{}).get(t)==h
 for t,n in policy['counts'].items():checks['count:'+t]=logical.get('counts',{}).get(t)==n
 return {'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'runtime_meta_policy':policy.get('meta_policy')}

def published_hashes(out):
 out=Path(out).resolve();result=json.loads((out/'IMPORT_RESULT.json').read_text());expected=dict(result['artifacts'])
 for line in (out/'SHA256SUMS.txt').read_text().splitlines():
  h,name=line.split('  ',1)
  if name in expected and expected[name]!=h:raise ValueError('conflicting artifact checksum '+name)
  expected[name]=h
 checks={}
 for name,h in expected.items():
  p=out/name
  if Path(name).name!=name or p.is_symlink() or not HEX.fullmatch(h):raise ValueError('unsafe artifact checksum entry')
  checks[name]=p.is_file() and sha(p)==h
 return {'status':'PASS' if checks and all(checks.values()) else 'FAIL','checks':checks}

def completeness(snapshots,post_close,expected,guards,import_completed,sql=None):
 """Never promote import success or a PROBE_ERROR to diagnostic PASS."""
 checks={};missing=[];failed=[]
 def put(name,value,absent=False):
  checks[name]=bool(value)
  if not value:(missing if absent else failed).append(name)
 put('import_completed',import_completed)
 for name in BOUNDARIES:
  r=snapshots.get(name)
  if r is None:put('boundary:'+name,False,True);continue
  put('boundary:'+name,r.get('status')=='OBSERVED',r.get('status')=='PROBE_ERROR')
  put('domain:'+name,r.get('domain')=='PASS',r.get('domain') is None)
  put('integrity:'+name,r.get('integrity')==[['ok']])
  put('foreign_keys:'+name,r.get('foreign_keys')==[])
  put('summary_counts:'+name,r.get('summary_counts_agree') is True)
  put('logical_hash:'+name,bool(HEX.fullmatch(r.get('logical',{}).get('sha256',''))))
  if name in ('after_final_commit','before_export','after_export_before_vacuum'):put('writer_not_in_transaction:'+name,r.get('writer_in_transaction') is False)
 for name in BACKUPS:
  r=snapshots.get(name,{});b=r.get('backup')
  if b is None:put('backup:'+name,False,True);continue
  put('backup:'+name,bool(HEX.fullmatch(b.get('sha256',''))) and b.get('bytes',0)>0 and b.get('integrity')==[['ok']] and b.get('logical')==r.get('logical'))
 before=snapshots.get(BACKUPS[0],{}).get('backup');after=snapshots.get(BACKUPS[1],{}).get('backup')
 put('backup_pair_expected_hash',before is not None and after is not None and before.get('sha256')==after.get('sha256'),before is None or after is None)
 hashes=[snapshots.get(name,{}).get('logical',{}).get('sha256') for name in BOUNDARIES]
 put('all_boundary_logical_hashes_equal',all(hashes) and len(set(hashes))==1,not all(hashes))
 put('post_close_verification',post_close.get('status')=='PASS',not post_close)
 put('post_close_logical_matches_boundaries',bool(hashes[-1]) and post_close.get('full_logical_digest',{}).get('sha256')==hashes[-1],not post_close or not hashes[-1])
 put('expected_scientific_hashes',expected.get('status')=='PASS',expected.get('status') in [None,'INCOMPLETE'])
 for name in ['core','sources_before','sources_after','published_artifacts']:
  value=guards.get(name);put('expected_hashes:'+name,isinstance(value,dict) and value.get('status')=='PASS',value is None)
 put('export_sql_select_only',bool(sql) and all(x['sql'].lstrip().upper().startswith('SELECT') for x in sql),sql is None)
 status='FAIL' if failed else 'INCOMPLETE' if missing else 'COMPLETE_PASS'
 return {'status':status,'checks':checks,'failed_checks':failed,'missing_or_incomplete_checks':missing,'reliability_scope':'single diagnostic run only; G3-B remains OPEN','g3_b':'OPEN'}
