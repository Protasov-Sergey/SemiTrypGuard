"""Stage 3.4 tests: UI-facing scoping, provenance, and untouched source."""

import io
import json
import sqlite3
import sys
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest.mock import patch

from native_reader import sha256
from stage34_reader import CleavageExplorerReader
from stage34_viewmodel import CleavageExplorerViewModel
from stage34_presentation import protein_track_html, label_for_class
from stage34_preflight import main as stage34_preflight_main
import test_biological_reader as fixture_module


class ExplorerTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture_module.BiologicalReaderTests()
        self.fixture.setUp()
        self.db = self.fixture.db
        self.digest = self.fixture.digest
        self.reader = CleavageExplorerReader(self.db, self.digest, "fixture")
        self.model = CleavageExplorerViewModel(self.db, self.digest, "fixture")

    def tearDown(self):
        self.fixture.tearDown()

    def test_default_hides_only_explicit_decoys(self):
        rows = self.reader.explorer_sites()
        self.assertEqual({r["site_id"] for r in rows},
                         {"S1", "S2", "S4", "S5"})
        self.assertEqual(self.reader.count_explorer_sites(), len(rows))
        self.assertEqual(self.reader.count_explorer_sites(hide_decoys=False), 5)
        self.assertEqual(
            {r["site_id"] for r in self.reader.explorer_sites(hide_decoys=False)},
            {"S1", "S2", "S3", "S4", "S5"},
        )

    def test_selected_class_counts_do_not_multiply_shared_psms(self):
        n = self.reader.explorer_sites(event_class="semi_N")
        self.assertEqual([r["site_id"] for r in n], ["S1"])
        self.assertEqual(n[0]["n_events"], 1)
        self.assertEqual(n[0]["n_evidence_records"], 2)
        self.assertEqual(n[0]["n_distinct_psm_ids"], 1)
        self.assertEqual(n[0]["total_events"], 2)
        self.assertEqual(n[0]["total_evidence_records"], 3)
        self.assertEqual(n[0]["end_classes"], ["semi_C", "semi_N"])
        c = self.reader.explorer_sites(event_class="semi_C")
        self.assertEqual(c[0]["n_evidence_records"], 1)
        all_classes = self.reader.explorer_sites(protein_query="P12345")
        self.assertEqual(all_classes[0]["n_distinct_psm_ids"], 2)

    def test_search_by_gene_description_is_literal(self):
        self.assertEqual(
            self.reader.count_explorer_sites(protein_query="example target"), 3
        )
        self.assertEqual(
            self.reader.count_explorer_sites(protein_query="%' OR 1=1 --"), 0
        )
        self.assertEqual(self.reader.explorer_sites(protein_query="%"), [])
        self.assertEqual(self.reader.explorer_sites(event_class="absent"), [])

    def test_peptide_must_belong_to_selected_class(self):
        # A diagnostic peptide appears only in the semi-C evidence, although
        # the physical site also has a semi-N event.
        with sqlite3.connect(self.db) as con:
            con.execute("INSERT INTO peptidoform VALUES ('PF4','ZZZAAA','ZZZAAA','exact')")
            con.execute("INSERT INTO mapping VALUES "
                        "('M4','PF4','P1','F1',4,8,0,1,'R1')")
            con.execute("INSERT INTO evidence VALUES "
                        "('E2','M4','PSM2',1,'recorded',NULL)")
        modified = CleavageExplorerReader(self.db, sha256(self.db), "fixture")
        self.assertEqual(modified.explorer_sites(
            peptide_fragment="ZZZ", event_class="semi_N"
        ), [])
        self.assertEqual([row["site_id"] for row in modified.explorer_sites(
            peptide_fragment="ZZZ", event_class="semi_C"
        )], ["S1"])

    def test_count_and_page_match_at_site_level(self):
        filters = {"hide_decoys": False}
        count = self.reader.count_explorer_sites(**filters)
        pages = []
        for offset in range(0, count, 2):
            pages.extend(self.reader.explorer_sites(limit=2, offset=offset,
                                                    **filters))
        self.assertEqual(count, len(pages))
        self.assertEqual(len({r["site_id"] for r in pages}), count)

    def test_event_pagination_filters_before_limit(self):
        self.assertEqual(self.reader.count_events_for_site("S1"), 2)
        self.assertEqual(self.reader.count_events_for_site("S1", "semi_N"), 1)
        self.assertEqual(self.reader.count_events_for_site("S1", "semi_C"), 1)
        c = self.reader.events_for_site("S1", "semi_C", limit=1)
        self.assertEqual([e["event_id"] for e in c], ["E2"])
        self.assertEqual(self.reader.events_for_site("S1", "semi_C", offset=1), [])
        self.assertEqual(self.reader.events_for_site("S1", "semi_N")[0]
                         ["n_distinct_psm_ids"], 1)

    def test_source_scoped_protein_track_and_bounded_result(self):
        track = self.reader.protein_track("S1")
        self.assertEqual({r["site_id"] for r in track["sites"]},
                         {"S1", "S2", "S5"})
        self.assertFalse(track["truncated"])
        self.assertNotIn("S4", {r["site_id"] for r in track["sites"]})
        two = self.reader.protein_track("S1", limit=2)
        self.assertEqual(len(two["sites"]), 2)
        self.assertTrue(two["truncated"])
        self.assertEqual(self.reader.protein_track("missing")["sites"], [])

    def test_visual_coordinates_and_html_escape(self):
        track = self.reader.protein_track("S1")["sites"]
        html = protein_track_html(track, 8, "S1", 3)
        self.assertIn("left:37.500000%", html)
        self.assertIn("selected site", html)
        # The out-of-range S5 (bond0=100) is not drawn at a false position.
        self.assertNotIn("1250.000000%", html)
        hostile = [{"site_id": "S1", "bond0": 3,
                    "end_classes": ['<img src=x onerror=alert(1)>']}]
        markup = protein_track_html(hostile, 8, "S1")
        self.assertIn("&lt;img", markup)
        self.assertNotIn("<img", markup)
        self.assertIsNone(protein_track_html(track, None, "S1"))
        self.assertEqual(label_for_class("semi_N"), "Semi-tryptic N terminus")

    def test_filtered_zip_has_both_files_and_view_provenance(self):
        rows = self.model.explorer_sites(event_class="semi_N")
        payload = self.model.export_filtered_page_zip(
            "stage34_sites", rows, "stage34_sites_p1",
            {"event_class": "semi_N", "page": 1,
             "hide_decoys": True, "total_matching_sites": 1},
        )
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            self.assertEqual(sorted(archive.namelist()),
                             ["stage34_sites_p1.csv", "stage34_sites_p1.json"])
            self.assertIn("S1", archive.read("stage34_sites_p1.csv").decode("utf-8-sig"))
            report = json.loads(archive.read("stage34_sites_p1.json"))
            self.assertEqual(report["source_sqlite_sha256"], self.digest)
            self.assertEqual(report["view_filters"]["event_class"], "semi_N")
            self.assertEqual(report["records"], rows)
            self.assertEqual(report["export_scope"], "displayed_page_only")
        self.assertEqual(sha256(self.db), self.digest)

    def test_invalid_query_types_and_export_names_rejected(self):
        for kwargs in ({"hide_decoys": 1}, {"event_class": 1},
                       {"bond0": -2}, {"peptide_fragment": "AA"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.reader.explorer_sites(**kwargs)
        with self.assertRaises(ValueError):
            self.reader.protein_track("S1", limit=1001)
        with self.assertRaises(ValueError):
            self.model.export_filtered_page_zip("x", [], "../bad", {})

    def test_readonly_queries_leave_sqlite_bytes_unchanged(self):
        self.reader.explorer_sites(event_class="semi_N")
        self.reader.count_explorer_sites(event_class="semi_N")
        self.reader.protein_track("S1")
        self.model.site_context("S1")
        self.assertEqual(sha256(self.db), self.digest)

    def test_preflight_reports_readonly_pass_on_fixture(self):
        args = [
            "stage34_preflight.py", "--db", str(self.db),
            "--sha256", self.digest, "--revision", "fixture",
        ]
        capture = io.StringIO()
        with patch.object(sys, "argv", args), redirect_stdout(capture):
            stage34_preflight_main()
        self.assertIn("STAGE 3.4 READ-ONLY PREFLIGHT: PASS",
                      capture.getvalue())
        self.assertEqual(sha256(self.db), self.digest)


if __name__ == "__main__":
    unittest.main()
