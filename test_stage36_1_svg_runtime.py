"""Regression for Streamlit's bytes->Pillow SVG rendering error."""

import unittest
from xml.etree import ElementTree

from stage35_presentation import frequency_logo_svg
from stage36_presentation import composition_heatmap_svg, svg_for_streamlit
import test_stage36_opportunity as fixture_module


class StreamlitSVGTests(unittest.TestCase):
    def test_streamlit_receives_svg_text_and_download_retains_bytes(self):
        fixture = fixture_module.OpportunityTests()
        fixture.setUp()
        try:
            comp = fixture.comparison()
            bytes_for_download = composition_heatmap_svg(comp)
            self.assertIsInstance(bytes_for_download, bytes)
            markup_for_streamlit = svg_for_streamlit(bytes_for_download)
            self.assertIsInstance(markup_for_streamlit, str)
            self.assertEqual(markup_for_streamlit.encode("utf-8"), bytes_for_download)
            self.assertEqual(ElementTree.fromstring(markup_for_streamlit).tag,
                             "{http://www.w3.org/2000/svg}svg")
        finally:
            fixture.tearDown()

    def test_old_motif_logo_svg_text_remains_compatible(self):
        old_svg = frequency_logo_svg([{
            "position": "P1", "residue": "F", "site_count": 1,
            "fraction": 1.0, "denominator_sites": 1,
        }], 1)
        self.assertIsInstance(old_svg, str)
        self.assertEqual(svg_for_streamlit(old_svg), old_svg)

    def test_malformed_image_payload_rejected(self):
        for item in (b"\x89PNG", b"abc", "not svg", 42):
            with self.subTest(item=item), self.assertRaises(ValueError):
                svg_for_streamlit(item)


if __name__ == "__main__":
    unittest.main()
