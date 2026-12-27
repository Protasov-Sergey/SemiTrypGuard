import io,json,os,sqlite3,sys,tempfile,unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
import project_manager as pm
sys.path.insert(0,str(pm.NATIVE))
from test_universal_native import row,write
from stg_identification_intake import normalized_fp,sha
sys.path.pop(0)

class ManagerTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.workspace=self.root/'studies'
    def tearDown(self):self.tmp.cleanup()
    def inputs(self):
        fasta=self.root/'r.fasta';fasta.write_text('>sp|P12345|ENTRY\nMAACDEKPLK\n');fp=self.root/'psm.tsv';write(fp,[row()],fmt='fragpipe');u=self.root/'universal.tsv';write(u,list(normalized_fp(fp,'r',sha(fp))));pr={'nocut':'','clip':False,'min_ntt':1,'decoy_prefix':'rev_','min_length':4,'max_length':30,'missed':2};return fasta,fp,u,pr
    def test_browser_upload_sanitized(self):
        p=pm.new_project(self.workspace,'study','universal');self.assertEqual(pm.save_upload(p,'fasta','a.fasta',io.BytesIO(b'>a\nAA\n')).read_bytes(),b'>a\nAA\n')
        for name in ('../bad','C:\\bad','/bad','..'):
            with self.assertRaises(ValueError):pm.save_upload(p,'other',name,io.BytesIO(b'x'))
    def test_unique_workspace_no_overwrite(self):
        a=pm.new_project(self.workspace,'same','fragpipe');b=pm.new_project(self.workspace,'same','fragpipe');self.assertNotEqual(a,b);self.assertEqual(pm.read(a/'project.json')['status'],'PENDING')
    def test_demo_and_viewer(self):
        p,r=pm.demo_project(self.workspace);self.assertEqual(r['counts'],{'psm':4,'site':3,'event':3,'evidence':3});self.assertTrue(r['constructed_fixture']);a,e=pm.viewer_spec(p);self.assertEqual(a.name,'studio_app_stage50.py');self.assertEqual(e['STG_DB'],str(p/'store/native.sqlite'));self.assertNotIn('STG_MEROPS_ANNOTATION_ZIP',e)
        with self.assertRaisesRegex(ValueError,'already attempted'):pm.import_project(p,{})
    def test_fragpipe_and_tsv_same_science(self):
        fasta,fp,u,pr=self.inputs();states=[]
        for fmt,path in [('fragpipe',fp),('universal',u)]:
            p=pm.new_project(self.workspace,fmt,fmt);r=pm.import_project(p,{'fasta':str(fasta),'runs':[{'run_id':'r','path':str(path)}],'protocol':pr});self.assertEqual(r['counts'],{'psm':1,'site':1,'event':1,'evidence':1});self.assertEqual(pm.viewer_spec(p)[0].name,'studio_app_universal.py');states.append(r)
        self.assertEqual(states[0]['revision'],states[1]['revision']);self.assertNotEqual(states[0]['db_sha256'],states[1]['db_sha256'])
    def test_failed_import_retained(self):
        fasta,fp,u,pr=self.inputs();p=pm.new_project(self.workspace,'bad','fragpipe');fp.write_text('wrong\n')
        with self.assertRaises(ValueError):pm.import_project(p,{'fasta':str(fasta),'runs':[{'run_id':'r','path':str(fp)}],'protocol':pr})
        self.assertEqual(pm.read(p/'project.json')['status'],'FAIL');self.assertTrue((p/'import.log').is_file());self.assertFalse((p/'store/native.sqlite').exists())
        with self.assertRaises(ValueError):pm.viewer_spec(p)
    def test_tamper_detected(self):
        p,r=pm.demo_project(self.workspace);db=p/'store/native.sqlite'
        with closing(sqlite3.connect(db)) as con, con:
            con.execute('update site set bond0=bond0+1')
        with self.assertRaises(sqlite3.ProgrammingError):con.execute('SELECT 1')
        with self.assertRaisesRegex(ValueError,'database modified'):pm.viewer_spec(p)
    def test_manifest_wizard_requires_matching_member(self):
        p=pm.new_project(self.workspace,'wizard','identipy');roles={}
        for k in pm.ROLE_KEYS:
            f=self.root/(k+'.txt');f.write_text('x');roles[k]=f
        roles['members'].write_text('other.xml\n')
        with self.assertRaisesRegex(ValueError,'matching documented member'):pm.single_identipy_config(p,roles,'r','rev_')
        roles['members'].write_text('/original/path/xml.txt\n');cfg=pm.read(pm.single_identipy_config(p,roles,'r','rev_'));self.assertEqual(cfg['invocations'][0]['member_bindings'],{'/original/path/xml.txt':'r'});self.assertEqual(cfg['invocations'][0]['provenance_kind'],'historical_source_documents')
    def test_protocol_params(self):
        f=self.root/'fragger.params';f.write_text('search_enzyme_sense_1=C\nsearch_enzyme_name_2=null\nsearch_enzyme_cut_2=\nsearch_enzyme_cut_1=KR\nsearch_enzyme_nocut_1=\nclip_nTerm_M=1\nnum_enzyme_termini=1\ndecoy_prefix=rev_\ndigest_min_length=7\ndigest_max_length=50\nallowed_missed_cleavage_1=2\n')
        self.assertEqual(pm.protocol_from_params(f),{'nocut':'','clip':True,'min_ntt':1,'decoy_prefix':'rev_','min_length':7,'max_length':50,'missed':2})
    def test_stale_env_cleared(self):
        with patch.dict(os.environ,{'STG_MEROPS_ANNOTATION_ZIP':'old.zip','STG_DB':'old.sqlite','PYTHONPATH':'old'}):
            e=pm.clean_env(STG_DB='new.sqlite');self.assertEqual(e['STG_DB'],'new.sqlite');self.assertNotIn('STG_MEROPS_ANNOTATION_ZIP',e);self.assertNotIn('PYTHONPATH',e)
    def test_request_tamper_detected(self):
        fasta,fp,u,pr=self.inputs();p=pm.new_project(self.workspace,'test','universal');pm.import_project(p,{'fasta':str(fasta),'runs':[{'run_id':'r','path':str(u)}],'protocol':pr});(p/'request.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'request modified'):pm.viewer_spec(p)
    def test_protocol_mismatch_rejected(self):
        fasta,fp,u,pr=self.inputs();p=pm.new_project(self.workspace,'test','fragpipe');param=self.root/'fragger.params';param.write_text('broken')
        with self.assertRaisesRegex(ValueError,'Protocol source mismatch'):pm.import_project(p,{'fasta':str(fasta),'runs':[{'run_id':'r','path':str(fp)}],'protocol':pr,'protocol_source':{'path':str(param),'sha256':'0'*64}})
        self.assertEqual(pm.read(p/'project.json')['status'],'FAIL')
    def test_unaccepted_project_no_annotation(self):
        p=pm.new_project(self.workspace,'pending','universal')
        with self.assertRaisesRegex(ValueError,'not accepted'):pm.annotate_project(p,self.root/'fake')

if __name__=='__main__':unittest.main()
