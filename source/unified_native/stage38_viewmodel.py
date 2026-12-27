"""Stage 3.8 motif explorer, with unambiguous full-data provenance exports."""

import io
import json
import re
import zipfile

from .stage37_viewmodel import CleavageProtocolViewModel
from .stage38_reader import MotifExplorerReader


class MotifExplorerViewModel(CleavageProtocolViewModel):
    def __init__(self, db, expected_sha, revision):
        super().__init__(db, expected_sha, revision)
        self.explorer = MotifExplorerReader(db, expected_sha, revision)

    def explore_motifs(self, catalog, settings=None, query_motif=None, baseline=None):
        return self.explorer.explore(catalog, settings, query_motif, baseline)

    def export_explorer_zip(self, exploration, stem="stg_stage38_motif_explorer"):
        if not isinstance(stem, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", stem):
            raise ValueError("Unsafe export stem")
        required = (
            "filters", "protocol_settings", "pair_rows", "observed_profile",
            "reference_profile", "matching_sites", "position_rows",
            "excluded_sites", "protein_opportunities", "inspected_motif",
            "expected_query_sites_exact", "n_eligible_observed_sites",
        )
        if not isinstance(exploration, dict) or not all(
                key in exploration for key in required):
            raise ValueError("Complete Stage 3.8 motif exploration required")
        meta = {
            "stage": "3.8_dev_motif_explorer",
            "source_sqlite_sha256": self.expected_sha,
            "scientific_revision": self.revision,
            "dataset": self.overview()["dataset_scope"],
            "data_type": "identification_only",
            "inferential_status": "descriptive_only_no_pvalues_or_protease_assignment",
            "ms_observability_calibrated": False,
            "experimental_null_validated": False,
            "protease_assignment": "unsupported",
            "discovery_baseline": exploration["discovery_baseline"],
            "filters_for_baseline": exploration["filters"],
            "inspected_motif": exploration["inspected_motif"],
            "protocol_settings": exploration["protocol_settings"],
            "counts": {
                key: value for key, value in exploration.items()
                if key.startswith("n_") or key in (
                    "expected_query_sites_exact", "observed_query_fraction",
                    "expected_query_fraction", "query_difference_percentage_points",
                    "query_observed_to_expected_ratio",
                )
            },
            "limitations": exploration["unvalidated_assumptions"],
            "weighting": (
                "For each eligible observed site, its exact source protein and "
                "optional tryptic-proximity stratum supplies reference bonds; "
                "each bond in that stratum receives weight observed_n/reference_n."
            ),
            "important": (
                "The inspected motif is NOT used to select the baseline or "
                "its denominator. Expected sites are fractional descriptive "
                "weights, not experimentally detected peptides or probabilities."
            ),
            "export_scope": "full_eligible_motif_matches_plus_all_pair_cells",
            "tables": (
                "pair_comparison", "motif_summary", "matching_sites",
                "observed_profile", "reference_profile",
                "position_comparison", "excluded_sites", "protein_opportunities",
            ),
        }
        tables = (
            ("pair_comparison", exploration["pair_rows"]),
            ("motif_summary", [{
                "inspected_motif": exploration["inspected_motif"],
                "n_eligible_observed_sites": exploration["n_eligible_observed_sites"],
                "n_query_observed_sites": exploration["n_query_observed_sites"],
                "n_query_reference_bonds": exploration["n_query_reference_bonds"],
                "expected_query_sites_exact": exploration["expected_query_sites_exact"],
                "observed_query_fraction": exploration["observed_query_fraction"],
                "expected_query_fraction": exploration["expected_query_fraction"],
                "difference_percentage_points": exploration["query_difference_percentage_points"],
                "observed_to_expected_ratio": exploration["query_observed_to_expected_ratio"],
            }]),
            ("matching_sites", exploration["matching_sites"]),
            ("observed_profile", exploration["observed_profile"]),
            ("reference_profile", exploration["reference_profile"]),
            ("position_comparison", exploration["position_rows"]),
            ("excluded_sites", exploration["excluded_sites"]),
            ("protein_opportunities", exploration["protein_opportunities"]),
        )
        bundle = io.BytesIO()
        with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                f"{stem}_manifest.json",
                json.dumps(meta, indent=2, ensure_ascii=False, allow_nan=False),
            )
            for name, rows in tables:
                archive.writestr(
                    f"{stem}_{name}.csv",
                    self.export_csv(rows).encode("utf-8-sig"),
                )
                archive.writestr(
                    f"{stem}_{name}.json",
                    json.dumps(
                        {"metadata": meta, "table": name, "records": rows},
                        ensure_ascii=False, indent=2, allow_nan=False,
                    ),
                )
        return bundle.getvalue()
