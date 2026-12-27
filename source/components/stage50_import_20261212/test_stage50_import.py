import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import sqlite3
from stage50_demo import generate
from stage50_import import build_manifest, import_verified, launch_command

class ImportControls(unittest.TestCase):
    def test_manifest_and_relocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); reports=[]
            for label in ('first','relocated'):
                d=root/label;cfg=generate(d);manifest=d/'manifest.json';build_manifest(cfg,manifest)
                r=import_verified(manifest,d/'workspace');reports.append(r)
                self.assertEqual(r['runs'],['DEMO_01']);self.assertTrue(r['constructed_fixture'])
                self.assertEqual({k:r['counts'][k] for k in ('psm','site','event','evidence')},{'psm':4,'site':3,'event':3,'evidence':3})
                with sqlite3.connect(r['db']) as c:
                    self.assertEqual(c.execute('select bond0,end_class from site join event using(site_id) order by bond0').fetchall(),[(6,'semi_N'),(13,'fully_tryptic_control'),(21,'semi_C')])
                    self.assertEqual(c.execute('select count(*) from psm where filtered=1').fetchone()[0],3)
                subprocess.run([sys.executable,str(Path(__file__).with_name('stage50_ui_check.py')),str(d/'workspace.stage50.json')],check=True)
                with self.assertRaises(ValueError):import_verified(manifest,d/'workspace')
            self.assertEqual(reports[0]['revision'],reports[1]['revision'])
            self.assertEqual({k:v for k,v in reports[0]['table_sha256'].items() if k!='meta'},{k:v for k,v in reports[1]['table_sha256'].items() if k!='meta'})
    def test_declared_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'demo';cfg=generate(d);x=json.loads(cfg.read_text());x['files'][0]['sha256']='0'*64;cfg.write_text(json.dumps(x));out=d/'manifest.json'
            with self.assertRaisesRegex(ValueError,'Input hash mismatch'):build_manifest(cfg,out)
            self.assertFalse(out.exists())
    def test_manifest_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'demo';cfg=generate(d);out=d/'manifest.json';out.write_text('sentinel')
            with self.assertRaises(FileExistsError):build_manifest(cfg,out)
            self.assertEqual(out.read_text(),'sentinel')
    def test_quarantine_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'demo';cfg=generate(d);x=json.loads(cfg.read_text());x['allow_row_quarantine']=True;cfg.write_text(json.dumps(x))
            with self.assertRaisesRegex(ValueError,'quarantine'):build_manifest(cfg,d/'manifest.json')
    def test_launch_isolated(self):
        r={'status':'PASS_IMPORT_CONTRACT','db':'/tmp/path with spaces/native.sqlite','sha256':'a'*64,'revision':'b'*64}
        x=launch_command(r,'/path to/python',8513)
        self.assertIn('unset STG_MEROPS_ANNOTATION_ZIP',x);self.assertIn("'/tmp/path with spaces/native.sqlite'",x);self.assertIn('--server.address 127.0.0.1',x)
        with self.assertRaises(ValueError):launch_command(dict(r,status='FAIL'),'python',8513)
if __name__=='__main__':unittest.main()
