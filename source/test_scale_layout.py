"""Exercise the complete catalog at and above the former limit for both contracts."""
import io,json,sqlite3,tempfile,unittest,zipfile,types,csv
from pathlib import Path
from contextlib import contextmanager,closing
from importlib import import_module
from build_unified_namespaces import HERE

@contextmanager
def fixture(n):
    with tempfile.TemporaryDirectory() as d:
        db=Path(d)/'scale.sqlite'
        with closing(sqlite3.connect(db)) as c:
            c.executescript('''CREATE TABLE protein(protein_id TEXT,source_id TEXT,accession TEXT,description TEXT,is_decoy INT,sequence TEXT,PRIMARY KEY(protein_id,source_id)); CREATE TABLE site(site_id TEXT PRIMARY KEY,protein_id TEXT,reference_source_id TEXT,bond0 INT); CREATE TABLE event(site_id TEXT,end_class TEXT); CREATE INDEX ev_site ON event(site_id,end_class);''')
            c.executemany('INSERT INTO protein VALUES (?,?,?,?,?,?)',[(f'p{i:05}', 'src', f'P{i:05}', 'example', 0, 'A'*80 if i%2==0 else 'D'*80) for i in range((n+64)//65)])
            c.executemany('INSERT INTO site VALUES (?,?,?,?)',[(f's{i:07}',f'p{i//65:05}','src',4+i%65) for i in range(n)])
            c.executemany('INSERT INTO event VALUES (?,?)',[(f's{i:07}','fully_tryptic_control') for i in range(n)])
            c.executemany('INSERT INTO event VALUES (?,?)',[(f's{i:07}','semi_N') for i in range(0,n,7)])
            # Native terminus, partial window, explicit decoy, unresolved reference, repeated event.
            c.execute("INSERT INTO protein VALUES ('extra','src','ZZ','extra',0,'ACDEFGHIK')")
            c.execute("INSERT INTO protein VALUES ('decoy','src','DEC','decoy',1,'DDDDDDDD')")
            c.executemany('INSERT INTO site VALUES (?,?,?,?)', [('terminal','extra','src',0),('partial','extra','src',2),('decoy','decoy','src',4),('unknown','missing','src',4)])
            c.executemany('INSERT INTO event VALUES (?,?)',[(x,'fully_tryptic_control') for x in ('terminal','partial','decoy','unknown')]);c.execute("INSERT INTO event VALUES ('s0000000','fully_tryptic_control')");c.commit()
        yield db

def reader(cls,db):
    obj=cls.__new__(cls)
    @contextmanager
    def connect():
        with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as c:
            c.row_factory=sqlite3.Row;yield c
    obj.connect=connect;return obj

class ScaleTests(unittest.TestCase):
    def test_exact_equivalence_below_limit(self):
        with fixture(132) as db:
            for ns in ('unified_identipy','unified_native'):
                current=import_module(ns+'.stage35_reader');old=types.ModuleType(ns+'.legacy_catalog');old.__package__=ns
                original=HERE/'components/stage50_import_20261212/stage35_reader.py'
                exec(compile(original.read_text().replace('from stage34_reader import','from .stage34_reader import'),str(original),'exec'),old.__dict__)
                for filters in ({'event_class':None},{'event_class':'fully_tryptic_control'},{'event_class':'semi_N'},{'event_class':None,'motif':'D|X'},{'event_class':None,'hide_decoys':False},{'protein_query':'P00001','event_class':None},{'motif':'!A|X','event_class':None}):
                    with self.subTest(ns=ns,filters=filters):self.assertEqual(reader(current.CleavageMotifReader,db).motif_catalog(**filters),reader(old.CleavageMotifReader,db).motif_catalog(**filters))
    def test_large_complete_catalog_and_export(self):
        n=65001
        with fixture(n) as db:
            for ns in ('unified_identipy','unified_native'):
                with self.subTest(ns=ns):
                    mod=import_module(ns+'.stage35_reader');r=reader(mod.CleavageMotifReader,db)
                    cat=r.motif_catalog(event_class=None)
                    self.assertEqual(cat['n_candidate_sites_before_motif'],n+3)
                    self.assertEqual(cat['n_selected_distinct_physical_sites'],n+3)
                    self.assertEqual(len({x['site_id'] for x in cat['records']}),n+3)
                    self.assertEqual(cat['n_full_window_sites'],n);self.assertEqual(cat['n_partial_window_sites'],1);self.assertEqual(cat['n_terminal_boundary_sites'],1)
                    a=sum((i//65)%2==0 for i in range(n));d=n-a
                    for p in mod.POSITIONS:
                        self.assertEqual({x['residue']:x['site_count'] for x in cat['frequencies'] if x['position']==p},{'A':a,'D':d})
                    self.assertEqual(cat,r.motif_catalog(event_class='fully_tryptic_control')|{'filters':cat['filters']})
                    specific=r.motif_catalog(event_class=None,motif='D|X');self.assertEqual(specific['n_candidate_sites_before_motif'],n+3);self.assertEqual(specific['n_full_window_sites'],d)
                    vm=import_module(ns+'.stage35_viewmodel').CleavageMotifViewModel.__new__(import_module(ns+'.stage35_viewmodel').CleavageMotifViewModel);vm.expected_sha='fixture';vm.revision='fixture'
                    with zipfile.ZipFile(io.BytesIO(vm.export_motif_zip(cat))) as z:
                        self.assertIsNone(z.testzip());data=json.loads(z.read('stg_stage35_motif_profile_sites.json'));self.assertEqual(data['records'],cat['records']);self.assertEqual(data['n_selected_distinct_physical_sites'],n+3)
                        self.assertEqual(sum(1 for _ in csv.DictReader(io.StringIO(z.read('stg_stage35_motif_profile_sites.csv').decode('utf-8-sig')))),n+3)
    def test_display_labels(self):
        for ns in ('unified_identipy','unified_native'):
            self.assertEqual(import_module(ns+'.stage34_1_presentation').protein_name('sp|Q13464|ROCK1_HUMAN','GN=ROCK1'),'ROCK1 (Q13464)')
            for name in ('stage39_ui','stage41_2_ui'):
                self.assertNotIn(' · ',(HERE/ns/(name+'.py')).read_text())
if __name__=='__main__':unittest.main()
