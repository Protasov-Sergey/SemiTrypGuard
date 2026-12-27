import gzip
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from stage41_merops import CONTRACT, parse_rows, extract, annotate, export_zip, VERSION
from stage41_ui import load_bundle
from native_reader import sha256


def row(table, **kw): return dict.fromkeys(CONTRACT[table]) | kw

def sqlval(x):
    if x is None: return 'NULL'
    if isinstance(x,int): return str(x)
    return "'"+x.replace('\\','\\\\').replace("'","\\'").replace('\n','\\n')+"'"

def fixture_sql(data):
    chunks=[]
    for t,cols in CONTRACT.items():
        chunks.append('CREATE TABLE `'+t+'` (\n'+',\n'.join('  `'+k+'` text' for k in cols)+'\n);\n')
        if data.get(t): chunks.append('INSERT INTO `'+t+'` VALUES '+','.join('('+','.join(sqlval(r[k]) for k in cols)+')' for r in data[t])+';\n')
    return ''.join(chunks).encode()


def sample():
    seq='ADLFS GVK'.replace(' ',''); h=hashlib.sha256(seq.encode()).hexdigest()
    r=dict(site_id='s',protein_id='p',reference_source_id='r',accession='P12345',bond0=4,sequence_sha256=h,cleavage_pair='F|S',status='target_internal_bond',semi_N=1,semi_C=1)
    sub=row('substrate',uniprot_acc='P12345',sequence=seq,taxonomy_id=9606)
    c=row('cleavage',code='C01.001',uniprot_acc='P12345',p1=4,cleavage_evidence='experimental',cleavage_type='physiological',Ref="Smith's paper")
    s=row('Substrate_search',cleavageID='x',Uniprot='P12345',resnum=4,code='C01.001',Site_P1='F',Site_P1prime='S')
    return {'records':[r]}, {'substrate':[sub],'cleavage':[c],'Substrate_search':[s], 'code':[row('code',code='C01.001',family='C01')],'protein_name':[row('protein_name',code='C01.001',name='Cathepsin',type='real')]}

class Stage41Tests(unittest.TestCase):
    def test_literal_parser(self):
        self.assertEqual(list(parse_rows(b"(1,'O\\'Brien, (x) \\n',NULL),(2,'it''s',0xAB);",0,3)),[[1,"O'Brien, (x) \n",None],[2,"it's",'0xAB']])
    def test_binary_ignored(self):
        self.assertEqual(list(parse_rows(b"('a',_binary '\xff');",0,2,(1,))),[['a',None]])
    def test_fail_bad_syntax(self):
        for s in [b'(1,2,3);',b'(1,func());',b'(1,2); DROP TABLE x;',b'(1,2),',b"(1,'bad\\q');"]:
            with self.subTest(s=s),self.assertRaises(ValueError): list(parse_rows(s,0,2))
    def test_extract_real_contract(self):
        scope,data=sample(); data['cleavage'].append(row('cleavage',uniprot_acc='OTHER',p1=1,code='X'))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.gz'; p.write_bytes(gzip.compress(fixture_sql(data)+b'INSERT INTO `unrelated` VALUES (\''+b'x'*200000+b'\');\n'))
            kept,counts=extract(p,{'P12345'},{('P12345',4)})
            self.assertEqual(counts['cleavage'],2);self.assertEqual(len(kept['cleavage']),1);self.assertEqual(kept['cleavage'][0]['Ref'],"Smith's paper")
    def test_large_selected_line(self):
        _,data=sample(); data['cleavage'][0]['cleavage_notes']='a'*200000
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.gz'; p.write_bytes(gzip.compress(fixture_sql(data))); kept,_=extract(p,{'P12345'},{('P12345',4)})
            self.assertEqual(len(kept['cleavage'][0]['cleavage_notes']),200000)
    def test_contract_mismatch(self):
        _,data=sample()
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.gz'; p.write_bytes(gzip.compress(fixture_sql(data).replace(b'`p1` text',b'`wrong` text')))
            with self.assertRaises(ValueError): extract(p,{'P12345'},{('P12345',4)})
    def test_exact(self):
        s,d=sample(); m,t=annotate(s,d)
        self.assertEqual((m['exact_sites'],m['exact_experimental_sites'],m['exact_experimental_physiological_sites']),(1,1,1))
        self.assertEqual(t['cleavage_candidates'][0]['external_cleavage_pair'],'F|S');self.assertEqual(t['cleavage_candidates'][0]['protease_real_names'],'Cathepsin')
        self.assertEqual(len(t['sites']),1)
    def test_multiple_codes_one_site(self):
        s,d=sample();d['cleavage'].append(d['cleavage'][0]|{'code':'C99.999','cleavage_evidence':'theoretical'});m,t=annotate(s,d)
        self.assertEqual((m['exact_sites'],m['candidate_rows'],m['exact_codes_present']),(1,2,1))
    def test_evidence_separated(self):
        s,d=sample();d['cleavage'][0]['cleavage_evidence']='theoretical';m,_=annotate(s,d);self.assertEqual((m['exact_sites'],m['exact_experimental_sites']),(1,0))
        d['cleavage'][0].update(cleavage_evidence='experimental',cleavage_type='synthetic');m,_=annotate(s,d);self.assertEqual((m['exact_experimental_sites'],m['exact_experimental_physiological_sites']),(1,0))
    def test_no_isoform_fallback(self):
        s,d=sample();s['records'][0]['accession']='P12345-2';m,t=annotate(s,d);self.assertEqual(m['exact_sites'],0);self.assertEqual(t['sites'][0]['mapping_status'],'no_cleavage_accession_match')
    def test_full_sequence_mismatch(self):
        s,d=sample();d['substrate'][0]['sequence']='MDLFSGVK';m,t=annotate(s,d);self.assertEqual(m['exact_sites'],0);self.assertEqual(t['cleavage_candidates'][0]['mapping_status'],'sequence_mismatch')
    def test_missing_sequence(self):
        s,d=sample();d['substrate']=[];m,t=annotate(s,d);self.assertEqual(t['cleavage_candidates'][0]['mapping_status'],'coordinate_only_sequence_missing')
    def test_context_conflict(self):
        s,d=sample();d['Substrate_search'][0]['Site_P1prime']='A';m,t=annotate(s,d);self.assertEqual(m['exact_sites'],0);self.assertEqual(t['cleavage_candidates'][0]['mapping_status'],'external_context_conflict')
    def test_no_coordinate_shift(self):
        s,d=sample();d['cleavage'][0]['p1']=5;m,t=annotate(s,d);self.assertEqual(t['sites'][0]['mapping_status'],'accession_present_no_coordinate_match')
    def test_scope_and_duplicates(self):
        s,d=sample();s['records'][0]['status']='decoy';m,t=annotate(s,d);self.assertEqual(m['candidate_rows'],0);self.assertEqual(m['target_site_count'],0)
        d['cleavage'].append(d['cleavage'][0]);self.assertRaises(ValueError,annotate,s,d)
    def test_search_only_not_promoted(self):
        s,d=sample();d['cleavage'][0]['p1']=5;m,t=annotate(s,d)
        self.assertEqual((m['exact_sites'],m['search_only_rows']),(0,1))
        self.assertEqual(t['search_metadata'][0]['link_status'],'no_primary_cleavage_record')
    def test_orientation_count_and_ranking(self):
        s,d=sample();m,t=annotate(s,d)
        self.assertEqual(m['by_orientation']['semi_N']['exact_sites'],1)
        self.assertEqual(m['by_orientation']['semi_C']['exact_sites'],1)
        self.assertEqual(t['protease_summary'][0]['experimental_physiological_sites'],1)
    def test_bundle_integrity(self):
        s,d=sample();m,t=annotate(s,d)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'out.zip'; meta=dict(stage=VERSION,annotation_status='completed_descriptive',native_sha256='db',scientific_revision='rev',summary=m,table_row_counts={k:len(v) for k,v in t.items()})
            export_zip(p,meta,t); digest=sha256(p)
            with zipfile.ZipFile(p) as z: self.assertEqual(len(z.namelist()),15); self.assertIsNone(z.testzip())
            self.assertEqual(load_bundle(p,digest,'db','rev')[0]['summary'],m)
            with self.assertRaises(ValueError): load_bundle(p,digest,'wrong','rev')
            with self.assertRaises(ValueError): load_bundle(p,'wrong','db','rev')
            with self.assertRaises(FileExistsError): export_zip(p,meta,t)

if __name__=='__main__': unittest.main()
