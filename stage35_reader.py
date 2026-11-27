"""Stage 3.5 descriptive, site-weighted cleavage motif exploration.

The native SQLite is opened by the verified Stage 3.4 read-only reader. Each
physical site is counted at most once within a requested recorded event class.
Only a source-matched protein sequence supplies a residue context. Neither a
peptide identification nor a sequence motif assigns a protease or a p-value.
"""

from collections import Counter
import re

from stage34_reader import CleavageExplorerReader


POSITIONS = ("P4", "P3", "P2", "P1", "P1'", "P2'", "P3'", "P4'")
MAX_SITE_ROWS = 50_000


def _pattern_tokens(side):
    """One token per *residue position*, including the two-character !F."""
    tokens = re.findall(r"![A-Z]|[A-Z]", side)
    if "".join(tokens) != side:
        raise ValueError(
            "Motif accepts letters, X (any residue), and !F (any except F)"
        )
    return tokens


def parse_motif(value):
    """Normalize a bond-anchored pattern, e.g. F|X, RQ|, or F|!F.

    `X` follows standard motif notation: any single observed amino acid,
    including an amino acid used at another fixed position. `!F` explicitly
    excludes F at its own position. Old `*` patterns are accepted solely as a
    backwards-compatible spelling and normalized to `X` in the view/export.
    """
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Motif must be text")
    value = value.strip().upper().replace("*", "X")
    if not value:
        return None
    if value.count("|") != 1:
        raise ValueError(
            "Include one cleavage bond '|', e.g. F|S, F|, |S, F|X or F|!F"
        )
    left, right = value.split("|")
    left_tokens, right_tokens = _pattern_tokens(left), _pattern_tokens(right)
    if not left_tokens and not right_tokens:
        raise ValueError("Motif must specify at least one residue")
    if max(len(left_tokens), len(right_tokens)) > 4:
        raise ValueError("Motif accepts at most four residue positions per side")
    return value


def motif_matches(sequence, bond0, pattern):
    """Match physical residue positions; missing termini match neither X nor !F."""
    if pattern is None:
        return True
    pattern = pattern.replace("*", "X")  # Legacy direct callers remain supported.
    left, right = pattern.split("|")
    lt, rt = _pattern_tokens(left), _pattern_tokens(right)
    if bond0 < len(lt) or len(sequence) - bond0 < len(rt):
        return False
    observed_left = sequence[bond0 - len(lt):bond0]
    observed_right = sequence[bond0:bond0 + len(rt)]

    def fits(token, observed):
        if token == "X":
            return True
        if token.startswith("!"):
            return observed != token[1]
        return token == observed

    return all(fits(t, r) for t, r in zip(lt, observed_left)) and all(
        fits(t, r) for t, r in zip(rt, observed_right)
    )


class CleavageMotifReader(CleavageExplorerReader):
    def motif_catalog(self, event_class="semi_N", protein_query=None,
                      motif=None, hide_decoys=True):
        """Return complete site set, QC coverage, and eight-position counts.

        Positions in the logo use only complete P4–P4' windows, all with the
        same denominator. Nonterminal partial contexts remain in the site
        results and status totals, but cannot bias a complete-window logo.
        """
        event_class = self._search_text(event_class, "event_class")
        protein_query = self._search_text(protein_query, "protein_query")
        motif = parse_motif(motif)
        if type(hide_decoys) is not bool:
            raise ValueError("hide_decoys must be boolean")

        terms = [
            "EXISTS (SELECT 1 FROM event ev WHERE ev.site_id = s.site_id "
            "AND (? IS NULL OR ev.end_class = ?))"
        ]
        params = [event_class, event_class]
        if protein_query:
            terms.append(
                "(INSTR(UPPER(p.accession), UPPER(?)) > 0 "
                "OR INSTR(UPPER(p.description), UPPER(?)) > 0)"
            )
            params.extend([protein_query, protein_query])
        if hide_decoys:
            # Missing reference/decoy metadata stays unknown, never target.
            terms.append("(p.is_decoy IS NULL OR p.is_decoy = 0)")

        sql = f"""
            SELECT s.site_id, s.protein_id, s.reference_source_id,
                   s.bond0, p.protein_id AS found_protein_id,
                   p.accession, p.description, p.is_decoy, p.sequence
            FROM site s
            LEFT JOIN protein p ON p.protein_id = s.protein_id
                               AND p.source_id = s.reference_source_id
            WHERE {' AND '.join(terms)}
            ORDER BY COALESCE(p.accession, s.protein_id),
                     s.reference_source_id, s.bond0, s.site_id
            LIMIT ?
        """
        with self.connect() as con:
            source = [dict(row) for row in con.execute(
                sql, (*params, MAX_SITE_ROWS + 1)
            )]
        if len(source) > MAX_SITE_ROWS:
            raise ValueError(
                f"More than {MAX_SITE_ROWS:,} sites: narrow the protein/class filter "
                "before computing a complete motif profile"
            )

        records = []
        for raw in source:
            seq = raw.pop("sequence")
            found = raw.pop("found_protein_id")
            bond = raw["bond0"]
            raw.update({
                "context_status": None, "window_status": None,
                "sequence_length": len(seq) if isinstance(seq, str) else None,
                "left_flank": None, "right_flank": None,
                "cleavage_pair": None, "window_P4_P4p": None,
            })
            if found is None:
                raw["context_status"] = "reference_not_found"
            elif not isinstance(seq, str) or not seq:
                raw["context_status"] = "sequence_unavailable"
            elif not seq.isascii() or not re.fullmatch(r"[A-Za-z]+", seq):
                raw["context_status"] = "nonletter_protein_sequence"
            elif type(bond) is not int or not 0 <= bond <= len(seq):
                raw["context_status"] = "bond_out_of_range"
            else:
                seq = seq.upper()
                if not motif_matches(seq, bond, motif):
                    continue
                left = seq[max(0, bond - 4):bond]
                right = seq[bond:bond + 4]
                raw["context_status"] = "sequence_located"
                raw["left_flank"] = left
                raw["right_flank"] = right
                raw["cleavage_pair"] = (
                    (seq[bond - 1] if bond else "∅") + "|" +
                    (seq[bond] if bond < len(seq) else "∅")
                )
                raw["window_P4_P4p"] = left.rjust(4, "∅") + "|" + right.ljust(4, "∅")
                raw["window_status"] = (
                    "full_window" if len(left) == len(right) == 4
                    else "terminal_boundary" if bond in (0, len(seq))
                    else "partial_window"
                )
            if motif is None or raw["context_status"] == "sequence_located":
                records.append(raw)

        full = [r for r in records if r["window_status"] == "full_window"]
        counts = [Counter() for _ in POSITIONS]
        for row in full:
            letters = row["left_flank"] + row["right_flank"]
            for i, residue in enumerate(letters):
                counts[i][residue] += 1

        frequencies = [
            {
                "position": pos, "residue": residue, "site_count": n,
                "fraction": n / len(full), "denominator_sites": len(full),
            }
            for pos, bucket in zip(POSITIONS, counts)
            for residue, n in sorted(bucket.items(), key=lambda item: (-item[1], item[0]))
        ]
        statuses = Counter(row["context_status"] for row in records)
        windows = Counter(row["window_status"] for row in records)
        return {
            "filters": {
                "event_class": event_class, "protein_query": protein_query,
                "motif": motif, "hide_decoys": hide_decoys,
            },
            "n_candidate_sites_before_motif": len(source),
            "n_selected_distinct_physical_sites": len(records),
            "n_distinct_source_scoped_proteins": len({
                (r["protein_id"], r["reference_source_id"]) for r in records
            }),
            "n_full_window_sites": len(full),
            "n_partial_window_sites": windows["partial_window"],
            "n_terminal_boundary_sites": windows["terminal_boundary"],
            "context_status_counts": dict(sorted(statuses.items())),
            "records": records,
            "frequencies": frequencies,
            "position_denominator": "complete_P4_to_P4_prime_windows_only",
            "weighting": "one_distinct_physical_site_per_selected_class",
            "inferential_status": "descriptive_only_no_protease_assignment",
        }
