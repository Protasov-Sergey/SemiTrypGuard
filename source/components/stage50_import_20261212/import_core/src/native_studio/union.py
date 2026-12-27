"""Explicit-column transport for reported union values. Authentic format acceptance is pending."""
from .common import rows,numeric,scav_mods,dump,pack,NativeError
from .profiling import timed_iter
def import_union(db,path,spec,invocation_id,source_id,family_id,audit,diag,quarantine):
 members={r['path_hint']:dict(r) for r in db.execute('SELECT * FROM invocation_member WHERE invocation_id=?',(invocation_id,))}
 if any(m not in members for m in spec.aliases.values()):raise NativeError('UNION_ALIAS_SCOPE','alias outside documented invocation')
 for n,raw in timed_iter(rows(path),'union_contract_tsv'):
  loc='row/'+str(n)
  try:
   if any(c not in raw for c in spec.columns.values()):raise NativeError('UNION_COLUMNS','missing explicit union column')
   row={k:raw[v] for k,v in spec.columns.items()};member=spec.aliases.get(row['source_alias'])
   if member is None:raise NativeError('UNION_ALIAS_UNRESOLVED','no exact alias; no basename/scan fallback')
   m=members[member]
   if m['availability']!='observed':raise NativeError('UNION_MEMBER_UNAVAILABLE','source fraction unavailable')
   sig=dump(scav_mods(row['modifications'],len(row['peptide'])))
   hits=db.execute('SELECT psm_id FROM psm WHERE source_id=? AND run_id=? AND native_spectrum_id=? AND charge=? AND peptide=? AND mod_signature=?',(m['source_id'],m['run_id'],row['spectrum'],int(row['assumed_charge']),row['peptide'],sig)).fetchall()
   if len(hits)!=1:raise NativeError('UNION_PSM_UNRESOLVED','no unique source/hit/modification join')
   q,unc,pep=[numeric(row[k],True) for k in ['q','q_uncorrected','PEP']];pid=hits[0][0]
   if db.execute('SELECT 1 FROM union_confidence WHERE family_id=? AND psm_id=?',(family_id,pid)).fetchone():raise NativeError('DUPLICATE_UNION_CONFIDENCE','duplicate original PSM in union family')
   db.execute('INSERT INTO union_confidence VALUES(?,?,?,?,?,?,?,?,?)',(family_id,pid,source_id,loc,member,q,unc,pep,pack(raw)))
   audit(source_id,'union_validation_row',loc,'retained',pid,'UPSTREAM_UNION_CONFIDENCE_NO_RECALCULATION')
  except (NativeError,ValueError) as e:
   code=getattr(e,'code','INVALID_VALUE');audit(source_id,'union_validation_row',loc,'quarantined',None,code,dump(raw));diag(source_id,loc,code,'warning',str(e))
   if not quarantine:raise NativeError(code,str(e)) from e
