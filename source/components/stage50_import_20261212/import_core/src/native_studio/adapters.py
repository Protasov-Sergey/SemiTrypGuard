"""Source-specific native parsers. No q-value fitting, normalization or sample-design inference."""
import csv,json,re
from pathlib import Path
from lxml import etree
from .common import NativeError,dump,digest,pack,unpack,mod_signature,bounded_list,numeric,scav_mods,rows
from foundation_contract.models import Peptidoform,Modification

from .profiling import timed_iter

META_TAGS={'msms_run_summary','search_summary','search_database','enzymatic_search_constraint','sample_enzyme','specificity','aminoacid_modification','terminal_modification','parameter'}
NS='http://regis-web.systemsbiology.net/pepXML'

def xml_records(path):
 """Yield metadata then one query; free preceding siblings to bound XML tree memory."""
 metadata={};query_index=0;header_sent=False
 try:
  parser=etree.iterparse(str(path),events=('start','end'),resolve_entities=False,no_network=True,load_dtd=False,huge_tree=False)
  for action,el in parser:
   if not isinstance(el.tag,str):raise NativeError('UNSAFE_XML','entity node unsupported')
   tag=etree.QName(el).localname
   if action=='start':
    if el.getparent() is None:
     if tag!='msms_pipeline_analysis' or etree.QName(el).namespace not in [None,NS]:raise NativeError('UNSUPPORTED_XML','not pepXML')
     if el.getroottree().docinfo.doctype:raise NativeError('UNSAFE_XML','DOCTYPE forbidden')
    if tag in META_TAGS:metadata.setdefault(tag,[]).append(dict(el.attrib))
    if tag=='spectrum_query' and not header_sent:
     yield 'metadata',metadata;header_sent=True
    continue
   if tag!='spectrum_query':continue
   query_index+=1;query=dict(el.attrib);hits=[]
   for h in el.findall('.//{*}search_hit'):
    hit=dict(h.attrib);rank=int(hit['hit_rank']);peptide=hit['peptide']
    if not re.fullmatch('[A-Z]+',peptide):raise NativeError('INVALID_PEPTIDE',peptide)
    proteins=[{k:hit.get(k) for k in ['protein','protein_descr','peptide_prev_aa','peptide_next_aa','num_tol_term']}]+[dict(x.attrib) for x in h.findall('{*}alternative_protein')]
    mods=[];mi=h.find('{*}modification_info')
    if mi is not None:
     if mi.get('mod_nterm_mass') is not None:mods.append(dict(position=0,mass=mi.get('mod_nterm_mass'),terminal='peptide_N',mass_basis='terminal_absolute'))
     if mi.get('mod_cterm_mass') is not None:mods.append(dict(position=len(peptide)+1,mass=mi.get('mod_cterm_mass'),terminal='peptide_C',mass_basis='terminal_absolute'))
     for m in mi.findall('{*}mod_aminoacid_mass'):
      pos=int(m.get('position'))
      if not 1<=pos<=len(peptide):raise NativeError('INVALID_MODIFICATION','XML residue position')
      mods.append(dict(position=pos,mass=m.get('mass'),terminal=None,mass_basis='residue_absolute'))
    for m in mods:numeric(m['mass'])
    # Structural typing only; unresolved ProForma is deliberate, raw absolute masses are authoritative.
    Peptidoform(peptidoform_id='validation',sequence=peptide,native_sequence=peptide,modifications_raw=[str(x) for x in mods],modifications=[Modification(native_token=m['mass']+'@'+str(m['position']),positions1=[] if m['terminal'] else [m['position']],terminal=m['terminal'],mass_basis=m['mass_basis'],mass_value=m['mass'],localization_status='localized') for m in mods],proforma_status='unresolved')
    scores=[dict(x.attrib) for x in h.findall('{*}search_score')]
    if len({x['name'] for x in scores})!=len(scores):raise NativeError('DUPLICATE_SCORE','duplicate score name')
    hits.append(dict(hit=hit,rank=rank,peptide=peptide,proteins=proteins,modifications=mods,modification_info={} if mi is None else dict(mi.attrib),scores={x['name']:x['value'] for x in scores}))
   if not hits:raise NativeError('NO_SEARCH_HIT','query has no hit')
   yield 'query',dict(index=query_index,attributes=query,hits=hits)
   el.clear()
   while el.getprevious() is not None:del el.getparent()[0]
  if not header_sent:raise NativeError('EMPTY_XML','no queries')
 except etree.XMLSyntaxError as e:raise NativeError('MALFORMED_XML',str(e)) from e

class IdentiPyAdapter:
 def __init__(self,db,source_id,run_id,protein_ids,audit,diag):self.db=db;self.source_id=source_id;self.run_id=run_id;self.protein_ids=protein_ids;self.audit=audit;self.diag=diag
 def import_file(self,path):
  count=0
  for kind,record in timed_iter(xml_records(path),'pepxml'):
   if kind=='metadata':
    metadata=record;summary=metadata.get('search_summary',[{}])[0]
    if summary.get('search_engine')!='IdentiPy':raise NativeError('UNSUPPORTED_ENGINE','expected IdentiPy source')
    enzyme=metadata.get('sample_enzyme',[{}])[0].get('name');specificity=metadata.get('specificity',[{}])[0]
    if enzyme!='trypsin' or set(specificity.get('cut',''))!=set('KR') or specificity.get('no_cut')!='P' or specificity.get('sense')!='C':raise NativeError('UNSUPPORTED_DIGESTION_RULE','bounded native adapter requires declared KR/not-P trypsin rule')
    version=summary.get('search_engine_version')
    if version!='0.3.9.18':raise NativeError('UNSUPPORTED_VERSION','bounded adapter is validated on source-declared 0.3.9.18')
    self.db.execute('INSERT INTO run(run_id,source_id,metadata_json,declared_version,search_fasta_path,historical_fasta_bytes) VALUES(?,?,?,?,?,?)',(self.run_id,self.source_id,dump(metadata),version,metadata.get('search_database',[{}])[0].get('local_path'),'unverified'))
    continue
   q=record['attributes'];qloc='query/'+str(record['index']);self.audit(self.source_id,'query',qloc,'retained',self.run_id,'QUERY_PARSED')
   for h in record['hits']:
    loc=qloc+'/hit/'+str(h['rank']);psm_id='PSM:'+digest((self.source_id+'|'+loc).encode());pf='PF:'+digest(dump([h['peptide'],h['modifications']]).encode())
    self.db.execute('INSERT OR IGNORE INTO peptidoform VALUES(?,?,?,?,?)',(pf,h['peptide'],dump(h['modifications']),None,'unresolved_mass_representation_preserved'))
    scan=re.search(r'(?:^|\s)scan=(\d+)(?:\s|$)',q.get('spectrumNativeID',q.get('spectrum','')))
    self.db.execute('INSERT INTO psm(psm_id,run_id,source_id,source_locator,query_locator,native_spectrum_id,charge,hit_rank,peptidoform_id,peptide,mod_signature,writer_scan,native_scan_token,query_json,hit_json,scores_json) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(psm_id,self.run_id,self.source_id,loc,qloc,q['spectrum'],int(q['assumed_charge']),h['rank'],pf,h['peptide'],dump(mod_signature(h['modifications'])),q.get('start_scan'),None if scan is None else scan.group(1),pack(q),pack(dict(attributes=h['hit'],modification_info=h['modification_info'],proteins=h['proteins'])),pack(h['scores'])))
    for ordinal,p in enumerate(h['proteins']):
     accession=p['protein'];protein_id=self.protein_ids.get(accession)
     self.db.execute('INSERT INTO attribution VALUES(?,?,?,?,?,?,?,?,?)',(psm_id,ordinal,accession,protein_id,p.get('peptide_prev_aa'),p.get('peptide_next_aa'),int(p.get('num_tol_term','-1')),'primary' if ordinal==0 else 'alternative',dump(p)))
    self.audit(self.source_id,'psm_hit',loc,'retained',psm_id,'PSM_PARSED');count+=1
  return count

class ScavagerAdapter:
 def __init__(self,db,source_id,run_id,scope,family_id,audit,diag,allow_quarantine=False):self.db=db;self.source_id=source_id;self.run_id=run_id;self.scope=scope;self.family_id=family_id;self.audit=audit;self.diag=diag;self.allow_quarantine=allow_quarantine
 def resolve(self,row):
  required=['spectrum','assumed_charge','peptide','modifications','protein','num_tol_term','peptide_prev_aa','peptide_next_aa','q','q_uncorrected','PEP','decoy']
  if any(k not in row for k in required):raise NativeError('INVALID_HEADER','missing required Scavager columns')
  sig=dump(scav_mods(row['modifications'],len(row['peptide'])))
  candidates=self.db.execute('SELECT * FROM psm WHERE run_id=? AND native_spectrum_id=? AND charge=? AND peptide=? AND mod_signature=?',(self.run_id,row['spectrum'],int(row['assumed_charge']),row['peptide'],sig)).fetchall()
  if len(candidates)!=1:raise NativeError('UNRESOLVED_PSM' if not candidates else 'PSM_COLLISION','no unique source/run/peptide/charge/modification match')
  p=candidates[0]
  if row.get('hit_rank') and int(row['hit_rank'])!=p['hit_rank']:raise NativeError('RANK_MISMATCH','rank disagrees with pepXML')
  accessions=bounded_list(row['protein']);prev=bounded_list(row['peptide_prev_aa']);nxt=bounded_list(row['peptide_next_aa']);ntt=bounded_list(row['num_tol_term'],int)
  if not len(accessions)==len(prev)==len(nxt)==len(ntt):raise NativeError('ATTRIBUTION_LENGTH_MISMATCH','aligned lists')
  native=[(a['accession'],a['prev_aa'],a['next_aa'],a['reported_ntt']) for a in self.db.execute('SELECT * FROM attribution WHERE psm_id=? ORDER BY ordinal',(p['psm_id'],))]
  if native!=list(zip(accessions,prev,nxt,ntt)):raise NativeError('ATTRIBUTION_MISMATCH','pepXML/TSV attribution mismatch')
  if row['decoy'] not in ['True','False']:raise NativeError('INVALID_DECOY','expected boolean token')
  for key in ['q','q_uncorrected','PEP']:numeric(row[key],probability=True)
  for key,token in row.items():
   if key.startswith(('tag_tmt_','raw_tag_tmt_')):numeric(token)
  return p
 def import_file(self,path):
  count=0
  for n,row in timed_iter(rows(path),'scavager_tsv'):
   loc='row/'+str(n)
   try:
    p=self.resolve(row);pid=p['psm_id']
    if self.scope=='filtered':
     full=self.db.execute('SELECT * FROM confidence WHERE psm_id=?',(pid,)).fetchone()
     if full is None:raise NativeError('FILTERED_WITHOUT_FULL','filtered PSM lacks ingested full row')
     if any(numeric(row[k],True)!=full[col] for k,col in [('q','q'),('q_uncorrected','q_uncorrected'),('PEP','pep')]):raise NativeError('CONFIDENCE_MISMATCH','full/filtered confidence differs')
     original=unpack(self.db.execute("SELECT raw_json FROM scv_row WHERE psm_id=? AND scope='full'",(pid,)).fetchone()[0])
     if any(v!=original.get(k) for k,v in row.items() if k.startswith('tag_tmt_')):raise NativeError('REPORTER_MISMATCH','scaled reporter differs full/filtered')
     self.db.execute('UPDATE psm SET filtered=1 WHERE psm_id=?',(pid,))
    else:
     self.db.execute('INSERT INTO confidence VALUES(?,?,?,?,?,?,?,?,?)',(pid,self.source_id,loc,self.family_id,'psm',numeric(row['q'],True),numeric(row['q_uncorrected'],True),numeric(row['PEP'],True),dump({k:row[k] for k in ['q','q_uncorrected','PEP','ML score','decoy'] if k in row})))
     self.db.execute('UPDATE psm SET scavager_decoy=? WHERE psm_id=?',(int(row['decoy']=='True'),pid))
    self.db.execute('INSERT INTO scv_row VALUES(?,?,?,?,?)',(self.source_id,n,pid,self.scope,pack(row)))
    self.audit(self.source_id,'validation_row',loc,'retained',pid,'UPSTREAM_FILTERED_LINK' if self.scope=='filtered' else 'FULL_PSM_LINK')
   except (NativeError,ValueError) as e:
    code=e.code if isinstance(e,NativeError) else 'INVALID_VALUE'
    self.audit(self.source_id,'validation_row',loc,'quarantined',None,code,dump(row));self.diag(self.source_id,loc,code,'warning',str(e))
    if not self.allow_quarantine:raise NativeError(code,'row '+str(n)+': '+str(e)) from e
   count+=1
  return count
