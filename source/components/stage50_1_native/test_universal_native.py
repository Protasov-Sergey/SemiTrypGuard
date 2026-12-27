import csv,json,sqlite3,tempfile,unittest,os
from pathlib import Path
from stg_identification_intake import FIELDS,FP,rule,sha,normalized_fp
from stg_universal_native import create_store
from stg_universal_verify import verify

STAGE50=Path(os.environ.get('STG_STAGE50',str(Path(__file__).resolve().parent.parent/'stage50_import_20261212')))

def row(**kw):
    x=dict.fromkeys(FIELDS,'');x.update(run_id='r',spectrum_id='s.1.1.2',spectrum_file='s.raw',peptide_sequence='ACDEK',charge='2',primary_protein='sp|P12345|ENTRY',mapped_proteins_json='[]',start1='3',end1='7',prev_aa='A',next_aa='P',reported_ntt='1',reported_missed_cleavages='0',is_decoy='false',is_contaminant='false',is_unique='true',source_engine='external',source_sha256='0'*64,source_record_number='1');x.update(kw);return x

def write(path,rows,fmt='universal'):
    if fmt=='fragpipe':
        rows=[{**{v:x[k] for k,v in FP.items()},'Mapped Proteins':','.join(json.loads(x['mapped_proteins_json']))} for x in rows];fields=list(rows[0])
    else:fields=FIELDS
    with path.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields,delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)

class NativeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.p=Path(self.temp.name);self.f=self.p/'r.fasta';self.f.write_text('>sp|P12345|ENTRY name\nMAACDEKPLK\n>ALT alternative\nMKACDEKPLK\n>rev_ALT decoy\nMAACDEKPLK\n>IL alternative\nMAAIDEKPLK\n')
    def tearDown(self):self.temp.cleanup()
    def build(self,rows,name='u',fmt='universal',r=None,min_ntt=1):
        f=self.p/(name+'.tsv');write(f,rows,fmt);return create_store(STAGE50,self.f,[('r',f)],self.p/name,r or rule(),min_ntt,'rev_',fmt)
    def sql(self,r,q):
        with sqlite3.connect(r['db']) as c:return c.execute(q).fetchall()
    def test_primary_and_alternatives(self):
        r=self.build([row(mapped_proteins_json='["ALT"]',reported_probability='.9')]);self.assertEqual(r['semi_sites'],1);self.assertEqual(self.sql(r,'select bond0 from site'),[(2,)]);self.assertEqual(self.sql(r,'select mapping_status from universal_alternative'),[('exact',)]);self.assertEqual(self.sql(r,'select reported_probability,reported_qvalue,upstream_source_verified from universal_identification'),[('.9',None,0)]);self.assertEqual(r['counts']['confidence'],0)
    def test_no_alt_promotion(self):
        r=self.build([row(reported_ntt='2',mapped_proteins_json='["ALT"]')]);self.assertEqual(r['counts']['site'],0);self.assertEqual(r['counts']['universal_alternative'],1)
    def test_decoy_prefix_conflict(self):
        r=self.build([row(primary_protein='rev_ALT')]);self.assertEqual(r['counts']['site'],0);self.assertEqual(r['run_stats']['r']['primary_decoy_status_conflict'],1)
    def test_ntt_and_wrong_flank(self):
        r=self.build([row(prev_aa='K')]);self.assertEqual(r['counts']['site'],0);self.assertEqual(r['counts']['mapping'],1)
    def test_full_specific_scope(self):
        r=self.build([row()],min_ntt=2);self.assertEqual(r['counts']['site'],0);self.assertEqual(r['run_stats']['r']['outside_declared_search_specificity'],1)
    def test_clip_anchor(self):
        self.f.write_text('>sp|P12345|ENTRY\nMACDEKPLK\n');r=self.build([row(start1='2',end1='6',prev_aa='M',reported_ntt='2')],r=rule(clip=True));self.assertEqual(r['event_classes'],{'fully_tryptic_control':1});self.assertEqual(self.sql(r,'select bond0 from site'),[(6,)])
    def test_direct_and_universal(self):
        f=self.p/'raw.tsv';write(f,[row()],fmt='fragpipe');r=create_store(STAGE50,self.f,[('r',f)],self.p/'direct',rule(),1,'rev_','fragpipe');u=self.p/'normalized.tsv';write(u,list(normalized_fp(f,'r',sha(f))));s=create_store(STAGE50,self.f,[('r',u)],self.p/'normalized',rule(),1,'rev_','universal');self.assertEqual(r['revision'],s['revision']);self.assertEqual(r['proof'],s['proof']);self.assertNotEqual(r['sha256'],s['sha256']);self.assertEqual(self.sql(r,'select upstream_source_verified from universal_identification'),[(1,)])
    def test_duplicate_blocked(self):
        with self.assertRaisesRegex(ValueError,'Duplicate spectrum'):self.build([row(),row(source_record_number='2')]);self.assertFalse((self.p/'u/native.sqlite').exists())
    def test_independent_mutation_rejected(self):
        r=self.build([row()]);
        with sqlite3.connect(r['db']) as c:c.execute('update site set bond0=3')
        with self.assertRaisesRegex(ValueError,'event/evidence mismatch'):verify(r['db'],r['revision'])
    def test_no_overwrite(self):
        self.build([row()]);
        with self.assertRaises(FileExistsError):self.build([row()])
if __name__=='__main__':unittest.main()
