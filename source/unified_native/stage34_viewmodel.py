"""Stage 3.4 adapter, preserving Stage 3.2/3.3 serializers untouched."""

import io
import json
import re
import zipfile

from .biological_viewmodel import BiologicalViewModel
from .stage34_reader import CleavageExplorerReader


class CleavageExplorerViewModel(BiologicalViewModel):
    def __init__(self, db, expected_sha, revision):
        super().__init__(db, expected_sha, revision)
        self.atlas = CleavageExplorerReader(db, expected_sha, revision)

    def explorer_sites(self, **filters):
        return self.atlas.explorer_sites(**filters)

    def count_explorer_sites(self, **filters):
        return self.atlas.count_explorer_sites(**filters)

    def protein_track(self, site_id, limit=500):
        return self.atlas.protein_track(site_id, limit)

    def events_for_site(self, site_id, event_class=None, limit=25, offset=0):
        return self.atlas.events_for_site(site_id, event_class, limit, offset)

    def count_events_for_site(self, site_id, event_class=None):
        return self.atlas.count_events_for_site(site_id, event_class)

    def export_filtered_page_zip(self, label, records, stem, view_filters):
        """CSV and provenance JSON from one displayed page, with view state.

        The legacy export methods remain byte-for-byte unchanged. Filtering
        parameters are recorded separately from scientific source metadata.
        """
        if not isinstance(stem, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", stem):
            raise ValueError("Export filename must be a safe basename")
        if not isinstance(view_filters, dict):
            raise ValueError("View filters must be a dictionary")
        provenance = json.loads(self.export_json(label, records))
        provenance["view_filters"] = dict(view_filters)
        provenance["count_scope"] = (
            "selected_event_class_if_filtered; "
            "distinct_psm_ids_are_not_independent_replicates"
        )
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as out:
            out.writestr(
                f"{stem}.csv", self.export_csv(records).encode("utf-8-sig")
            )
            out.writestr(
                f"{stem}.json",
                json.dumps(provenance, indent=2, ensure_ascii=False).encode("utf-8"),
            )
        return data.getvalue()
