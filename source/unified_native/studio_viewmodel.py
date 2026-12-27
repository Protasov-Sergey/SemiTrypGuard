"""Stage 3.2 presentation adapter. No transformation of scientific results."""

import csv
import io
import json

from .atlas_reader import AtlasReader


class StudioViewModel:
    def __init__(self, db, expected_sha, revision):
        self.atlas = AtlasReader(db, expected_sha, revision)
        self.expected_sha = expected_sha
        self.revision = revision

    def overview(self):
        return self.atlas.overview()

    def sites(self, protein_id=None, bond0=None, limit=25, offset=0):
        return self.atlas.sites(
            protein_id=protein_id,
            bond0=bond0,
            limit=limit,
            offset=offset,
        )

    def events(self, site_id):
        return self.atlas.events(site_id, limit=100)

    def evidence(self, event_id, offset=0):
        return self.atlas.evidence(event_id, limit=50, offset=offset)

    def lineage(self, event_id, offset=0):
        return self.atlas.lineage(event_id, limit=50, offset=offset)

    def linked_rows(self, table, id_column, ids):
        """Fetch exact upstream rows using parameterised key matching."""
        allowed = {
            ("psm", "psm_id"),
            ("peptidoform", "peptidoform_id"),
        }
        if (table, id_column) not in allowed:
            raise ValueError("Unsupported provenance lookup")

        values = sorted({x for x in ids if x is not None})
        if len(values) > 100:
            raise ValueError("At most 100 source IDs per page")

        if not values:
            return {"available": True, "rows": [], "truncated": False}

        with self.atlas.connect() as con:
            if table not in self.atlas.available_tables(con):
                return {"available": False, "rows": [], "truncated": False}

            columns = {x["name"] for x in self.atlas.columns(con, table)}
            if id_column not in columns:
                return {"available": False, "rows": [], "truncated": False}

            placeholders = ",".join("?" for _ in values)
            sql = (
                f'SELECT * FROM "{table}" '
                f'WHERE "{id_column}" IN ({placeholders}) '
                f'ORDER BY "{id_column}" LIMIT 101'
            )
            rows = [
                dict(row)
                for row in con.execute(sql, values)
            ]

        return {
            "available": True,
            "rows": rows[:100],
            "truncated": len(rows) > 100,
        }

    def export_json(self, label, records):
        envelope = {
            "source_sqlite_sha256": self.expected_sha,
            "scientific_revision": self.revision,
            "data_type": "identification_only",
            "inferential_status": "unsupported",
            "dataset": self.overview()["dataset_scope"],
            "export_scope": "displayed_page_only",
            "table": label,
            "row_count": len(records),
            "records": records,
        }
        return json.dumps(
            envelope,
            ensure_ascii=False,
            indent=2,
            default=lambda x: (
                {"bytes_hex": x.hex()}
                if isinstance(x, bytes) else str(x)
            ),
        )

    @staticmethod
    def export_csv(records):
        if not records:
            return ""

        out = io.StringIO()
        columns = list(records[0])
        writer = csv.DictWriter(out, fieldnames=columns)
        writer.writeheader()

        for row in records:
            safe = {}
            for key in columns:
                value = row.get(key)
                if isinstance(value, bytes):
                    value = value.hex()
                elif value is None:
                    value = ""
                elif isinstance(value, str):
                    if value.lstrip().startswith(("=", "+", "-", "@")):
                        value = "'" + value
                safe[key] = value
            writer.writerow(safe)

        return out.getvalue()
