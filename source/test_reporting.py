import unittest,sqlite3,tempfile,types,sys,importlib.util
from contextlib import closing
from unittest.mock import patch,Mock
from pathlib import Path
from xml.etree import ElementTree as ET
import product_reporting as r
import build_unified_namespaces as b

class ReportingTests(unittest.TestCase):
    def test_orientation_union(self):
        with closing(sqlite3.connect(':memory:')) as con:
            con.row_factory=sqlite3.Row
            with con, closing(con.cursor()) as cur:
                cur.execute('CREATE TABLE event (site_id,end_class)')
                cur.executemany('INSERT INTO event VALUES (?,?)',[('a','semi_N'),('a','semi_C'),('a','semi_N'),('b','semi_N'),('c','semi_C'),('d','fully_tryptic_control')])
            model=Mock();model.atlas.connect.return_value=con
            self.assertEqual(r.orientation_counts(model),dict(union_sites=3,semi_N=2,semi_C=2,shared=1))
    def test_chart_exact_values_and_escape(self):
        s=r.bars('Test',[('<a>&',54,'#65516F'),('Expected',24.260839453634414,'#A37346')]);root=ET.fromstring(s)
        self.assertEqual([x.text for x in root.findall('.//{*}g/{*}title')],['<a>&: 54','Expected: 24.260839453634414']);self.assertIn('&lt;a&gt;&amp;',s)
    def test_chart_zero_and_invalid(self):
        self.assertIsNone(r.bars('No rows',[]));self.assertIn('0',r.bars('Zero',[('a',0,'#65516F')]));
        for v in [float('nan'),-1,float('inf')]:
            with self.assertRaises(ValueError):r.bars('Invalid',[('a',v,'#65516F')])
    def test_protease_rank_levels(self):
        a=[dict(code='A',exact_sites=10,experimental_sites=1,experimental_physiological_sites=0),dict(code='B',exact_sites=9,experimental_sites=8,experimental_physiological_sites=7)]
        self.assertEqual([x['code'] for x in r.protease_rows(a,'exact_sites')],['A','B']);self.assertEqual([x['code'] for x in r.protease_rows(a,'experimental_sites')],['B','A']);self.assertEqual([x['code'] for x in r.protease_rows(a,'experimental_physiological_sites')],['B'])
    def test_method_display(self):
        self.assertEqual(r.display(False),'Disabled');self.assertEqual(r.display(None),'Not selected');self.assertEqual(r.rows({'min_length':7})[0]['Parameter'],'Minimum length (aa)')
    def test_signed_charts(self):
        x=r.signed_bars('Shifts',[('P1 D',1.25),('P2 R',-2.5)]);root=ET.fromstring(x);self.assertEqual([x.text for x in root.findall('.//{*}g/{*}title')],['P1 D: 1.25 pp','P2 R: -2.5 pp']);self.assertIn('#65516F',x);self.assertIn('#A37346',x)
    def test_committed_methods_snapshot(self):
        st=Mock();st.session_state={};result={'filters':{'event_class':'semi_N','hide_decoys':True},'protocol_settings':{'min_length':7},'n_eligible_observed_sites':5281,'matching_sites':[{'site_id':'private'}]};r.remember(st,'Motif explorer',result);result['filters']['event_class']='semi_C';x=st.session_state['ux_completed_methods']['Motif explorer'];self.assertEqual(x['filters']['event_class'],'semi_N');self.assertEqual(x['denominators'],{'n_eligible_observed_sites':5281});self.assertNotIn('matching_sites',x)
    def test_scientific_functions_unchanged(self):
        import ast
        with patch.object(b,'reporting_transform',side_effect=lambda name,s:s):old=b.generate()
        new=b.generate()
        allowed={f'{ns}/{name}.py' for ns,entry in [('unified_native','studio_app_universal'),('unified_identipy','studio_app_stage50')] for name in (entry,'stage39_ui','stage41_2_ui')}
        self.assertEqual({k for k in old if old[k]!=new[k]},allowed|{'UNIFIED_PROVENANCE.json'})
        for k in allowed:
            a={x.name:ast.dump(x) for x in ast.parse(old[k]).body if isinstance(x,ast.FunctionDef)};z={x.name:ast.dump(x) for x in ast.parse(new[k]).body if isinstance(x,ast.FunctionDef)}
            for name in a:
                if name.startswith('cached_') or name in ('open_model','native_config','load_bundle','download_page'):self.assertEqual(a[name],z[name],k+':'+name)
    def test_demo_reuse(self):
        if importlib.util.find_spec('streamlit') is None:
            with patch.dict(sys.modules,{'streamlit':types.ModuleType('streamlit')}):import unified_manager as m
        else:import unified_manager as m
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'study_a';p.mkdir();(p/'demo_inputs').mkdir();cfg=p/'demo_inputs/config.json';cfg.write_text('{}');state={'name':'Synthetic IdentiPy demonstration','format':'identipy','constructed_fixture':True,'status':'PASS'};m.pm.write(p/'project.json',state);m.pm.write(p/'request.json',{'config':str(cfg)})
            with patch.object(m.pm,'checked_project',return_value=(state,{'constructed_fixture':True},None)),patch.object(m.pm,'demo_project') as new:
                self.assertEqual(m.open_or_create_example(root),(p,state));new.assert_not_called()
            self.assertFalse(m.is_builtin_example(p,{**state,'constructed_fixture':False}))
if __name__=='__main__':unittest.main()
