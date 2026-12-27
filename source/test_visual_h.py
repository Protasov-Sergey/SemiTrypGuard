import unittest
from xml.etree import ElementTree as ET
import visual_h as v
class VisualH(unittest.TestCase):
 def test_donut(self):
  s=v.donut('Evidence',[('Phys',336,'#65516F'),('Other experimental',606,'#A37346'),('Other exact',1,'#908293'),('None',6561,'#DED9D2')]);self.assertIn('7,504',s);ET.fromstring(s)
 def test_associations(self):
  sites=[dict(site_id='a',status='target_internal_bond',accession='P1'),dict(site_id='b',status='target_internal_bond',accession='P1')];r=dict(code='C',mapping_status='exact_sequence_and_site',cleavage_evidence='experimental',cleavage_type='physiological');matches=[dict(r,site_id='a'),dict(r,site_id='a'),dict(r,site_id='b',cleavage_type='nonphysiological')];self.assertEqual(v.associations(matches,sites,'C','Physiological experimental'),[('P1',1)]);self.assertEqual(v.associations(matches,sites,'C','Exact matches'),[('P1',2)])
 def test_coverage(self):
  r=dict(start1=2,end1=5,peptide_sequence='ABCD');s=v.coverage([r,r,dict(r,start1=0)],5,10);self.assertEqual(len(ET.fromstring(s).findall('.//{*}rect/{*}title')),1)
 def test_scatter(self):
  r=dict(position='P1',residue='D',observed_fraction=.2,expected_fraction=.1,difference_percentage_points=10,motif_constraint='free');self.assertIn('0.2',v.scatter([r]));self.assertIsNone(v.scatter([]))


class StateSafetyTests(unittest.TestCase):
    def test_only_explicit_input_keys_are_preserved(self):
        from product_reporting import preserve_analysis_widgets, PERSISTENT_INPUT_KEYS
        from types import SimpleNamespace
        class Guarded(dict):
            def __setitem__(self, key, value):
                if key not in PERSISTENT_INPUT_KEYS: raise AssertionError(key)
                super().__setitem__(key,value)
        state=Guarded(stage35_1_logo_svg=False, stg41_export=False, stage36_build_background=False, stage38_export=False, stage39_svg_Observed=False, stg_g_unknown_button=False, stage38_min_length=9, ux_motif_result_view='Motif landscape')
        preserve_analysis_widgets(SimpleNamespace(session_state=state))
        self.assertEqual(state['stage38_min_length'],9)
        self.assertEqual(state['ux_motif_result_view'],'Motif landscape')

    def test_allowlist_disjoint_from_action_widgets(self):
        import ast
        from pathlib import Path
        from product_reporting import PERSISTENT_INPUT_KEYS
        root=Path(__file__).resolve().parent
        for path in [root/'product_reporting.py', *[root/ns/name for ns in ('unified_native','unified_identipy') for name in (( 'studio_app_universal.py' if ns=='unified_native' else 'studio_app_stage50.py'),'stage39_ui.py')]]:
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr in ('button','download_button','form_submit_button'):
                    for kw in node.keywords:
                        if kw.arg=='key' and isinstance(kw.value,ast.Constant):
                            self.assertNotIn(kw.value.value,PERSISTENT_INPUT_KEYS)
