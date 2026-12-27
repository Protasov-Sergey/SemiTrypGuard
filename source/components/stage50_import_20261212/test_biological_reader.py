"""Focused Stage 3.3 scientific-contract and provenance tests."""

import json
import io
import csv
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from biological_reader import BiologicalAtlasReader
from biological_viewmodel import BiologicalViewModel
from native_reader import sha256
from stage33_preflight import main as preflight_main


class BiologicalReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "bio.sqlite"
        con = sqlite3.connect(self.db)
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
            CREATE TABLE protein (
                protein_id TEXT PRIMARY KEY, source_id TEXT,
                accession TEXT, description TEXT, sequence TEXT,
                is_decoy INTEGER
            );
            CREATE TABLE peptidoform (
                peptidoform_id TEXT PRIMARY KEY, sequence TEXT,
                proforma TEXT, proforma_status TEXT
            );
            CREATE TABLE psm (
                psm_id TEXT PRIMARY KEY, run_id TEXT,
                source_locator TEXT, charge INTEGER
            );
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);

            INSERT INTO site VALUES
              ('S1','P1','F1',3),
              ('S2','P1','F1',8),
              ('S3','PX','F1',2),
              ('S4','P1','F2',3),
              ('S5','P1','F1',100);
            INSERT INTO protein VALUES
              ('P1','F1','P12345','Example target','ABCDEKFG',0),
              ('PX','F1','DECOY_X','Example decoy','MPEPTIDEX',1);
            INSERT INTO event VALUES
              ('E1','S1','semi_N'),
              ('E2','S1','semi_C'),
              ('E3','S2','fully_tryptic'),
              ('E4','S3','semi_N');
            INSERT INTO mapping VALUES
              ('M1','PF1','P1','F1',4,8,0,1,'R1'),
              ('M2','PF2','P1','F1',5,8,0,1,'R1'),
              ('M3','PF3','PX','F1',3,9,0,1,'R1');
            INSERT INTO evidence VALUES
              ('E1','M1','PSM1',0,'recorded',NULL),
              ('E1','M2','PSM1',1,'recorded','ambiguous'),
              ('E2','M1','PSM2',0,'recorded',NULL),
              ('E4','M3','PSM3',0,'recorded',NULL);
            INSERT INTO peptidoform VALUES
              ('PF1','DEKFG','DEKFG','exact'),
              ('PF2','EKFG','EKFG','exact'),
              ('PF3','PEPTIDE','PEPTIDE','exact');
            INSERT INTO psm VALUES
              ('PSM1','B1S1_f01','scan=42',2),
              ('PSM2','B1S1_f02','scan=43',3),
              ('PSM3','B1S1_f02','scan=44',2);
            INSERT INTO lineage VALUES
              ('L1','PSM1',0,'M1','S1','E1','accepted',NULL);
            INSERT INTO meta VALUES
              ('summary','{"analysis_revision":"fixture"}');
        """)
        con.commit()
        con.close()
        self.digest = sha256(self.db)
        self.reader = BiologicalAtlasReader(self.db, self.digest, "fixture")
        self.model = BiologicalViewModel(self.db, self.digest, "fixture")

    def tearDown(self):
        self.tmp.cleanup()

    def test_accession_lookup_is_literal_case_insensitive(self):
        rows = self.reader.annotated_sites(accession="p123")
        self.assertEqual({r["site_id"] for r in rows}, {"S1", "S2", "S5"})
        self.assertEqual(self.reader.annotated_sites(accession="%"), [])

    def test_peptide_search_checks_observed_evidence(self):
        rows = self.reader.annotated_sites(peptide_fragment="ekf")
        self.assertEqual([r["site_id"] for r in rows], ["S1"])
        self.assertEqual(
            self.reader.annotated_sites(peptide_fragment="ZZZZ"), []
        )

    def test_injection_is_never_a_sql_predicate(self):
        rows = self.reader.annotated_sites(accession="' OR 1=1 --")
        self.assertEqual(rows, [])

    def test_decoys_are_explicit_and_optional(self):
        all_rows = self.reader.annotated_sites()
        self.assertIn("S3", {r["site_id"] for r in all_rows})
        filtered = self.reader.annotated_sites(hide_decoys=True)
        self.assertNotIn("S3", {r["site_id"] for r in filtered})
        # Reference-missing S4 stays unknown rather than falsely called target.
        self.assertIn("S4", {r["site_id"] for r in filtered})

    def test_support_counts_are_not_join_multiplied(self):
        site = self.reader.annotated_sites(bond0=3)
        row = next(r for r in site if r["site_id"] == "S1")
        self.assertEqual(row["n_events"], 2)
        self.assertEqual(row["n_evidence_records"], 3)
        self.assertEqual(row["n_distinct_psm_ids"], 2)
        self.assertEqual(row["end_classes"], ["semi_C", "semi_N"])
        exact = self.reader.site_stats("S1")
        self.assertEqual(exact["n_evidence_records"], 3)
        self.assertEqual(exact["n_distinct_psm_ids"], 2)

    def test_source_scoped_sequence_context(self):
        context = self.reader.site_context("S1", flank=4)
        self.assertEqual(context["accession"], "P12345")
        self.assertEqual(context["P1"], "C")
        self.assertEqual(context["P1_prime"], "D")
        self.assertEqual(context["cleavage_pair"], "C|D")
        self.assertEqual(context["left_flank"], "ABC")
        self.assertEqual(context["right_flank"], "DEKF")
        self.assertEqual(context["context_status"], "sequence_located")

    def test_source_mismatch_does_not_borrow_sequence(self):
        context = self.reader.site_context("S4")
        self.assertEqual(context["context_status"], "reference_not_found")
        self.assertIsNone(context["accession"])
        self.assertIsNone(context["cleavage_pair"])

    def test_terminal_boundary_is_not_fabricated(self):
        context = self.reader.site_context("S2")
        self.assertEqual(context["P1"], "G")
        self.assertIsNone(context["P1_prime"])
        self.assertEqual(context["cleavage_pair"], "G|∅")

    def test_out_of_range_bond_is_not_corrected(self):
        context = self.reader.site_context("S5")
        self.assertEqual(context["context_status"], "bond_out_of_range")
        self.assertIsNone(context["left_flank"])

    def test_evidence_preserves_distinct_mapping_attributions(self):
        rows = self.reader.event_evidence_display("E1")
        self.assertEqual(len(rows), 2)
        self.assertEqual({r["psm_id"] for r in rows}, {"PSM1"})
        self.assertEqual(
            {r["attribution_ordinal"] for r in rows}, {0, 1}
        )
        self.assertEqual({r["peptide_sequence"] for r in rows},
                         {"DEKFG", "EKFG"})
        self.assertEqual({r["source_locator"] for r in rows}, {"scan=42"})

    def test_fully_tryptic_classes_are_not_silently_excluded(self):
        classes = {r["end_class"] for r in self.reader.event_class_totals()}
        self.assertEqual(classes, {"semi_N", "semi_C", "fully_tryptic"})

    def test_input_validation(self):
        with self.assertRaises(ValueError):
            self.reader.annotated_sites(peptide_fragment="A")
        with self.assertRaises(ValueError):
            self.reader.annotated_sites(hide_decoys="yes")
        with self.assertRaises(ValueError):
            self.reader.annotated_sites(bond0=-1)
        with self.assertRaises(ValueError):
            self.reader.site_context("S1", flank=31)
        with self.assertRaises(ValueError):
            self.reader.event_evidence_display("E1", limit=101)

    def test_readonly_source_bytes_unchanged(self):
        self.reader.annotated_sites(peptide_fragment="DEKF")
        self.reader.site_context("S1")
        self.reader.event_evidence_display("E1")
        self.reader.event_class_totals()
        self.assertEqual(sha256(self.db), self.digest)

    def test_viewmodel_export_keeps_provenance_and_full_identifiers(self):
        rows = self.model.annotated_sites(accession="P12345")
        exported = json.loads(
            self.model.export_json("annotated_site_page", rows)
        )
        self.assertEqual(exported["source_sqlite_sha256"], self.digest)
        self.assertEqual(exported["scientific_revision"], "fixture")
        self.assertEqual(exported["inferential_status"], "unsupported")
        self.assertEqual(exported["records"][0]["site_id"], "S1")

    def test_zip_export_contains_matching_csv_and_provenance_json(self):
        rows = self.model.annotated_sites(accession="P12345")
        stem = "stg_stage33_sites_page_1"
        payload = self.model.export_csv_json_zip(
            "annotated_site_page", rows, stem
        )
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            self.assertEqual(
                sorted(archive.namelist()),
                [f"{stem}.csv", f"{stem}.json"],
            )
            csv_text = archive.read(f"{stem}.csv").decode("utf-8-sig")
            json_text = archive.read(f"{stem}.json").decode("utf-8")
            self.assertEqual(csv_text, self.model.export_csv(rows))
            self.assertEqual(
                json.loads(json_text),
                json.loads(self.model.export_json("annotated_site_page", rows)),
            )
            data = json.loads(json_text)
            self.assertEqual(data["row_count"], len(rows))
            self.assertEqual(data["export_scope"], "displayed_page_only")
            self.assertEqual(data["source_sqlite_sha256"], self.digest)
            self.assertEqual(data["scientific_revision"], "fixture")
            self.assertEqual(
                [r["site_id"] for r in csv.DictReader(io.StringIO(csv_text))],
                [r["site_id"] for r in rows],
            )
        self.assertEqual(sha256(self.db), self.digest)

    def test_zip_export_preserves_csv_formula_safety_and_json_raw_text(self):
        rows = [{"site_id": "S1", "description": "=1+2", "accession": "é"}]
        payload = self.model.export_csv_json_zip("test_page", rows, "safe_stem")
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            csv_text = archive.read("safe_stem.csv").decode("utf-8-sig")
            exported = next(csv.DictReader(io.StringIO(csv_text)))
            self.assertEqual(exported["description"], "'=1+2")
            self.assertEqual(exported["accession"], "é")
            data = json.loads(archive.read("safe_stem.json"))
            self.assertEqual(data["records"], rows)

    def test_zip_export_empty_page_and_unsafe_name(self):
        payload = self.model.export_csv_json_zip("empty", [], "page_0")
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            self.assertEqual(archive.read("page_0.csv").decode("utf-8-sig"), "")
            self.assertEqual(json.loads(archive.read("page_0.json"))["row_count"], 0)
        for unsafe in ("../out", "a/b", "bad.csv", "a\\b", ""):
            with self.subTest(unsafe=unsafe), self.assertRaises(ValueError):
                self.model.export_csv_json_zip("table", [], unsafe)

    def test_pagination_deterministic(self):
        whole = self.reader.annotated_sites(limit=5)
        split = (
            self.reader.annotated_sites(limit=2)
            + self.reader.annotated_sites(limit=2, offset=2)
            + self.reader.annotated_sites(limit=2, offset=4)
        )
        self.assertEqual([r["site_id"] for r in whole],
                         [r["site_id"] for r in split])

    def test_preflight_runs_on_fixture_without_mutation(self):
        args = [
            "stage33_preflight.py", "--db", str(self.db),
            "--sha256", self.digest, "--revision", "fixture",
        ]
        capture = io.StringIO()
        with patch.object(sys, "argv", args), redirect_stdout(capture):
            preflight_main()
        self.assertIn("STAGE 3.3 READ-ONLY PREFLIGHT: PASS",
                      capture.getvalue())
        self.assertEqual(sha256(self.db), self.digest)


if __name__ == "__main__":
    unittest.main()
