"""Stage 3.7 read-only protocol sensitivity and full-provenance exports."""

import io
import json
import re
import zipfile

from .stage36_viewmodel import CleavageBackgroundViewModel
from .stage37_reader import CleavageProtocolReader, ProtocolSettings


class CleavageProtocolViewModel(CleavageBackgroundViewModel):
    def __init__(self, db, expected_sha, revision):
        super().__init__(db, expected_sha, revision)
        self.protocol = CleavageProtocolReader(db, expected_sha, revision)

    def protocol_comparison(self, catalog, settings=None):
        return self.protocol.protocol_comparison(catalog, settings)

    def export_protocol_zip(self, comparison, stem="stg_stage37_protocol"):
        if not isinstance(stem, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", stem):
            raise ValueError("Unsafe export stem")
        keys = (
            "filters", "protocol_settings", "comparison_rows", "opportunity_proteins",
            "selected_full_sites", "excluded_full_sites", "excluded_reasons",
            "n_observed_complete_sites", "n_observed_complete_sites_before_eligibility",
        )
        if not isinstance(comparison, dict) or not all(k in comparison for k in keys):
            raise ValueError("Complete Stage 3.7 comparison required")
        meta = {
            "stage": "3.7_dev_protocol_aware_background",
            "source_sqlite_sha256": self.expected_sha,
            "scientific_revision": self.revision,
            "data_type": "identification_only",
            "dataset": self.overview()["dataset_scope"],
            "inferential_status": "descriptive_sequence_eligibility_sensitivity_no_pvalues",
            "experimental_null_validated": False,
            "ms_observability_calibrated": False,
            "protease_assignment": "unsupported",
            "background_type": comparison["background_type"],
            "background_sampling": comparison["background_sampling"],
            "filters": comparison["filters"],
            "protocol_settings": comparison["protocol_settings"],
            "counts": {k: v for k, v in comparison.items() if k.startswith("n_")},
            "excluded_reasons": comparison["excluded_reasons"],
            "limitations": comparison["unvalidated_assumptions"],
            "export_scope": "all_eligible_and_excluded_selected_complete_sites_not_display_page",
            "tables": (
                "position_comparison", "protein_opportunities",
                "eligible_sites", "excluded_sites",
            ),
        }
        files = {f"{stem}_manifest.json": json.dumps(
            meta, ensure_ascii=False, indent=2, allow_nan=False,
        ).encode("utf-8")}
        for label, key in (
            ("position_comparison", "comparison_rows"),
            ("protein_opportunities", "opportunity_proteins"),
            ("eligible_sites", "selected_full_sites"),
            ("excluded_sites", "excluded_full_sites"),
        ):
            rows = comparison[key]
            files[f"{stem}_{label}.csv"] = self.export_csv(rows).encode("utf-8-sig")
            files[f"{stem}_{label}.json"] = json.dumps(
                {"metadata": meta, "table": label, "records": rows},
                ensure_ascii=False, indent=2, allow_nan=False,
            ).encode("utf-8")
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        return out.getvalue()
