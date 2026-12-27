"""UI polish regression checks; underlying scientific/provenance rows untouched."""

import copy
import io
import json
import sys
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest.mock import patch

import test_biological_reader as fixture_module
from native_reader import sha256
from stage34_viewmodel import CleavageExplorerViewModel
from stage34_1_presentation import (
    annotation_text, evidence_detail_rows, evidence_table_rows,
    protein_name, short_identifier, site_table_rows,
)
from stage34_1_preflight import main as stage34_1_preflight_main


class PresentationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture_module.BiologicalReaderTests()
        self.fixture.setUp()
        self.db = self.fixture.db
        self.digest = self.fixture.digest
        self.model = CleavageExplorerViewModel(self.db, self.digest, "fixture")

    def tearDown(self):
        self.fixture.tearDown()

    def test_gene_label_from_uniprot_reference(self):
        actual = protein_name(
            "sp|A0A075B6P5|KV228_HUMAN",
            "Ig kappa OS=Homo sapiens GN=IGKV2-28 PE=3 SV=1",
        )
        self.assertEqual(actual, "IGKV2-28 · A0A075B6P5")

    def test_gene_appears_only_with_recorded_gene_annotation(self):
        self.assertEqual(protein_name("sp|P12345|FOO_HUMAN", "No GN annotation"),
                         "P12345")
        self.assertEqual(protein_name(None, None),
                         "Unresolved protein reference")
        self.assertEqual(protein_name("P12345", "name GN=KLK7"),
                         "KLK7 · P12345")

    def test_identifier_shorthand_preserves_namespace_but_not_full_string(self):
        full = "PSM:5d14f05adb9c9c1d598023f1a993faca8aa2c5af13facffb871b6558ace5dd95"
        display = short_identifier(full)
        self.assertTrue(display.startswith("PSM:5d14f05"))
        self.assertTrue(display.endswith("5dd95"))
        self.assertLess(len(display), len(full))
        self.assertEqual(short_identifier("PSM1"), "PSM1")
        self.assertEqual(short_identifier(None), "Not recorded")

    def test_none_proforma_is_unknown_not_unmodified(self):
        self.assertEqual(annotation_text(None), "Not recorded")
        self.assertEqual(annotation_text(""), "Not recorded")
        self.assertEqual(annotation_text("PEP[+15.9949]TIDE"),
                         "PEP[+15.9949]TIDE")

    def test_site_table_is_compact_with_explicit_decoy_state(self):
        rows = self.model.explorer_sites(hide_decoys=False)
        view = site_table_rows(rows)
        self.assertEqual(len(rows), len(view))
        self.assertEqual(
            list(view[0]),
            ["Protein", "Bond", "Classes", "PSM IDs", "Evidence", "Events"],
        )
        decoy = next(x for x in view if "DECOY" in x["Protein"])
        self.assertIn("[DECOY]", decoy["Protein"])
        missing = next(x for x in view if "status unknown" in x["Protein"])
        self.assertIn("Unresolved", missing["Protein"])

    def test_evidence_view_retains_support_semantics(self):
        evidence = self.model.event_evidence_display("E1")
        table = evidence_table_rows(evidence)
        self.assertEqual(len(table), 2)
        self.assertEqual(table[0]["PSM"], table[1]["PSM"])
        self.assertEqual(table[0]["Residues"], "4–8")
        self.assertEqual(list(table[0]), [
            "Peptide", "Residues", "Run", "PSM", "Evidence status",
        ])

    def test_full_ids_modification_and_reason_in_advanced_view(self):
        evidence = self.model.event_evidence_display("E1")
        detailed = evidence_detail_rows(evidence)
        self.assertEqual(detailed[0]["Full PSM ID"], "PSM1")
        self.assertEqual(detailed[1]["Attribution ordinal"], 1)
        self.assertEqual(detailed[1]["Reason code"], "ambiguous")
        self.assertEqual(detailed[0]["Mapping ID"], "M1")

    def test_presentation_does_not_change_records_or_zip_exports(self):
        source = self.model.event_evidence_display("E1")
        unchanged = copy.deepcopy(source)
        evidence_table_rows(source)
        evidence_detail_rows(source)
        self.assertEqual(source, unchanged)
        payload = self.model.export_filtered_page_zip(
            "event_evidence_page", source, "stage34_1_evidence_p1",
            {"event_id": "E1", "page": 1},
        )
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            exported = json.loads(archive.read("stage34_1_evidence_p1.json"))
            self.assertEqual(exported["records"], unchanged)
            self.assertEqual(exported["records"][1]["psm_id"], "PSM1")
            self.assertEqual(exported["records"][1]["reason_code"],
                             "ambiguous")
            self.assertIn(b"PSM1", archive.read("stage34_1_evidence_p1.csv"))
        self.assertEqual(sha256(self.db), self.digest)

    def test_real_data_preflight_accepts_the_fixture_without_mutation(self):
        args = ["stage34_1_preflight.py", "--db", str(self.db),
                "--sha256", self.digest, "--revision", "fixture"]
        output = io.StringIO()
        with patch.object(sys, "argv", args), redirect_stdout(output):
            stage34_1_preflight_main()
        self.assertIn("STAGE 3.4.1 READ-ONLY UX PREFLIGHT: PASS",
                      output.getvalue())
        self.assertEqual(sha256(self.db), self.digest)


if __name__ == "__main__":
    unittest.main()
