"""Presentation regression (no scientific recomputation)."""
import unittest,os,zipfile,json
from unittest.mock import patch
from types import SimpleNamespace
import stage63_presentation as p
import stage63_evidence as e
import stage63_context as c
import stage63_ui as u
import product_reporting as reporting
from test_rc131 import KeyUI
from test_stage63_external_export import dataset
class PresentationTests(unittest.TestCase):
    def test_sorting_duplicate_and_unmapped(self):
        full=SimpleNamespace(names={'Z':{'alpha'},'A':{'Zebra'},'Y':{'Alpha'},'B':{'beta'}},triples={(x,'p','s'):1 for x in ('Z','A','Y','B','U')})
        entries=p.protease_entries(full)
        self.assertEqual([x['code'] for x in entries],['Y','Z','B','U','A'])
        self.assertEqual([x['code'] for x in p.search_entries(entries,'ALPHA')],['Y','Z'])
        self.assertEqual(len({x['label'] for x in entries}),5)
    def test_verified_alias_and_wrong_name(self):
        full=SimpleNamespace(names={'C13.004':{'legumain, animal-type'}},triples={('C13.004','p','s'):1})
        r=p.protease_entries(full)
        for q in ('legumain','LGMN','Q99538','C13.004'):
            self.assertEqual([x['code'] for x in p.search_entries(r,q)],['C13.004'])
        full.names['C13.004']={'unrelated enzyme'}
        self.assertEqual(p.search_entries(p.protease_entries(full),'Q99538'),[])
    def test_export_panel_before_graph_and_option_order(self):
        d,r=dataset()
        class Ordered(KeyUI):
            def __init__(self):super().__init__();self.order=[]
            def download_button(self,label,data,**kw):
                self.order.append(kw['key']);super().download_button(label,data,**kw)
        ui=Ordered()
        with patch.object(u,'figure',side_effect=lambda *a,**kw:ui.order.append('figure')):
            u.associations(ui,d,{'annotation_sha256':'test'},reporting,r,view='Network')
            key,opts,kw=ui.calls['Protease'];self.assertEqual(opts[0],u.ALL_CODES)
            self.assertEqual(kw['format_func'](opts[0]),'All proteases')
            self.assertEqual(opts[1:],[x['code'] for x in p.protease_entries(d)])
            self.assertTrue(ui.by_key['stg63_string_txt'][1]['disabled'])
            ui.choose('Protease','C14.003');ui.order=[]
            u.associations(ui,d,{'annotation_sha256':'test'},reporting,r,view='Network')
            self.assertEqual(ui.order[:3],['stg63_string_txt','stg63_string_tsv','stg63_string_provenance'])
            self.assertFalse(ui.by_key['stg63_string_txt'][1]['disabled'])
            self.assertLess(ui.order.index('stg63_string_provenance'),ui.order.index('figure'))
    @unittest.skipUnless(os.environ.get('STG_TEST_ANNOTATION'),'read-only annotation required')
    def test_real_name_mapping_and_counts(self):
        with zipfile.ZipFile(os.environ['STG_TEST_ANNOTATION']) as z:
            sites,records,names,substrates=[json.loads(z.read(n+'.json')) for n in ('sites','cleavage_candidates','protease_names','external_substrates')]
        d=e.Evidence(sites,records);entries=p.protease_entries(d,names)
        self.assertEqual(len(entries),68)
        for term in ('legumain','LGMN','Q99538','C13.004','AEP','asparaginyl endopeptidase'):
            self.assertIn('C13.004',[r['code'] for r in p.search_entries(entries,term)])
        self.assertEqual(entries,sorted(entries,key=lambda r:(r['name'].casefold(),r['code'])))
        labels=p.protein_labels(d,substrates)
        self.assertEqual(set(labels),set(d.proteins))
        self.assertEqual(len(set(labels.values())),len(labels))
        self.assertFalse(any(any(t in v for t in ('RecName:','Contains:','Includes:')) for v in labels.values()))
        ui=KeyUI()
        for q in ('casp','AEP','Q99538','C13.004','LGMN','totally-unmatched'):
            ui.session_state['stg63_protease_query']=q
            self.assertEqual(u.protease_picker(ui,ui.session_state,entries,'real'),u.ALL_CODES)
            self.assertEqual(ui.calls['Protease'][1],[u.ALL_CODES]+[r['code'] for r in p.search_entries(entries,q)])
        ui.session_state['stg63_protease_query']='AEP'
        u.protease_picker(ui,ui.session_state,entries,'real')
        ui.choose('Protease','C13.004')
        ui.session_state['stg63_protease_query']='casp'
        self.assertEqual(u.protease_picker(ui,ui.session_state,entries,'real'),'C13.004')
        ui.session_state['stg63_clear_protease_search']=True
        self.assertEqual(u.protease_picker(ui,ui.session_state,entries,'real'),'C13.004')
        self.assertEqual(ui.calls['Protease'][1],[u.ALL_CODES]+[r['code'] for r in entries])
        filtered,recs=c.project(d,records,'Human')
        ui=KeyUI();ui.session_state['stg_g_protease_filter']='C13.004'
        u.associations(ui,filtered,{'annotation_sha256':'real','substrate_organism':'Human'},reporting,recs,substrates,level=e.LEVELS[2],view='Network',full=d,names=names)
        self.assertEqual(sum('No associations' in msg or 'No eligible associations' in msg for msg in ui.notices),1)
        self.assertTrue(ui.by_key['stg63_string_txt'][1]['disabled'])
    def test_picker_duplicate_names_and_no_implicit_selection(self):
        full=SimpleNamespace(names={'Z':{'alpha'},'A':{'Zebra'},'Y':{'Alpha'},'B':{'beta'}},triples={(x,'p','s'):1 for x in ('Z','A','Y','B','U')})
        entries=p.protease_entries(full,[{'code':'Z','name':'shared synonym'},{'code':'Y','name':'shared synonym'}])
        ui=KeyUI();ui.session_state['stg63_protease_query']='SHARED'
        self.assertEqual(u.protease_picker(ui,ui.session_state,entries,'s'),u.ALL_CODES)
        self.assertEqual(ui.calls['Protease'][1],[u.ALL_CODES,'Y','Z'])
        ui.choose('Protease','Z')
        ui.session_state['stg63_protease_query']='beta'
        self.assertEqual(u.protease_picker(ui,ui.session_state,entries,'s'),'Z')
        self.assertEqual(ui.calls['Protease'][1],[u.ALL_CODES,'B'])
        ui.choose('Protease','B')
        self.assertEqual(u.protease_picker(ui,ui.session_state,entries,'s'),'B')
    def test_donut_absolute_units_and_sequence_labels(self):
        import math
        from xml.etree import ElementTree as ET
        import stage63_visual as v
        counts=[6569,1,599,335]
        svg=v.coverage_donut('coverage',list(zip(e.CLASSES,counts,e.COLORS)))
        root=ET.fromstring(svg)
        rings=root.findall('.//{http://www.w3.org/2000/svg}circle')
        self.assertEqual(len(rings),4)
        circumference=2*math.pi*77
        for i,(ring,n) in enumerate(zip(rings,counts)):
            self.assertNotIn('pathLength',ring.attrib)
            length,gap=map(float,ring.attrib['stroke-dasharray'].split())
            self.assertAlmostEqual(length,circumference*n/sum(counts),places=8)
            self.assertAlmostEqual(length+gap,circumference,places=8)
            self.assertAlmostEqual(float(ring.attrib['stroke-dashoffset']),-circumference*sum(counts[:i])/sum(counts),places=8)
        self.assertIsNone(v.coverage_donut('empty',list(zip(e.CLASSES,[0]*4,e.COLORS))))
        self.assertNotIn('stroke-dasharray',v.coverage_donut('all',list(zip(e.CLASSES,[10,0,0,0],e.COLORS))))
        root=ET.fromstring(v.sequence_context_svg('ABC','DEF'))
        labels=[n for n in root.findall('.//{http://www.w3.org/2000/svg}text') if n.text.startswith('P')]
        self.assertEqual(len(labels),6)
        self.assertTrue(all(n.attrib['font-size']=='16' for n in labels))
if __name__=='__main__':unittest.main()
