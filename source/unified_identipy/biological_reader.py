"""Stage 3.3 biological presentation queries on an immutable native atlas.

All coordinates and annotations come from the source-scoped native protein
table. This module does not infer a protease, event FDR or biological activity.
"""

from .atlas_reader import AtlasReader


BIOLOGICAL_COLUMNS = {
    "protein": {
        "protein_id", "source_id", "accession", "description",
        "sequence", "is_decoy",
    },
    "peptidoform": {
        "peptidoform_id", "sequence", "proforma", "proforma_status",
    },
    "psm": {"psm_id", "run_id", "source_locator", "charge"},
}


class BiologicalAtlasReader(AtlasReader):
    """Read-only source-aware sequence annotations and evidence summaries."""

    def __init__(self, path, expected_sha256, expected_revision=None):
        super().__init__(path, expected_sha256, expected_revision)
        with self.connect() as con:
            tables = self.available_tables(con)
            for table, required in BIOLOGICAL_COLUMNS.items():
                if table not in tables:
                    raise ValueError(f"Stage 3.3 needs native table: {table}")
                found = {col["name"] for col in self.columns(con, table)}
                missing = required - found
                if missing:
                    raise ValueError(
                        f"Stage 3.3 {table}: missing {sorted(missing)}"
                    )

    @staticmethod
    def _search_text(value, name, minimum=1):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError(f"{name} must be text")
        value = value.strip()
        if not value:
            return None
        if not minimum <= len(value) <= 128:
            raise ValueError(
                f"{name} must contain {minimum} to 128 characters"
            )
        return value

    def annotated_sites(
        self, accession=None, peptide_fragment=None, bond0=None,
        hide_decoys=False, limit=25, offset=0,
    ):
        """Page physical sites without multiplying rows by evidence joins.

        An accession search is case-insensitive and literal (no SQL wildcards).
        The peptide filter searches recorded peptidoform sequences, not an
        inferred in-silico peptide digest.
        """
        self._page(limit, offset)
        accession = self._search_text(accession, "accession")
        fragment = self._search_text(
            peptide_fragment, "peptide_fragment", minimum=3
        )
        if bond0 is not None and (type(bond0) is not int or bond0 < 0):
            raise ValueError("bond0 must be a nonnegative integer")
        if type(hide_decoys) is not bool:
            raise ValueError("hide_decoys must be boolean")

        filters, params = [], []
        if accession is not None:
            filters.append("INSTR(UPPER(p.accession), UPPER(?)) > 0")
            params.append(accession)
        if fragment is not None:
            filters.append("""
                EXISTS (
                    SELECT 1 FROM event ev
                    JOIN evidence d ON d.event_id = ev.event_id
                    JOIN mapping m ON m.mapping_id = d.mapping_id
                    JOIN peptidoform pf
                      ON pf.peptidoform_id = m.peptidoform_id
                    WHERE ev.site_id = s.site_id
                      AND INSTR(UPPER(pf.sequence), UPPER(?)) > 0
                )
            """)
            params.append(fragment)
        if bond0 is not None:
            filters.append("s.bond0 = ?")
            params.append(bond0)
        if hide_decoys:
            # Unknown reference identity is retained rather than silently
            # labelled a target protein.
            filters.append("(p.is_decoy IS NULL OR p.is_decoy = 0)")

        where = "WHERE " + " AND ".join(filters) if filters else ""
        sql = f"""
            WITH selected AS MATERIALIZED (
                SELECT s.site_id, s.protein_id, s.reference_source_id,
                       s.bond0, p.accession, p.description, p.is_decoy
                FROM site s
                LEFT JOIN protein p
                  ON p.protein_id = s.protein_id
                 AND p.source_id = s.reference_source_id
                {where}
                ORDER BY COALESCE(p.accession, s.protein_id),
                         s.bond0, s.site_id
                LIMIT ? OFFSET ?
            ),
            event_stats AS (
                SELECT ev.site_id, COUNT(*) AS n_events,
                       GROUP_CONCAT(DISTINCT ev.end_class) AS end_classes
                FROM event ev
                JOIN selected s ON s.site_id = ev.site_id
                GROUP BY ev.site_id
            ),
            evidence_stats AS (
                SELECT ev.site_id, COUNT(*) AS n_evidence_records,
                       COUNT(DISTINCT d.psm_id) AS n_distinct_psm_ids
                FROM selected s
                JOIN event ev ON ev.site_id = s.site_id
                JOIN evidence d ON d.event_id = ev.event_id
                GROUP BY ev.site_id
            )
            SELECT s.*, COALESCE(es.n_events, 0) AS n_events,
                   COALESCE(ds.n_evidence_records, 0) AS n_evidence_records,
                   COALESCE(ds.n_distinct_psm_ids, 0) AS n_distinct_psm_ids,
                   es.end_classes
            FROM selected s
            LEFT JOIN event_stats es ON es.site_id = s.site_id
            LEFT JOIN evidence_stats ds ON ds.site_id = s.site_id
            ORDER BY COALESCE(s.accession, s.protein_id),
                     s.bond0, s.site_id
        """
        with self.connect() as con:
            rows = [
                dict(row)
                for row in con.execute(sql, (*params, limit, offset))
            ]
        for row in rows:
            row["end_classes"] = sorted(
                (row["end_classes"] or "").split(",")
            ) if row["end_classes"] else []
        return rows

    def site_context(self, site_id, flank=8):
        """Locate a bond in its *matching source* protein sequence.

        bond0 is the count of residues to the left of a bond. At an internal
        bond, P1 is sequence[bond0-1] and P1' is sequence[bond0].
        """
        if not isinstance(site_id, str) or not site_id:
            raise ValueError("site_id must be nonempty text")
        if type(flank) is not int or not 1 <= flank <= 30:
            raise ValueError("flank must be an integer from 1 to 30")
        sql = """
            SELECT s.site_id, s.protein_id, s.reference_source_id,
                   s.bond0, p.protein_id AS found_protein_id,
                   p.accession, p.description, p.sequence, p.is_decoy
            FROM site s
            LEFT JOIN protein p
              ON p.protein_id = s.protein_id
             AND p.source_id = s.reference_source_id
            WHERE s.site_id = ?
        """
        with self.connect() as con:
            hit = con.execute(sql, (site_id,)).fetchone()
        if hit is None:
            return None

        result = dict(hit)
        sequence = result.pop("sequence")
        found_protein = result.pop("found_protein_id")
        result.update({
            "context_status": None,
            "sequence_length": None,
            "left_flank": None,
            "right_flank": None,
            "P1": None,
            "P1_prime": None,
            "cleavage_pair": None,
        })
        if found_protein is None:
            result["context_status"] = "reference_not_found"
            return result
        if not isinstance(sequence, str) or not sequence:
            result["context_status"] = "sequence_unavailable"
            return result

        result["sequence_length"] = len(sequence)
        bond = result["bond0"]
        if type(bond) is not int or not 0 <= bond <= len(sequence):
            result["context_status"] = "bond_out_of_range"
            return result

        result.update({
            "context_status": "sequence_located",
            "left_flank": sequence[max(0, bond - flank):bond],
            "right_flank": sequence[bond:bond + flank],
            "P1": sequence[bond - 1] if bond > 0 else None,
            "P1_prime": sequence[bond] if bond < len(sequence) else None,
        })
        result["cleavage_pair"] = (
            f'{result["P1"] or "∅"}|{result["P1_prime"] or "∅"}'
        )
        return result

    def site_stats(self, site_id):
        """Exact-site counts for navigation by ID, without page dependence."""
        if not isinstance(site_id, str) or not site_id:
            raise ValueError("site_id must be nonempty text")
        sql = """
            SELECT s.site_id,
                   COUNT(DISTINCT ev.event_id) AS n_events,
                   COUNT(d.event_id) AS n_evidence_records,
                   COUNT(DISTINCT d.psm_id) AS n_distinct_psm_ids
            FROM site s
            LEFT JOIN event ev ON ev.site_id = s.site_id
            LEFT JOIN evidence d ON d.event_id = ev.event_id
            WHERE s.site_id = ?
            GROUP BY s.site_id
        """
        with self.connect() as con:
            row = con.execute(sql, (site_id,)).fetchone()
        return dict(row) if row else None

    def event_evidence_display(self, event_id, limit=50, offset=0):
        """Evidence-level rows with peptide and upstream PSM annotations.

        No aggregation: distinct mapping attributions remain distinct rows.
        """
        self._page(limit, offset)
        if not isinstance(event_id, str) or not event_id:
            raise ValueError("event_id must be nonempty text")
        sql = """
            SELECT d.event_id, d.mapping_id, d.psm_id,
                   d.attribution_ordinal, d.evidence_status, d.reason_code,
                   m.peptidoform_id, pf.sequence AS peptide_sequence,
                   pf.proforma, pf.proforma_status,
                   m.start1, m.end1, m.left_tryptic, m.right_tryptic,
                   m.rule_id, psm.run_id, psm.source_locator, psm.charge
            FROM evidence d
            LEFT JOIN mapping m ON m.mapping_id = d.mapping_id
            LEFT JOIN peptidoform pf
              ON pf.peptidoform_id = m.peptidoform_id
            LEFT JOIN psm ON psm.psm_id = d.psm_id
            WHERE d.event_id = ?
            ORDER BY d.psm_id, d.attribution_ordinal, d.mapping_id
            LIMIT ? OFFSET ?
        """
        with self.connect() as con:
            return [
                dict(row)
                for row in con.execute(sql, (event_id, limit, offset))
            ]

    def event_class_totals(self):
        """Describe recorded classes, including fully tryptic where present."""
        sql = """
            SELECT end_class, COUNT(*) AS n_events,
                   COUNT(DISTINCT site_id) AS n_distinct_sites
            FROM event
            GROUP BY end_class
            ORDER BY n_events DESC, end_class
        """
        with self.connect() as con:
            return [dict(row) for row in con.execute(sql)]
