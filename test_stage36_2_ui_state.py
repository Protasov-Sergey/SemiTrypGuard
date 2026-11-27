"""Stage 3.6.2 regression for reliable navigation and successive searches."""

import ast
import io
from pathlib import Path
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from stage36_2_state import (
    SECTIONS, background_request_is_current, profile_signature,
    remember_background_request, starting_motif_filters, submit_motif_profile,
)
from native_reader import sha256
from stage36_2_preflight import main as stage36_2_preflight_main
import test_stage35_motif as fixture_module


class StateTests(unittest.TestCase):
    def setUp(self):
        self.state = {
            "stage35_filters": starting_motif_filters(["semi_N", "semi_C"]),
            "stage36_2_active_section": "Cleavage motifs",
        }

    def submit(self, motif):
        return submit_motif_profile(
            self.state, event_class="semi_N", motif=motif,
            protein_query="", hide_decoys=True,
        )

    def test_consecutive_submissions_apply_the_new_value_each_time(self):
        self.assertEqual(self.submit(" f|x ")["motif"], "F|X")
        self.assertEqual(self.submit("f|s")["motif"], "F|S")
        self.assertEqual(self.submit("f|")["motif"], "F|")
        self.assertEqual(self.state["stage35_filters"]["motif"], "F|")
        self.assertEqual(self.state["stage35_page"], 1)

    def test_malformed_input_cannot_revert_to_older_valid_profile(self):
        self.submit("F|X")
        original = dict(self.state["stage35_filters"])
        with self.assertRaisesRegex(ValueError, "Include one cleavage bond"):
            self.submit("FS")
        self.assertEqual(self.state["stage35_filters"], original)
        self.assertEqual(self.submit("F|S")["motif"], "F|S")

    def test_background_result_survives_navigation_and_excludes_stale_filters(self):
        self.submit("F|X")
        remember_background_request(self.state, self.state["stage35_filters"])
        self.state["stage36_2_active_section"] = "Explore cleavage sites"
        self.assertTrue(background_request_is_current(
            self.state, self.state["stage35_filters"],
        ))
        self.state["stage36_2_active_section"] = "Background comparison"
        self.assertTrue(background_request_is_current(
            self.state, self.state["stage35_filters"],
        ))
        self.submit("F|S")
        self.assertFalse(background_request_is_current(
            self.state, self.state["stage35_filters"],
        ))
        remember_background_request(self.state, self.state["stage35_filters"])
        self.assertTrue(background_request_is_current(
            self.state, self.state["stage35_filters"],
        ))

    def test_profile_signature_is_canonical_and_complete(self):
        result = self.submit("F|*")
        self.assertEqual(result["motif"], "F|X")
        self.assertEqual(profile_signature(result),
                         ("semi_N", None, "F|X", True))
        self.assertEqual(len(SECTIONS), len(set(SECTIONS)))

    def test_invalid_types_do_not_mutate_session(self):
        original = dict(self.state["stage35_filters"])
        for bad in (123, "F|X|S"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.submit(bad)
            self.assertEqual(self.state["stage35_filters"], original)

    def test_new_entrypoint_has_no_untracked_tabs_or_dynamic_form_defaults(self):
        source = Path(__file__).with_name("studio_app_stage36_2.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(source)
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
        self.assertFalse(any(
            isinstance(c.func, ast.Attribute) and c.func.attr == "tabs"
            for c in calls
        ))
        self.assertTrue(any(
            isinstance(c.func, ast.Attribute) and c.func.attr == "radio"
            and any(k.arg == "key"
                    and isinstance(k.value, ast.Constant)
                    and k.value.value == "stage36_2_active_section"
                    for k in c.keywords)
            for c in calls
        ))
        # There must be no changing `value=current["motif"]` passed to the
        # widget: that made its anonymous identity drift on each successful
        # profile submission in Stage 3.6.1.
        self.assertNotIn('value=current.get("motif")', source)
        self.assertIn('key="stage36_2_form_motif"', source)
        self.assertIn('key="stage36_2_form_protein"', source)
        self.assertIn('key="stage36_2_form_class"', source)

    def test_real_sqlite_style_preflight_on_fixture(self):
        fixture = fixture_module.MotifTests()
        fixture.setUp()
        try:
            capture = io.StringIO()
            argv = ["stage36_2_preflight.py", "--db", str(fixture.db),
                    "--sha256", fixture.digest, "--revision", "fixture"]
            with patch.object(sys, "argv", argv), redirect_stdout(capture):
                stage36_2_preflight_main()
            self.assertIn("STAGE 3.6.2 READ-ONLY UI STATE PREFLIGHT: PASS",
                          capture.getvalue())
            self.assertEqual(sha256(fixture.db), fixture.digest)
        finally:
            fixture.tearDown()


if __name__ == "__main__":
    unittest.main()
