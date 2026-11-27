import sqlite3
import tempfile
import unittest
from pathlib import Path

from atlas_reader import AtlasReader
from native_reader import sha256


class AtlasTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "atlas.sqlite"

        con = sqlite3.connect(self.db)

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
            CREATE TABLE evidence (
                event_id TEXT,
                mapping_id TEXT,
                psm_id TEXT,
                attribution_ordinal INTEGER,
                evidence_status TEXT,
                reason_code TEXT
            );
            CREATE TABLE lineage (
                lineage_id TEXT PRIMARY KEY,
                psm_id TEXT,
                attribution_ordinal INTEGER,
                mapping_id TEXT,
                site_id TEXT,
                event_id TEXT,
                status TEXT,
                reason_code TEXT,
                reported_prev TEXT,
                actual_prev TEXT,
                reported_next TEXT,
                actual_next TEXT,
                reported_ntt INTEGER,
                actual_ntt INTEGER,
                occurrences INTEGER
            );
        """)

        con.executemany(
            "INSERT INTO site VALUES (?, ?, ?, ?)",
            [("S1", "P1", "F1", 22), ("S2", "P1", "F1", 42)],
        )
        con.executemany(
            "INSERT INTO event VALUES (?, ?, ?)",
            [("E1", "S1", "semi_N"),
             ("E2", "S1", "semi_C"),
             ("E3", "S2", "semi_N")],
        )
        con.executemany(
            "INSERT INTO mapping VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                ("M1", "PF1", "P1", "F1", 23, 31, 0, 1, "R1"),
                ("M2", "PF2", "P1", "F1", 23, 35, 0, 1, "R1"),
            ],
        )
        con.executemany(
            "INSERT INTO evidence VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("E1", "M1", "PSM1", 0, "recorded", None),
                ("E1", "M2", "PSM1", 1, "recorded", None),
                ("E2", "M1", "PSM2", 0, "recorded", None),
            ],
        )
        con.execute(
            "INSERT INTO lineage "
            "(lineage_id, psm_id, attribution_ordinal, mapping_id, "
            "site_id, event_id, status, reason_code, occurrences) "
            "VALUES ('L1','PSM1',0,'M1','S1','E1','accepted',NULL,1)"
        )
        con.commit()
        con.close()

        self.digest = sha256(self.db)
        self.reader = AtlasReader(self.db, self.digest)

    def tearDown(self):
        self.tmp.cleanup()

    def test_physical_site_is_not_duplicated(self):
        rows = self.reader.sites()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["n_events"], 2)
        self.assertEqual(rows[0]["n_evidence_records"], 3)
        self.assertEqual(rows[0]["n_distinct_psm_ids"], 2)

    def test_event_orientation_preserved(self):
        rows = self.reader.events("S1")
        self.assertEqual(
            {r["end_class"] for r in rows},
            {"semi_N", "semi_C"},
        )

    def test_evidence_multiplicity_preserved(self):
        rows = self.reader.evidence("E1")
        self.assertEqual(len(rows), 2)
        self.assertEqual({r["psm_id"] for r in rows}, {"PSM1"})
        self.assertEqual(
            {r["attribution_ordinal"] for r in rows},
            {0, 1},
        )

    def test_mapping_reference_is_explicit(self):
        rows = self.reader.evidence("E1")
        self.assertTrue(all(r["same_protein_reference"] == 1 for r in rows))

    def test_lineage_provenance(self):
        rows = self.reader.lineage("E1")
        self.assertEqual(rows[0]["lineage_id"], "L1")
        self.assertEqual(rows[0]["status"], "accepted")

    def test_pagination_and_filtering(self):
        rows = self.reader.sites(limit=1, offset=1)
        self.assertEqual(rows[0]["site_id"], "S2")
        self.assertEqual(
            self.reader.sites(protein_id="P1", bond0=22)[0]["site_id"],
            "S1",
        )

    def test_sql_injection_is_data_not_sql(self):
        rows = self.reader.sites(protein_id="P1' OR 1=1 --")
        self.assertEqual(rows, [])

    def test_relation_audit(self):
        self.assertTrue(
            all(value == 0 for value in self.reader.relation_audit().values())
        )

    def test_source_unchanged(self):
        self.reader.sites()
        self.reader.events("S1")
        self.reader.evidence("E1")
        self.reader.lineage("E1")
        self.assertEqual(sha256(self.db), self.digest)


if __name__ == "__main__":
    unittest.main()
