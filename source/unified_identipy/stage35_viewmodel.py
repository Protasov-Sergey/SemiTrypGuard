"""Stage 3.5 read-only motif and export adapter; older serializers untouched."""

import io
import json
import re
import zipfile

from .stage34_viewmodel import CleavageExplorerViewModel
from .stage35_reader import CleavageMotifReader


class CleavageMotifViewModel(CleavageExplorerViewModel):
    def __init__(self, db, expected_sha, revision):
        super().__init__(db, expected_sha, revision)
        self.motifs = CleavageMotifReader(db, expected_sha, revision)

    def motif_catalog(self, **filters):
        return self.motifs.motif_catalog(**filters)

    def export_motif_zip(self, catalog, stem="stg_stage35_motif_profile"):
        """Four files with exact site IDs, frequency counts and provenance."""
        if not isinstance(stem, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", stem):
            raise ValueError("Export filename must be a safe basename")
        if not isinstance(catalog, dict) or not all(
            key in catalog for key in ("records", "frequencies", "filters", "n_full_window_sites")
        ):
            raise ValueError("A complete motif catalog is required")

        meta = {
            "stage": "3.5_dev_descriptive_motif",
            "source_sqlite_sha256": self.expected_sha,
            "scientific_revision": self.revision,
            "data_type": "identification_only",
            "inferential_status": "unsupported",
            "motif_interpretation": "descriptive_only_no_protease_assignment",
            "export_scope": "all_matching_sites_not_a_results_page",
            "unit_of_analysis": "distinct_physical_site_within_requested_event_class",
            "logo_denominator": "complete_P4_to_P4_prime_windows_only",
            "filters": catalog["filters"],
            "n_candidate_sites_before_motif": catalog["n_candidate_sites_before_motif"],
            "n_selected_distinct_physical_sites": catalog["n_selected_distinct_physical_sites"],
            "n_full_window_sites": catalog["n_full_window_sites"],
            "context_status_counts": catalog["context_status_counts"],
        }
        contents = {
            f"{stem}_sites.csv": self.export_csv(catalog["records"]).encode("utf-8-sig"),
            f"{stem}_sites.json": json.dumps(
                {**meta, "table": "motif_sites", "records": catalog["records"]},
                ensure_ascii=False, indent=2,
            ).encode("utf-8"),
            f"{stem}_frequencies.csv": self.export_csv(catalog["frequencies"]).encode("utf-8-sig"),
            f"{stem}_frequencies.json": json.dumps(
                {**meta, "table": "position_frequencies", "records": catalog["frequencies"]},
                ensure_ascii=False, indent=2,
            ).encode("utf-8"),
        }
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for name, payload in contents.items():
                bundle.writestr(name, payload)
        return output.getvalue()
