"""Stage 3.4 read-only discovery on the frozen Stage 3.3 biological atlas.

The layer selects *recorded* events, not inferred cleavage activities.  Sites
remain physical entities, and counts refer to distinct PSMs versus attribution
rows.  Nothing in this module modifies the upstream scientific store.
"""

from .biological_reader import BiologicalAtlasReader


class CleavageExplorerReader(BiologicalAtlasReader):
    @staticmethod
    def _predicates(protein_query, peptide_fragment, bond0,
                    hide_decoys, event_class):
        protein_query = BiologicalAtlasReader._search_text(
            protein_query, "protein_query"
        )
        peptide_fragment = BiologicalAtlasReader._search_text(
            peptide_fragment, "peptide_fragment", minimum=3
        )
        if bond0 is not None and (type(bond0) is not int or bond0 < 0):
            raise ValueError("bond0 must be a nonnegative integer")
        if type(hide_decoys) is not bool:
            raise ValueError("hide_decoys must be boolean")
        event_class = BiologicalAtlasReader._search_text(
            event_class, "event_class"
        )

        conditions, params = [], []
        if protein_query:
            conditions.append(
                "(INSTR(UPPER(p.accession), UPPER(?)) > 0 "
                "OR INSTR(UPPER(p.description), UPPER(?)) > 0)"
            )
            params.extend((protein_query, protein_query))
        if peptide_fragment:
            conditions.append("""
                EXISTS (
                    SELECT 1 FROM event ev
                    JOIN evidence d ON d.event_id = ev.event_id
                    JOIN mapping m ON m.mapping_id = d.mapping_id
                    JOIN peptidoform pf
                      ON pf.peptidoform_id = m.peptidoform_id
                    WHERE ev.site_id = s.site_id
                      AND INSTR(UPPER(pf.sequence), UPPER(?)) > 0
                      AND (? IS NULL OR ev.end_class = ?)
                )
            """)
            params.extend((peptide_fragment, event_class, event_class))
        if bond0 is not None:
            conditions.append("s.bond0 = ?")
            params.append(bond0)
        if hide_decoys:
            # Unknown source status must remain explicitly unknown.
            conditions.append("(p.is_decoy IS NULL OR p.is_decoy = 0)")
        if event_class:
            conditions.append("""
                EXISTS (SELECT 1 FROM event ev
                        WHERE ev.site_id = s.site_id AND ev.end_class = ?)
            """)
            params.append(event_class)
        return ("WHERE " + " AND ".join(conditions) if conditions else ""), params

    def explorer_sites(self, protein_query=None, peptide_fragment=None,
                       bond0=None, hide_decoys=True, event_class=None,
                       limit=25, offset=0):
        """One physical site per row; counts honor the chosen event class.

        `end_classes` retains all recorded classes at the physical site, while
        the numerical fields represent the *selected* class, if any.
        """
        self._page(limit, offset)
        where, params = self._predicates(
            protein_query, peptide_fragment, bond0, hide_decoys, event_class
        )
        sql = f"""
            WITH selected AS MATERIALIZED (
                SELECT s.site_id, s.protein_id, s.reference_source_id,
                       s.bond0, p.accession, p.description, p.is_decoy
                FROM site s
                LEFT JOIN protein p ON p.protein_id = s.protein_id
                                   AND p.source_id = s.reference_source_id
                {where}
                ORDER BY COALESCE(p.accession, s.protein_id),
                         s.bond0, s.site_id
                LIMIT ? OFFSET ?
            ),
            event_stats AS (
                SELECT ev.site_id,
                       GROUP_CONCAT(DISTINCT ev.end_class) AS end_classes,
                       COUNT(*) AS total_events,
                       SUM(CASE WHEN (? IS NULL OR ev.end_class = ?)
                                THEN 1 ELSE 0 END) AS n_events
                FROM event ev JOIN selected s ON s.site_id = ev.site_id
                GROUP BY ev.site_id
            ),
            evidence_stats AS (
                SELECT ev.site_id,
                       COUNT(*) AS total_evidence_records,
                       SUM(CASE WHEN (? IS NULL OR ev.end_class = ?)
                                THEN 1 ELSE 0 END) AS n_evidence_records,
                       COUNT(DISTINCT CASE
                             WHEN (? IS NULL OR ev.end_class = ?)
                             THEN d.psm_id END) AS n_distinct_psm_ids
                FROM selected s
                JOIN event ev ON ev.site_id = s.site_id
                JOIN evidence d ON d.event_id = ev.event_id
                GROUP BY ev.site_id
            )
            SELECT s.*, COALESCE(es.n_events, 0) AS n_events,
                   COALESCE(ds.n_evidence_records, 0) AS n_evidence_records,
                   COALESCE(ds.n_distinct_psm_ids, 0) AS n_distinct_psm_ids,
                   COALESCE(es.total_events, 0) AS total_events,
                   COALESCE(ds.total_evidence_records, 0) AS total_evidence_records,
                   es.end_classes
            FROM selected s
            LEFT JOIN event_stats es ON es.site_id = s.site_id
            LEFT JOIN evidence_stats ds ON ds.site_id = s.site_id
            ORDER BY COALESCE(s.accession, s.protein_id), s.bond0, s.site_id
        """
        args = (*params, limit, offset, event_class, event_class,
                event_class, event_class, event_class, event_class)
        with self.connect() as con:
            rows = [dict(row) for row in con.execute(sql, args)]
        for row in rows:
            row["end_classes"] = sorted(
                (row["end_classes"] or "").split(",")
            ) if row["end_classes"] else []
        return rows

    def count_explorer_sites(self, protein_query=None, peptide_fragment=None,
                             bond0=None, hide_decoys=True, event_class=None):
        """Count filtered *sites*, not events, for honest pagination."""
        where, params = self._predicates(
            protein_query, peptide_fragment, bond0, hide_decoys, event_class
        )
        sql = f"""
            SELECT COUNT(*) FROM site s
            LEFT JOIN protein p ON p.protein_id = s.protein_id
                               AND p.source_id = s.reference_source_id
            {where}
        """
        with self.connect() as con:
            return con.execute(sql, params).fetchone()[0]

    def events_for_site(self, site_id, event_class=None,
                        limit=25, offset=0):
        """A paginated event list, with the filter applied *inside* SQL."""
        self._page(limit, offset)
        if not isinstance(site_id, str) or not site_id or len(site_id) > 256:
            raise ValueError("site_id must be a nonempty bounded string")
        event_class = self._search_text(event_class, "event_class")
        sql = """
            SELECT ev.event_id, ev.site_id, ev.end_class,
                   COUNT(d.event_id) AS n_evidence_records,
                   COUNT(DISTINCT d.psm_id) AS n_distinct_psm_ids
            FROM event ev
            LEFT JOIN evidence d ON d.event_id = ev.event_id
            WHERE ev.site_id = ?
              AND (? IS NULL OR ev.end_class = ?)
            GROUP BY ev.event_id, ev.site_id, ev.end_class
            ORDER BY ev.event_id LIMIT ? OFFSET ?
        """
        with self.connect() as con:
            return [dict(row) for row in con.execute(
                sql, (site_id, event_class, event_class, limit, offset)
            )]

    def count_events_for_site(self, site_id, event_class=None):
        if not isinstance(site_id, str) or not site_id or len(site_id) > 256:
            raise ValueError("site_id must be a nonempty bounded string")
        event_class = self._search_text(event_class, "event_class")
        with self.connect() as con:
            return con.execute(
                "SELECT COUNT(*) FROM event "
                "WHERE site_id = ? AND (? IS NULL OR end_class = ?)",
                (site_id, event_class, event_class),
            ).fetchone()[0]

    def protein_track(self, site_id, limit=500):
        """Other physical bonds for exactly this protein *and* reference.

        A bounded response protects UI latency.  Pagination is not silently
        assumed to be a complete protein map: `truncated` is explicit.
        """
        if not isinstance(site_id, str) or not site_id or len(site_id) > 256:
            raise ValueError("site_id must be a nonempty bounded string")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer from 1 to 1000")
        sql = """
            SELECT s.site_id, s.bond0,
                   GROUP_CONCAT(DISTINCT ev.end_class) AS end_classes
            FROM site anchor
            JOIN site s ON s.protein_id = anchor.protein_id
                       AND s.reference_source_id = anchor.reference_source_id
            LEFT JOIN event ev ON ev.site_id = s.site_id
            WHERE anchor.site_id = ?
            GROUP BY s.site_id, s.bond0
            ORDER BY s.bond0, s.site_id
            LIMIT ?
        """
        with self.connect() as con:
            records = [dict(row) for row in con.execute(sql, (site_id, limit + 1))]
        truncated = len(records) > limit
        records = records[:limit]
        for row in records:
            row["end_classes"] = sorted(
                (row["end_classes"] or "").split(",")
            ) if row["end_classes"] else []
        return {"sites": records, "truncated": truncated}
