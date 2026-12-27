import gzip, json, tempfile, unittest, zipfile
from pathlib import Path
from stage41_1_merops import normalize_accession, compute, VERSION
from stage41_merops import export_zip
from stage41_1_verify import verify
from test_stage41_merops import sample,fixture_sql,row

class Stage411Tests(unittest.TestCase):
    def run_fixture(self,s,d):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'test.sql.gz'; p.write_bytes(gzip.compress(fixture_sql(d)))
            return compute(s,p)
    def test_syntax(self):
        for raw,expected in [('sp|P12345|ENTRY_HUMAN','P12345'),('tr|A0A075B6P5|ENTRY_HUMAN','A0A075B6P5'),('sp|P12345-2|ENTRY_HUMAN','P12345-2'),('P12345-2','P12345-2'),('sp|P12345|',None),('foo|P12345|ENTRY',None),('REV_sp|P12345|ENTRY',None),('P12345;P23456',None),('P12345-0',None),(None,None)]:
            self.assertEqual(normalize_accession(raw),expected)
    def test_realistic_end_to_end(self):
        s,d=sample();s['records'][0]['accession']='sp|P12345|ENTRY_HUMAN'
        m,t,c,diag,gate=self.run_fixture(s,d)
        self.assertEqual(gate,'completed_descriptive'); self.assertEqual(m['exact_sites'],1)
        self.assertEqual(t['sites'][0]['accession'],s['records'][0]['accession']);self.assertEqual(t['sites'][0]['uniprot_accession'],'P12345')
        self.assertEqual(diag['external']['cleavage']['intersecting_accessions'],1)
        self.assertEqual(t['cleavage_candidates'][0]['native_accession_raw'],s['records'][0]['accession'])
    def test_no_isoform_collapse(self):
        s,d=sample();s['records'][0]['accession']='sp|P12345-2|ENTRY_HUMAN'
        m,t,c,diag,gate=self.run_fixture(s,d)
        self.assertEqual(gate,'blocked_no_accession_overlap'); self.assertEqual(m['exact_sites'],0)
    def test_zero_sites_with_positive_overlap_valid(self):
        s,d=sample();d['cleavage'][0]['p1']=5
        m,t,c,diag,gate=self.run_fixture(s,d)
        self.assertEqual(gate,'completed_descriptive');self.assertEqual(m['exact_sites'],0)
    def test_unsupported(self):
        s,d=sample();s['records'][0]['accession']='other|P12345|ENTRY'
        m,t,c,diag,gate=self.run_fixture(s,d)
        self.assertEqual(t['sites'][0]['mapping_status'],'unsupported_native_accession');self.assertEqual(gate,'blocked_no_accession_overlap')
    def test_strict_sequence(self):
        s,d=sample();s['records'][0]['accession']='sp|P12345|ENTRY';d['substrate'][0]['sequence']='MDLFSGVK'
        m,t,c,diag,gate=self.run_fixture(s,d)
        self.assertEqual(m['exact_sites'],0);self.assertEqual(t['cleavage_candidates'][0]['mapping_status'],'sequence_mismatch')
    def test_independent_export(self):
        s,d=sample();s['records'][0]['accession']='sp|P12345|ENTRY';m,t,c,diag,gate=self.run_fixture(s,d)
        manifest=dict(stage=VERSION,annotation_status=gate,native_sha256='db',scientific_revision='rev',merops_sha256='merops',summary=m,table_row_counts={k:len(v) for k,v in t.items()},accession_diagnostics=diag)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'test.zip';export_zip(p,manifest,t);self.assertEqual(verify(p,s,'db','rev','merops')['exact_sites'],1)
            t['sites'][0]['exact_match_count']=0;p2=Path(tmp)/'bad.zip';export_zip(p2,manifest,t)
            with self.assertRaises(ValueError): verify(p2,s,'db','rev','merops')
