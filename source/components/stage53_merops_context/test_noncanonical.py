import gzip,tempfile,unittest,copy,json
from pathlib import Path
from test_stage41_merops import sample,fixture_sql
from stg_merops_recovery import compute,VERSION,noncanonical_contexts
from stg_merops_context_recovery import decode_residue,annotate
from stg_merops_verify_recovery import verify
from stage41_merops import export_zip

class Quarantine(unittest.TestCase):
    def run_fixture(self,s,d,tmp):
        p=Path(tmp)/'fixture.gz';p.write_bytes(gzip.compress(fixture_sql(d)));return compute(s,p)
    def test_exact_canonical(self):
        s,d=sample();m,t=annotate(s,d);self.assertEqual(m['exact_sites'],1);self.assertEqual(noncanonical_contexts(t['search_metadata']),[])
    def test_literal_dash(self):
        s,d=sample();d['Substrate_search'][0]['Site_P1']="'-'";m,t=annotate(s,d);self.assertEqual(m['exact_sites'],1);self.assertEqual(m['context_positions_compared'],1)
    def test_special_tokens(self):
        for raw in ('Xaa','AMC'):
            with self.subTest(raw=raw):
                s,d=sample();d['Substrate_search'][0]['Site_P1']=raw;m,t=annotate(s,d)
                self.assertEqual(m['exact_sites'],0);self.assertEqual(t['cleavage_candidates'][0]['mapping_status'],'external_context_noncanonical');self.assertEqual(t['search_metadata'][0]['Site_P1'],raw);self.assertEqual(m['context_positions_compared'],1);self.assertEqual(m['context_disagreement_rows'],0);self.assertEqual(len(noncanonical_contexts(t['search_metadata'])),1)
    def test_separate_protease(self):
        s,d=sample();d['Substrate_search'][0]['Site_P1']='AMC';d['cleavage'].append(d['cleavage'][0]|{'code':'C99.999'});m,t=annotate(s,d)
        self.assertEqual(m['exact_sites'],1);self.assertEqual(m['candidate_mapping_status_counts'],{'external_context_noncanonical':1,'exact_sequence_and_site':1});self.assertEqual(t['protease_summary'][0]['code'],'C99.999')
    def test_conflict_precedence(self):
        s,d=sample();d['Substrate_search'][0].update(Site_P1='Xaa',Site_P1prime='Arg');m,t=annotate(s,d);self.assertEqual(t['cleavage_candidates'][0]['mapping_status'],'external_context_conflict');self.assertEqual(len(noncanonical_contexts(t['search_metadata'])),1)
    def test_sequence_precedence(self):
        s,d=sample();d['Substrate_search'][0]['Site_P1']='AMC';d['substrate'][0]['sequence']='MDLFSGVK';m,t=annotate(s,d);self.assertEqual(t['cleavage_candidates'][0]['mapping_status'],'sequence_mismatch')
    def test_search_only(self):
        s,d=sample();d['cleavage'][0]['p1']=5;d['Substrate_search'][0]['Site_P1']='AMC';m,t=annotate(s,d);self.assertEqual(m['exact_sites'],0);self.assertEqual(noncanonical_contexts(t['search_metadata']),[]);self.assertEqual(t['search_metadata'][0]['Site_P1'],'AMC')
    def test_unknown_still_blocks(self):
        s,d=sample();d['Substrate_search'][0].update(Site_P1='Xaa',Site_P1prime='Bogus');
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'Bogus'):self.run_fixture(s,d,tmp)
        for raw in ('X','Ter','--',"'Ala'",'Bogus'):
            with self.assertRaises(ValueError):decode_residue(raw)
    def test_roundtrip_tamper(self):
        s,d=sample();s['records'][0]['accession']='sp|P12345|ENTRY';d['Substrate_search'][0].update(Site_P3='Xaa',Site_P1prime='AMC')
        with tempfile.TemporaryDirectory() as tmp:
            m,t,c,diag,gate=self.run_fixture(s,d,tmp)
            manifest=dict(stage=VERSION,context_decoder_revision='noncanonical_quarantine_v2',noncanonical_linked_contexts=noncanonical_contexts(t['search_metadata']),annotation_status=gate,native_sha256='db',scientific_revision='rev',merops_sha256='merops',summary=m,table_row_counts={k:len(v) for k,v in t.items()},accession_diagnostics=diag)
            p=Path(tmp)/'good.zip';export_zip(p,manifest,t);self.assertEqual(verify(p,s,'db','rev','merops')['exact_sites'],0)
            bad=Path(tmp)/'bad.zip';export_zip(bad,manifest|{'noncanonical_linked_contexts':[]},t)
            with self.assertRaisesRegex(ValueError,'inventory'):verify(bad,s,'db','rev','merops')
            bad=Path(tmp)/'bad2.zip';t['cleavage_candidates'][0]['mapping_status']='exact_sequence_and_site';export_zip(bad,manifest,t)
            with self.assertRaisesRegex(ValueError,'classification'):verify(bad,s,'db','rev','merops')
if __name__=='__main__':unittest.main()
