"""Stage D acceptance cases derived from independent Stage C fixtures.
Recording widgets execute production rendering; not live browser evidence.
"""
import csv, io, json, os, hashlib, zipfile, unittest
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET
from test_stage63_external_export import Capture
import stage63_evidence as E, stage63_context as C, stage63_external_export as X, stage63_ui as U
import product_reporting as P
from unified_native.stage41_2_ui import render_known_sites as native
from unified_identipy.stage41_2_ui import render_known_sites as identipy

class UI(Capture):
    def __init__(self):
        super().__init__();self.buttons={};self.notices=[];self.metrics={};self.tables=[]
    def metric(self,label,value): self.metrics[label]=value
    def info(self,msg):self.notices.append(msg)
    def warning(self,msg):self.notices.append(msg)
    def error(self,msg):raise AssertionError(msg)
    def button(self,label,**kw):self.buttons[label]=kw
    def text_input(self,label,**kw):return self.session_state.get(kw.get('key'),'')
    def dataframe(self,rows,**kw):self.tables.append(rows)
    def rerun(self):raise RuntimeError('rerun')
    def clear(self):self.downloads.clear();self.buttons.clear();self.calls.clear();self.tables.clear();self.notices.clear()

def packet(ui,label,key):
    # Capture stores by label; multiple figure-ready ZIPs share the same label,
    # so use key-indexed capture below.
    with zipfile.ZipFile(io.BytesIO(ui.by_key[key][0])) as z:
        return json.loads(z.read('data.json')),json.loads(z.read('metadata.json')),z.read('figure.svg') if 'figure.svg' in z.namelist() else b''

class KeyUI(UI):
    def __init__(self):super().__init__();self.by_key={}
    def download_button(self,label,data,**kw):
        super().download_button(label,data,**kw);self.by_key[kw['key']]=(data,kw)
    def clear(self):super().clear();self.by_key.clear()

class Regression(unittest.TestCase):
    def test_mixed_organism_levels(self):
        s=dict(site_id='s',protein_id='p',reference_source_id='src',accession='P12345',accession_raw='P12345',uniprot_accession='P12345',accession_normalization_status='bare',status='target_internal_bond',is_decoy=False,external_taxonomy_id=9606,bond0=2,cleavage_pair='A|G')
        def r(t,e,typ,status='exact_sequence_and_site',code='X'):
            return dict(site_id='s',protein_id='p',reference_source_id='src',code=code,mapping_status=status,external_taxonomy_id=t,cleavage_evidence=e,cleavage_type=typ)
        records=[r(9606,'experimental','non-physiological'),r(9913,'experimental','physiological'),r(None,'theoretical','unknown'),r(9913,'experimental','physiological','coordinate_candidate_unconfirmed'),r(10090,'experimental','non-physiological')]
        full=E.Evidence([s],records)
        expected={'All organisms':[(['10090','9606','9913'],True),(['10090','9606','9913'],False),(['9913'],False)],'Human':[(['9606'],False),(['9606'],False),None],'Other organisms':[(['10090','9913'],False),(['10090','9913'],False),(['9913'],False)],'Unknown':[([],True),None,None]}
        for g,cases in expected.items():
            d,trace=C.project(full,records,g)
            for level,want in zip(E.LEVELS,cases):
                with self.subTest(g=g,level=level):
                    out=X.build_export(d,level,'X',trace,{'substrate_organism':g})
                    self.assertEqual(len(out['rows']),int(want is not None))
                    if want is None:self.assertEqual(out['txt'],b'');continue
                    ids,unknown=want;row=out['rows'][0];m=out['metadata']
                    self.assertEqual(json.loads(row['eligible_substrate_taxonomy_ids_json']),ids)
                    self.assertEqual(row['eligible_substrate_taxonomy_unknown'],unknown)
                    self.assertEqual(row['eligible_substrate_taxonomy_multiple'],len(ids)>1)
                    self.assertEqual(m['taxonomy_ids'],ids);self.assertEqual(m['eligible_substrate_taxonomy_ids'],ids)
                    self.assertEqual(m['native_proteins_with_unknown_taxonomy'],int(unknown))
                    self.assertEqual(row['legacy_site_taxonomy_id'],9606)
    @unittest.skipUnless(os.environ.get('STG_TEST_ANNOTATION'),'read-only PXD049007 archive required')
    def test_real_both_routes(self):
        path=Path(os.environ['STG_TEST_ANNOTATION']);dh=hashlib.sha256(path.read_bytes()).hexdigest()
        with zipfile.ZipFile(path) as z:
            m,S=[json.loads(z.read(n+'.json')) for n in ('manifest','sites')]
        sid='SITE:00910d65a5108c1703724dc8b60890cca1e8f5726b159f2cdbe0b14a1fe459ae'
        site=next(x for x in S if x['site_id']==sid)
        class Model:
            def site_context(self,sid,flank):return dict(context_status='sequence_located',sequence_length=site['sequence_length'],accession=site['accession'],bond0=site['bond0'],cleavage_pair=site['cleavage_pair'],left_flank='AAAAAAAA',right_flank='GGGGGGGG')
            def site_stats(self,sid):return {'n_distinct_psm_ids':1}
            def protein_track(self,sid,limit):return {'truncated':False,'sites':[]}
            def count_events_for_site(self,sid):return 0
            def events_for_site(self,sid,limit,offset):return []
        for route in [native,identipy]:
            ui=KeyUI()
            def run(model=None):
                ui.clear();route(ui,model,m['native_sha256'],m['scientific_revision'],path,dh)
            run();self.assertEqual(ui.metrics['Exact matches'],'943 / 7,504')
            ui.session_state['stg63_substrate_organism']='Human';run();self.assertEqual(ui.metrics['Exact matches'],'935 / 7,504')
            ui.session_state.update(stg_g_biology_view='Matrix',stg_g_protease_level=E.LEVELS[2],stg_g_protease_filter='C13.004')
            for g,n in [('All organisms',1),('Human',0),('All organisms',1)]:
                ui.session_state['stg63_substrate_organism']=g;run()
                payload,opts=ui.by_key['stg63_string_txt']
                self.assertEqual(len(payload.splitlines()),n);self.assertEqual(opts['disabled'],not n)
                self.assertEqual(ui.session_state['stg_g_protease_filter'],'C13.004')
                self.assertNotIn('network_data',ui.by_key)
                if not n:self.assertTrue(any('C13.004' in msg and 'Human' in msg for msg in ui.notices))
            ui.session_state.update(stg_g_protease_level=E.LEVELS[1],stg63_substrate_organism='Human')
            run();payload=json.loads(ui.by_key['stg63_string_provenance'][0])
            self.assertEqual(payload['unique_associations'],104);self.assertEqual(payload['distinct_native_proteins'],64)
            for code in ('M12.066','A01.076'):
                ui.session_state['stg_g_protease_filter']=code;run();self.assertTrue(ui.by_key['stg63_string_txt'][1]['disabled'])
            ui.session_state.update(stg_g_protease_filter='C13.004',stg_g_protease_level=E.LEVELS[0],stg63_matrix_size='Compact (5 × 10)')
            run();rows,meta,svg=packet(ui,'','matrix_data');self.assertEqual(meta['substrate_organism'],'Human');self.assertEqual(len(rows),50)
            full,meta,_=packet(ui,'','stg63_all_edges');self.assertEqual(len(full),1105)
            ui.session_state['stg_g_biology_view']='Network';run();self.assertNotIn('matrix_data',ui.by_key);self.assertIn('network_data',ui.by_key)
            self.assertEqual(ui.session_state['stg_g_protease_filter'],'C13.004')
            ui.session_state.update(stg_g_biology_view='Site explorer',stg_g_protease_filter='C01.009',stg41_protein='P29692',stg63_protein=site['protein_id'],stg41_site=sid,stg_g_protease_level=E.LEVELS[1])
            run(Model());rows,meta,svg=packet(ui,'','landscape_data')
            row=next(x for x in rows if x['site_id']==sid)
            self.assertEqual(row['highest_evidence'],2);self.assertEqual(row['merops_codes'],['C01.009'])
            self.assertEqual(meta['association'],'C01.009');self.assertEqual(meta['site_scope'],'Sites with selected evidence')
            root=ET.fromstring(svg)
            marker=next(e for e in root.iter() if e.attrib.get('data-select') and sid in e.attrib['data-select'])
            self.assertIn('Experimental, not classified as physiological',marker.attrib['aria-label'])
            self.assertNotIn('C01.036',svg.decode())
            _,sequence_meta,sequence_svg=packet(ui,'','merops_context_data');self.assertIn(b'<metadata>',sequence_svg);self.assertIn('not taxonomy-filtered',sequence_meta['plot_scope'])
            # Explicit reset must reset analytical context only on user action.
            ui.buttons['Reset analytical context']['on_click']();self.assertNotIn('stg63_substrate_organism',ui.session_state);self.assertNotIn('stg_g_protease_filter',ui.session_state)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),dh)
    def test_synthetic_multi_protease_both_routes(self):
        import tempfile
        from unittest.mock import patch
        site=dict(site_id='s',protein_id='p',reference_source_id='ref',accession='sp|P12345|TEST',uniprot_accession='P12345',status='target_internal_bond',is_decoy=0,bond0=4,cleavage_pair='E|F',semi_N=0,semi_C=1,mapping_status='exact_sequence_and_site',exact_match_count=2,exact_experimental_count=2,exact_experimental_physiological_count=1)
        def record(code,typ):
            return dict(site_id='s',protein_id='p',reference_source_id='ref',code=code,mapping_status='exact_sequence_and_site',cleavage_evidence='experimental',cleavage_type=typ,external_taxonomy_id=9606,protease_real_names=code,Ref='synthetic')
        recs=[record('X','non-physiological'),record('Y','physiological')]
        m=dict(stage='stage41_2_known_sites_v1',annotation_status='completed_descriptive',native_sha256='fixture',scientific_revision='fixture-revision',merops_sha256='fixture-merops',summary=dict(target_site_count=1,exact_sites=1,exact_experimental_sites=1,exact_experimental_physiological_sites=1),table_row_counts=dict(sites=1,cleavage_candidates=2,protease_summary=2,search_metadata=0))
        class Model:
            def site_context(self,sid,flank):return dict(context_status='sequence_located',sequence_length=8,accession='P12345',bond0=4,cleavage_pair='E|F',left_flank='ACDE',right_flank='FGHI')
            def site_stats(self,sid):return {'n_distinct_psm_ids':1}
            def protein_track(self,sid,limit):return {'truncated':False,'sites':[]}
            def count_events_for_site(self,sid):return 1
            def events_for_site(self,sid,limit,offset):return [dict(event_id='ev',end_class='semi_C',n_distinct_psm_ids=1,n_evidence_records=1)]
            def event_evidence_display(self,ev,offset):return [dict(psm_id='psm',mapping_id='mapping',peptide_sequence='ACDE',start1=1,end1=4,end_class='semi_C',reported_alternatives=[],other_mapping_ids=[])]
            def export_filtered_page_zip(self,label,records,stem,view_filters):
                self.filters=view_filters;return b'fixture'
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'fixture.zip'
            with zipfile.ZipFile(path,'w') as z:
                for n,value in [('manifest',m),('sites',[site]),('cleavage_candidates',recs),('protease_summary',[dict(code='X'),dict(code='Y')]),('search_metadata',[])]:z.writestr(n+'.json',json.dumps(value))
            dh=hashlib.sha256(path.read_bytes()).hexdigest()
            for route in [native,identipy]:
                ui=KeyUI();model=Model()
                ui.number_input=lambda *a,**kw:1
                ui.session_state.update(stg_g_biology_view='Site explorer',stg_g_protease_filter='X',stg63_protein='p',stg41_site='s',stg_g_protease_level=E.LEVELS[1])
                with patch.object(E,'checked_tracks',side_effect=lambda model,sid,ev,records:(records,[])):
                    route(ui,model,'fixture','fixture-revision',path,dh)
                rows,meta,svg=packet(ui,'','landscape_data')
                self.assertEqual(rows[0]['highest_evidence'],2);self.assertEqual(rows[0]['merops_codes'],['X'])
                self.assertEqual(meta['selected_merops_code'],'X')
                _,track_meta,_=packet(ui,'','merops_peptide_coverage_data')
                self.assertIn('not taxonomy-filtered',track_meta['plot_scope'])
                self.assertEqual(track_meta['site_scope'],'Sites with selected evidence')
                self.assertEqual(model.filters['selected_merops_code'],'X')
                self.assertIn('not taxonomy-filtered',model.filters['export_scope'])
                P.methods(ui,SimpleNamespace(name='fixture',format='identipy',digest='fixture',revision='fixture-revision',annotation_digest=dh))
                self.assertIn(b'Biological Evidence',ui.by_key['g_methods_export'][0])
                self.assertIn(b'fixture-revision',ui.by_key['g_methods_export'][0])
                self.assertIn(b'Selected merops code: X',ui.by_key['g_methods_export'][0])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),dh)
    def test_graph_event_validation(self):
        state={};edges={('c','p'):{'s':2}}
        self.assertFalse(U.graph_selection(state,['edge','other','p'],edges));self.assertEqual(state,{})
        self.assertTrue(U.graph_selection(state,['edge','c','p'],edges))
        self.assertEqual(state['stg_g_protease_filter'],'c');self.assertEqual(state['stg63_protein'],'p')
        self.assertEqual(state['stg63_event_epoch'],1)
if __name__=='__main__':unittest.main()
