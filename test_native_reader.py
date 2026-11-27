import sqlite3
import tempfile
import unittest
from pathlib import Path

from native_reader import NativeReader, sha256


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "fixture.sqlite"

        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE site (id TEXT PRIMARY KEY, bond INTEGER)")
        con.execute("INSERT INTO site VALUES ('S1', 42)")
        con.execute("CREATE TABLE event (id TEXT)")
        con.execute("CREATE TABLE evidence (id TEXT)")
        con.execute("CREATE TABLE psm (id TEXT)")
        con.execute("CREATE TABLE lineage (id TEXT)")
        con.execute("CREATE TABLE meta (key TEXT, value TEXT)")
        con.execute(
            "INSERT INTO meta VALUES ('summary', "
            "'{\"analysis_revision\":\"test\"}')"
        )
        con.commit()
        con.close()

        self.digest = sha256(self.db)
        self.reader = NativeReader(self.db, self.digest, "test")

    def tearDown(self):
        self.temp.cleanup()

    def test_readonly_and_unchanged(self):
        data = self.reader.overview()
        self.assertEqual(data["counts"]["site"], 1)
        self.assertEqual(data["scientific_revision"], "test")
        self.assertEqual(sha256(self.db), self.digest)

    def test_records(self):
        rows = self.reader.records("site")
        self.assertEqual(rows[0]["id"], "S1")
        self.assertEqual(rows[0]["bond"], 42)

    def test_disallow_arbitrary_sql_table(self):
        with self.assertRaises(ValueError):
            self.reader.records("site; DROP TABLE site;--")

    def test_wrong_hash_rejected(self):
        with self.assertRaises(ValueError):
            NativeReader(self.db, "0" * 64)

    def test_invalid_pagination(self):
        with self.assertRaises(ValueError):
            self.reader.records("site", limit=1000000)


if __name__ == "__main__":
    unittest.main()
