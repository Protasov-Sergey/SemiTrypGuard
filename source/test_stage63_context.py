"""RC1.3 regressions for record-level taxonomy and the production reporting route."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile

import product_reporting as reporting
import stage63_context as context
import stage63_evidence as evidence
import stage63_external_export as export
import stage63_ui as ui
from test_stage63 import cand
from test_stage63_external_export import Capture, s, tsv
from unified_native.stage41_2_ui import load_bundle


class TaxonomyTests(unittest.TestCase):
    def test_mixed_records_on_one_triple(self):
        sites = [s('s', 'p')]
        records = [
            dict(cand(typ='other'), external_taxonomy_id=9606),
            dict(cand(), external_taxonomy_id=9913),
            dict(cand(typ='other'), external_taxonomy_id='invalid'),
        ]
        full = evidence.Evidence(sites, records)
        human, trace = context.project(full, records, 'Human')
        self.assertEqual(human.coverage(), [0, 0, 1, 0])
        self.assertEqual(human.links(evidence.LEVELS[2]), {})
        for organism, expected in [('Human', '9606'), ('Other organisms', '9913'),
                                   ('Unknown', '')]:
            projected, trace = context.project(full, records, organism)
            result = export.build_export(projected, evidence.LEVELS[1], 'unknown', trace,
                                         {'substrate_organism': organism})
            rows = tsv(result)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['taxonomy_id'], expected)
            self.assertEqual(len(json.loads(rows[0]['included_merops_records_json'])), 1)
        self.assertEqual(full.coverage(), [0, 0, 0, 1])

    @unittest.skipUnless(os.environ.get('STG_TEST_ANNOTATION'), 'PXD049007 archive required')
    def test_pxd049007_coverage_and_string_transition(self):
        path = Path(os.environ['STG_TEST_ANNOTATION'])
        from hashlib import sha256
        digest = sha256(path.read_bytes()).hexdigest()
        with zipfile.ZipFile(path) as archive:
            manifest = json.loads(archive.read('manifest.json'))
        data = Capture()
        metrics, notices = [], []
        data.metric = lambda label, value: metrics.append((label, value))
        data.info = notices.append
        def render():
            reporting.render_biology(data, None, manifest['native_sha256'],
                                     manifest['scientific_revision'], path, digest, load_bundle)
        with patch.object(ui, 'figure', return_value=None):
            render()
            self.assertEqual(metrics[-1], ('Exact matches', '943 / 7,504'))
            data.session_state['stg63_substrate_organism'] = 'Human'
            render()
            self.assertEqual(metrics[-1], ('Exact matches', '935 / 7,504'))
            data.session_state.update(stg_g_biology_view='Matrix',
                                      stg_g_protease_level=evidence.LEVELS[2],
                                      stg63_substrate_organism='All organisms')
            render()
            data.choose('Protease', 'C13.004')
            for organism, count in [('All organisms', 1), ('Human', 0), ('All organisms', 1)]:
                data.session_state['stg63_substrate_organism'] = organism
                render()
                payload, options = data.downloads['Protein IDs (TXT)']
                sidecar = json.loads(data.downloads['Provenance (JSON)'][0])
                self.assertEqual(sidecar['unique_associations'], count)
                self.assertEqual(sidecar['selected_merops_code'], 'C13.004')
                self.assertEqual(payload, b'P02769\n' if count else b'')
                self.assertEqual(options['disabled'], not count)
            self.assertTrue(any('No associations for C13.004' in msg and 'Human' in msg
                                for msg in notices))
        self.assertEqual(sha256(path.read_bytes()).hexdigest(), digest)
