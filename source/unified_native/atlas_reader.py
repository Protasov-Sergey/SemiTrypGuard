"""SemiTrypGuard Stage 3.1: read-only physical-site and evidence explorer."""

import argparse
import json
from pathlib import Path

from .native_reader import NativeReader, sha256


REQUIRED = {
    "site": {"site_id", "protein_id", "reference_source_id", "bond0"},
    "event": {"event_id", "site_id", "end_class"},
    "evidence": {
        "event_id", "mapping_id", "psm_id",
        "attribution_ordinal", "evidence_status", "reason_code",
    },
    "mapping": {
        "mapping_id", "peptidoform_id", "protein_id",
        "reference_source_id", "start1", "end1",
        "left_tryptic", "right_tryptic", "rule_id",
    },
    "lineage": {
        "lineage_id", "psm_id", "attribution_ordinal",
        "mapping_id", "site_id", "event_id", "status", "reason_code",
    },
}


class AtlasReader(NativeReader):

    def __init__(self, path, expected_sha256, expected_revision=None):
        super().__init__(path, expected_sha256, expected_revision)

        with self.connect() as con:
            available = self.available_tables(con)
            for table, required in REQUIRED.items():
                if table not in available:
                    raise ValueError(f"Missing table: {table}")
                present = {r["name"] for r in self.columns(con, table)}
                missing = required - present
                if missing:
                    raise ValueError(f"{table}: missing {sorted(missing)}")

    @staticmethod
    def _page(limit, offset):
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer from 1 to 100")
        if type(offset) is not int or offset < 0:
            raise ValueError("offset must be a nonnegative integer")

    def sites(self, limit=25, offset=0, protein_id=None, bond0=None):
        """One row per physical site; aggregate evidence without join fanout."""
        self._page(limit, offset)

        predicates = []
        params = []

        if protein_id is not None:
            if not isinstance(protein_id, str) or not protein_id:
                raise ValueError("protein_id must be a nonempty string")
            predicates.append("protein_id = ?")
            params.append(protein_id)

        if bond0 is not None:
            if type(bond0) is not int or bond0 < 0:
                raise ValueError("bond0 must be a nonnegative integer")
            predicates.append("bond0 = ?")
            params.append(bond0)

        where = ("WHERE " + " AND ".join(predicates)) if predicates else ""

        sql = f"""
        WITH selected AS MATERIALIZED (
            SELECT site_id, protein_id, reference_source_id, bond0
            FROM site
            {where}
            ORDER BY protein_id, bond0, site_id
            LIMIT ? OFFSET ?
        ),
        event_stats AS (
            SELECT ev.site_id, COUNT(*) AS n_events
            FROM event ev
            JOIN selected s ON s.site_id = ev.site_id
            GROUP BY ev.site_id
        ),
        evidence_stats AS (
            SELECT ev.site_id,
                   COUNT(*) AS n_evidence_records,
                   COUNT(DISTINCT d.psm_id) AS n_distinct_psm_ids
            FROM selected s
            JOIN event ev ON ev.site_id = s.site_id
            JOIN evidence d ON d.event_id = ev.event_id
            GROUP BY ev.site_id
        )
        SELECT s.site_id, s.protein_id, s.reference_source_id,
               s.bond0,
               COALESCE(es.n_events, 0) AS n_events,
               COALESCE(ds.n_evidence_records, 0) AS n_evidence_records,
               COALESCE(ds.n_distinct_psm_ids, 0) AS n_distinct_psm_ids
        FROM selected s
        LEFT JOIN event_stats es ON es.site_id = s.site_id
        LEFT JOIN evidence_stats ds ON ds.site_id = s.site_id
        ORDER BY s.protein_id, s.bond0, s.site_id
        """

        with self.connect() as con:
            return [
                dict(row)
                for row in con.execute(sql, (*params, limit, offset))
            ]

    def events(self, site_id, limit=50, offset=0):
        """Analytical events remain separate from physical cleavage sites."""
        self._page(limit, offset)

        sql = """
        SELECT ev.event_id, ev.site_id, ev.end_class,
               COUNT(d.event_id) AS n_evidence_records,
               COUNT(DISTINCT d.psm_id) AS n_distinct_psm_ids
        FROM event ev
        LEFT JOIN evidence d ON d.event_id = ev.event_id
        WHERE ev.site_id = ?
        GROUP BY ev.event_id, ev.site_id, ev.end_class
        ORDER BY ev.event_id
        LIMIT ? OFFSET ?
        """

        with self.connect() as con:
            return [
                dict(row)
                for row in con.execute(sql, (site_id, limit, offset))
            ]

    def evidence(self, event_id, limit=50, offset=0):
        """Return each evidence row with its exact mapping and site context."""
        self._page(limit, offset)

        sql = """
        SELECT
            d.event_id,
            d.mapping_id,
            d.psm_id,
            d.attribution_ordinal,
            d.evidence_status,
            d.reason_code,
            ev.site_id,
            ev.end_class,
            s.protein_id AS site_protein_id,
            s.reference_source_id AS site_reference_source_id,
            s.bond0,
            m.peptidoform_id,
            m.protein_id AS mapping_protein_id,
            m.reference_source_id AS mapping_reference_source_id,
            m.start1,
            m.end1,
            m.left_tryptic,
            m.right_tryptic,
            m.rule_id,
            CASE
                WHEN m.mapping_id IS NULL OR s.site_id IS NULL THEN NULL
                WHEN m.protein_id = s.protein_id
                 AND m.reference_source_id = s.reference_source_id
                THEN 1 ELSE 0
            END AS same_protein_reference
        FROM evidence d
        LEFT JOIN event ev ON ev.event_id = d.event_id
        LEFT JOIN site s ON s.site_id = ev.site_id
        LEFT JOIN mapping m ON m.mapping_id = d.mapping_id
        WHERE d.event_id = ?
        ORDER BY d.psm_id, d.attribution_ordinal, d.mapping_id
        LIMIT ? OFFSET ?
        """

        with self.connect() as con:
            return [
                dict(row)
                for row in con.execute(sql, (event_id, limit, offset))
            ]

    def lineage(self, event_id, limit=50, offset=0):
        """Expose recorded provenance, including status and reason codes."""
        self._page(limit, offset)

        sql = """
        SELECT lineage_id, psm_id, attribution_ordinal, mapping_id,
               site_id, event_id, status, reason_code,
               reported_prev, actual_prev,
               reported_next, actual_next,
               reported_ntt, actual_ntt, occurrences
        FROM lineage
        WHERE event_id = ?
        ORDER BY lineage_id
        LIMIT ? OFFSET ?
        """

        with self.connect() as con:
            return [
                dict(row)
                for row in con.execute(sql, (event_id, limit, offset))
            ]

    def relation_audit(self):
        """Read-only referential diagnostics; never repair or omit bad rows."""

        queries = {
            "event_without_site": """
                SELECT COUNT(*) FROM event ev
                LEFT JOIN site s ON s.site_id = ev.site_id
                WHERE s.site_id IS NULL
            """,
            "evidence_without_event": """
                SELECT COUNT(*) FROM evidence d
                LEFT JOIN event ev ON ev.event_id = d.event_id
                WHERE ev.event_id IS NULL
            """,
            "evidence_without_mapping": """
                SELECT COUNT(*) FROM evidence d
                LEFT JOIN mapping m ON m.mapping_id = d.mapping_id
                WHERE m.mapping_id IS NULL
            """,
            "evidence_protein_reference_mismatch": """
                SELECT COUNT(*)
                FROM evidence d
                JOIN event ev ON ev.event_id = d.event_id
                JOIN site s ON s.site_id = ev.site_id
                JOIN mapping m ON m.mapping_id = d.mapping_id
                WHERE m.protein_id != s.protein_id
                   OR m.reference_source_id != s.reference_source_id
            """,
        }

        with self.connect() as con:
            return {
                name: con.execute(sql).fetchone()[0]
                for name, sql in queries.items()
            }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--revision", required=True)
    p.add_argument("--out", required=True)
    args = p.parse_args()

    out = Path(args.out)
    if out.exists():
        raise FileExistsError(out)

    atlas = AtlasReader(args.db, args.sha256, args.revision)

    overview = atlas.overview()
    sites = atlas.sites(limit=5)

    selected = next((s for s in sites if s["n_events"] > 0), None)
    events = atlas.events(selected["site_id"], limit=10) if selected else []
    event = next((e for e in events if e["n_evidence_records"] > 0), None)

    result = {
        "stage": "3.1",
        "source_sha256": args.sha256,
        "revision": overview["scientific_revision"],
        "identification_only": True,
        "inferential_status": "unsupported",
        "relation_audit": atlas.relation_audit(),
        "sample_sites": sites,
        "selected_site_events": events,
        "selected_event_evidence": (
            atlas.evidence(event["event_id"], limit=3) if event else []
        ),
        "selected_event_lineage": (
            atlas.lineage(event["event_id"], limit=3) if event else []
        ),
    }

    if sha256(args.db) != args.sha256:
        raise RuntimeError("SQLite bytes changed during Atlas preview")

    with out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, ensure_ascii=False)

    print("ATLAS READER: PASS")
    print("Real site sample:", len(sites))
    print("Event sample:", len(events))
    print("Evidence sample:", len(result["selected_event_evidence"]))
    print("Lineage sample:", len(result["selected_event_lineage"]))
    print("Relation audit:", result["relation_audit"])
    print("SQLite SHA256 unchanged: PASS")
    print("Preview:", out)


if __name__ == "__main__":
    main()
