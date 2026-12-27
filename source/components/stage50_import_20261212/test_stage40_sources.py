import gzip
import io
import sqlite3
import tarfile
import tempfile
import unittest
from pathlib import Path
from native_reader import sha256
from stage40_sources import inspect_sql, inspect_dump, native_scope

SQL = b'CREATE TABLE `cleavage` (\n `id` int,\n `position` int\n);\nINSERT INTO `cleavage` VALUES (1,2);\n'

class SourceTests(unittest.TestCase):
    def test_sql(self):
        self.assertEqual(inspect_sql(io.BytesIO(SQL))[0]['name'], 'cleavage')
    def test_large_insert(self):
        sql = b'INSERT INTO x VALUES (' + b'a'*200000 + b');\n' + SQL
        self.assertEqual(len(inspect_sql(io.BytesIO(sql))),1)
    def test_incomplete(self):
        with self.assertRaises(ValueError): inspect_sql(io.BytesIO(b'CREATE TABLE x (\n'))
    def test_sql_gz(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'x.sql.gz'; p.write_bytes(gzip.compress(SQL)); old=sha256(p)
            r=inspect_dump(p,'test','local'); self.assertEqual(r['sha256'], old)
            self.assertEqual(r['table_count'],1); self.assertFalse(r['release_verified'])
    def test_tar_no_extract(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'x.tar.gz'
            with tarfile.open(p,'w:gz') as t:
                m=tarfile.TarInfo('../outside.sql'); m.size=len(SQL); t.addfile(m,io.BytesIO(SQL))
            r=inspect_dump(p,'test','local'); self.assertEqual(r['table_count'],1)
            self.assertEqual(list(Path(tmp).iterdir()),[p])
    def test_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'x.sql'; p.write_text('SELECT 1;')
            self.assertEqual(inspect_dump(p,'test','local')['status'],'no_sql_schema_detected')
    def test_source_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'db.sqlite'
            with sqlite3.connect(p) as c:
                c.executescript('''CREATE TABLE site(site_id TEXT,protein_id TEXT,reference_source_id TEXT,bond0 INT);
                  CREATE TABLE event(site_id TEXT,end_class TEXT);
                  CREATE TABLE evidence(x);CREATE TABLE psm(x);CREATE TABLE lineage(x);
                  CREATE TABLE protein(protein_id TEXT,source_id TEXT,accession TEXT,is_decoy INT,sequence TEXT);
                  CREATE TABLE meta(key TEXT,value TEXT);
                  INSERT INTO meta VALUES ('summary','{"analysis_revision":"fixture"}');
                  INSERT INTO protein VALUES ('p','a','P12345',0,'MAFSK'),('p','b','P12345',0,'MATSQ'),('d','a','decoy',1,'MAFSK');
                  INSERT INTO site VALUES ('s','p','a',3),('t','p','b',3),('u','p','c',3),('v','p','a',5),('w','d','a',3);
                  INSERT INTO event VALUES ('s','semi_N'),('s','semi_N'),('s','semi_C'),('t','semi_N'),('u','semi_N'),('v','semi_C'),('w','semi_N');''')
            c.close()
            h=sha256(p); r=native_scope(p,h,'fixture')
            self.assertEqual((r['distinct_sites'],r['semi_N_sites'],r['semi_C_sites'],r['shared_sites']),(5,4,2,1))
            self.assertEqual(r['status_counts'],{'target_internal_bond':2,'target_status_unknown':1,'not_internal_bond':1,'decoy':1})
            self.assertEqual([x['cleavage_pair'] for x in r['records'][:2]],['F|S','T|S'])
            self.assertEqual(sha256(p),h)
            with self.assertRaises(ValueError): native_scope(p,h,'wrong')

if __name__=='__main__': unittest.main()
