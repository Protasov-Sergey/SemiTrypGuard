"""Stage 3.6 exact opportunity comparison and lossless audited export."""

import io
import json
import re
import zipfile

from .stage35_viewmodel import CleavageMotifViewModel
from .stage36_reader import CleavageOpportunityReader


class CleavageBackgroundViewModel(CleavageMotifViewModel):
    def __init__(self, db, expected_sha, revision):
        super().__init__(db, expected_sha, revision)
        self.opportunities = CleavageOpportunityReader(db, expected_sha, revision)

    def opportunity_comparison(self, catalog):
        return self.opportunities.opportunity_comparison(catalog)

    def export_opportunity_zip(self, comparison, stem="stg_stage36_opportunity"):
        if not isinstance(stem, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", stem):
            raise ValueError("Export filename must be a safe basename")
        if not isinstance(comparison, dict) or not all(
            k in comparison for k in (
                "filters", "comparison_rows", "opportunity_proteins", "selected_full_sites",
                "n_observed_complete_sites", "n_motif_constrained_opportunities",
            )
        ):
            raise ValueError("A complete Stage 3.6 comparison is required")
        metadata = {
            "stage": "3.6_dev_background_aware_motif",
            "source_sqlite_sha256": self.expected_sha,
            "scientific_revision": self.revision,
            "dataset": self.overview()["dataset_scope"],
            "data_type": "identification_only",
            "inferential_status": "descriptive_composition_only_no_pvalues",
            "background_type": comparison["background_type"],
            "background_sampling": comparison["background_sampling"],
            "experimental_null_validated": False,
            "protease_assignment": "unsupported",
            "export_scope": "all_selected_complete_window_sites_not_page",
            "filters": comparison["filters"],
            "n_observed_complete_sites": comparison["n_observed_complete_sites"],
            "n_selected_source_scoped_proteins": comparison["n_selected_source_scoped_proteins"],
            "n_all_internal_bond_opportunities": comparison["n_all_internal_bond_opportunities"],
            "n_motif_constrained_opportunities": comparison["n_motif_constrained_opportunities"],
            "n_observed_partial_or_terminal_excluded": (
                comparison["n_observed_partial_or_terminal_excluded"]
            ),
            "limitations": (
                "Uniform internal-bond composition reference only. This does not "
                "model trypsin digestion, peptide availability, analytical "
                "observability, experimental sampling, or biological dependence. "
                "No p-values, protease activities, or endogenous cleavage calls."
            ),
            "tables": ["position_comparison", "protein_opportunities", "complete_sites"],
        }
        content = {
            f"{stem}_manifest.json": json.dumps(
                metadata, ensure_ascii=False, indent=2, allow_nan=False,
            ).encode("utf-8"),
        }
        for name, key in (
            ("position_comparison", "comparison_rows"),
            ("protein_opportunities", "opportunity_proteins"),
            ("complete_sites", "selected_full_sites"),
        ):
            rows = comparison[key]
            content[f"{stem}_{name}.csv"] = self.export_csv(rows).encode("utf-8-sig")
            content[f"{stem}_{name}.json"] = json.dumps(
                {"metadata": metadata, "table": name, "records": rows},
                ensure_ascii=False, indent=2, allow_nan=False,
            ).encode("utf-8")
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for filename, payload in content.items():
                bundle.writestr(filename, payload)
        return out.getvalue()
