"""Read-only paged services shared by GUI and headless reporting."""
import json
from pathlib import Path
from .common import connect,unpack,hashfile,NativeImportResult,NativeError

def verify_workspace(path):
 root=Path(path);result=NativeImportResult.model_validate_json((root/'IMPORT_RESULT.json').read_bytes())
 for name,sha in result.artifacts.items():
  if Path(name).name!=name or hashfile(root/name)!=sha:raise NativeError('ARTIFACT_MISMATCH',name)
 return result

def summary(path):
 with connect(Path(path)/'native.sqlite',True) as db:return json.loads(db.execute("SELECT value FROM meta WHERE key='summary'").fetchone()[0])

def proteins(path,term='',limit=200):
 with connect(Path(path)/'native.sqlite',True) as db:
  return [dict(r) for r in db.execute('''SELECT pr.protein_id,pr.accession,pr.is_decoy,count(DISTINCT a.psm_id) AS filtered_psms FROM protein pr JOIN attribution a USING(protein_id) JOIN psm p USING(psm_id) WHERE p.filtered=1 AND pr.accession LIKE ? GROUP BY pr.protein_id ORDER BY filtered_psms DESC,pr.accession LIMIT ?''',('%'+term+'%',limit))]

def psm_table(path,protein_id=None,scope='filtered',limit=1000):
 where=[];params=[]
 if scope=='filtered':where.append('p.filtered=1')
 elif scope!='full':raise ValueError('scope must be filtered or full')
 if protein_id is not None:where.append('EXISTS (SELECT 1 FROM attribution a WHERE a.psm_id=p.psm_id AND a.protein_id=?)');params.append(protein_id)
 query='''SELECT p.psm_id,p.run_id,p.native_spectrum_id,p.peptide,p.charge,p.hit_rank,p.filtered,p.scavager_decoy,c.q AS identification_q,c.pep AS identification_pep,c.family_id,p.peptidoform_id FROM psm p LEFT JOIN confidence c USING(psm_id)'''
 if where:query+=' WHERE '+' AND '.join(where)
 query+=' ORDER BY p.run_id,p.source_locator'
 if limit is not None:query+=' LIMIT ?';params.append(limit)
 with connect(Path(path)/'native.sqlite',True) as db:return [dict(x) for x in db.execute(query,params)]

def protein_lineage(path,protein_id,limit=1000):
 with connect(Path(path)/'native.sqlite',True) as db:
  return [dict(r) for r in db.execute('''SELECT p.psm_id,p.run_id,p.peptide,p.filtered,pr.accession,m.start1,m.end1,s.bond0,e.end_class,l.status,l.reason_code,l.reported_prev,l.actual_prev,l.reported_next,l.actual_next,l.reported_ntt,l.actual_ntt,l.occurrences FROM lineage l JOIN psm p USING(psm_id) JOIN attribution a ON a.psm_id=l.psm_id AND a.ordinal=l.attribution_ordinal JOIN protein pr USING(protein_id) LEFT JOIN mapping m USING(mapping_id) LEFT JOIN site s USING(site_id) LEFT JOIN event e USING(event_id) WHERE a.protein_id=? ORDER BY p.run_id,p.source_locator,l.mapping_id LIMIT ?''',(protein_id,limit))]

def psm_details(path,psm_id):
 with connect(Path(path)/'native.sqlite',True) as db:
  p=dict(db.execute('SELECT * FROM psm WHERE psm_id=?',(psm_id,)).fetchone());p['query_json']=unpack(p['query_json']);p['hit_json']=unpack(p['hit_json']);p['scores_json']=unpack(p['scores_json'])
  attrs=[dict(x) for x in db.execute('SELECT * FROM attribution WHERE psm_id=? ORDER BY ordinal',(psm_id,))]
  cf=db.execute('SELECT * FROM confidence WHERE psm_id=?',(psm_id,)).fetchone();cf={} if cf is None else dict(cf)
  pf=dict(db.execute('SELECT * FROM peptidoform WHERE peptidoform_id=?',(p['peptidoform_id'],)).fetchone())
  row=db.execute("SELECT raw_json FROM scv_row WHERE psm_id=? AND scope='full'",(psm_id,)).fetchone();scv={} if row is None else unpack(row[0])
  reporters=[dict(channel=k.removeprefix('tag_tmt_'),raw=scv.get('raw_'+k),scaled=v,upstream_xml_raw=p['scores_json'].get(k)) for k,v in scv.items() if k.startswith('tag_tmt_')]
  union=[dict(x) for x in db.execute('SELECT c.family_id,c.q,c.q_uncorrected,c.pep,c.source_id,c.source_locator,v.invocation_id FROM union_confidence c JOIN fdr_family f USING(family_id) JOIN validation_run v USING(validation_run_id) WHERE c.psm_id=?',(psm_id,))] if db.execute("SELECT 1 FROM sqlite_master WHERE name='union_confidence'").fetchone() else []
  return dict(psm=p,attributions=attrs,confidence=cf,union_confidence=union,peptidoform=pf,reporter_observations=reporters,quantification_status='not_available',reporter_design_status='not_evaluable_no_channel_sample_mapping')
