"""Stage 3.7 sequence eligibility invariants, not statistical validation."""

import io
import json
import math
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree
import zipfile

from native_reader import sha256
from stage35_reader import POSITIONS
from stage37_reader import (
    CleavageProtocolReader, ProtocolSettings, nearest_tryptic_stratum,
    theoretical_partner, tryptic_bonds,
)
from stage37_viewmodel import CleavageProtocolViewModel
from stage37_presentation import protocol_heatmap_svg
from stage37_preflight import validate_protocol_comparison as validate_comparison
import test_stage36_opportunity


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_stage36_opportunity.OpportunityTests()
        self.fixture.setUp()
        self.db = self.fixture.db
        self.digest = self.fixture.digest
        self.model = CleavageProtocolViewModel(self.db, self.digest, "test_rev")

    def tearDown(self):
        self.fixture.tearDown()

    def calc(self, event_class="semi_N", settings=None, motif=None):
        return self.model.protocol_comparison(
            self.model.motif_catalog(event_class=event_class, motif=motif),
            settings,
        )

    def test_kr_cut_proline_block_and_relaxed_sensitivity(self):
        s = "AKPRAKQZ"
        self.assertEqual(tryptic_bonds(s), (4, 6))
        self.assertEqual(tryptic_bonds(s, allow_preproline=True), (2, 4, 6))
        self.assertEqual(nearest_tryptic_stratum(5, (4, 6)), "1")
        self.assertEqual(nearest_tryptic_stratum(11, (4, 6)), "4+")
        self.assertEqual(nearest_tryptic_stratum(5, ()), "no_kr_cut")

    def test_parameter_validation_strict(self):
        for args in ({"min_length": 0}, {"min_length": 12, "max_length": 7},
                     {"max_length": 100}, {"max_missed_cleavages": 6},
                     {"min_length": True}, {"allow_preproline": "yes"}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                ProtocolSettings(**args)

    def test_candidate_length_missed_limits_and_two_orientations(self):
        s = "AAAAKAAAKAAAKAAAA"
        cuts = tryptic_bonds(s)
        self.assertEqual(cuts, (5, 9, 13))
        a = theoretical_partner(s, 4, cuts, ProtocolSettings(
            min_length=7, max_length=10, max_missed_cleavages=2), "semi_N")
        self.assertTrue(a["eligible"])
        self.assertEqual(a["shortest_feasible_length"], 9)
        self.assertEqual(a["minimum_missed_cleavages"], 2)
        b = theoretical_partner(s, 4, cuts, ProtocolSettings(
            min_length=7, max_length=10, max_missed_cleavages=1), "semi_N")
        self.assertEqual(b["reason"], "no_length_missed_partner")
        c = theoretical_partner(s, 13, cuts, ProtocolSettings(
            min_length=7, max_length=10, max_missed_cleavages=1,
            require_nontryptic_boundary=False), "semi_C")
        self.assertTrue(c["eligible"])
        self.assertEqual(c["shortest_feasible_length"], 8)

    def test_semi_n_and_c_identical_scoped_fixture_with_exclusions(self):
        n = self.calc()
        self.assertEqual(n["n_observed_complete_sites_before_eligibility"], 3)
        self.assertEqual(n["n_observed_complete_sites"], 2)
        self.assertEqual(n["n_observed_excluded_by_protocol"], 1)
        self.assertEqual(n["excluded_reasons"], {"no_length_missed_partner": 1})
        self.assertEqual(n["n_selected_source_scoped_proteins"], 2)
        self.assertEqual(n["n_motif_constrained_opportunities"], 4)
        self.assertEqual(n["n_effective_matched_opportunities"], 4)
        self.assertEqual({r["site_id"] for r in n["selected_full_sites"]}, {"S1", "S3"})
        self.assertEqual({r["site_id"] for r in n["excluded_full_sites"]}, {"S2"})
        validate_comparison(n)
        c = self.calc(event_class="semi_C")
        self.assertEqual(c["n_observed_complete_sites"], 0)  # no semi_C events in fixture
        self.assertEqual(c["n_motif_constrained_opportunities"], 0)
        validate_comparison(c)

    def test_semi_c_orientation_with_site_at_eight(self):
        with sqlite3.connect(self.db) as con:
            con.execute("INSERT INTO event VALUES ('E8','S2','semi_C')")
        self.digest = sha256(self.db)
        self.model = CleavageProtocolViewModel(self.db, self.digest, "test_rev")
        c = self.calc(event_class="semi_C")
        self.assertEqual(c["n_observed_complete_sites"], 1)
        self.assertEqual(c["n_motif_constrained_opportunities"], 2)
        self.assertEqual(c["selected_full_sites"][0]["shortest_feasible_length"], 8)
        validate_comparison(c)

    def test_pattern_conditioning_and_position_sums(self):
        n = self.calc(motif="A|X")
        self.assertEqual(n["n_observed_complete_sites"], 1)
        p1a = next(r for r in n["comparison_rows"] if (r["position"], r["residue"]) == ("P1", "A"))
        self.assertAlmostEqual(p1a["expected_fraction"], 1.0)
        self.assertAlmostEqual(p1a["observed_fraction"], 1.0)
        validate_comparison(n)
        x = self.calc(motif="A|!A")
        self.assertEqual(x["n_observed_complete_sites"], 1)
        validate_comparison(x)

    def test_tryptic_boundary_exclusion_and_matching_toggle(self):
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE protein SET sequence='AAAARCCCCCCC' WHERE protein_id='P1'")
        self.digest = sha256(self.db)
        self.model = CleavageProtocolViewModel(self.db, self.digest, "test_rev")
        # Site context is recomputed from source, no reuse of stale catalog.
        strict = self.calc()
        self.assertEqual(strict["n_observed_complete_sites"], 2)
        self.assertEqual(strict["n_proximity_strata"], 2)
        loose = self.calc(settings=ProtocolSettings(match_tryptic_proximity=False))
        self.assertEqual(loose["n_proximity_strata"], 2)  # two source-scoped proteins
        validate_comparison(strict)
        validate_comparison(loose)

    def test_motif_x_query_does_not_silently_duplicate_sites(self):
        all_n = self.calc()
        selected = self.calc(motif="A|X")
        self.assertLessEqual(selected["n_observed_complete_sites"], all_n["n_observed_complete_sites"])
        self.assertEqual(len({r["site_id"] for r in selected["selected_full_sites"]}),
                         selected["n_observed_complete_sites"])
        self.assertFalse(any("p_value" in r or "q_value" in r for r in selected["comparison_rows"]))

    def test_export_metadata_and_safe_csv(self):
        comp = self.calc()
        comp["selected_full_sites"][0]["description"] = "=SUM(1,2)"
        payload = self.model.export_protocol_zip(comp)
        with zipfile.ZipFile(io.BytesIO(payload)) as z:
            self.assertEqual(len(z.namelist()), 9)
            meta = json.loads(z.read("stg_stage37_protocol_manifest.json"))
            self.assertEqual(meta["source_sqlite_sha256"], self.digest)
            self.assertFalse(meta["experimental_null_validated"])
            self.assertFalse(meta["ms_observability_calibrated"])
            self.assertIn("'=SUM(1,2)", z.read("stg_stage37_protocol_eligible_sites.csv").decode("utf-8-sig"))
            rows = json.loads(z.read("stg_stage37_protocol_eligible_sites.json"))
            self.assertEqual(rows["records"][0]["description"], "=SUM(1,2)")
        with self.assertRaises(ValueError):
            self.model.export_protocol_zip(comp, stem="../unsafe")
        self.assertEqual(sha256(self.db), self.digest)

    def test_protocol_plot_svg_and_repeated_readonly(self):
        comp = self.calc()
        svg = protocol_heatmap_svg(comp)
        self.assertIsNotNone(svg)
        ElementTree.fromstring(svg)
        self.assertIn(b"sequence-eligible", svg)
        self.assertEqual(sha256(self.db), self.digest)

    def test_max_bond_guard(self):
        with patch("stage37_reader.MAX_OPPORTUNITY_BONDS", 1):
            with self.assertRaisesRegex(ValueError, "Too many"):
                self.calc()

    def test_undefined_class_prevents_misinterpretation(self):
        with self.assertRaisesRegex(ValueError, "semi_N or semi_C"):
            self.calc(event_class=None)


    def test_partner_oracle_exhaustive_short_sequences(self):
        # Independent brute-force oracle: no bisect usage, no shared algorithm.
        from itertools import product
        for letters in product("AKPR", repeat=6):
            seq = "AA" + "".join(letters) + "AAAA"  # length 12
            for preproline in (False, True):
                cuts = tuple(i for i in range(1, len(seq))
                    if seq[i-1] in "KR" and (preproline or seq[i] != "P"))
                for orientation in ("semi_N", "semi_C"):
                    for bond in range(4, len(seq) - 3):
                        params = ProtocolSettings(
                            min_length=4, max_length=9,
                            max_missed_cleavages=1,
                            allow_preproline=preproline,
                            require_nontryptic_boundary=False,
                        )
                        actual = theoretical_partner(seq, bond, cuts, params, orientation)
                        endpoints = (*cuts, len(seq)) if orientation == "semi_N" else (0, *cuts)
                        brute = []
                        for terminus in endpoints:
                            start, end = ((bond, terminus) if orientation == "semi_N"
                                          else (terminus, bond))
                            if not 4 <= bond <= len(seq) - 4:
                                continue
                            if not (4 <= end-start <= 9):
                                continue
                            internal = sum(start < cut < end for cut in cuts)
                            if internal <= 1:
                                brute.append((end-start, internal))
                        self.assertEqual(actual["eligible"], bool(brute))
                        if brute:
                            self.assertEqual(actual["n_feasible_tryptic_partners"], len(brute))
                            self.assertEqual(actual["shortest_feasible_length"], min(a for a, _ in brute))
                            self.assertEqual(actual["minimum_missed_cleavages"], min(b for _, b in brute))

    def test_protocol_preflight_with_full_schema_fixture(self):
        import test_stage35_motif
        from stage37_preflight import main as preflight
        import sys
        from contextlib import redirect_stdout
        f = test_stage35_motif.MotifTests()
        f.setUp()
        try:
            stream = io.StringIO()
            with patch.object(sys, "argv", [
                "stage37_preflight.py", "--db", str(f.db),
                "--sha256", f.digest, "--revision", "fixture",
            ]), redirect_stdout(stream):
                preflight()
            self.assertIn("STAGE 3.7 READ-ONLY PROTOCOL PREFLIGHT: PASS", stream.getvalue())
            self.assertEqual(sha256(f.db), f.digest)
        finally:
            f.tearDown()

    def test_new_ui_uses_stateful_navigation_and_keyed_controls(self):
        import ast
        source = Path(__file__).with_name("studio_app_stage37.py").read_text()
        ast.parse(source)
        self.assertIn('key="stage36_2_active_section"', source)
        self.assertIn('key="stage37_min_length"', source)
        self.assertIn('st.session_state["stage37_request"]', source)
        self.assertIn('svg_for_streamlit(graph)', source)
        tree = ast.parse(source)
        self.assertFalse(any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name)
            and n.func.value.id == "st" and n.func.attr == "tabs"
            for n in ast.walk(tree)
        ))


if __name__ == "__main__":
    unittest.main()
