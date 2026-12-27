"""Stage 3.5.1: scientific motif notation and unclipped vector layout."""

import unittest
import io
import sys
from contextlib import redirect_stdout
from unittest.mock import patch
from xml.etree import ElementTree

from stage35_reader import motif_matches, parse_motif
from stage35_presentation import frequency_logo_svg
from stage35_1_preflight import main as ux_preflight_main
import test_stage35_motif as base_fixture


class MotifUXTests(unittest.TestCase):
    def test_x_is_one_observed_residue_and_can_equal_fixed_letter(self):
        self.assertEqual(parse_motif("f|x"), "F|X")
        self.assertTrue(motif_matches("AFF", 2, "F|X"))  # F|F is allowed.
        self.assertTrue(motif_matches("AFS", 2, "F|X"))
        self.assertFalse(motif_matches("AF", 2, "F|X"))  # No invented terminus.

    def test_exclusion_token_is_explicit_and_single_position(self):
        self.assertEqual(parse_motif("f|!f"), "F|!F")
        self.assertTrue(motif_matches("AFS", 2, "F|!F"))
        self.assertFalse(motif_matches("AFF", 2, "F|!F"))
        self.assertTrue(motif_matches("RQS", 2, "RQ|!Q"))
        self.assertFalse(motif_matches("RQQ", 2, "RQ|!Q"))
        self.assertEqual(parse_motif("ABCD|!EXXX"), "ABCD|!EXXX")

    def test_legacy_asterisk_normalizes_without_losing_motif(self):
        self.assertEqual(parse_motif("Q|*"), "Q|X")
        self.assertEqual(parse_motif("*F|S*"), "XF|SX")
        self.assertTrue(motif_matches("AQS", 2, "Q|*"))

    def test_incomplete_or_bondless_pattern_gives_specific_error(self):
        with self.assertRaisesRegex(ValueError, "Include one cleavage bond"):
            parse_motif("F")
        for bad in ("F|!", "Q|!1", "ABCDE|X", "ABCD|!EXXXX", "|", "F|!F|S"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_motif(bad)

    def test_negation_filters_real_site_universe(self):
        fixture = base_fixture.MotifTests()
        fixture.setUp()
        try:
            self.assertEqual(
                [r["site_id"] for r in fixture.reader.motif_catalog(motif="D|X")["records"]],
                ["S6"],
            )
            self.assertEqual(
                fixture.reader.motif_catalog(motif="D|!E")[
                    "n_selected_distinct_physical_sites"
                ], 0,
            )
            self.assertEqual(
                [r["site_id"] for r in fixture.reader.motif_catalog(motif="D|!D")["records"]],
                ["S6"],
            )
            self.assertEqual(
                fixture.reader.motif_catalog(motif="D|*")["filters"]["motif"],
                "D|X",
            )
        finally:
            fixture.tearDown()

    def test_svg_viewbox_contains_axis_position_labels_and_footer(self):
        records = [
            {"position": "P1", "residue": "F", "site_count": 1},
            {"position": "P1'", "residue": "S", "site_count": 1},
        ]
        markup = frequency_logo_svg(records, 1)
        root = ElementTree.fromstring(markup)
        self.assertEqual(root.attrib["viewBox"], "0 0 1010 380")
        self.assertEqual(root.attrib["preserveAspectRatio"], "xMidYMid meet")
        self.assertIn("cleavage bond", markup)
        self.assertIn("P1′", markup)
        self.assertIn("P1", markup)
        self.assertIn("n = 1", markup)
        self.assertIn("font-weight=\"800\"", markup)
        self.assertIn(">0<", markup)

    def test_real_sqlite_preflight_logic_on_fixture(self):
        fixture = base_fixture.MotifTests()
        fixture.setUp()
        try:
            capture = io.StringIO()
            argv = [
                "stage35_1_preflight.py", "--db", str(fixture.db),
                "--sha256", fixture.digest, "--revision", "fixture",
            ]
            with patch.object(sys, "argv", argv), redirect_stdout(capture):
                ux_preflight_main()
            self.assertIn("STAGE 3.5.1 READ-ONLY UX PREFLIGHT: PASS",
                          capture.getvalue())
        finally:
            fixture.tearDown()


if __name__ == "__main__":
    unittest.main()
