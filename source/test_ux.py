import unittest, tempfile, sys, importlib, importlib.util, types, os, io
from pathlib import Path
from unittest.mock import patch, Mock
import ux_design as d
# The pure UI helper tests are also runnable without Streamlit in a build environment.
if importlib.util.find_spec('streamlit') is None:
    with patch.dict(sys.modules,{'streamlit':types.ModuleType('streamlit')}):
        import unified_manager as m
else:import unified_manager as m

class UXTests(unittest.TestCase):
    def test_nav_partition(self):
        flattened=[x for group in d.GROUPS.values() for x in group]
        self.assertEqual(len(flattened),9);self.assertEqual(set(flattened),set(d.NAV));self.assertEqual(len(set(flattened)),9)
        self.assertEqual(d.GROUPS['Study details'],('Provenance & QC',));self.assertEqual(set(d.HELP),set(d.NAV))
    def test_escaped_html(self):
        ui=Mock();d.hero(ui,'<script>','x & y');text=ui.markdown.call_args.args[0];self.assertIn('&lt;script&gt;',text);self.assertIn('x &amp; y',text);self.assertNotIn('<script>',text)
    def test_local_file_over_200mb(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'large psm.tsv'
            with f.open('wb') as h:h.truncate(201*1024*1024)
            self.assertEqual(m.file_state('"'+str(f)+'"','Local file paths')[1],201*1024*1024)
            self.assertIsNone(m.file_state(str(f)+'-missing','Local file paths'))
    def test_picker_only_local_desktop(self):
        with patch.object(m.sys,'platform','win32'):
            with patch.dict(os.environ,{'STG_DESKTOP_PICKER':'1','STG_UNIFIED_MODE':'demo'}):self.assertFalse(m.can_pick())
            with patch.dict(os.environ,{'STG_DESKTOP_PICKER':'1','STG_UNIFIED_MODE':'local'}):self.assertTrue(m.can_pick())
            with patch.dict(os.environ,{'STG_DESKTOP_PICKER':'0','STG_UNIFIED_MODE':'local'}):self.assertFalse(m.can_pick())
    def test_protocol_preview(self):
        raw=b'search_enzyme_sense_1=C\nsearch_enzyme_name_2=null\nsearch_enzyme_cut_2=\nsearch_enzyme_cut_1=KR\nsearch_enzyme_nocut_1=P\nclip_nTerm_M=1\nnum_enzyme_termini=1\ndecoy_prefix=rev_\ndigest_min_length=7\ndigest_max_length=50\nallowed_missed_cleavage_1=2\n'
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'fragger.params';p.write_bytes(raw);a=m.preview_params(str(p),'Local file paths');b=m.preview_params(io.BytesIO(raw),'Browser upload');self.assertEqual(a,b);self.assertEqual(dict(m.protocol_rows(a))['Cleavage before proline'],'Blocked');self.assertEqual(dict(m.protocol_rows(a))['Peptide length'],'7–50 aa');self.assertEqual(p.read_bytes(),raw)
    def test_empty_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'empty';p.touch();self.assertIsNone(m.file_state(str(p),'Local file paths'))
    def test_frozen_science_not_in_ui_transform(self):
        from build_unified_namespaces import generate,HERE
        for path,raw in generate().items():self.assertEqual((HERE/path).read_bytes(),raw,path)

if __name__=='__main__':unittest.main()
