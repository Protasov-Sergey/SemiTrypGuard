import gzip,tempfile,unittest
from pathlib import Path
from test_stage41_merops import sample,fixture_sql
from stg_merops_recovery import compute,VERSION
from stg_merops_context_recovery import decode_residue,annotate
from stg_merops_verify_recovery import verify
from stage41_merops import export_zip,value
class ContextRecovery(unittest.TestCase):
    def test_literal_dash(self):
        self.assertIsNone(decode_residue("'-'"))
        self.assertEqual(value(b"'''-'''"),"'-'")
    def test_canonical(self):
        for name,aa in zip('Ala Cys Asp Glu Phe Gly His Ile Lys Leu Met Asn Pro Gln Arg Ser Thr Val Trp Tyr'.split(),'ACDEFGHIKLMNPQRSTVWY'):
            self.assertEqual(decode_residue(name),aa);self.assertEqual(decode_residue(aa),aa)
    def test_unknown(self):
        for x in ('X','Ter',"'Ala'",'--','Bogus'):
            with self.assertRaises(ValueError):decode_residue(x)
    def test_roundtrip(self):
        s,d=sample();s['records'][0]['accession']='sp|P12345|ENTRY';d['Substrate_search'][0].update(Site_P1="'-'",Site_P1prime='Ser')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'fixture.gz';p.write_bytes(gzip.compress(fixture_sql(d)));m,t,counts,diag,gate=compute(s,p)
            self.assertEqual(m['context_positions_compared'],1);self.assertEqual(m['exact_sites'],1);self.assertEqual(t['search_metadata'][0]['Site_P1'],"'-'")
            manifest=dict(stage=VERSION,context_decoder_revision='quoted_dash_v1',annotation_status=gate,native_sha256='db',scientific_revision='rev',merops_sha256='merops',summary=m,table_row_counts={k:len(v) for k,v in t.items()},accession_diagnostics=diag)
            o=Path(tmp)/'good.zip';export_zip(o,manifest,t);self.assertEqual(verify(o,s,'db','rev','merops')['exact_sites'],1)
            t['search_metadata'][0]['context_positions_compared']=2;bad=Path(tmp)/'bad.zip';export_zip(bad,manifest,t)
            with self.assertRaises(ValueError):verify(bad,s,'db','rev','merops')
    def test_conflict(self):
        s,d=sample();d['Substrate_search'][0].update(Site_P1="'-'",Site_P1prime='Arg');m,t=annotate(s,d)
        self.assertEqual(m['exact_sites'],0);self.assertEqual(m['context_disagreement_rows'],1)
    def test_inventory_all_unknowns(self):
        s,d=sample();d['Substrate_search'][0].update(Site_P1='Bogus',Site_P1prime='Ter')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'fixture.gz';p.write_bytes(gzip.compress(fixture_sql(d)))
            with self.assertRaisesRegex(ValueError,'Bogus.*Ter'):compute(s,p)
