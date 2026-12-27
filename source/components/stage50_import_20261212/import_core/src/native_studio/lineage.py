"""Reported-attribution recheck against supplied FASTA, not exhaustive proteome inference."""
import json
from collections import OrderedDict
from .common import dump,digest
from foundation_contract.geometry import trypsin_boundaries
RULE='trypsin-KR-not-P-native-boundaries-v1;no-implicit-initiator-M-excision'

def build_lineage(db,fasta_source,diag,cache_entries=2048):
 counts={};cache=OrderedDict()
 query='''SELECT p.psm_id,p.run_id,p.peptide,p.peptidoform_id,p.source_id,p.source_locator,a.*,pr.sequence,pr.is_decoy
 FROM psm p JOIN attribution a USING(psm_id) LEFT JOIN protein pr USING(protein_id) WHERE p.filtered=1 ORDER BY p.psm_id,a.ordinal'''
 for row in db.execute(query):
  r=dict(row);key=(r['protein_id'],r['peptidoform_id']);sequence=r['sequence'];peptide=r['peptide'];pid=r['psm_id'];ordinal=r['ordinal']
  def count(k):counts[k]=counts.get(k,0)+1
  count(r['run_id']+':attributions')
  if key not in cache:
   hits=[]
   if sequence:
    start=0
    while (i:=sequence.find(peptide,start))>=0:
     end=i+len(peptide);left,right=trypsin_boundaries(sequence,i+1,end);mid='MAP:'+digest(dump([fasta_source,r['protein_id'],r['peptidoform_id'],i+1,end]).encode())
     hits.append(dict(mapping_id=mid,start1=i+1,end1=end,prev=sequence[i-1] if i else '-',next=sequence[end] if end<len(sequence) else '-',left=int(left),right=int(right)))
     db.execute('INSERT OR IGNORE INTO mapping VALUES(?,?,?,?,?,?,?,?,?)',(mid,r['peptidoform_id'],r['protein_id'],fasta_source,i+1,end,int(left),int(right),RULE));start=i+1
   cache[key]=hits
   if len(cache)>cache_entries:cache.popitem(last=False)
  cache.move_to_end(key)
  hits=cache[key];matching=[h for h in hits if (h['prev'],h['next'])==(r['prev_aa'],r['next_aa'])]
  concordant=[h for h in matching if h['left']+h['right']==r['reported_ntt']]
  if len(hits)>1:count(r['run_id']+':multiple_occurrences')
  if not matching:count(r['run_id']+':flank_mismatch');reason='FLANK_MISMATCH' if hits else 'SEQUENCE_NOT_IN_FASTA'
  elif not concordant:count(r['run_id']+':trypticity_mismatch');reason='TRYPTICITY_MISMATCH'
  else:reason='BOUNDARIES_CONCORDANT'
  if reason!='BOUNDARIES_CONCORDANT':
   diag(r['source_id'],r['source_locator'],reason,'warning',dump(dict(psm_id=pid,accession=r['accession'],reported_prev=r['prev_aa'],reported_next=r['next_aa'],reported_ntt=r['reported_ntt'],occurrences=hits)))
  # Every occurrence remains in lineage; mismatch is never repaired into a verified site.
  for h in hits or [None]:
   event_id=None;site_id=None;status='sequence_verified' if h else 'reported_only';code=reason
   eligible=(h in concordant and len(concordant)==1 and not r['is_decoy'])
   if r['is_decoy']:code='DECOY_ATTRIBUTION_EXCLUDED';status='sequence_verified_decoy'
   elif h in concordant and len(concordant)>1:code='MULTIPLE_CONCORDANT_OCCURRENCES';status='sequence_verified_ambiguous'
   if eligible:
    left,right=h['left'],h['right'];start,end=h['start1'],h['end1']
    if left and right:kind='fully_tryptic_control';bond=end
    elif left and not right:kind='semi_C';bond=end
    elif not left and right:kind='semi_N';bond=start-1
    else:kind=None;bond=None;code='NO_TRYPTIC_ANCHOR';status='sequence_verified'
    if kind:
     if bond in (0,len(sequence)):kind='native_terminus_control'
     site_id='SITE:'+digest(dump([fasta_source,r['protein_id'],bond]).encode());event_id='EV:'+digest(dump([site_id,kind]).encode())
     db.execute('INSERT OR IGNORE INTO site VALUES(?,?,?,?)',(site_id,r['protein_id'],fasta_source,bond))
     db.execute('INSERT OR IGNORE INTO event VALUES(?,?,?)',(event_id,site_id,kind))
     status='site_verified_candidate';code='GLOBAL_MAPPING_NOT_EXHAUSTIVE'
     db.execute('INSERT INTO evidence VALUES(?,?,?,?,?,?)',(event_id,h['mapping_id'],pid,ordinal,status,code))
   lid='LINK:'+digest(dump([pid,ordinal,None if h is None else h['mapping_id'],event_id]).encode())
   db.execute('INSERT INTO lineage VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(lid,pid,ordinal,None if h is None else h['mapping_id'],site_id,event_id,status,code,r['prev_aa'],None if h is None else h['prev'],r['next_aa'],None if h is None else h['next'],r['reported_ntt'],None if h is None else h['left']+h['right'],len(hits)))
  # PSM ambiguity is a separate QC property; exact coordinates do not certify unique biological attribution.
  if r['reported_ntt']==1:count(r['run_id']+':ntt1_attribution')
 # Full-only PSMs retain attribution lineage but never acquire a physical site via the filtered scope.
 for r in db.execute("SELECT p.psm_id,a.ordinal,a.prev_aa,a.next_aa,a.reported_ntt FROM psm p JOIN attribution a USING(psm_id) WHERE p.filtered=0 ORDER BY p.psm_id,a.ordinal"):
  lid='LINK:'+digest(dump([r['psm_id'],r['ordinal'],None,None]).encode())
  db.execute('INSERT INTO lineage VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(lid,r['psm_id'],r['ordinal'],None,None,None,'reported_only','UPSTREAM_NOT_IN_FILTERED_SOURCE',r['prev_aa'],None,r['next_aa'],None,r['reported_ntt'],None,0))
 return counts
