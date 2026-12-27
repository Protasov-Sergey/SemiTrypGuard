import tempfile,unittest,gzip
from pathlib import Path
from test_stage41_merops import sample,fixture_sql,row
from stage41_2_merops import compute,VERSION
from stage41_2_context import decode_residue,annotate
from stage41_merops import export_zip
from stage41_2_verify import verify

class Stage412Tests(unittest.TestCase):
    def test_all_residues(self):
        for name,aa in zip('Ala Cys Asp Glu Phe Gly His Ile Lys Leu Met Asn Pro Gln Arg Ser Thr Val Trp Tyr'.split(),'ACDEFGHIKLMNPQRSTVWY'):
            self.assertEqual(decode_residue(name),aa);self.assertEqual(decode_residue(aa),aa)
        for missing in (None,'','-'):self.assertIsNone(decode_residue(missing))
        with self.assertRaises(ValueError):decode_residue('Bogus')
    def test_real_format(self):
        s,d=sample();d['Substrate_search'][0].update(Site_P1='Phe',Site_P1prime='Ser',Site_P2='Leu',Site_P2prime='Gly')
        m,t=annotate(s,d); self.assertEqual(m['exact_sites'],1); self.assertEqual(m['context_positions_compared'],4);self.assertEqual(t['search_metadata'][0]['Site_P1'],'Phe')
    def test_conflict(self):
        s,d=sample();d['Substrate_search'][0].update(Site_P1='Arg',Site_P1prime='Ser');m,t=annotate(s,d)
        self.assertEqual(m['exact_sites'],0);self.assertEqual(m['context_disagreement_rows'],1);self.assertEqual(t['cleavage_candidates'][0]['mapping_status'],'external_context_conflict')
    def test_missing_and_search_only(self):
        s,d=sample();d['Substrate_search'][0].update(Site_P1='-',Site_P1prime='Ser');d['Substrate_search'].append(d['Substrate_search'][0]|{'cleavageID':'y','code':'OTHER'})
        m,t=annotate(s,d);self.assertEqual(m['context_positions_compared'],1);self.assertEqual(m['search_only_rows'],1);self.assertEqual(m['exact_sites'],1)
    def test_multiple_codes(self):
        s,d=sample();d['Substrate_search'][0]['Site_P1']='Arg';d['cleavage'].append(d['cleavage'][0]|{'code':'OTHER'});m,t=annotate(s,d)
        self.assertEqual(m['exact_sites'],1);self.assertEqual(m['candidate_mapping_status_counts'],{'external_context_conflict':1,'exact_sequence_and_site':1})
    def test_end_to_end_and_independent_check(self):
        s,d=sample();s['records'][0]['accession']='sp|P12345|ENTRY';d['Substrate_search'][0].update(Site_P1='Arg',Site_P1prime='Ser')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'fixture.gz';p.write_bytes(gzip.compress(fixture_sql(d)));m,t,counts,diag,gate=compute(s,p)
            manifest=dict(stage=VERSION,annotation_status=gate,native_sha256='db',scientific_revision='rev',merops_sha256='merops',summary=m,table_row_counts={k:len(v) for k,v in t.items()},accession_diagnostics=diag)
            o=Path(tmp)/'good.zip';export_zip(o,manifest,t);self.assertEqual(verify(o,s,'db','rev','merops')['exact_sites'],0)
            t['search_metadata'][0]['context_positions_compared']=0
            bad=Path(tmp)/'bad.zip';export_zip(bad,manifest,t)
            with self.assertRaises(ValueError):verify(bad,s,'db','rev','merops')
