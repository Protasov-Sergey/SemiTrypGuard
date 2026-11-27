"""Stage 3.8 exact joint-motif tests and read-only UI/export contracts."""

import ast
import io
import json
import math
from pathlib import Path
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from xml.etree import ElementTree
import zipfile

from native_reader import sha256
from stage37_reader import ProtocolSettings
from stage38_presentation import (
    pair_difference_svg, profile_logo_svg, ranked_pairs,
)
from stage38_preflight import main as preflight, validate_motif_exploration
from stage38_viewmodel import MotifExplorerViewModel
import test_stage36_opportunity


class MotifExplorerTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_stage36_opportunity.OpportunityTests()
        self.fixture.setUp()
        self.db = self.fixture.db
        self.digest = self.fixture.digest
        self.model = MotifExplorerViewModel(self.db, self.digest, "test_rev")
        self.catalog = self.model.motif_catalog(event_class="semi_N")

    def tearDown(self):
        self.fixture.tearDown()

    def explore(self, query=None, **settings):
        return self.model.explore_motifs(
            self.catalog, ProtocolSettings(**settings), query,
        )

    def test_pair_grid_conserves_exact_observed_and_weighted_reference(self):
        e = self.explore()
        validate_motif_exploration(e)
        self.assertEqual(e["n_full_window_sites_before_eligibility"], 3)
        self.assertEqual(e["n_eligible_observed_sites"], 2)
        self.assertEqual(e["n_excluded_observed_sites"], 1)
        self.assertEqual(e["n_reference_bonds"], 4)
        self.assertEqual(len(e["pair_rows"]), 400)
        lookup = {r["motif"]: r for r in e["pair_rows"]}
        # Independent hand oracle: P1 has two opportunities A|C,C|C
        # with weight 0.5 each; P2 has two G|G with weight 0.5 each.
        self.assertEqual(lookup["A|C"]["observed_sites"], 1)
        self.assertAlmostEqual(lookup["A|C"]["expected_sites_exact"], .5)
        self.assertEqual(lookup["C|C"]["observed_sites"], 0)
        self.assertAlmostEqual(lookup["C|C"]["expected_sites_exact"], .5)
        self.assertEqual(lookup["G|G"]["observed_sites"], 1)
        self.assertAlmostEqual(lookup["G|G"]["expected_sites_exact"], 1)
        self.assertAlmostEqual(lookup["A|C"]["difference_percentage_points"], 25)

    def test_expected_marginals_equal_frozen_protocol_reference(self):
        e = self.explore()
        validate_motif_exploration(e)
        for pos, side in (("P1", "P1"), ("P1'", "P1_prime")):
            for aa in "ACDEFGHIKLMNPQRSTVWY":
                p = next(r for r in e["position_rows"]
                         if r["position"] == pos and r["residue"] == aa)
                pair = [r for r in e["pair_rows"] if r[side] == aa]
                self.assertEqual(sum(x["observed_sites"] for x in pair),
                                 p["observed_sites"])
                self.assertTrue(math.isclose(
                    sum(x["expected_sites_exact"] for x in pair),
                    p["expected_sites_exact"], abs_tol=1e-9,
                ))

    def test_arbitrary_motif_selection_does_not_change_baseline(self):
        baseline = self.explore()
        selected = self.explore("A|C")
        validate_motif_exploration(selected)
        self.assertEqual(selected["n_query_observed_sites"], 1)
        self.assertAlmostEqual(selected["expected_query_sites_exact"], .5)
        self.assertEqual([s["site_id"] for s in selected["matching_sites"]], ["S1"])
        self.assertEqual(selected["n_eligible_observed_sites"],
                         baseline["n_eligible_observed_sites"])
        self.assertEqual(selected["pair_rows"], baseline["pair_rows"])
        self.assertEqual(selected["n_reference_bonds"], baseline["n_reference_bonds"])
        # This is NOT self-conditioned A|C vs A|C = 100% / 100%.
        self.assertAlmostEqual(selected["observed_query_fraction"], .5)
        self.assertAlmostEqual(selected["expected_query_fraction"], .25)

    def test_wildcards_and_explicit_exclusion_partition_observed_and_reference(self):
        broad = self.explore("A|X")
        exact = self.explore("A|C")
        other = self.explore("A|!C")
        self.assertEqual(broad["n_query_observed_sites"],
                         exact["n_query_observed_sites"] + other["n_query_observed_sites"])
        self.assertAlmostEqual(
            broad["expected_query_sites_exact"],
            exact["expected_query_sites_exact"] + other["expected_query_sites_exact"],
        )
        self.assertEqual(self.explore("A|*")["inspected_motif"], "A|X")
        self.assertEqual(self.explore("|C")["n_eligible_observed_sites"], 2)

    def test_motif_profile_uses_actual_joint_window_not_pair_independence(self):
        selected = self.explore("A|C")
        obs = {(r["position"], r["residue"]): r for r in selected["observed_profile"]}
        ref = {(r["position"], r["residue"]): r for r in selected["reference_profile"]}
        self.assertEqual(obs[("P1", "A")]["fraction"], 1)
        self.assertEqual(obs[("P1'", "C")]["fraction"], 1)
        self.assertAlmostEqual(ref[("P1", "A")]["fraction"], 1)
        self.assertAlmostEqual(ref[("P1'", "C")]["fraction"], 1)
        self.assertEqual(sum(r["site_count"] for r in selected["observed_profile"]
                             if r["position"] == "P4"), 1)
        self.assertAlmostEqual(sum(r["expected_sites_exact"]
                                   for r in selected["reference_profile"]
                                   if r["position"] == "P4"), .5)

    def test_background_can_exist_without_observed_pattern(self):
        e = self.explore("C|C")
        self.assertEqual(e["n_query_observed_sites"], 0)
        self.assertAlmostEqual(e["expected_query_sites_exact"], .5)
        self.assertIsNone(profile_logo_svg(e["observed_profile"], 0, "Observed", observed=True))
        self.assertIsNotNone(profile_logo_svg(
            e["reference_profile"], .5, "Reference", observed=False,
        ))
        validate_motif_exploration(e)

    def test_empty_query_safely_has_undefined_ratio(self):
        e = self.explore("W|W")
        self.assertEqual(e["n_query_observed_sites"], 0)
        self.assertEqual(e["expected_query_sites_exact"], 0)
        self.assertIsNone(e["query_observed_to_expected_ratio"])
        self.assertIsNone(profile_logo_svg(e["reference_profile"], 0, "Reference",
                                           observed=False))
        self.assertEqual(e["n_eligible_observed_sites"], 2)
        validate_motif_exploration(e)

    def test_semi_c_empty_fixture_is_not_misreported(self):
        catalog = self.model.motif_catalog(event_class="semi_C")
        e = self.model.explore_motifs(catalog)
        self.assertEqual(e["n_eligible_observed_sites"], 0)
        self.assertEqual(len(e["pair_rows"]), 400)
        self.assertIsNone(pair_difference_svg(e))
        validate_motif_exploration(e)

    def test_motif_conditioning_of_baseline_is_explicitly_rejected(self):
        catalog = self.model.motif_catalog(event_class="semi_N", motif="A|C")
        with self.assertRaisesRegex(ValueError, "unrestricted"):
            self.model.explore_motifs(catalog, ProtocolSettings(), "A|C")

    def test_cached_unrestricted_baseline_reuse_is_exact_and_validated(self):
        baseline = self.model.protocol_comparison(self.catalog, ProtocolSettings())
        from_cache = self.model.explore_motifs(
            self.catalog, ProtocolSettings(), "A|C", baseline,
        )
        self.assertEqual(from_cache, self.explore("A|C"))
        with self.assertRaisesRegex(ValueError, "Cached baseline"):
            self.model.explore_motifs(
                self.catalog, ProtocolSettings(max_length=20), "A|C", baseline,
            )

    def test_injection_and_invalid_inputs_never_reach_sql_predicates(self):
        for query in ("A|C' OR 1=1", "A", "../unsafe", "A||C", "=1|A"):
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.explore(query)
        with self.assertRaises(ValueError):
            self.model.explore_motifs(self.catalog, "not settings")

    def test_svg_assets_parse_and_scale_without_clipping(self):
        e = self.explore("A|C")
        for svg in (
            pair_difference_svg(e),
            profile_logo_svg(e["observed_profile"], e["n_query_observed_sites"],
                             "Observed", observed=True),
            profile_logo_svg(e["reference_profile"], e["expected_query_sites_exact"],
                             "Reference", observed=False),
        ):
            root = ElementTree.fromstring(svg)
            self.assertIn("viewBox", root.attrib)
            self.assertIn("svg", root.tag)
        self.assertIn("P1′", pair_difference_svg(e))
        self.assertIn("P4′", profile_logo_svg(
            e["observed_profile"], e["n_query_observed_sites"],
            "Observed", observed=True,
        ))

    def test_pair_ranking_is_descriptive_and_count_floor_only_display(self):
        e = self.explore()
        ranked = ranked_pairs(e["pair_rows"], minimum_observed=1)
        self.assertEqual(ranked[0]["Motif"], "A|C")
        self.assertTrue(all(r["Observed sites"] >= 1 for r in ranked))
        self.assertEqual(len(e["pair_rows"]), 400)
        self.assertFalse(any("p_value" in r or "q_value" in r for r in e["pair_rows"]))

    def test_export_includes_full_provenance_and_csv_formula_safety(self):
        e = self.explore("A|C")
        e["matching_sites"][0]["description"] = "=SUM(1,2)"
        out = self.model.export_explorer_zip(e)
        with zipfile.ZipFile(io.BytesIO(out)) as z:
            self.assertEqual(len(z.namelist()), 17)
            m = json.loads(z.read("stg_stage38_motif_explorer_manifest.json"))
            self.assertEqual(m["source_sqlite_sha256"], self.digest)
            self.assertEqual(m["inspected_motif"], "A|C")
            self.assertIsNone(m["filters_for_baseline"]["motif"])
            self.assertFalse(m["ms_observability_calibrated"])
            self.assertIn("'=SUM(1,2)", z.read(
                "stg_stage38_motif_explorer_matching_sites.csv",
            ).decode("utf-8-sig"))
            raw = json.loads(z.read("stg_stage38_motif_explorer_matching_sites.json"))
            self.assertEqual(raw["records"][0]["description"], "=SUM(1,2)")
            pairs = json.loads(z.read("stg_stage38_motif_explorer_pair_comparison.json"))
            self.assertEqual(len(pairs["records"]), 400)
        for stem in ("../unsafe", "a/b", ""):
            with self.assertRaises(ValueError):
                self.model.export_explorer_zip(e, stem=stem)

    def test_readonly_source_sha_stable_across_queries_and_exports(self):
        for query in (None, "A|C", "A|X", "A|!C", "C|C"):
            e = self.explore(query)
            self.model.export_explorer_zip(e)
        self.assertEqual(sha256(self.db), self.digest)

    def test_preflight_runs_on_full_schema_fixture_and_does_not_mutate(self):
        import test_stage35_motif
        f = test_stage35_motif.MotifTests()
        f.setUp()
        try:
            buf = io.StringIO()
            with patch.object(sys, "argv", [
                "stage38_preflight.py", "--db", str(f.db),
                "--sha256", f.digest, "--revision", "fixture",
            ]), redirect_stdout(buf):
                preflight()
            self.assertIn("STAGE 3.8 READ-ONLY MOTIF EXPLORER PREFLIGHT: PASS",
                          buf.getvalue())
            self.assertEqual(sha256(f.db), f.digest)
        finally:
            f.tearDown()

    def test_ui_is_isolated_stateful_and_uncircular(self):
        src = Path(__file__).with_name("studio_app_stage38.py").read_text()
        tree = ast.parse(src)
        self.assertIn('"Motif explorer"', src)
        self.assertIn('key="stage36_2_active_section"', src)
        self.assertIn('"stage38_reference_signature"', src)
        self.assertIn('"stage38_committed_query"', src)
        self.assertIn('svg_for_streamlit(pair_svg)', src)
        self.assertIn('protein_query, None, hide_decoys', src)
        self.assertFalse(any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name)
            and n.func.value.id == "st" and n.func.attr == "tabs"
            for n in ast.walk(tree)
        ))


if __name__ == "__main__":
    unittest.main()
