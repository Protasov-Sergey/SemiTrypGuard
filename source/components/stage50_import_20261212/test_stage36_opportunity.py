"""Stage 3.6 exact protein matched expectations and scientific safeguards."""

import io
import json
import math
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree
import zipfile

from native_reader import sha256
from stage35_reader import POSITIONS
from stage36_presentation import composition_heatmap_svg, top_composition_shifts
from stage36_preflight import main as preflight_main, validate_comparison
from stage36_reader import (
    CleavageOpportunityReader, motif_position_restrictions,
)
from stage36_viewmodel import CleavageBackgroundViewModel


class OpportunityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "fixture.sqlite"
        with sqlite3.connect(self.db) as con:
            con.executescript("""
                CREATE TABLE site (
                    site_id TEXT PRIMARY KEY, protein_id TEXT,
                    reference_source_id TEXT, bond0 INTEGER
                );
                CREATE TABLE event (
                    event_id TEXT PRIMARY KEY, site_id TEXT, end_class TEXT
                );
                CREATE TABLE evidence (
                    event_id TEXT, mapping_id TEXT, psm_id TEXT,
                    attribution_ordinal INTEGER, evidence_status TEXT,
                    reason_code TEXT
                );
                CREATE TABLE mapping (
                    mapping_id TEXT PRIMARY KEY, peptidoform_id TEXT,
                    protein_id TEXT, reference_source_id TEXT,
                    start1 INTEGER, end1 INTEGER, left_tryptic INTEGER,
                    right_tryptic INTEGER, rule_id TEXT
                );
                CREATE TABLE lineage (
                    lineage_id TEXT PRIMARY KEY, psm_id TEXT,
                    attribution_ordinal INTEGER, mapping_id TEXT,
                    site_id TEXT, event_id TEXT, status TEXT, reason_code TEXT
                );
                CREATE TABLE peptidoform (
                    peptidoform_id TEXT PRIMARY KEY, sequence TEXT,
                    proforma TEXT, proforma_status TEXT
                );
                CREATE TABLE psm (
                    psm_id TEXT PRIMARY KEY, run_id TEXT,
                    source_locator TEXT, charge INTEGER
                );
                CREATE TABLE protein (
                    protein_id TEXT PRIMARY KEY, source_id TEXT,
                    accession TEXT, description TEXT, sequence TEXT,
                    is_decoy INTEGER
                );
                CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
                INSERT INTO meta VALUES
                    ('summary','{"analysis_revision":"test_rev"}');
                INSERT INTO protein VALUES
                    ('P1','F1','Protein_A','Protein A','AAAACCCCCCCC',0),
                    ('P2','F1','Protein_B','Protein B','GGGGGGGGGGGG',0),
                    ('P3','F1','DECOY_C','Decoy C','HHHHHHHHHHHH',1);
                INSERT INTO site VALUES
                    ('S1','P1','F1',4),
                    ('S2','P1','F1',8),
                    ('S3','P2','F1',4),
                    ('S4','P1','F2',5),
                    ('S5','P3','F1',4),
                    ('S6','P1','F1',2);
                INSERT INTO event VALUES
                    ('E1','S1','semi_N'),
                    ('E2','S2','semi_N'),
                    ('E3','S3','semi_N'),
                    ('E4','S1','semi_N'),
                    ('E5','S4','semi_N'),
                    ('E6','S5','semi_N'),
                    ('E7','S6','semi_N');
            """)
        self.digest = sha256(self.db)
        self.model = CleavageBackgroundViewModel(
            self.db, self.digest, "test_rev",
        )
        self.reader = CleavageOpportunityReader(
            self.db, self.digest, "test_rev",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def comparison(self, **kw):
        return self.model.opportunity_comparison(
            self.model.motif_catalog(**kw)
        )

    def test_exact_protein_weighting_instead_of_global_bond_pooling(self):
        result = self.comparison()
        self.assertEqual(result["n_observed_complete_sites"], 3)
        self.assertEqual(result["n_selected_source_scoped_proteins"], 2)
        self.assertEqual(result["n_all_internal_bond_opportunities"], 10)
        self.assertEqual(result["n_motif_constrained_opportunities"], 10)
        p1_a = next(r for r in result["comparison_rows"]
                    if r["position"] == "P1" and r["residue"] == "A")
        p1_c = next(r for r in result["comparison_rows"]
                    if r["position"] == "P1" and r["residue"] == "C")
        self.assertEqual(p1_a["observed_sites"], 1)
        self.assertAlmostEqual(p1_a["expected_sites_exact"], 0.4)
        self.assertAlmostEqual(p1_a["difference_percentage_points"], 20.0)
        self.assertAlmostEqual(p1_c["expected_sites_exact"], 1.6)
        self.assertAlmostEqual(p1_c["difference_percentage_points"], -20.0)
        self.assertEqual({r["protein_id"]: r["observed_complete_sites"]
                          for r in result["opportunity_proteins"]},
                         {"P1": 2, "P2": 1})
        self.assertEqual(result["n_observed_partial_or_terminal_excluded"], 1)
        validate_comparison(result)

    def test_motif_constraint_applies_to_background_and_observed(self):
        result = self.comparison(motif="A|X")
        self.assertEqual(result["n_observed_complete_sites"], 1)
        self.assertEqual(result["n_motif_constrained_opportunities"], 1)
        p1_a = next(r for r in result["comparison_rows"]
                    if r["position"] == "P1" and r["residue"] == "A")
        self.assertEqual(p1_a["motif_constraint"], "fixed:A")
        self.assertEqual(p1_a["expected_fraction"], 1.0)
        self.assertEqual(p1_a["observed_fraction"], 1.0)
        self.assertEqual(p1_a["log2_observed_to_expected"], 0.0)
        p1_excluded = self.comparison(motif="C|!A")
        self.assertEqual(p1_excluded["n_observed_complete_sites"], 1)
        self.assertEqual(p1_excluded["n_motif_constrained_opportunities"], 4)
        p1p_a = next(r for r in p1_excluded["comparison_rows"]
                     if r["position"] == "P1'" and r["residue"] == "A")
        self.assertEqual(p1p_a["motif_constraint"], "excluded:A")
        self.assertEqual(p1p_a["expected_sites_exact"], 0.0)
        self.assertEqual(p1p_a["ratio_status"], "both_zero")

    def test_sources_unknown_decoys_and_site_duplication(self):
        result = self.comparison()
        self.assertEqual(len(result["selected_full_sites"]), 3)
        self.assertEqual({x["site_id"] for x in result["selected_full_sites"]},
                         {"S1", "S2", "S3"})
        with_decoys = self.comparison(hide_decoys=False)
        self.assertEqual(with_decoys["n_observed_complete_sites"], 4)
        self.assertEqual(with_decoys["n_selected_source_scoped_proteins"], 3)
        self.assertNotIn("F2", {
            row["reference_source_id"] for row in with_decoys["selected_full_sites"]
        })

    def test_empty_matching_pattern_and_unavailable_windows(self):
        result = self.comparison(motif="W|W")
        self.assertEqual(result["n_observed_complete_sites"], 0)
        self.assertEqual(result["comparison_rows"][0]["ratio_status"], "empty")
        self.assertIsNone(composition_heatmap_svg(result))
        partial = self.comparison(motif="A|A")
        self.assertEqual(partial["n_observed_complete_sites"], 0)

    def test_ratios_not_silently_smoothed(self):
        result = self.comparison()
        row = next(r for r in result["comparison_rows"]
                   if r["position"] == "P1" and r["residue"] == "W")
        self.assertIsNone(row["observed_to_expected_ratio"])
        self.assertIsNone(row["log2_observed_to_expected"])
        self.assertEqual(row["ratio_status"], "both_zero")
        self.assertFalse(any("p_value" in r for r in result["comparison_rows"]))
        self.assertTrue(all(r["denominator_observed_complete_sites"] == 3
                            for r in result["comparison_rows"]))

    def test_tampered_sequence_and_guard_are_rejected(self):
        catalog = self.model.motif_catalog()
        next(row for row in catalog["records"] if row["window_status"] == "full_window")[
            "left_flank"
        ] = "ZZZZ"
        with self.assertRaisesRegex(ValueError, "disagrees"):
            self.model.opportunity_comparison(catalog)
        with patch("stage36_reader.MAX_OPPORTUNITY_BONDS", 2):
            with self.assertRaisesRegex(ValueError, "narrow"):
                self.comparison()

    def test_svg_and_legend_and_no_made_up_significance(self):
        result = self.comparison()
        svg = composition_heatmap_svg(result)
        self.assertIsNotNone(svg)
        root = ElementTree.fromstring(svg)
        self.assertIn("viewBox", root.attrib)
        self.assertIn("P1′".encode(), svg)
        self.assertIn(b"percentage points", svg)
        self.assertIn(b"not a significance test", svg)
        changes = top_composition_shifts(result["comparison_rows"])
        self.assertEqual(abs(changes[0]["Difference (pp)"]), 20.0)
        self.assertEqual(len(motif_position_restrictions("RQ|!Q")), 8)
        self.assertEqual(motif_position_restrictions("RQ|!Q")[4], "excluded:Q")

    def test_export_manifest_csv_safety_and_byte_integrity(self):
        result = self.comparison()
        result["selected_full_sites"][0]["description"] = "=1+1"
        payload = self.model.export_opportunity_zip(result)
        with zipfile.ZipFile(io.BytesIO(payload)) as z:
            self.assertEqual(len(z.namelist()), 7)
            meta = json.loads(z.read("stg_stage36_opportunity_manifest.json"))
            self.assertEqual(meta["source_sqlite_sha256"], self.digest)
            self.assertFalse(meta["experimental_null_validated"])
            self.assertEqual(meta["scientific_revision"], "test_rev")
            self.assertIn("'=1+1", z.read(
                "stg_stage36_opportunity_complete_sites.csv").decode("utf-8-sig"))
            rows = json.loads(z.read(
                "stg_stage36_opportunity_complete_sites.json"))
            self.assertEqual(rows["records"][0]["description"], "=1+1")
        self.assertEqual(sha256(self.db), self.digest)
        with self.assertRaises(ValueError):
            self.model.export_opportunity_zip(result, stem="../bad")

    def test_stage36_preflight_with_complete_fixture(self):
        # Preflight also checks the native study overview. It needs the same
        # complete schema as the upstream Stage 3.5 preflight tests.
        import test_stage35_motif

        original = test_stage35_motif.MotifTests()
        original.setUp()
        try:
            capture = io.StringIO()
            args = ["stage36_preflight.py", "--db", str(original.db),
                    "--sha256", original.digest, "--revision", "fixture"]
            with patch.object(sys, "argv", args), redirect_stdout(capture):
                preflight_main()
            self.assertIn("STAGE 3.6 READ-ONLY OPPORTUNITY PREFLIGHT: PASS",
                          capture.getvalue())
            self.assertEqual(sha256(original.db), original.digest)
        finally:
            original.tearDown()


if __name__ == "__main__":
    unittest.main()
