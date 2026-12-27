"""Regression cases for stateful selections; no scientific data mutation."""
import unittest
from contextlib import nullcontext
from unittest.mock import Mock
import product_reporting as reporting

class UI:
    def __init__(self):
        self.session_state={}; self.protein=''; self.calls={}; self.selected=[]
    def selectbox(self,label,options,**kw):
        options=list(options)
        key=kw.get('key')
        self.calls[label]=(key,options,kw)
        value=self.session_state.get(key,options[kw.get('index') or 0])
        if 'format_func' in kw:kw['format_func'](value)
        return value
    def choose(self,label,value):
        key,options,kw=self.calls[label]
        assert value in options
        self.session_state[key]=value
        if 'on_change' in kw:kw['on_change']()
    def radio(self,label,options,**kw):
        if label=='Protease':
            self.calls[label]=(kw['key'],list(options),kw)
            return self.session_state.get(kw['key'])
        return self.session_state.get(kw.get('key'),options[0])
    def text_input(self,*a,**kw):
        if kw.get('key')=='stg63_protease_query':return self.session_state.get(kw['key'],'')
        return self.protein
    def popover(self,*a,**kw):return self
    def container(self,*a,**kw):return self
    def columns(self,n):return [self]*n
    def expander(self,*a,**kw):return nullcontext()
    def __getattr__(self,name):return Mock()

class StabilityTests(unittest.TestCase):
    def test_dynamic_sites_and_callbacks(self):
        ui=UI()
        choose=lambda opts:reporting.scoped_select(ui,'Site',opts,key='site')
        self.assertEqual(choose(['a','b']),'a')
        first=ui.calls['Site'][0];ui.choose('Site','b')
        self.assertEqual(choose(['a','b']),'b')
        self.assertEqual(choose(['c']),'c')
        self.assertNotEqual(first,ui.calls['Site'][0])
        self.assertEqual(choose(['b','c']),'c')
        self.assertIsNone(choose([]))
        self.assertEqual(choose(['a','b']),'a')
    def test_handoff_and_duplicate_labels(self):
        ui=UI();select=lambda:reporting.scoped_select(ui,'Association',['all','A','B'],key='association',format_func=lambda v:'same')
        self.assertEqual(select(),'all')
        ui.session_state['association']='B'
        self.assertEqual(select(),'B')
        kw=ui.calls['Association'][2]
        self.assertNotEqual(kw['format_func']('A'),kw['format_func']('B'))
    def test_scenario_reduced(self):
        ui=UI()
        select=lambda opts:reporting.scoped_select(ui,'Scenario',opts,key='stage39_scenario')
        self.assertEqual(select(['baseline','toggle_proximity']),'baseline')
        ui.choose('Scenario','toggle_proximity')
        self.assertEqual(select(['baseline','toggle_proximity']),'toggle_proximity')
        self.assertEqual(select(['baseline']),'baseline')
    def test_filter_real_annotation(self):
        # The local acceptance replay supplies the existing Windows F export.
        import os, json, zipfile
        path=os.environ.get('STG_TEST_ANNOTATION')
        if not path:self.skipTest('External read-only annotation replay not supplied')
        with zipfile.ZipFile(path) as z:
            m,sites,matches,ranking,search=[json.loads(z.read(n)) for n in ('manifest.json','sites.json','cleavage_candidates.json','protease_summary.json','search_metadata.json')]
        original='SITE:000f6d8a0ed40992ca1e1ca36266e99f1c95d5b805a11a03971d05fbc31dcf72'
        rock='SITE:64c93034374546e7c900c4f86f188b9f23f6d7a405fe19874e3a6863868740c7'
        ui=UI();ui.session_state.update(stg_g_biology_view='Site explorer',stg41_site=original)
        model=Mock();model.site_context.return_value=None;model.site_stats.return_value=None;model.events_for_site.return_value=[]
        def render():
            reporting.render_biology(ui,model,'digest','revision','path','expected',lambda *a:(m,sites,matches,ranking,search,b'zip'))
        render();self.assertEqual(model.site_context.call_args.args[0],original)
        ui.protein='Q13464';render();self.assertEqual(ui.session_state['stg41_site'],'');ui.choose('Inspect physical site',rock);render();self.assertEqual(model.site_context.call_args.args[0],rock)
        ui.protein='NO_SUCH_ACCESSION';model.site_context.reset_mock();render();model.site_context.assert_not_called();self.assertNotIn('stg41_site',ui.session_state)
        ui.protein='Q13464';render();ui.choose('Inspect physical site',rock);render();self.assertEqual(model.site_context.call_args.args[0],rock)
    def test_streamlit_widget(self):
        # Fast optional integration case using the actual installed Streamlit.
        try:from streamlit.testing.v1 import AppTest
        except ImportError:self.skipTest('Streamlit not installed in local test environment')
        app=AppTest.from_string("""
import streamlit as st
from product_reporting import scoped_select
scope=st.radio('Population',['All','Filtered','Empty'])
values={'All':['a','b'],'Filtered':['c'],'Empty':[]}[scope]
st.write('Selected: '+str(scoped_select(st,'Site',values,key='site')))
""")
        app.run(timeout=15);self.assertEqual(len(app.exception),0)
        app.selectbox[0].select('b').run(timeout=15);self.assertEqual(app.session_state['site'],'b')
        app.radio[0].set_value('Filtered').run(timeout=15);self.assertEqual(len(app.exception),0);self.assertEqual(app.session_state['site'],'c')
        app.radio[0].set_value('Empty').run(timeout=15);self.assertEqual(len(app.exception),0);self.assertEqual(len(app.selectbox),0)
        app.radio[0].set_value('All').run(timeout=15);self.assertEqual(len(app.exception),0);self.assertEqual(app.session_state['site'],'a')
