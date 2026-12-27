"""Small synthetic controls only. No full native imports or host runs."""
import copy,contextlib,importlib.util,io,json,sqlite3,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from diagnostic_policy import BOUNDARIES,BACKUPS,completeness,expected_hashes,frozen_core
from forensic_mode import ForensicMode
from observer import Observer
from native_studio import importer,pipeline,lifecycle

def fixtures():
 logical={'sha256':'a'*64,'counts':{'psm':1},'table_sha256':{'psm':'b'*64}}
 snapshots={n:{'status':'OBSERVED','domain':'PASS','integrity':[['ok']],'foreign_keys':[],'summary_counts_agree':True,'logical':copy.deepcopy(logical),'writer_in_transaction':False} for n in BOUNDARIES}
 for n in BACKUPS:snapshots[n]['backup']={'sha256':'c'*64,'bytes':4096,'logical':copy.deepcopy(logical),'integrity':[['ok']]}
 verification={'status':'PASS','revision':'d'*64,'core_code_sha256':'e'*64,'parameter_sha256':'f'*64,'full_logical_digest':copy.deepcopy(logical),'sha256_after':'1'*64}
 policy={'analysis_revision':'d'*64,'core_code_sha256':'e'*64,'parameter_sha256':'f'*64,'counts':{'psm':1},'table_sha256':{'psm':'b'*64}}
 guards={x:{'status':'PASS'} for x in ['core','sources_before','sources_after','published_artifacts']}
 return snapshots,verification,policy,guards

class CompletenessTests(unittest.TestCase):
 def evaluate(self,s=None,v=None,e=None,g=None):
  a,b,c,d=fixtures();return completeness(s if s is not None else a,v if v is not None else b,e if e is not None else expected_hashes(b,c),g if g is not None else d,True,[{'sql':'SELECT 1'}])
 def test_complete_fixture_is_run_local_pass_only(self):
  r=self.evaluate();self.assertEqual(r['status'],'COMPLETE_PASS');self.assertEqual(r['g3_b'],'OPEN')
 def test_each_missing_backup_is_incomplete_despite_import_success(self):
  for name in BACKUPS:
   s,_,_,_=fixtures();del s[name]['backup'];self.assertEqual(self.evaluate(s=s)['status'],'INCOMPLETE')
 def test_probe_error_is_not_success(self):
  s,_,_,_=fixtures();s[BACKUPS[0]]['status']='PROBE_ERROR';self.assertEqual(self.evaluate(s=s)['status'],'INCOMPLETE')
 def test_each_missing_boundary_is_incomplete(self):
  for name in BOUNDARIES:
   s,_,_,_=fixtures();del s[name];self.assertNotEqual(self.evaluate(s=s)['status'],'COMPLETE_PASS')
 def test_domain_failure_is_fail(self):
  s,_,_,_=fixtures();s['after_export_before_vacuum']['domain']='FAIL';self.assertEqual(self.evaluate(s=s)['status'],'FAIL')
 def test_backup_hash_mismatch_is_fail(self):
  s,_,_,_=fixtures();s[BACKUPS[1]]['backup']['sha256']='9'*64;self.assertEqual(self.evaluate(s=s)['status'],'FAIL')
 def test_missing_post_close_is_not_pass(self):self.assertEqual(self.evaluate(v={})['status'],'INCOMPLETE')
 def test_post_close_different_content_is_fail(self):
  _,v,_,_=fixtures();v['full_logical_digest']['sha256']='8'*64;self.assertEqual(self.evaluate(v=v)['status'],'FAIL')
 def test_expected_scientific_hash_and_source_failures(self):
  _,v,p,g=fixtures();v['full_logical_digest']['table_sha256']['psm']='7'*64;e=expected_hashes(v,p);self.assertEqual(e['status'],'FAIL');self.assertEqual(self.evaluate(e=e)['status'],'FAIL')
  g['sources_after']['status']='FAIL';self.assertEqual(self.evaluate(g=g)['status'],'FAIL')
 def test_additional_nonmeta_table_is_rejected(self):
  _,v,p,_=fixtures();v['full_logical_digest']['table_sha256']['unexpected']='7'*64;self.assertEqual(expected_hashes(v,p)['status'],'FAIL')
 def test_runtime_metadata_may_differ_but_science_may_not(self):
  _,v,p,_=fixtures();v['full_logical_digest']['table_sha256']['meta']='4'*64;self.assertEqual(expected_hashes(v,p)['status'],'PASS')
 def test_frozen_28_files_unchanged(self):self.assertEqual(frozen_core(ROOT)['status'],'PASS')

class ForensicTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(prefix='stg23-guard-test-');self.root=Path(self.tmp.name);self.out=self.root/'result';self.stage=self.root/'.result-pending-test';self.stage.mkdir();self.forensics=self.root/'forensics'
 def tearDown(self):self.tmp.cleanup()
 def seed(self):
  db=sqlite3.connect(self.stage/'native.sqlite');db.execute('CREATE TABLE t(v INTEGER)');db.execute('INSERT INTO t VALUES(1)');db.commit();db.execute('UPDATE t SET v=2');(self.stage/'native.sqlite-wal').write_bytes(b'CONTROL_WAL');(self.stage/'native.sqlite-shm').write_bytes(b'CONTROL_SHM');(self.stage/'native.compacted.sqlite').write_bytes(b'CONTROL_TEMP');(self.stage/'nested').mkdir();(self.stage/'nested/.transient').write_bytes(b'CONTROL_TRANSIENT');return db
 def failure_function(self):
  code="""def failure(stage,out,db):
 try:
  raise RuntimeError('SYNTHETIC_NATURAL_FAILURE_PATH')
 except BaseException:
  lifecycle.record('import_rejected',message='synthetic control, not historical reproduction')
  raise
 finally:
  db.close()
  pipeline.cleanup(stage)
"""
  ns={'lifecycle':lifecycle,'pipeline':pipeline};exec(compile(code,pipeline.__file__,'exec'),ns);return ns['failure']
 def test_raw_candidate_companions_temporaries_traceback_before_cleanup(self):
  db=self.seed();journal=(self.stage/'native.sqlite-journal').read_bytes();compact=importer.compact_store
  with ForensicMode(self.out,self.forensics) as f:
   self.assertIs(importer.compact_store,compact)
   with self.assertRaisesRegex(RuntimeError,'SYNTHETIC_NATURAL_FAILURE_PATH'):self.failure_function()(self.stage,self.out,db)
  self.assertFalse(self.stage.exists());before=self.forensics/'001_before_writer_close';candidate=before/'candidate'
  self.assertEqual((candidate/'native.sqlite-journal').read_bytes(),journal)
  for n in ['native.sqlite-wal','native.sqlite-shm','native.compacted.sqlite','nested/.transient']:self.assertTrue((candidate/n).is_file())
  self.assertIn('SYNTHETIC_NATURAL_FAILURE_PATH',(before/'ORIGINAL_TRACEBACK.txt').read_text());self.assertTrue(all(x['complete'] for x in f.captures));self.assertIs(importer.compact_store,compact)
 def test_native_traceback_not_replaced_by_earlier_diagnostic_error(self):
  db=self.seed()
  with ForensicMode(self.out,self.forensics) as f:
   try:raise OSError('EARLIER_DIAGNOSTIC_ERROR')
   except OSError:f.capture(self.stage,'boundary_backup_failure')
   with self.assertRaisesRegex(RuntimeError,'SYNTHETIC_NATURAL_FAILURE_PATH'):self.failure_function()(self.stage,self.out,db)
  native=self.forensics/'002_before_writer_close/ORIGINAL_TRACEBACK.txt'
  self.assertIn('SYNTHETIC_NATURAL_FAILURE_PATH',native.read_text());self.assertNotIn('EARLIER_DIAGNOSTIC_ERROR',native.read_text())
 def test_retention_copy_failure_suppresses_cleanup_and_preserves_exception(self):
  (self.stage/'native.sqlite').write_bytes(b'CONTROL_ONLY')
  with ForensicMode(self.out,self.forensics) as f:
   with patch.object(f,'_copy_file',side_effect=OSError('SYNTHETIC_ENOSPC')):
    try:raise RuntimeError('ORIGINAL_SENTINEL')
    except RuntimeError:
     pipeline.cleanup(self.stage)
  self.assertTrue((self.stage/'native.sqlite').exists());self.assertTrue(f.errors);self.assertIn('ORIGINAL_SENTINEL',(self.forensics/'001_before_automatic_cleanup/ORIGINAL_TRACEBACK.txt').read_text())
 def test_original_traceback_survives_cleanup_error(self):
  db=self.seed()
  with patch.object(pipeline,'cleanup',side_effect=OSError('SYNTHETIC_CLEANUP_ERROR')):
   with ForensicMode(self.out,self.forensics):
    with self.assertRaisesRegex(OSError,'SYNTHETIC_CLEANUP_ERROR'):self.failure_function()(self.stage,self.out,db)
  self.assertIn('SYNTHETIC_NATURAL_FAILURE_PATH',(self.forensics/'001_before_writer_close/ORIGINAL_TRACEBACK.txt').read_text());self.assertTrue(self.stage.exists())
 def test_symlink_is_not_followed(self):
  outside=self.root/'outside';outside.write_text('DO_NOT_COPY');(self.stage/'link').symlink_to(outside)
  with ForensicMode(self.out,self.forensics) as f:ok=f.capture(self.stage,'control')
  self.assertFalse(ok);self.assertFalse((self.forensics/'001_control/candidate/link').exists());self.assertTrue(outside.exists())
 def test_optout_keeps_original_cleanup(self):
  (self.stage/'native.sqlite').write_bytes(b'CONTROL');pipeline.cleanup(self.stage);self.assertFalse(self.stage.exists());self.assertFalse(self.forensics.exists())
 def test_open_unlinked_temporary_retained_without_changing_offset(self):
  (self.stage/'native.sqlite').write_bytes(b'CONTROL_SQLITE_BYTES')
  with tempfile.TemporaryFile() as temp:
   temp.write(b'CONTROL_UNLINKED_TEMPORARY');temp.flush();temp.seek(3)
   with ForensicMode(self.out,self.forensics) as f:self.assertTrue(f.capture(self.stage,'control'))
   self.assertEqual(temp.tell(),3)
  copied=list((self.forensics/'001_control/open_unlinked').glob('*.raw'));self.assertTrue(any(p.read_bytes()==b'CONTROL_UNLINKED_TEMPORARY' for p in copied))
 def test_unowned_stage_is_rejected(self):
  other=self.root/'unowned';other.mkdir();(other/'native.sqlite').write_bytes(b'CONTROL')
  with ForensicMode(self.out,self.forensics) as f:self.assertFalse(f.capture(other,'control'))
  self.assertTrue((other/'native.sqlite').exists())
 def test_export_error_not_masked_by_diagnostic_finally(self):
  db=self.seed();compact=importer.compact_store
  def diagnostic_capture(event,*args,**kwargs):
   if event=='after_export_before_vacuum':raise OSError('SYNTHETIC_DIAGNOSTIC_FAILURE')
   return {}
  with patch.object(pipeline,'export_tables',side_effect=RuntimeError('EXPORT_ORIGINAL_SENTINEL')):
   with ForensicMode(self.out,self.forensics) as f:
    with Observer(self.root/'observer',on_failure=f.note_exception) as o:
     with patch.object(o,'capture',side_effect=diagnostic_capture):
      with self.assertRaisesRegex(RuntimeError,'EXPORT_ORIGINAL_SENTINEL'):pipeline.export_tables(db,self.stage,[],{})
  db.close();self.assertIs(importer.compact_store,compact);self.assertIn('EXPORT_ORIGINAL_SENTINEL',(self.forensics/'001_export_exception/ORIGINAL_TRACEBACK.txt').read_text())

class ExternalControllerTests(unittest.TestCase):
 def module(self):
  spec=importlib.util.spec_from_file_location('external_under_test',ROOT/'run_external.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
 def test_imported_incomplete_driver_cannot_be_promoted_by_independent_pass(self):
  m=self.module()
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);manifest=root/'input.json';manifest.write_text('{"files": []}');work=root/'runs';_,v,_,_=fixtures()
   def fake_run(cmd,**kw):
    if any(str(x).endswith('run_observed.py') for x in cmd):
     out=work/'observed';out.mkdir();(out/'native.sqlite').write_bytes(b'SYNTHETIC_NOT_SQLITE');b=work/'observed_boundaries';b.mkdir();(b/'RUN_RESULT.json').write_text(json.dumps({'status':'IMPORTED_DIAGNOSTICS_INCOMPLETE','diagnostics_status':'INCOMPLETE','import_completed':True,'import_status':'accepted_subset','post_close':v}));return SimpleNamespace(returncode=4)
    (work/'observed_logs/independent.json').write_text(json.dumps(v));return SimpleNamespace(returncode=0,stdout='synthetic pass',stderr='')
   with patch.object(m.subprocess,'check_output',return_value='ext4\n'),patch.object(m.subprocess,'run',side_effect=fake_run),patch.object(m.shutil,'disk_usage',return_value=SimpleNamespace(free=20*1024**3)),patch.object(m,'source_hashes',return_value={'status':'PASS'}),patch.object(m,'expected_hashes',return_value={'status':'PASS'}),patch.object(m,'published_hashes',return_value={'status':'PASS'}),contextlib.redirect_stdout(io.StringIO()):
    code=m.main(['--manifest',str(manifest),'--work-root',str(work),'--mode','observed'])
   self.assertEqual(code,4);result=json.loads((work/'observed_logs/RESULT.json').read_text());self.assertEqual(result['status'],'IMPORTED_DIAGNOSTICS_INCOMPLETE')
 def test_trace_denied_blocks_import_without_silent_fallback(self):
  m=self.module()
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);manifest=root/'input.json';manifest.write_text('{"files": []}');work=root/'runs'
   with patch.object(m.subprocess,'check_output',return_value='ext4\n'),patch.object(m.subprocess,'run',return_value=SimpleNamespace(returncode=1,stderr='SYNTHETIC_PTRACE_DENIED')) as run,patch.object(m.shutil,'which',return_value='/usr/bin/strace'),patch.object(m.shutil,'disk_usage',return_value=SimpleNamespace(free=20*1024**3)),patch.object(m,'source_hashes',return_value={'status':'PASS'}),contextlib.redirect_stdout(io.StringIO()):
    code=m.main(['--manifest',str(manifest),'--work-root',str(work),'--mode','observed','--trace'])
   self.assertEqual(code,2);self.assertEqual(run.call_count,1);self.assertFalse((work/'observed').exists())

if __name__=='__main__':unittest.main(verbosity=2)
