import io,json,math,unittest,zipfile
from dataclasses import replace
from pathlib import Path
from stage39_analysis import analyze,conditional_pairs,contributions,rank_pairs,scenario_settings,export_zip
from stage39_preflight import validate
from stage37_reader import ProtocolSettings
from stage38_viewmodel import MotifExplorerViewModel
from native_reader import sha256
import test_stage36_opportunity

class AdvancedTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_stage36_opportunity.OpportunityTests(); self.fixture.setUp()
        self.model=MotifExplorerViewModel(self.fixture.db,self.fixture.digest,'test_rev')
        self.result=analyze(self.model,'A|C',ProtocolSettings(),sensitivity=False)
        self.r=self.result['results']['baseline','semi_N']
    def tearDown(self): self.fixture.tearDown()
    def test_hand_oracle(self):
        rows=conditional_pairs(self.r['pair_rows']); a=next(r for r in rows if r['motif']=='A|C' and r['conditioned_on']=='P1_prime')
        self.assertEqual(a['observed_conditional_fraction'],1); self.assertAlmostEqual(a['reference_conditional_fraction'],.5); self.assertAlmostEqual(a['conditional_ratio'],2)
        a=next(r for r in rows if r['motif']=='A|C' and r['conditioned_on']=='P1')
        self.assertEqual(a['conditional_ratio'],1)
    def test_empty_class_and_normalization(self): validate(self.result)
    def test_undefined_ratio(self):
        row=next(r for r in conditional_pairs(self.r['pair_rows']) if r['motif']=='W|W' and r['conditioned_on']=='P1');self.assertIsNone(row['conditional_ratio'])
    def test_rank_floor_only(self):
        self.assertEqual(rank_pairs(self.r['pair_rows'],1)[0]['motif'],'A|C');self.assertEqual(len(self.r['pair_rows']),400)
        self.assertFalse(rank_pairs(self.r['pair_rows'],3));self.assertEqual(len(rank_pairs(self.r['pair_rows'],1,minimum_expected=.75)),1)
    def test_sort_ratio_no_undefined(self): self.assertTrue(all(r['observed_to_expected_ratio'] is not None for r in rank_pairs(self.r['pair_rows'],0,'observed_to_expected_ratio')))
    def test_invalid_rank(self):
        with self.assertRaises(ValueError):rank_pairs(self.r['pair_rows'],-1)
    def test_contribution_count(self):
        p,w=contributions(self.r['matching_sites']);self.assertEqual(sum(x['observed_sites'] for x in p),1);self.assertEqual(w[0]['fraction'],1)
    def test_duplicate_site_rejected(self):
        with self.assertRaises(ValueError):contributions(self.r['matching_sites']*2)
    def test_same_window_distinct_proteins(self):
        a=self.r['matching_sites'][0]; b=dict(a,site_id='other',protein_id='other'); p,w=contributions([a,b]);self.assertEqual(len(p),2);self.assertEqual(w[0]['source_scoped_proteins'],2)
    def test_scenario_single_factor(self):
        base=ProtocolSettings(); scenarios=dict(scenario_settings(base));self.assertEqual(scenarios['toggle_KR_before_P'],replace(base,allow_preproline=True));self.assertEqual(scenarios['toggle_proximity'],replace(base,match_tryptic_proximity=False))
    def test_sensitivity_and_orientation(self):
        x=analyze(self.model,'A|X',ProtocolSettings());validate(x);self.assertEqual(len(x['tables']['summary']),6);self.assertEqual(len(x['tables']['pair_comparison']),2400);self.assertEqual(len(x['tables']['conditional_pairs']),4800)
    def test_arbitrary_motif(self):
        x=analyze(self.model,'A|!C',ProtocolSettings(),sensitivity=False);self.assertEqual(x['results']['baseline','semi_N']['n_query_observed_sites'],0);validate(x)
    def test_export(self):
        with zipfile.ZipFile(io.BytesIO(export_zip(self.model,self.result))) as z:
            self.assertEqual(len(z.namelist()),25);self.assertIsNone(z.testzip());self.assertEqual(json.loads(z.read('manifest.json'))['source_sqlite_sha256'],self.fixture.digest);self.assertEqual(len(json.loads(z.read('conditional_pairs.json'))['records']),1600)
        self.assertEqual(sha256(self.fixture.db),self.fixture.digest)
    def test_wrong_cached_result_rejected(self):
        with self.assertRaises(ValueError):analyze(self.model,'C|C',ProtocolSettings(),compute=lambda *args:self.r)
    def test_ui_contract(self):
        src=Path(__file__).with_name('stage39_ui.py').read_text();self.assertIn('stage39_committed',src);self.assertIn('record[0]!=scope',src);self.assertIn('svg_for_streamlit(svg)',src)

    def test_preflight_cli_fixture(self):
        import tempfile,sys
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from stage39_preflight import main
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'audit.zip'; stream=io.StringIO()
            with patch.object(sys,'argv',['stage39_preflight','--db',str(self.fixture.db),'--sha256',self.fixture.digest,'--revision','test_rev','--output',str(out),'--motif','A|C']),redirect_stdout(stream): main()
            self.assertIn('PREFLIGHT: PASS',stream.getvalue()); self.assertTrue(out.is_file()); self.assertEqual(sha256(self.fixture.db),self.fixture.digest)
    def test_cached_scope_mismatch(self):
        with self.assertRaises(ValueError): analyze(self.model,'A|C',ProtocolSettings(),protein_query='different',compute=lambda *args:self.r)
