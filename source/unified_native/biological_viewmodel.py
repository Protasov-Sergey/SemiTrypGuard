"""Human-oriented Stage 3.3 adapter; retains Stage 3.2 export provenance."""

import io
import re
import zipfile

from .biological_reader import BiologicalAtlasReader
from .studio_viewmodel import StudioViewModel


class BiologicalViewModel(StudioViewModel):
    def __init__(self, db, expected_sha, revision):
        self.atlas = BiologicalAtlasReader(db, expected_sha, revision)
        self.expected_sha = expected_sha
        self.revision = revision

    def annotated_sites(self, **filters):
        return self.atlas.annotated_sites(**filters)

    def site_context(self, site_id, flank=8):
        return self.atlas.site_context(site_id, flank)

    def site_stats(self, site_id):
        return self.atlas.site_stats(site_id)

    def event_evidence_display(self, event_id, offset=0):
        return self.atlas.event_evidence_display(
            event_id, limit=50, offset=offset
        )

    def event_class_totals(self):
        return self.atlas.event_class_totals()

    def export_csv_json_zip(self, label, records, stem):
        """Package the exact page-only CSV and provenance JSON in one download.

        This is presentation-only: neither the underlying rows nor the frozen
        Stage 3.2 serializers are altered. Names are single safe path segments.
        """
        if not isinstance(stem, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", stem):
            raise ValueError("Export filename must be a safe basename")

        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(f"{stem}.csv", self.export_csv(records).encode("utf-8-sig"))
            archive.writestr(f"{stem}.json", self.export_json(label, records).encode("utf-8"))
        return buffer.getvalue()
