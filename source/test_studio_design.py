import ast,unittest,os,tempfile
from pathlib import Path
from unittest.mock import patch
import studio_design as design
import project_manager as pm

class FakeSidebar:
    def __init__(self):self.markups=[];self.args=None
    def markdown(self,*a,**kw):self.markups.append(a[0])
    def caption(self,*a,**kw):pass
    def radio(self,*a,**kw):self.args=(a,kw);return a[1][0]
class FakeUI:
    def __init__(self):self.sidebar=FakeSidebar();self.markups=[];self.values=[]
    def markdown(self,*a,**kw):self.markups.append(a[0])
    def columns(self,n):return [self]*n
    def metric(self,*a):self.values.append(a)
class Design(unittest.TestCase):
    def test_nav_complete_and_stable(self):
        st=FakeUI();self.assertEqual(design.workspace_nav(st,design.NAV,8518),'Study summary');self.assertEqual(st.sidebar.args[1]['key'],'stage36_2_active_section');self.assertIn('8518',st.sidebar.markups[0]);self.assertEqual(len(set(design.NAV)),9)
    def test_nav_missing_rejected(self):
        with self.assertRaises(ValueError):design.workspace_nav(FakeUI(),design.NAV[:-1])
    def test_escape(self):
        st=FakeUI();design.note(st,'<script>');design.kicker(st,'<img>');self.assertIn('&lt;script&gt;',st.markups[0]);self.assertIn('&lt;img&gt;',st.markups[1])
    def test_counts(self):
        st=FakeUI();design.metrics(st,{'psm':115615,'site':63780,'event':64077,'evidence':115345});self.assertEqual(st.values,[('PSMs','115,615'),('Physical sites','63,780'),('Analytical events','64,077'),('Evidence records','115,345')])
    def test_quarantine_wiring(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);db=p/'native.sqlite';db.write_bytes(b'db');dump=p/'merops.gz';dump.write_bytes(b'dump');state={};report={'sha256':pm.sha(db),'revision':'rev'};calls=[]
            def run(ad,label,argv,env):
                calls.append((label,Path(argv[1])));(ad/'annotation.zip').write_bytes(b'annotation') if label=='annotation' else None
            with patch.object(pm,'checked_project',return_value=(state,report,db)),patch.object(pm,'MEROPS_SHA',pm.sha(dump)),patch.object(pm,'run_step',side_effect=run):
                result=pm.annotate_project(p,dump)
            self.assertEqual(calls,[('annotation',pm.MEROPS_QUARANTINE/'stg_merops_recovery.py'),('verify',pm.MEROPS_QUARANTINE/'stg_merops_verify_recovery.py')]);self.assertEqual(result['annotation_sha256'],pm.sha(p/result['annotation']))
    def test_invalid_port_no_link(self):
        st=FakeUI();design.workspace_nav(st,design.NAV,'<script>');self.assertFalse(st.sidebar.markups)
