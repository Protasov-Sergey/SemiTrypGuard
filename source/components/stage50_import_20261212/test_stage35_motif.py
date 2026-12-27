"""Stage 3.5 motif invariants, source context and export regression tests."""

from collections import Counter
import csv
import io
import json
import sqlite3
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
import zipfile

from native_reader import sha256
from stage35_reader import CleavageMotifReader, POSITIONS, motif_matches, parse_motif
from stage35_presentation import frequency_logo_svg, motif_site_table_rows
from stage35_preflight import main as preflight_main
from stage35_viewmodel import CleavageMotifViewModel
import test_biological_reader as fixture_module


class MotifTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture_module.BiologicalReaderTests()
        self.fixture.setUp()
        self.db = self.fixture.db
        with sqlite3.connect(self.db) as con:
            con.executescript("""
                INSERT INTO site VALUES ('S6','P1','F1',4);
                INSERT INTO event VALUES ('E5','S6','semi_N');
                INSERT INTO event VALUES ('E6','S6','semi_C');
                INSERT INTO event VALUES ('E7','S4','semi_N');
                INSERT INTO event VALUES ('E8','S5','semi_N');
            """)
        self.digest = sha256(self.db)
        self.reader = CleavageMotifReader(self.db, self.digest, "fixture")
        self.model = CleavageMotifViewModel(self.db, self.digest, "fixture")

    def tearDown(self):
        self.fixture.tearDown()

    def test_site_universe_deduplicates_cross_class_events(self):
        a = self.reader.motif_catalog(event_class="semi_N")
        self.assertEqual(a["n_candidate_sites_before_motif"], 4)
        self.assertEqual({r["site_id"] for r in a["records"]},
                         {"S1", "S4", "S5", "S6"})
        all_classes = self.reader.motif_catalog(event_class=None)
        self.assertEqual(all_classes["n_selected_distinct_physical_sites"], 5)
        self.assertEqual(len({r["site_id"] for r in all_classes["records"]}), 5)
        # Source matching and explicit decoy status, even across event classes.
        self.assertEqual(self.reader.motif_catalog(
            event_class=None, hide_decoys=False
        )["n_selected_distinct_physical_sites"], 6)

    def test_source_scoped_sequence_and_missing_context_preserved(self):
        catalog = self.reader.motif_catalog()
        rows = {r["site_id"]: r for r in catalog["records"]}
        self.assertEqual(rows["S6"]["window_P4_P4p"], "ABCD|EKFG")
        self.assertEqual(rows["S6"]["cleavage_pair"], "D|E")
        self.assertEqual(rows["S1"]["window_status"], "partial_window")
        self.assertEqual(rows["S4"]["context_status"], "reference_not_found")
        self.assertIsNone(rows["S4"]["window_P4_P4p"])
        self.assertEqual(rows["S5"]["context_status"], "bond_out_of_range")
        self.assertEqual(catalog["n_full_window_sites"], 1)
        self.assertEqual(catalog["n_partial_window_sites"], 1)

    def test_frequency_denominator_is_distinct_complete_sites(self):
        c = self.reader.motif_catalog()
        self.assertEqual(len(c["frequencies"]), 8)
        self.assertEqual(
            [(r["position"], r["residue"], r["site_count"], r["fraction"])
             for r in c["frequencies"]],
            [(pos, aa, 1, 1.0) for pos, aa in zip(POSITIONS, "ABCDEKFG")],
        )
        self.assertEqual(Counter(r["position"] for r in c["frequencies"]),
                         Counter(POSITIONS))

    def test_pattern_matches_anchored_and_wildcard_is_one_existing_residue(self):
        self.assertEqual(parse_motif(" rq|* "), "RQ|X")
        self.assertTrue(motif_matches("ACDE", 2, "C|D"))
        self.assertFalse(motif_matches("ACDE", 0, "*|A"))
        self.assertFalse(motif_matches("ACDE", 4, "E|*"))
        self.assertEqual([
            r["site_id"] for r in self.reader.motif_catalog(motif="D|E")["records"]
        ], ["S6"])
        self.assertEqual([
            r["site_id"] for r in self.reader.motif_catalog(motif="C|D")["records"]
        ], ["S1"])
        self.assertEqual({
            r["site_id"] for r in self.reader.motif_catalog(motif="*|*")["records"]
        }, {"S1", "S6"})

    def test_input_validation_and_literal_query(self):
        for bad in ("A", "Q|.*", "ABCDE|", "||", "|", "A|B|C", "Q|[A-Z]", "Q|*;DROP"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_motif(bad)
        with self.assertRaises(ValueError):
            self.reader.motif_catalog(hide_decoys="yes")
        with self.assertRaises(ValueError):
            self.reader.motif_catalog(protein_query=123)
        self.assertEqual(self.reader.motif_catalog(
            protein_query="%' OR 1=1 --"
        )["n_selected_distinct_physical_sites"], 0)
        self.assertEqual(self.reader.motif_catalog(
            protein_query="Example decoy"
        )["n_selected_distinct_physical_sites"], 0)
        self.assertEqual(self.reader.motif_catalog(
            protein_query="Example decoy", hide_decoys=False
        )["n_selected_distinct_physical_sites"], 1)

    def test_overlarge_catalog_is_rejected_without_silent_truncation(self):
        with patch("stage35_reader.MAX_SITE_ROWS", 2), self.assertRaisesRegex(
            ValueError, "narrow the protein/class filter"
        ):
            self.reader.motif_catalog()

    def test_terminal_boundary_not_fabricated_or_matched_by_wildcard(self):
        c = self.reader.motif_catalog(event_class="fully_tryptic")
        self.assertEqual(c["n_terminal_boundary_sites"], 1)
        self.assertEqual(c["records"][0]["cleavage_pair"], "G|∅")
        self.assertEqual(c["n_full_window_sites"], 0)
        self.assertEqual(self.reader.motif_catalog(
            event_class="fully_tryptic", motif="G|*"
        )["n_selected_distinct_physical_sites"], 0)

    def test_no_full_window_has_no_artificial_frequency(self):
        c = self.reader.motif_catalog(motif="C|D")
        self.assertEqual(c["n_selected_distinct_physical_sites"], 1)
        self.assertEqual(c["n_full_window_sites"], 0)
        self.assertEqual(c["frequencies"], [])
        self.assertIsNone(frequency_logo_svg([], 0))

    def test_svg_is_validated_not_html_injected(self):
        c = self.reader.motif_catalog(motif="D|E")
        svg = frequency_logo_svg(c["frequencies"], c["n_full_window_sites"])
        self.assertIn("<svg", svg)
        self.assertIn("P4", svg)
        self.assertIn("n = 1", svg)
        with self.assertRaises(ValueError):
            frequency_logo_svg([{
                "position": "P1", "residue": "<img>", "site_count": 1,
            }], 1)
        self.assertEqual(len(motif_site_table_rows(c["records"])), 1)
        self.assertEqual(motif_site_table_rows(c["records"])[0]["Reference"],
                         "Recorded target")
        full = self.reader.motif_catalog()
        unknown = next(r for r in motif_site_table_rows(full["records"])
                       if r["Context"] == "reference_not_found")
        self.assertEqual(unknown["Reference"], "Unknown status")

    def test_zip_contains_full_motif_universe_and_filters(self):
        c = self.model.motif_catalog(motif="D|E")
        payload = self.model.export_motif_zip(c)
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            self.assertEqual(len(archive.namelist()), 4)
            self.assertEqual(len([x for x in archive.namelist() if x.endswith(".csv")]), 2)
            sites = json.loads(archive.read("stg_stage35_motif_profile_sites.json"))
            counts = json.loads(archive.read("stg_stage35_motif_profile_frequencies.json"))
            self.assertEqual(sites["source_sqlite_sha256"], self.digest)
            self.assertEqual(sites["scientific_revision"], "fixture")
            self.assertEqual(sites["filters"]["motif"], "D|E")
            self.assertEqual(sites["records"], c["records"])
            self.assertEqual(counts["records"], c["frequencies"])
            csv_rows = list(csv.DictReader(io.StringIO(
                archive.read("stg_stage35_motif_profile_sites.csv").decode("utf-8-sig")
            )))
            self.assertEqual(csv_rows[0]["site_id"], "S6")

    def test_csv_formula_escape_and_filename_safety(self):
        c = self.model.motif_catalog(motif="D|E")
        c["records"][0]["description"] = "=2+2"
        with zipfile.ZipFile(io.BytesIO(self.model.export_motif_zip(c))) as arc:
            csv_text = arc.read("stg_stage35_motif_profile_sites.csv").decode("utf-8-sig")
            self.assertIn("'=2+2", csv_text)
            exported_json = json.loads(arc.read("stg_stage35_motif_profile_sites.json"))
            self.assertEqual(exported_json["records"][0]["description"], "=2+2")
        with self.assertRaises(ValueError):
            self.model.export_motif_zip(c, stem="../escape")

    def test_source_bytes_remain_identical(self):
        self.reader.motif_catalog(event_class=None)
        self.reader.motif_catalog(event_class="semi_C", motif="D|E")
        self.model.export_motif_zip(self.model.motif_catalog())
        self.assertEqual(sha256(self.db), self.digest)

    def test_preflight_uses_real_scoping_on_fixture(self):
        capture = io.StringIO()
        argv = [
            "stage35_preflight.py", "--db", str(self.db),
            "--sha256", self.digest, "--revision", "fixture",
        ]
        with patch.object(sys, "argv", argv), redirect_stdout(capture):
            preflight_main()
        self.assertIn("STAGE 3.5 READ-ONLY MOTIF PREFLIGHT: PASS", capture.getvalue())
        self.assertEqual(sha256(self.db), self.digest)


if __name__ == "__main__":
    unittest.main()
