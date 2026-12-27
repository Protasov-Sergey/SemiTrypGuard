"""Read-only SemiTrypGuard native data adapter. No scientific transformations."""

import argparse
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


PUBLIC_TABLES = (
    "run", "source", "source_alias", "source_usage",
    "validation_invocation", "validation_run",
    "invocation_member", "external_member", "fdr_family",
    "psm", "peptidoform", "protein", "mapping",
    "site", "event", "evidence", "lineage",
    "confidence", "diagnostic",
)


def sha256(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def quote_identifier(value):
    return '"' + value.replace('"', '""') + '"'


class NativeReader:
    def __init__(self, path, expected_sha256, expected_revision=None):
        self.path = Path(path).resolve(strict=True)
        self.expected_sha256 = expected_sha256
        self.expected_revision = expected_revision

        if not self.path.is_file():
            raise ValueError("Expected a regular SQLite file")

        if sha256(self.path) != expected_sha256:
            raise ValueError("Native SQLite SHA256 mismatch")

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(
            self.path.as_uri() + "?mode=ro",
            uri=True,
        )
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA query_only=ON")
            connection.execute("PRAGMA foreign_keys=ON")
            yield connection
        finally:
            connection.close()

    @staticmethod
    def available_tables(connection):
        rows = connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        return {row["name"] for row in rows}

    @staticmethod
    def columns(connection, table):
        query = "PRAGMA table_info(" + quote_identifier(table) + ")"
        return [dict(row) for row in connection.execute(query)]

    def overview(self):
        with self.connect() as connection:
            available = self.available_tables(connection)
            required = {"site", "event", "evidence", "psm", "lineage"}
            if not required.issubset(available):
                raise ValueError(
                    "Missing required native tables: "
                    + repr(sorted(required - available))
                )

            counts = {}
            for table in PUBLIC_TABLES:
                if table in available:
                    counts[table] = connection.execute(
                        "SELECT COUNT(*) FROM " + quote_identifier(table)
                    ).fetchone()[0]

            row = connection.execute(
                "SELECT value FROM meta WHERE key='summary'"
            ).fetchone()
            if row is None:
                raise ValueError("Native summary missing")

            summary = json.loads(row["value"])
            revision = summary.get("analysis_revision")

            if self.expected_revision and revision != self.expected_revision:
                raise ValueError("Scientific revision mismatch")

            run_ids = [r[0] for r in connection.execute("SELECT run_id FROM run ORDER BY run_id")] if "run" in available else []
            constructed_fixture = bool(connection.execute("SELECT 1 FROM invocation_detail WHERE provenance_kind='constructed_contract_fixture' LIMIT 1").fetchone()) if "invocation_detail" in available else False
            selected = (
                "site", "event", "evidence", "mapping", "lineage",
                "psm", "protein", "peptidoform",
                "confidence", "run", "source", "fdr_family",
            )

            schema = {
                table: self.columns(connection, table)
                for table in selected
                if table in available
            }

        if sha256(self.path) != self.expected_sha256:
            raise ValueError("Database bytes changed during inspection")

        return {
            "stage": "3.0",
            "component": "native_readonly_adapter",
            "source": str(self.path),
            "sqlite_sha256": self.expected_sha256,
            "scientific_revision": revision,
            "dataset_scope": ", ".join(run_ids) or "No recorded run IDs",
            "run_ids": run_ids,
            "constructed_fixture": constructed_fixture,
            "data_type": "identification_only",
            "inferential_status": "unsupported",
            "counts": counts,
            "schema": schema,
        }

    def records(self, table, limit=50, offset=0):
        if table not in PUBLIC_TABLES:
            raise ValueError("Table is not exposed by the native reader")
        if not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        if not isinstance(offset, int) or offset < 0:
            raise ValueError("offset must be nonnegative")

        with self.connect() as connection:
            if table not in self.available_tables(connection):
                raise ValueError("Requested table does not exist")

            info = self.columns(connection, table)
            primary = sorted(
                (col for col in info if col["pk"]),
                key=lambda col: col["pk"],
            )

            if primary:
                order = ", ".join(
                    quote_identifier(col["name"]) for col in primary
                )
            else:
                order = "rowid"

            query = (
                "SELECT * FROM " + quote_identifier(table)
                + " ORDER BY " + order + " LIMIT ? OFFSET ?"
            )
            rows = connection.execute(query, (limit, offset)).fetchall()

            return [dict(row) for row in rows]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    reader = NativeReader(args.db, args.sha256, args.revision)
    result = reader.overview()

    out = Path(args.out)
    if out.exists():
        raise FileExistsError(out)

    out.write_text(
        json.dumps(result, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("NATIVE_READER: PASS")
    print("Scientific revision:", result["scientific_revision"])
    print("SQLite SHA256:", result["sqlite_sha256"])
    print("Data type:", result["data_type"])

    print("\n=== TABLE COUNTS ===")
    for key, value in sorted(result["counts"].items()):
        print(f"{key}: {value}")

    print("\n=== SCIENTIFIC TABLE COLUMNS ===")
    for table in ("site", "event", "evidence", "mapping", "lineage"):
        columns = result["schema"].get(table, [])
        print(table, ":", ", ".join(c["name"] for c in columns))

    print("\nSCHEMA CONTRACT:", out)


if __name__ == "__main__":
    main()
