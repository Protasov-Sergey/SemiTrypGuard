import unittest,tempfile,sqlite3,json,sys,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from native_studio import importer,pipeline
from stage22_harness_frozen import Harness
from observer import Observer,sha,fd_observations

class IsolationTests(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory(prefix='stg23-test-');self.root=Path(self.temp.name)
 def tearDown(self):self.temp.cleanup()
 def db(self,root):
  root.mkdir();db=sqlite3.connect(root/'native.sqlite');db.execute('CREATE TABLE t(id INTEGER PRIMARY KEY,v TEXT)');db.executemany('INSERT INTO t VALUES(?,?)',[(n,str(n)*100) for n in range(60)]);db.commit();return db
 def test_original_vs_harness_compact_bytes_and_sql(self):
  results=[]
  for mode in ['original','stage22']:
   root=self.root/mode;db=self.db(root);trace=[];db.set_trace_callback(trace.append);before=db.in_transaction
   if mode=='original':importer.compact_store(db,root)
   else:
    with Harness(self.root/'published',self.root/'stage22.jsonl'):importer.compact_store(db,root)
   with sqlite3.connect(root/'native.sqlite') as c:rows=c.execute('SELECT * FROM t').fetchall();integrity=c.execute('PRAGMA integrity_check').fetchone()[0]
   results.append((sha(root/'native.sqlite'),rows,integrity,before,trace))
  self.assertEqual(results[0][:4],results[1][:4])
  for r in results:self.assertEqual(sum(s.lstrip().upper().startswith('VACUUM INTO') for s in r[4]),1)
  (self.root/'trace.json').write_text(json.dumps(results,default=str))
 def test_observer_preserves_original_compact_and_restores_export(self):
  compact=importer.compact_store;export=pipeline.export_tables
  with Observer(self.root/'logs'):self.assertIs(importer.compact_store,compact);self.assertIsNot(pipeline.export_tables,export)
  self.assertIs(pipeline.export_tables,export)
 def test_original_export_reads_only(self):
  root=self.root/'export';root.mkdir();db=sqlite3.connect(root/'native.sqlite');db.row_factory=sqlite3.Row;db.executescript((Path(importer.__file__).parent/'schema.sql').read_text());db.commit();queries=[];db.set_trace_callback(queries.append);before=sha(root/'native.sqlite')
  from native_studio.export_tables import export_tables
  export_tables(db,root,[],{})
  self.assertTrue(queries);self.assertTrue(all(s.strip().upper().startswith('SELECT') for s in queries));self.assertFalse(db.in_transaction);db.close();self.assertEqual(before,sha(root/'native.sqlite'))
 def test_observer_backup_is_consistent_and_source_unchanged(self):
  root=self.root/'backup';db=self.db(root);db.execute('CREATE TABLE meta(key TEXT,value TEXT)');db.commit();before=sha(root/'native.sqlite')
  with Observer(self.root/'logs') as o:r=o.capture('probe',root/'native.sqlite',db,backup=True)
  self.assertEqual(r['status'],'OBSERVED');self.assertEqual(r['backup']['logical'],r['logical']);self.assertEqual(before,sha(root/'native.sqlite'));self.assertFalse(list(root.glob('stg23-consistent-*')));db.close()
 def test_no_snapshot_during_uncommitted_writer(self):
  root=self.root/'tx';db=self.db(root);db.execute('INSERT INTO t VALUES(99,?)',('pending',))
  with Observer(self.root/'logs') as o:r=o.capture('probe',root/'native.sqlite',db,backup=True)
  self.assertEqual(r['status'],'PROBE_ERROR');self.assertIn('forbidden',r['error']['message']);db.rollback();db.close()
 def test_readonly_probe_does_not_repair_or_delete_companion(self):
  root=self.root/'ro';db=self.db(root);db.execute('CREATE TABLE meta(key TEXT,value TEXT)');db.commit();db.close();journal=root/'native.sqlite-journal';journal.write_bytes(b'nonhot-observation-control');before=sha(journal)
  with Observer(self.root/'logs') as o:r=o.capture('probe',root/'native.sqlite')
  self.assertEqual(r['status'],'PROBE_ERROR');self.assertEqual(r['error']['sqlite_extended_code'],776);self.assertEqual(before,sha(journal))
 def test_domain_failure_is_not_success(self):
  root=self.root/'empty';root.mkdir();db=sqlite3.connect(root/'native.sqlite');db.executescript((Path(importer.__file__).parent/'schema.sql').read_text());db.execute('PRAGMA foreign_keys=OFF');db.execute("INSERT INTO attribution VALUES('absent_psm',0,'synthetic',NULL,NULL,NULL,1,'primary','{}')");db.commit();db.close()
  with Observer(self.root/'logs') as o:r=o.capture('probe',root/'native.sqlite')
  # Deliberately orphaned attribution control, never a claimed natural reproduction.
  self.assertEqual(r['integrity'],[['ok']]);self.assertEqual(r['domain'],'FAIL')
 def test_fd_observation_declares_scope(self):
  r=fd_observations(self.root/'not-existing.sqlite');self.assertIn('scope',r);self.assertIn('inaccessible_processes',r)

 def test_parent_directory_fsync_primitive(self):
  from durability_proposal import fsync_published_parent
  out=self.root/'published';out.mkdir();self.assertEqual(fsync_published_parent(out)['directory_fsync'],'completed')
 def test_parent_fsync_failure_is_not_rollback(self):
  from durability_proposal import fsync_published_parent
  from unittest.mock import patch
  out=self.root/'published';out.mkdir()
  with patch('os.fsync',side_effect=OSError('injected durability error')):
   with self.assertRaises(OSError):fsync_published_parent(out)
  self.assertTrue(out.exists())

 def test_backup_disk_guard_is_explicit_probe_error(self):
  from unittest.mock import patch
  import shutil
  root=self.root/'lowdisk';db=self.db(root);db.execute('CREATE TABLE meta(key TEXT,value TEXT)');db.commit()
  with Observer(self.root/'logs') as o:
   with patch('observer.shutil.disk_usage',return_value=shutil._ntuple_diskusage(100,100,0)):
    r=o.capture('probe',root/'native.sqlite',db,backup=True)
  self.assertEqual(r['status'],'PROBE_ERROR');self.assertIn('disk reserve',r['error']['message']);self.assertNotIn('backup',r);db.close()

if __name__=='__main__':unittest.main(verbosity=2)
