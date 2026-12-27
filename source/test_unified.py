import ast, tempfile, unittest, os
from pathlib import Path
from unittest.mock import patch
import build_unified_namespaces as b
import unified_context as u
from unified_identipy.stage37_reader import ProtocolSettings as I
from unified_native.stage37_reader import ProtocolSettings as N
from unified_identipy.stage38_viewmodel import MotifExplorerViewModel as IV
from unified_native.stage38_viewmodel import MotifExplorerViewModel as NV

class UnifiedTests(unittest.TestCase):
    def test_generation(self):
        for p,data in b.generate().items():self.assertEqual((b.HERE/p).read_bytes(),data,p)
    def test_only_import_changes(self):
        import json
        data=json.loads((b.HERE/'UNIFIED_PROVENANCE.json').read_text())
        for k,r in data.items():
            if r['kind']!='relative_import_only':continue
            original=ast.parse((b.HERE/r['source']).read_text());generated=ast.parse((b.HERE/k).read_text())
            for n in ast.walk(generated):
                if isinstance(n,ast.ImportFrom) and n.level==1:n.level=0
            self.assertEqual(ast.dump(original),ast.dump(generated),k)
    def test_independent_contracts(self):
        self.assertIsNot(I,N);self.assertIsNot(IV,NV);self.assertFalse(hasattr(I(),'allow_initiator_m_clip'));self.assertTrue(N(allow_initiator_m_clip=True).allow_initiator_m_clip)
        self.assertIn('unified_identipy',IV.__module__);self.assertIn('unified_native',NV.__module__)
    def test_session_switch(self):
        a={'stage39_result':42,'stage35_filters':{'x':1},'stage36_2_active_section':'Known cleavage sites'};other=dict(a);u.switch(a,'study_a');self.assertEqual(a,{'unified_study':'study_a'});self.assertIn('stage39_result',other);u.switch(a);self.assertEqual(a,{})
    def test_path_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);good=root/'study_a';good.mkdir();self.assertEqual(u.local_project(root,'study_a'),good)
            for bad in ['../study_a','study_a/..','study_a\\x','study_none','/study_a']:
                with self.assertRaises((ValueError,OSError)):u.local_project(root,bad)
            if os.name!='nt':
                (root/'study_link').symlink_to(good,target_is_directory=True)
                with self.assertRaises(ValueError):u.local_project(root,'study_link')
    def test_explicit_context(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);db=p/'native.sqlite';db.write_bytes(b'db');a=p/'ann.zip';a.write_bytes(b'ann');sha=u.pm.sha(a)
            state={'format':'fragpipe','name':'Test','annotation':'ann.zip','annotation_sha256':sha};report={'sha256':'abc','revision':'xyz'}
            with patch.object(u.pm,'checked_project',return_value=(state,report,db)):
                c=u.context_for(p);self.assertEqual(c.annotation_digest,sha);self.assertEqual(c.revision,'xyz');a.write_bytes(b'changed')
                with self.assertRaises(ValueError):u.context_for(p)
    def test_no_global_viewer_state(self):
        for n in ['unified_identipy/studio_app_stage50.py','unified_native/studio_app_universal.py','unified_identipy/stage41_2_ui.py','unified_native/stage41_2_ui.py']:
            s=(b.HERE/n).read_text();self.assertNotIn('os.environ',s);self.assertNotIn('sys.path.insert',s)
        self.assertNotIn('pm.Viewer(', (b.HERE/'unified_manager.py').read_text())
if __name__=='__main__':unittest.main()
