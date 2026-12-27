"""Presentation regression: original values, colors, exports, and generated lineage."""
import ast, base64, unittest
from html.parser import HTMLParser
from unittest.mock import patch, Mock
from xml.etree import ElementTree as ET
import science_visual as sv
import responsive_visual as rv
import build_unified_namespaces as b
from unified_native.stage35_presentation import frequency_logo_svg


def position():
    return sv.composition_svg({'n_observed_complete_sites':2,'comparison_rows':[
        {'position':p,'residue':a,'difference_percentage_points':10.125 if (p,a)==('P1','D') else -2.175 if (p,a)==('P2','A') else 0.}
        for p in sv.POSITIONS for a in sv.AA]},protocol=True)


def pair():
    return sv.pair_svg({'n_eligible_observed_sites':4,'pair_rows':[
        {'P1':a,'P1_prime':c,'difference_percentage_points':-3.125 if (a,c)==('D','G') else 0.}
        for a in sv.AA for c in sv.AA]})


def logo():
    return sv.logo(frequency_logo_svg([dict(position=p,residue=a,site_count=n) for p in sv.POSITIONS for a,n in [('D',2),('E',1)]],3))


class Images(HTMLParser):
    def __init__(self):super().__init__();self.img=[]
    def handle_starttag(self,tag,attrs):
        if tag=='img':self.img.append(dict(attrs))


class ResponsiveTests(unittest.TestCase):
    def test_exact_position_cells(self):
        old=position();new=rv.screen_svg(old)
        self.assertEqual(len(rv.cells(ET.fromstring(new))),160)
        self.assertEqual(rv.cells(ET.fromstring(old)),rv.cells(ET.fromstring(new)))
        self.assertLess(rv.dimensions(ET.fromstring(new))[1],rv.dimensions(ET.fromstring(old))[1])
        self.assertIn(b'percentage points',new)

    def test_noncanonical_recorded_residue_preserved(self):
        rows=[dict(position=p,residue=a,difference_percentage_points=.125 if a=='U' else 0.) for p in sv.POSITIONS for a in sv.AA+'U']
        old=sv.composition_svg(dict(n_observed_complete_sites=2,comparison_rows=rows))
        new=rv.screen_svg(old)
        self.assertEqual(len(rv.cells(ET.fromstring(new))),168)
        self.assertEqual(rv.cells(ET.fromstring(old)),rv.cells(ET.fromstring(new)))
        self.assertIn(b'U / P1:',new)

    def test_exact_joint_pair_cells(self):
        old=pair();new=rv.screen_svg(old)
        self.assertEqual(len(rv.cells(ET.fromstring(new))),400)
        self.assertEqual(rv.cells(ET.fromstring(old)),rv.cells(ET.fromstring(new)))
        self.assertIn(b'D / G: -3.125 pp',new)
        self.assertLess(rv.dimensions(ET.fromstring(new))[1],rv.dimensions(ET.fromstring(old))[1])

    def test_logo_unchanged(self):
        old=logo();self.assertEqual(rv.screen_svg(old),old.encode())

    def test_markup_preserves_publication_bytes(self):
        for old in (position(),pair(),logo(),sv.context_svg('DETD','GNLP')):
            markup=rv.markup(old,'test');h=Images();h.feed(markup)
            self.assertEqual(len(h.img),2)
            expanded=next(a for a in h.img if a['alt'].endswith('expanded'))
            fitted=next(a for a in h.img if a['alt'].endswith('fit to screen'))
            self.assertEqual(base64.b64decode(expanded['src'].split(',',1)[1]),rv.as_bytes(old))
            self.assertEqual(base64.b64decode(fitted['src'].split(',',1)[1]),rv.screen_svg(old))
            self.assertIn('Back to fit view',markup);self.assertNotIn('<script',markup)
            self.assertNotIn('https://',markup)

    def test_empty_plot(self):
        st=Mock();rv.plot(st,None,'empty');st.html.assert_not_called()

    def test_layout_only_generated_changes(self):
        with patch.object(b,'reporting_transform',side_effect=lambda name,s:s):
            with patch.object(b,'responsive_transform',side_effect=lambda name,s:s):
                before=b.generate()
            after=b.generate()
        allowed={f'{ns}/{name}.py' for ns,entry in [('unified_identipy','studio_app_stage50'),('unified_native','studio_app_universal')] for name in (entry,'stage39_ui','stage41_2_ui')}
        changes={name for name in before if before[name]!=after[name]}
        self.assertEqual(changes,allowed|{'UNIFIED_PROVENANCE.json'})
        def calls(text):
            result=[]
            for n in ast.walk(ast.parse(text)):
                if not isinstance(n,ast.Call):continue
                f=ast.unparse(n.func)
                if f in ('st.download_button','st.warning','st.error') or f.startswith(('cached_','model.','sv.','visual.scope','visual.chart')):
                    result.append(ast.dump(n,include_attributes=False))
            return sorted(result)
        for name in allowed:
            self.assertEqual(calls(before[name]),calls(after[name]),name)
            self.assertNotIn('st.image(',after[name].decode())

    def test_both_landscape_views_keep_export(self):
        for path in ('unified_identipy/studio_app_stage50.py','unified_native/studio_app_universal.py'):
            s=(b.HERE/path).read_text()
            self.assertIn('key="stg_landscape_view"',s)
            self.assertIn('if landscape_view == "Position differences":',s)
            self.assertIn('Joint P1/P1′ pairs',s)
            self.assertLess(s.index('model.export_explorer_zip(exploration)'),s.index('key="stg_landscape_view"'))
            self.assertIn('Technical details: record identity and traceability',s)
            self.assertIn('Selection coverage and exclusions',s)
            self.assertIn('not independent biological replicates',s)

    def test_screen_cap_and_local_expansion(self):
        self.assertIn('100dvh - 150px',rv.CSS)
        self.assertIn('details[open] + .stg-plot-fit {display:none;}',rv.CSS)
        self.assertIn('@container (max-width:1520px)',rv.CSS)
        self.assertIn('overflow:auto',rv.CSS)

if __name__=='__main__':unittest.main()
