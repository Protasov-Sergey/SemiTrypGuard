"""Read-only Stage 6.3 tests; external oracle supplied only to test process."""
import csv,io,json,os,sqlite3,tempfile,unittest,zipfile
from pathlib import Path
from contextlib import closing
from importlib import import_module
from unittest.mock import Mock,patch
from xml.etree import ElementTree as ET
import stage63_evidence as e
import stage63_visual as v
import stage63_ui as u
import product_reporting as r
from test_stability import UI

def site(s='s',p='p',acc='sp|X|X_BOVIN'):
    return dict(site_id=s,protein_id=p,reference_source_id='ref',accession=acc,status='target_internal_bond',is_decoy=0,bond0=4,cleavage_pair='D|E',semi_N=0,semi_C=1)
def cand(s='s',p='p',code='unknown',exp='experimental',typ='physiological'):
    return dict(site_id=s,protein_id=p,reference_source_id='ref',code=code,mapping_status='exact_sequence_and_site',cleavage_evidence=exp,cleavage_type=typ)
def fixture():
    return e.Evidence([site(),site('t','p'),site('u','q'),site('v','r')],[cand(),cand(typ='other'),cand('t',code='unknown',exp='theoretical'),cand('s',code='A'),cand('u','q','A',typ='other')])

class EvidenceTests(unittest.TestCase):
    def test_duplicates_and_nonhuman(self):
        d=fixture();self.assertEqual(d.coverage(),[1,1,1,1])
        self.assertEqual(len(d.triples),4)
        self.assertEqual(d.edges(e.LEVELS[2])[('unknown','p')],{'s':3})
        self.assertIn('name unavailable',d.code_label('unknown'))
        self.assertIn('BOVIN',d.protein_label('p'))
        self.assertNotEqual(d.protein_label('p'),d.protein_label('q'))
        self.assertEqual(d.totals(d.edges(e.LEVELS[0]))['distinct_sites'],3)
        self.assertEqual(d.totals(d.edges(e.LEVELS[0]))['triples'],4)
    def test_contract_violations(self):
        with self.assertRaises(ValueError):e.Evidence([site(),site()],[])
        with self.assertRaises(ValueError):e.Evidence([site()],[cand(p='q')])
        with self.assertRaises(ValueError):e.Evidence([dict(site(),exact_match_count=0)],[cand()])
    def test_empty(self):
        d=e.Evidence([],[]);self.assertEqual(d.coverage(),[0]*4)
        self.assertEqual(d.matrix(e.LEVELS[0]),([],[],[]))
        self.assertEqual(d.network(e.LEVELS[0],'Overview'),{})
    def test_filter_and_ranking(self):
        d=fixture();cs,ps,rows=d.matrix(e.LEVELS[0],1,1)
        self.assertEqual(cs,['A']);self.assertEqual(ps,['p']);self.assertEqual(rows[0]['distinct_sites'],1)
        self.assertEqual(d.matrix(e.LEVELS[2],1,1)[2][0]['distinct_sites'],1)
        self.assertEqual(d.network(e.LEVELS[0],'Focused',('protein','p')),{('A','p'):{'s':3},('unknown','p'):{'s':3,'t':1}})
    def test_display_exports(self):
        d=fixture();cs,ps,rows=d.matrix(e.LEVELS[0]);svg=v.matrix_svg(d,cs,ps,rows)
        xml=ET.fromstring(svg)
        self.assertEqual(len([x for x in xml.iter() if x.get('data-select')]),sum(x['distinct_sites']>0 for x in rows))
        z=zipfile.ZipFile(io.BytesIO(e.packet(svg,rows,{'level':'exact'})))
        self.assertEqual(json.loads(z.read('data.json')),rows)
        self.assertEqual(z.read('figure.svg').decode(),svg)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(z.read('data.csv').decode())))),len(rows))
    def test_sequence_validation(self):
        good,bad=e.validate_tracks([dict(start1=1,end1=4,peptide_sequence='ACDE'),dict(start1=1,end1=4,peptide_sequence='XXXX'),dict(start1=2,end1=3,peptide_sequence='CD')],'ACDEFGH',4,'semi_C')
        self.assertEqual(len(good),1);self.assertEqual(len(bad),2)
        self.assertEqual(len(e.validate_tracks([dict(start1=1,end1=4,peptide_sequence='ACDE')],'ACDEACDE',4,'semi_C')[1]),1)
        self.assertEqual(len(e.validate_tracks([dict(start1=5,end1=7,peptide_sequence='FGH')],'ACDEFGH',4,'semi_N')[0]),1)
    def test_tracks_grouped_display(self):
        rr=[dict(start1=1,end1=4,peptide_sequence='ACDE',end_class='semi_C',psm_id='one',mapping_id='m'),dict(start1=1,end1=4,peptide_sequence='ACDE',end_class='semi_C',psm_id='one',mapping_id='m')]
        rows=e.grouped_tracks(rr);self.assertEqual(rows[0]['distinct_psms'],1);self.assertEqual(rows[0]['evidence_records'],2)
        self.assertIn('1 PSMs',v.peptide_tracks_svg(rows,4,7))
        self.assertEqual(len(e.validate_tracks(rr,'ACDEFGH',4,'fully_tryptic_control')[1]),2)
    def test_readonly_source(self):
        from unified_native.native_reader import NativeReader,sha256
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'fixture.sqlite'
            with closing(sqlite3.connect(p)) as con, con, closing(con.cursor()) as cur:
                cur.executescript("CREATE TABLE protein(protein_id,source_id,sequence);CREATE TABLE site(site_id,protein_id,reference_source_id,bond0);CREATE TABLE mapping(mapping_id,protein_id,reference_source_id);INSERT INTO protein VALUES('p','ref','ACDEFGH');INSERT INTO site VALUES('s','p','ref',4);INSERT INTO mapping VALUES('m','p','ref');")
            before=sha256(p);model=Mock();model.atlas=NativeReader(p,before)
            good,bad=e.checked_tracks(model,'s',{'end_class':'semi_C'},[dict(mapping_id='m',start1=1,end1=4,peptide_sequence='ACDE'),dict(mapping_id='wrong',start1=1,end1=4,peptide_sequence='ACDE')])
            self.assertEqual((len(good),len(bad)),(1,1));self.assertEqual(sha256(p),before)
    def _release_fixture(self,p,*,broken=False):
        with closing(sqlite3.connect(p)) as con, con, closing(con.cursor()) as cur:
            cur.executescript("""
                CREATE TABLE protein(protein_id,source_id,sequence);
                CREATE TABLE site(site_id,protein_id,reference_source_id,bond0);
                CREATE TABLE mapping(mapping_id,protein_id,reference_source_id);
                CREATE TABLE event(site_id,end_class);
                CREATE TABLE evidence(psm_id,mapping_id);
                INSERT INTO protein VALUES('p','ref','ACDEFGH');
                INSERT INTO site VALUES('s','p','ref',4);
                INSERT INTO mapping VALUES('m','p','ref');
                INSERT INTO event VALUES('s','semi_C');
                INSERT INTO evidence VALUES('psm','alternative');
            """)
            if broken:
                cur.execute('CREATE TABLE universal_alternative(psm_id)')
            else:
                cur.executescript("""
                    CREATE TABLE universal_alternative(psm_id,accession,mapping_status,occurrences_json,ordinal);
                    INSERT INTO universal_alternative VALUES('psm','ALT','reported','[]',1);
                """)

    def _check_explicit_release(self,p,namespace,broken):
        reader=import_module(namespace+'.native_reader')
        before=reader.sha256(p)
        model=Mock();model.atlas=reader.NativeReader(p,before)
        connections=[];cursors=[]
        connect=sqlite3.connect
        class Cursor(sqlite3.Cursor):
            closed=False
            def close(self):
                super().close();self.closed=True
        class Connection(sqlite3.Connection):
            closed=False
            def cursor(self,*args,**kwargs):
                c=super().cursor(factory=Cursor);cursors.append(c);return c
            def close(self):
                super().close();self.closed=True
        def tracked(*a,**kw):
            c=connect(*a,**kw,factory=Connection);connections.append(c);return c
        row=dict(mapping_id='m',psm_id='psm',start1=1,end1=4,peptide_sequence='ACDE')
        with patch.object(reader.sqlite3,'connect',side_effect=tracked):
            self.assertEqual(e.sequence_for_site(model,'s')['sequence'],'ACDEFGH')
            self.assertIsNone(e.sequence_for_site(model,'absent'))
            self.assertEqual(r.orientation_counts(model)['semi_C'],1)
            if broken:
                with self.assertRaises(sqlite3.OperationalError):
                    e.checked_tracks(model,'s',{'end_class':'semi_C'},[row])
            else:
                good,bad=e.checked_tracks(model,'s',{'end_class':'semi_C'},[row])
                self.assertEqual((len(good),len(bad)),(1,0))
                self.assertEqual(good[0]['reported_alternatives'][0]['accession'],'ALT')
                self.assertEqual(good[0]['other_mapping_ids'],['alternative'])
            with model.atlas.connect() as con, closing(con.cursor()) as cur:
                self.assertEqual(cur.execute('PRAGMA query_only').fetchone()[0],1)
                with self.assertRaises(sqlite3.OperationalError):
                    cur.execute('DELETE FROM protein')
        # Retain ALL handles deliberately: no refcount/GC dependence.
        self.assertEqual(len(connections),6)
        self.assertEqual(len(cursors),6)
        self.assertTrue(all(c.closed for c in connections))
        self.assertTrue(all(c.closed for c in cursors))
        for c in connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                c.execute('SELECT 1')
        self.assertEqual(reader.sha256(p),before)
        renamed=p.with_suffix('.renamed.sqlite')
        p.rename(renamed)
        renamed.unlink()
        self.assertFalse(renamed.exists())
        self.assertFalse(p.exists())

    def test_sqlite_release_after_read(self):
        for namespace in ('unified_native','unified_identipy'):
            with self.subTest(namespace=namespace), tempfile.TemporaryDirectory() as td:
                p=Path(td)/'fixture.sqlite';self._release_fixture(p)
                self._check_explicit_release(p,namespace,False)

    def test_sqlite_release_after_query_exception(self):
        for namespace in ('unified_native','unified_identipy'):
            with self.subTest(namespace=namespace), tempfile.TemporaryDirectory() as td:
                p=Path(td)/'fixture.sqlite';self._release_fixture(p,broken=True)
                self._check_explicit_release(p,namespace,True)

    def test_study_scope(self):
        st=UI();d,m=u.setup(st,'d','r','a',[site()],[cand()]);st.session_state.update(stg63_pair=('unknown','p'),stg63_protein='p')
        d2,m=u.setup(st,'d','r','a',[site()],[cand()]);self.assertIs(d,d2)
        d3,m=u.setup(st,'new','r','a',[],[]);self.assertNotIn('stg63_pair',st.session_state);self.assertNotIn('stg63_protein',st.session_state);self.assertEqual(d3.coverage(),[0]*4)
    def test_view_state_matrix_selection_handoff(self):
        class Capture(UI):
            def button(self,label,**kw):self.callback=kw.get('on_click')
            def rerun(self):raise RuntimeError('rerun')
        ui=Capture();d=fixture();meta={'annotation_sha256':'test'}
        with patch.object(u,'figure',side_effect=lambda st,svg,key,*a,**k:['edge','unknown','p'] if key=='matrix' else None):
            with self.assertRaisesRegex(RuntimeError,'rerun'):u.associations(ui,d,meta,r)
        self.assertEqual(ui.session_state['stg_g_protease_filter'],'unknown')
        self.assertEqual(ui.session_state['stg63_protein'],'p')
        with patch.object(u,'figure',return_value=None):u.associations(ui,d,meta,r)
        ui.callback();self.assertEqual(ui.session_state['stg_g_biology_view'],'Site explorer')
        ui.session_state['stg_g_protease_level']=e.LEVELS[2]
        with patch.object(u,'figure',return_value=None):u.associations(ui,d,meta,r)
        self.assertEqual(ui.session_state['stg63_protein'],'p') # explicit object intent retained
        self.assertEqual(ui.session_state['stg_g_protease_filter'],'unknown')
    def test_actual_real_oracle(self):
        path=os.environ.get('STG_TEST_ANNOTATION'); ref=os.environ.get('STG63_REFERENCE')
        if not path or not ref:self.skipTest('External read-only audit and independent reference required')
        with zipfile.ZipFile(path) as z:d=e.Evidence(*[json.loads(z.read(n+'.json')) for n in ('sites','cleavage_candidates')])
        self.assertEqual(d.coverage(),[6561,1,606,336])
        with zipfile.ZipFile(ref) as z:
            def table(n):return list(csv.DictReader(io.StringIO(z.read(n+'.tsv').decode()),delimiter='\t'))
            triples={(r['code'],r['protein_id'],r['site_id']):3 if r['physiological']=='True' else 2 if r['experimental']=='True' else 1 for r in table('site_links')}
            self.assertEqual(d.triples,triples)
            refedges=table('edges')
            for level,col in zip(e.LEVELS,('exact_sites','experimental_sites','physiological_sites')):
                edges=d.edges(level)
                expected={(r['code'],r['protein_id']):int(r[col]) for r in refedges if int(r[col])}
                self.assertEqual({k:len(v) for k,v in edges.items()},expected)
                matrix=table('matrix_'+col)
                # Compare ALL cells, including absent associations and all-zero filtered axes.
                for row in matrix:
                    code=row.pop('code')
                    for pid,n in row.items():self.assertEqual(len(edges.get((code,pid),{})),int(n))
                self.assertLessEqual(d.totals(d.network(level,'Overview'))['codes']+d.totals(d.network(level,'Overview'))['proteins'],60)
                for c in d.ranks(edges)[0]:
                    focus=d.network(level,'Focused',('code',c))
                    self.assertLessEqual(len(focus),12)
                    self.assertEqual(list(focus),sorted([k for k in edges if k[0]==c],key=lambda k:(-len(edges[k]),k[1]))[:12])
            self.assertEqual(sum(r['distinct_sites'] for r in d.matrix(e.LEVELS[0])[2]),237)
            sites_by_code={}
            for c,p,s in d.triples:sites_by_code.setdefault(s,set()).add(c)
            self.assertEqual(sum(len(x)>1 for x in sites_by_code.values()),284)
            rock=[s for s in d.sites.values() if s['accession']=='sp|Q13464|ROCK1_HUMAN' and s['bond0']==1113][0]
            self.assertEqual(d.site_levels[rock['site_id']],3)
            self.assertIn(('C14.003',rock['protein_id'],rock['site_id']),d.triples)
if __name__=='__main__':unittest.main()
