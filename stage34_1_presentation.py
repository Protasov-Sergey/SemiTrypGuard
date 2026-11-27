"""Stage 3.4.1: compact human-facing tables; never mutate exported records.

These functions alter *display only*. Source-specific accessions, full PSM IDs,
attribution ordinals, and null annotation states remain untouched in storage
and in the inherited scientific/provenance serializers.
"""

import re


def protein_name(accession, description):
    """Prefer the recorded gene label; retain a useful accession fragment."""
    accession = accession if isinstance(accession, str) else ""
    description = description if isinstance(description, str) else ""
    uniprot = accession.split("|")
    primary_accession = (
        uniprot[1] if len(uniprot) == 3 and uniprot[0] in {"sp", "tr"}
        else accession
    )
    gene = re.search(r"(?:^|\s)GN=([^\s]+)", description)
    if gene:
        name = gene.group(1)
        return f"{name} · {primary_accession}" if primary_accession else name
    return primary_accession or "Unresolved protein reference"


def short_identifier(raw):
    """Readable UI shorthand; intentionally not a reversible identifier."""
    if raw is None:
        return "Not recorded"
    value = str(raw)
    if len(value) <= 25:
        return value
    # Preserve the source ID namespace and sufficiently much of both ends.
    head, sep, remainder = value.partition(":")
    if sep and 0 < len(head) <= 12:
        return f"{head}:{remainder[:7]}…{remainder[-6:]}"
    return f"{value[:10]}…{value[-6:]}"


def annotation_text(value):
    """An unrecorded ProForma is not the same as an unmodified peptide."""
    return "Not recorded" if value is None or value == "" else value


def site_table_rows(rows):
    """Compact table; the original `rows` still supply the CSV/JSON exports."""
    result = []
    for record in rows:
        protein = protein_name(record.get("accession"), record.get("description"))
        if record.get("is_decoy") == 1:
            protein += " [DECOY]"
        elif record.get("is_decoy") is None:
            protein += " [status unknown]"
        result.append({
            "Protein": protein,
            "Bond": record["bond0"],
            "Classes": ", ".join(record.get("end_classes") or []),
            "PSM IDs": record["n_distinct_psm_ids"],
            "Evidence": record["n_evidence_records"],
            "Events": record["n_events"],
        })
    return result


def evidence_table_rows(rows):
    """Compact table with no raw provenance columns in the primary viewport."""
    return [
        {
            "Peptide": record.get("peptide_sequence") or "Not recorded",
            "Residues": (
                f'{record["start1"]}–{record["end1"]}'
                if record.get("start1") is not None
                and record.get("end1") is not None else "Not recorded"
            ),
            "Run": record.get("run_id") or "Not recorded",
            "PSM": short_identifier(record.get("psm_id")),
            "Evidence status": record.get("evidence_status") or "Not recorded",
        }
        for record in rows
    ]


def evidence_detail_rows(rows):
    """Transparent original fields, including full IDs and null annotations."""
    return [
        {
            "Full PSM ID": record.get("psm_id"),
            "Mapping ID": record.get("mapping_id"),
            "Attribution ordinal": record.get("attribution_ordinal"),
            "ProForma": annotation_text(record.get("proforma")),
            "ProForma status": annotation_text(record.get("proforma_status")),
            "Charge": record.get("charge"),
            "Source locator": record.get("source_locator"),
            "Evidence status": record.get("evidence_status"),
            "Reason code": record.get("reason_code"),
        }
        for record in rows
    ]
