import sqlite3
import tempfile
import unittest
from pathlib import Path

from studio_viewmodel import StudioViewModel
from native_reader import sha256


class StudioTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "test.sqlite"

        con = sqlite3.connect(self.path)
        con.executescript("""
            CREATE TABLE site (
                site_id TEXT PRIMARY KEY,
                protein_id TEXT,
                reference_source_id TEXT,
                bond0 INTEGER
            );
            CREATE TABLE event (
                event_id TEXT PRIMARY KEY,
                site_id TEXT,
                end_class TEXT
            );
            CREATE TABLE evidence (
                event_id TEXT,
                mapping_id TEXT,
                psm_id TEXT,
                attribution_ordinal INTEGER,
                evidence_status TEXT,
                reason_code TEXT
            );
            CREATE TABLE mapping (
                mapping_id TEXT PRIMARY KEY,
                peptidoform_id TEXT,
                protein_id TEXT,
                reference_source_id TEXT,
                start1 INTEGER,
                end1 INTEGER,
                left_tryptic INTEGER,
                right_tryptic INTEGER,
                rule_id TEXT
            );
            CREATE TABLE lineage (
                lineage_id TEXT PRIMARY KEY,
                psm_id TEXT,
                attribution_ordinal INTEGER,
                mapping_id TEXT,
                site_id TEXT,
                event_id TEXT,
                status TEXT,
                reason_code TEXT
            );
            CREATE TABLE psm (
                psm_id TEXT PRIMARY KEY,
                source_locator TEXT
            );
            CREATE TABLE peptidoform (
                peptidoform_id TEXT PRIMARY KEY,
                sequence TEXT
            );
            CREATE TABLE meta (key TEXT, value TEXT);

            INSERT INTO site VALUES ('S1','P1','F1',22);
            INSERT INTO event VALUES ('E1','S1','semi_N');
            INSERT INTO mapping VALUES
                ('M1','PF1','P1','F1',23,30,0,1,'R1');
            INSERT INTO evidence VALUES
                ('E1','M1','PSM1',0,'recorded',NULL);
            INSERT INTO lineage VALUES
                ('L1','PSM1',0,'M1','S1','E1','accepted',NULL);
            INSERT INTO psm VALUES ('PSM1','scan=42');
            INSERT INTO peptidoform VALUES ('PF1','PEPTIDEK');
            INSERT INTO meta VALUES
                ('summary','{"analysis_revision":"fixture"}');
        """)
        con.commit()
        con.close()

        self.digest = sha256(self.path)
        self.model = StudioViewModel(self.path, self.digest, "fixture")

    def tearDown(self):
        self.tmp.cleanup()

    def test_site_to_event(self):
        self.assertEqual(self.model.sites()[0]["site_id"], "S1")
        self.assertEqual(self.model.events("S1")[0]["event_id"], "E1")

    def test_event_to_evidence(self):
        row = self.model.evidence("E1")[0]
        self.assertEqual(row["psm_id"], "PSM1")
        self.assertEqual(row["attribution_ordinal"], 0)

    def test_psm_lookup(self):
        rows = self.model.linked_rows("psm", "psm_id", ["PSM1"])
        self.assertTrue(rows["available"])
        self.assertEqual(rows["rows"][0]["source_locator"], "scan=42")

    def test_peptidoform_lookup(self):
        rows = self.model.linked_rows(
            "peptidoform", "peptidoform_id", ["PF1"]
        )
        self.assertEqual(rows["rows"][0]["sequence"], "PEPTIDEK")

    def test_disallowed_table(self):
        with self.assertRaises(ValueError):
            self.model.linked_rows("meta", "key", ["summary"])

    def test_injection_is_not_sql(self):
        rows = self.model.linked_rows(
            "psm", "psm_id", ["PSM1' OR 1=1 --"]
        )
        self.assertEqual(rows["rows"], [])

    def test_csv_formula_escape(self):
        text = self.model.export_csv(
            [{"name": "=SUM(1,1)", "count": 1}]
        )
        self.assertIn("'=SUM(1,1)", text)

    def test_json_export_provenance(self):
        import json
        obj = json.loads(self.model.export_json("site", self.model.sites()))
        self.assertEqual(obj["source_sqlite_sha256"], self.digest)
        self.assertEqual(obj["inferential_status"], "unsupported")
        self.assertEqual(obj["export_scope"], "displayed_page_only")

    def test_no_mutation(self):
        self.model.sites()
        self.model.evidence("E1")
        self.model.linked_rows("psm", "psm_id", ["PSM1"])
        self.assertEqual(sha256(self.path), self.digest)


if __name__ == "__main__":
    unittest.main()
