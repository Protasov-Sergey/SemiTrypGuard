"""Offline RC1.2 export regressions; no scientific recomputation."""
import csv, io, json, os, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET
import stage63_evidence as e
import stage63_external_export as x
import stage63_ui as u
import stage63_visual as v
import product_reporting as reporting
from test_stage63 import site, cand
from test_stability import UI

def s(sid,pid,acc='P12345',tax=9606,raw=None):
    raw=raw if raw is not None else ('sp|'+acc+'|EXAMPLE' if acc else 'ambiguous;identifier')
    return dict(site(sid,pid,raw),accession_raw=raw,uniprot_accession=acc,external_taxonomy_id=tax,
                accession_normalization_status='uniprot_fasta_token' if raw.startswith('sp|') else 'bare' if raw==acc else 'unsupported')
def dataset():
    sites=[s('s'+str(i),'p'+str(i),f'P{i:05d}') for i in range(1,16)]
    sites += [s('extra','p1','P00001'),s('iso','iso','P12345-2',10090),
              s('amb','amb',None,None),s('bad','bad','P11111',9606,'P11111;P11112'),s('copy','copy','P00001')]
    records=[cand(r['site_id'],r['protein_id'],'C14.003',typ='other' if i%2 else 'physiological') for i,r in enumerate(sites)]
    records += [cand('s1','p1','C14.003'),cand('s1','p1','OTHER'),cand('s1','p1','THEORETICAL',exp='theoretical')]
    records += [dict(cand('s2','p2','C14.003'),mapping_status='coordinate_candidate_unconfirmed')]
    return e.Evidence(sites,records),records
def tsv(result):
    return list(csv.DictReader(io.StringIO(result['tsv'].decode()),delimiter='\t'))

class Capture(UI):
    def __init__(self):
        super().__init__();self.downloads={};self.warnings=[];self.links=[];self.captions=[]
    def download_button(self,label,data,**kw):self.downloads[label]=(data,kw)
    def warning(self,msg):self.warnings.append(msg)
    def caption(self,msg):self.captions.append(msg)
    def link_button(self,label,url):self.links.append((label,url))

class ExternalExportTests(unittest.TestCase):
    def test_complete_scope_and_trace(self):
        d,r=dataset()
        result=x.build_export(d,e.LEVELS[0],'C14.003',r,{'study_identifier':'fixture'})
        rows=tsv(result);m=result['metadata'];ids=result['txt'].decode().splitlines()
        self.assertEqual(len(rows),20);self.assertEqual(m['unique_associations'],20)
        self.assertEqual(m['distinct_native_proteins'],19);self.assertEqual(m['excluded_native_proteins'],2)
        self.assertEqual(len(ids),16);self.assertEqual(ids,sorted(set(ids)))
        self.assertTrue(result['txt'].endswith(b'\n'));self.assertIn('P12345-2',ids)
        self.assertNotIn('P11111',ids);self.assertNotIn('C14.003',ids)
        self.assertEqual(len(d.network(e.LEVELS[0],'Focused',('code','C14.003'))),12)
        self.assertGreater(m['distinct_native_proteins'],12)
        self.assertEqual(len({(q['merops_code'],q['protein_id'],q['physical_site_id']) for q in rows}),20)
        self.assertEqual(next(q['included_merops_record_count'] for q in rows if q['physical_site_id']=='s1'),'2')
        self.assertEqual(next(q['included_merops_record_count'] for q in rows if q['physical_site_id']=='s2'),'1')
        self.assertEqual(json.loads(result['provenance']),m)
        self.assertEqual(result,x.build_export(d,e.LEVELS[0],'C14.003',list(reversed(r)),{'study_identifier':'fixture'}))
    def test_filters_and_switch(self):
        d,r=dataset()
        for level in e.LEVELS:
            result=x.build_export(d,level,'C14.003',r,{})
            self.assertEqual({(q['merops_code'],q['protein_id'],q['physical_site_id']) for q in tsv(result)},
                             {k for k in d.links(level) if k[0]=='C14.003'})
        self.assertEqual(x.build_export(d,e.LEVELS[1],'THEORETICAL',r,{})['txt'],b'')
        self.assertEqual(x.build_export(d,e.LEVELS[0],'OTHER',r,{})['txt'],b'P00001\n')
        self.assertEqual(x.build_export(d,e.LEVELS[0],None,r,{})['txt'],b'')
        self.assertNotIn('/',x.build_export(d,e.LEVELS[0],'../../bad',r,{})['base'])
    def test_selection_and_ui(self):
        d,r=dataset();ui=Capture()
        for mode,focus,selection,expected in [
            ('Overview',None,('none',),None),('Overview',None,('edge','OTHER','p1'),'OTHER'),
            ('Overview',None,('protein','p1'),None),('Focused',('code','C14.003'),('code','OTHER'),'C14.003'),
            ('Focused',('protein','p1'),('code','OTHER'),'OTHER')]:
            self.assertEqual(x.selected_code(mode,focus,selection),expected)
            result=x.render(ui,d,e.LEVELS[0],expected,r,{})
            self.assertEqual(ui.downloads['Download substrate list (.txt)'][1]['disabled'],expected is None)
            self.assertEqual(ui.downloads['Download associations (.tsv)'][0],result['tsv'])
        self.assertFalse(any('Multiple taxonomy' in msg for msg in ui.warnings)) # secondary details, not warning
        self.assertTrue(any('excluded from TXT' in msg for msg in ui.warnings))
        self.assertTrue(all(v==( 'Open STRING','https://string-db.org/') for v in ui.links))
    def test_associations_integration_and_svg(self):
        d,r=dataset();ui=Capture()
        with patch.object(u,'figure',return_value=None):
            u.associations(ui,d,{'annotation_sha256':'test'},reporting,r)
            self.assertTrue(ui.downloads['Protein IDs (TXT)'][1]['disabled'])
            ui.choose('Protease','C14.003')
            u.associations(ui,d,{'annotation_sha256':'test'},reporting,r)
            self.assertEqual(ui.downloads['Protein IDs (TXT)'][0],x.build_export(d,e.LEVELS[0],'C14.003',r,{})['txt'])
            ui.session_state['stg63_mode']='Focused';ui.session_state['stg_g_protease_filter']='OTHER'
            u.associations(ui,d,{'annotation_sha256':'test'},reporting,r)
            self.assertEqual(ui.downloads['Protein IDs (TXT)'][0],b'P00001\n')
        for mode,focus in [('Overview',None),('Focused',('code','C14.003'))]:
            svg=v.network_svg(d,d.network(e.LEVELS[0],mode,focus),mode)
            ET.fromstring(svg)
            with zipfile.ZipFile(io.BytesIO(e.packet(svg,d.edge_rows(d.network(e.LEVELS[0],mode,focus)),{}))) as z:
                self.assertEqual(z.read('figure.svg').decode(),svg)
    def test_no_database_or_network_io(self):
        d,r=dataset()
        with patch('sqlite3.connect',side_effect=AssertionError('unexpected DB access')),patch('socket.create_connection',side_effect=AssertionError('unexpected network')):
            x.build_export(d,e.LEVELS[0],'C14.003',r,{})
    def test_real_annotation_reference(self):
        path=os.environ.get('STG_TEST_ANNOTATION'); ref=os.environ.get('STG63_REFERENCE')
        if not path or not ref:self.skipTest('External read-only annotation + independent reference needed')
        from hashlib import sha256
        p=Path(path);before=sha256(p.read_bytes()).hexdigest()
        with zipfile.ZipFile(p) as z:
            sites,records,substrates,m=[json.loads(z.read(n+'.json')) for n in ('sites','cleavage_candidates','external_substrates','manifest')]
        with zipfile.ZipFile(ref) as z:
            oracle=list(csv.DictReader(io.StringIO(z.read('site_links.tsv').decode()),delimiter='\t'))
        d=e.Evidence(sites,records);lookup={s['site_id']:s for s in sites}
        for code in ('C14.003','M10.005'):
            for level in e.LEVELS:
                expected={(r['code'],r['protein_id'],r['site_id']) for r in oracle if r['code']==code and (level==e.LEVELS[0] or r['experimental']=='True') and (level!=e.LEVELS[2] or r['physiological']=='True')}
                result=x.build_export(d,level,code,records,dict(native_sha256=m['native_sha256'],revision=m['scientific_revision'],annotation_sha256=before),substrates)
                rows=tsv(result);self.assertEqual({(r['merops_code'],r['protein_id'],r['physical_site_id']) for r in rows},expected)
                self.assertEqual(len(rows),len(expected))
                # All real reference accessions are normalized valid UniProt tokens.
                self.assertEqual(set(result['txt'].decode().splitlines()),{lookup[s]['uniprot_accession'] for _,_,s in expected})
                self.assertEqual(result['metadata']['distinct_native_proteins'],len({p for _,p,_ in expected}))
                if code=='C14.003':
                    rock=[r for r in rows if r['protein_accession']=='Q13464' and r['cleavage_position']=='1113']
                    self.assertEqual(len(rock),1);self.assertEqual(rock[0]['cleavage_pair'],'D|G')
        # Production loader + actual reporting entry point in both namespaces.
        from importlib import import_module
        for ns in ('unified_native','unified_identipy'):
            loader=import_module(ns+'.stage41_2_ui').load_bundle
            ui=Capture();ui.session_state.update(stg_g_biology_view='Matrix',
                stg63_study_identifier='PXD049007',stg63_study_name='Real annotation replay',
                stg63_mode='Focused',stg_g_protease_level=e.LEVELS[1])
            with patch.object(u,'figure',return_value=None):
                reporting.render_biology(ui,None,m['native_sha256'],m['scientific_revision'],p,before,loader)
                ui.choose('Protease','C14.003')
                reporting.render_biology(ui,None,m['native_sha256'],m['scientific_revision'],p,before,loader)
            downloaded=ui.downloads['Protein IDs (TXT)'][0]
            direct=x.build_export(d,e.LEVELS[1],'C14.003',records,{},substrates)
            self.assertEqual(downloaded,direct['txt'])
            self.assertEqual(ui.downloads['Associations (TSV)'][0],direct['tsv'])
            sidecar=json.loads(ui.downloads['Provenance (JSON)'][0])
            self.assertEqual(sidecar['study_identifier'],'PXD049007')
            self.assertEqual(sidecar['native_sha256'],m['native_sha256'])
            self.assertEqual(sidecar['revision'],m['scientific_revision'])
            self.assertEqual(sidecar['annotation_sha256'],before)
        self.assertEqual(sha256(p.read_bytes()).hexdigest(),before)
if __name__=='__main__':unittest.main()
