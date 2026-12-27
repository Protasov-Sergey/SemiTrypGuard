import unittest, math
from xml.etree import ElementTree as ET
from unittest.mock import Mock
from stage60c_presentation import event_svg,sensitivity_svg,scope

class VisualTests(unittest.TestCase):
    def test_event_counts_exact(self):
        rows=[dict(end_class='semi_N',n_events=5315),dict(end_class='semi_C',n_events=2486)]
        svg=event_svg(rows); root=ET.fromstring(svg)
        self.assertIn('5,315',svg);self.assertIn('2,486',svg)
        self.assertEqual([x.text for x in root.findall('.//{*}rect/{*}title')],['5315','2486'])
    def test_ratios_and_undefined(self):
        rows=[dict(scenario='baseline',event_class='semi_N',observed_expected_ratio=2.225809),dict(scenario='baseline',event_class='semi_C',observed_expected_ratio=None),dict(scenario='toggle_proximity',event_class='semi_C',observed_expected_ratio=0)]
        svg=sensitivity_svg(rows);root=ET.fromstring(svg)
        self.assertIn('2.226×',svg);self.assertIn('undefined',svg);self.assertIn('0.000×',svg);self.assertIn('O/E = 1',svg)
        self.assertEqual(len(root.findall('.//{*}rect/{*}title')),2)
    def test_xml_escape(self):
        svg=event_svg([dict(end_class='<x>&',n_events=1)]);self.assertIn('&lt;x&gt;&amp;',svg);ET.fromstring(svg)
    def test_empty(self):
        self.assertIsNone(event_svg([]));self.assertIsNone(sensitivity_svg([]))
    def test_invalid_values(self):
        for v in [-1,math.inf,math.nan]:
            with self.assertRaises(ValueError):sensitivity_svg([dict(scenario='baseline',event_class='semi_N',observed_expected_ratio=v)])
    def test_scope_keeps_values(self):
        st=Mock();scope(st,'Scope',{'Motif':'DXXD|X','Hide decoys':True});st.write.assert_called_once_with('Scope: Motif: DXXD|X; Hide decoys: Enabled')
if __name__=='__main__':unittest.main()
