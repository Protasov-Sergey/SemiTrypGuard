import unittest, math
from xml.etree import ElementTree as ET
import science_visual as v
from unified_native.stage35_presentation import frequency_logo_svg
from unified_identipy.stage38_presentation import profile_logo_svg
from unified_native.stage36_presentation import svg_for_streamlit

def els(s,tag):return ET.fromstring(s).findall('.//{*}'+tag)
class ScientificVisualTests(unittest.TestCase):
    def test_logo_preserves_geometry_and_exact_values(self):
        rows=[dict(position=p,residue=a,site_count=n) for p in v.POSITIONS for a,n in [('D',2),('E',1)]]
        before=frequency_logo_svg(rows,3);after=v.logo(before)
        self.assertEqual([x.get('transform') for x in els(before,'g') if x.get('transform')],[x.get('transform') for x in els(after,'g') if x.get('transform')])
        self.assertEqual([x.text for x in els(before,'title')],[x.text for x in els(after,'title')]);self.assertIn('Hydrophobic / aromatic',after);self.assertEqual(svg_for_streamlit(after),after)
        self.assertIsNone(v.logo(None))
    def test_weighted_logo(self):
        rows=[dict(position=p,residue=a,fraction=f) for p in v.POSITIONS for a,f in [('A',.25),('D',.75)]]
        old=profile_logo_svg(rows,2.25,'Reference',observed=False);new=v.logo(old)
        self.assertEqual([e.text for e in els(old,'title')],[e.text for e in els(new,'title')]);self.assertIn('2.250 exact expected',new)
    def test_color_scale_and_contrast(self):
        self.assertEqual(v.delta_color(0,20),'#ffffff');self.assertEqual(v.delta_color(20,20),v.PLUM.lower());self.assertEqual(v.delta_color(-20,20),v.BRONZE.lower())
        for i in range(-100,101):
            fill=v.delta_color(i,100);self.assertGreaterEqual(v.contrast(fill,v.label_color(fill)),4.5)
    def test_complete_composition(self):
        rows=[dict(position=p,residue=a,difference_percentage_points=10.125 if p=='P1' and a=='D' else 0.) for p in v.POSITIONS for a in v.AA]
        d={'n_observed_complete_sites':2,'comparison_rows':rows};s=v.composition_svg(d,protocol=True);self.assertEqual(len([t for t in els(s,'title') if ' pp' in (t.text or '')]),160);self.assertIn(b'10.125 pp',s);self.assertIn(b'sequence-eligible',s);self.assertEqual(svg_for_streamlit(s),s.decode())
        self.assertIsNone(v.composition_svg({'n_observed_complete_sites':0}));self.assertRaises(ValueError,v.composition_svg,{'n_observed_complete_sites':2,'comparison_rows':rows[:-1]})
    def test_joint_pairs_and_undefined(self):
        rows=[dict(P1=a,P1_prime=b,difference_percentage_points=-3.125 if a=='D' and b=='G' else 0.) for a in v.AA for b in v.AA];d={'n_eligible_observed_sites':4,'pair_rows':rows};s=v.pair_svg(d);self.assertEqual(len([t for t in els(s,'title') if ' pp' in (t.text or '')]),400);self.assertIn('D / G: -3.125 pp',s)
        rows[0]['difference_percentage_points']=None;self.assertIsNone(v.pair_svg(d))
    def test_protein_exact_coordinate_and_both_orientations(self):
        sites=[dict(site_id='a',bond0=1113,end_classes=['semi_N','semi_C']),dict(site_id='bad',bond0=9999,end_classes=['semi_N'])];s=v.protein_svg(sites,1354,'a',1113,'D|G');circles=els(s,'circle');cx=f'{55+850*1113/1354:.6f}';self.assertEqual(sum(c.get('cx')==cx for c in circles),3);self.assertNotIn('9999',s);self.assertIn('D|G at bond 1113',s);self.assertIsNone(v.protein_svg([],10,'a',11,'A|B'))
    def test_flanks_and_terminal(self):
        s=v.context_svg('DETD','GNLP');self.assertEqual([x.text for x in els(s,'text')][::2],list('DETDGNLP'));self.assertNotIn('P1′',v.context_svg('DETD',''));self.assertIsNone(v.context_svg('',''));self.assertNotIn('<script>',v.context_svg('<','>'))
    def test_interpretations(self):
        rows=[dict(event_class='semi_N',scenario='baseline',observed_expected_ratio=2.2),dict(event_class='semi_N',scenario='toggle_proximity',observed_expected_ratio=None),dict(event_class='semi_C',scenario='baseline',observed_expected_ratio=0.)];s=v.reference_text(rows);self.assertIn('2.20×',s);self.assertIn('1 undefined',s);self.assertIn('0.00×',s);self.assertIn('Unmatched sites are not necessarily novel',v.coverage_text(dict(target_site_count=7504,exact_sites=943,exact_experimental_physiological_sites=336)))
if __name__=='__main__':unittest.main()
