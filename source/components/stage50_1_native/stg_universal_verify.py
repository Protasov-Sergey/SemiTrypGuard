"""Reopen native-compatible store and independently verify persisted geometry and evidence."""
import hashlib,json,sqlite3,zlib,re
from collections import Counter
from pathlib import Path

def require(c,msg):
    if not c:raise ValueError(msg)

def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def verify(path,revision):
    path=Path(path).resolve();before=digest(path)
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
    try:
        db.execute('PRAGMA query_only=ON');require(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','Integrity check');require(not db.execute('PRAGMA foreign_key_check').fetchall(),'Foreign keys')
        summary=json.loads(db.execute("SELECT value FROM meta WHERE key='summary'").fetchone()[0]);require(summary['analysis_revision']==revision and summary['import_contract']=='universal-native-1','Revision or contract mismatch');cfg=summary['parameters'];r=cfg['digestion'];prefix=cfg['decoy_prefix'];min_ntt=cfg['minimum_reported_ntt'];classes=Counter();stats=Counter();sites=set();events=set();logical=hashlib.sha256()
        require(db.execute('SELECT count(*) FROM confidence').fetchone()[0]==0 and db.execute('SELECT count(*) FROM scv_row').fetchone()[0]==0 and db.execute('SELECT count(*) FROM fdr_family').fetchone()[0]==0,'Fabricated historical confidence')
        for table in ('universal_identification','attribution','lineage','audit'):
            require(db.execute('SELECT count(*) FROM '+table).fetchone()[0]==db.execute('SELECT count(*) FROM psm').fetchone()[0],'Row cardinality: '+table)
        proteins={row['accession']:(row['protein_id'],row['sequence'],row['source_id'],row['is_decoy']) for row in db.execute('SELECT * FROM protein')}
        require(all(v[2]=='SRC:'+cfg['fasta_sha256'] and v[3]==int(k.startswith(prefix)) for k,v in proteins.items()),'Reference or decoy metadata mismatch')
        alt_rows=iter(db.execute('SELECT * FROM universal_alternative ORDER BY psm_id,ordinal'));alt=next(alt_rows,None)
        sql='''SELECT p.psm_id,p.run_id,p.peptide,p.charge,p.native_spectrum_id,p.hit_rank,p.scavager_decoy,p.filtered,p.hit_json,p.scores_json,p.peptidoform_id,p.source_locator,p.source_id,
        u.*,a.accession,a.ordinal,a.protein_id AS attributed_protein,a.prev_aa,a.next_aa,a.reported_ntt,
        l.mapping_id,l.site_id,l.event_id,l.actual_ntt,l.actual_prev,l.actual_next,l.occurrences,
        m.protein_id AS mapping_protein,m.reference_source_id,m.start1,m.end1,m.left_tryptic,m.right_tryptic,m.rule_id,
        s.bond0,s.protein_id AS site_protein,s.reference_source_id AS site_reference,e.end_class,e.site_id AS event_site,
        d.event_id AS evidence_event,d.mapping_id AS evidence_mapping,d.attribution_ordinal AS evidence_ordinal,
        pf.sequence AS form_sequence,pf.modifications_json,pf.proforma,pf.proforma_status,
        src.sha256 AS physical_source_sha,src.role AS source_role
        FROM psm p JOIN universal_identification u USING(psm_id) JOIN attribution a USING(psm_id) JOIN lineage l USING(psm_id)
        JOIN peptidoform pf ON pf.peptidoform_id=p.peptidoform_id JOIN source src ON src.source_id=p.source_id
        LEFT JOIN mapping m ON m.mapping_id=l.mapping_id LEFT JOIN site s ON s.site_id=l.site_id LEFT JOIN event e ON e.event_id=l.event_id
        LEFT JOIN evidence d ON d.psm_id=p.psm_id ORDER BY p.psm_id'''
        for row in db.execute(sql):
            x=json.loads(row['normalized_json']);pid=row['psm_id'];p=x['primary_protein'];pep=x['peptide_sequence'];a=int(x['start1'])-1;b=int(x['end1']);n=int(x['reported_ntt']);s=proteins.get(p);seq=s[1] if s else None
            require(row['run_id']==x['run_id'] and row['native_spectrum_id']==x['spectrum_id'] and row['peptide']==pep and row['charge']==int(x['charge']) and row['accession']==p and row['reported_ntt']==n and row['ordinal']==0,'Primary provenance mismatch')
            require(row['hit_rank'] is None and row['scavager_decoy'] is None and row['filtered']==(1 if row['source_role']=='fragpipe_psm' else None),'Unexpected historical metadata')
            require(row['upstream_source_sha256']==x['source_sha256'] and row['upstream_source_record_number']==int(x['source_record_number']),'Source locator mismatch')
            require(row['upstream_source_verified']==int(row['source_role']=='fragpipe_psm'),'Upstream source verification flag')
            if row['upstream_source_verified']:require(row['physical_source_sha']==x['source_sha256'] and int(row['source_locator'])==int(x['source_record_number']),'Direct source mismatch')
            require(json.loads(zlib.decompress(row['hit_json']))==x and json.loads(zlib.decompress(row['scores_json']))=={k:x[k] for k in ('reported_probability','reported_qvalue')},'Raw confidence mismatch')
            require(row['reported_probability']==(x['reported_probability'] or None) and row['reported_qvalue']==(x['reported_qvalue'] or None) and row['reported_decoy']==x['is_decoy'] and row['reported_contaminant']==x['is_contaminant'],'Source confidence/status mismatch')
            require(row['form_sequence']==pep and row['proforma'] is None and row['proforma_status']=='raw_source_modifications_preserved' and json.loads(row['modifications_json'])=={k:x[k] for k in ('source_engine','modified_sequence','assigned_modifications')},'Modification mismatch')
            def enz(t,i):
                if i==0 or i==len(t):return True
                return t[i-1] in 'KR' and (not r['nocut'] or t[i] not in r['nocut'])
            def ends(t,i,j):return (enz(t,i) or (r['clip_nterm_m'] and i==1 and t.startswith('M')),enz(t,j))
            exact=seq is not None and b<=len(seq) and seq[a:b]==pep
            actual=None;l=rr=None;prev=nxt=None;status='primary_missing' if seq is None else 'primary_sequence_mismatch'
            if exact:
                prev=seq[a-1] if a else '-';nxt=seq[b] if b<len(seq) else '-';l,rr=ends(seq,a,b)
                status='primary_flank_mismatch'
                if (prev,nxt)==(x['prev_aa'],x['next_aa']):
                    actual=int(l)+int(rr);status='primary_ntt_disagreement' if n!=actual else 'primary_not_target_noncontaminant' if x['is_decoy']!='false' or x['is_contaminant']!='false' else 'primary_concordant'
            if seq is not None and x['is_decoy']!='unknown' and (x['is_decoy']=='true')!=p.startswith(prefix):status='primary_decoy_status_conflict'
            if n<min_ntt:status='outside_declared_search_specificity'
            require(row['primary_status']==status and row['derived_ntt']==actual and row['actual_ntt']==actual and row['actual_prev']==prev and row['actual_next']==nxt,'Independent primary status mismatch')
            require(row['attributed_protein']==(s[0] if s else None),'Attribution identity')
            require(row['occurrences']==(len(list(re.finditer('(?='+re.escape(pep)+')',seq))) if seq else 0),'Primary exact occurrence count')
            if exact:
                require(row['mapping_id'] and row['mapping_protein']==s[0] and row['reference_source_id']==s[2] and (row['start1'],row['end1'])==(a+1,b) and (row['left_tryptic'],row['right_tryptic'])==(int(l),int(rr)) and json.loads(row['rule_id'])==r,'Independent mapping mismatch')
            else:require(row['mapping_id'] is None,'Unverified mapping promoted')
            should=exact and status=='primary_concordant' and n in (1,2)
            if should:
                bond=b if l else a;kind='fully_tryptic_control' if n==2 else 'semi_C' if l else 'semi_N'
                if bond in (0,len(seq)):kind='native_terminus_control'
                require(row['site_id'] and row['event_id'] and row['site_protein']==s[0] and row['site_reference']==s[2] and row['bond0']==bond and row['end_class']==kind and row['event_site']==row['site_id'] and row['evidence_event']==row['event_id'] and row['evidence_mapping']==row['mapping_id'] and row['evidence_ordinal']==0,'Independent event/evidence mismatch')
                classes[kind]+=1;sites.add((p,bond));events.add((p,bond,kind))
            else:require(all(row[k] is None for k in ('site_id','event_id','evidence_event')),'Unverified candidate promoted')
            expected_alts=json.loads(x['mapped_proteins_json']);observed=[]
            while alt is not None and alt['psm_id']==pid:
                ap=alt['accession'];target=proteins.get(ap);hits=[]
                if target:
                    t=target[1];q=pep.translate(str.maketrans('I','L'));v=t.translate(str.maketrans('I','L'));start=0
                    while (i:=v.find(q,start))!=-1:
                        j=i+len(q);hits.append([i+1,j,'exact' if t[i:j]==pep else 'IL_only',sum(ends(t,i,j))]);start=i+1
                kind='missing' if target is None else 'exact' if any(h[2]=='exact' for h in hits) else 'IL_only' if hits else 'not_found'
                require(alt['ordinal']==len(observed)+1 and alt['mapping_status']==kind and json.loads(alt['occurrences_json'])==hits,'Alternative occurrence mismatch');observed.append(ap);stats['alternative_'+kind]+=1;alt=next(alt_rows,None)
            require(observed==expected_alts,'Alternative source order mismatch')
            logical.update(canonical([x,status,actual,observed,row['site_id'],row['event_id']]).encode());logical.update(b'\n');stats['rows']+=1;stats[status]+=1
        require(alt is None,'Unconsumed alternatives');require(stats['rows']==db.execute('SELECT count(*) FROM psm').fetchone()[0],'Join cardinality')
        require(len(sites)==db.execute('SELECT count(*) FROM site').fetchone()[0] and len(events)==db.execute('SELECT count(*) FROM event').fetchone()[0] and sum(classes.values())==db.execute('SELECT count(*) FROM evidence').fetchone()[0],'Orphan or duplicate site/event/evidence')
        semantic=hashlib.sha256();semantic.update(canonical(cfg).encode());last=None
        for rr in db.execute('SELECT p.run_id,u.normalized_json FROM psm p JOIN universal_identification u USING(psm_id) ORDER BY p.run_id,CAST(p.source_locator AS INTEGER)'):
            if rr[0]!=last:semantic.update(canonical(rr[0]).encode());last=rr[0]
            semantic.update(canonical(json.loads(rr[1])).encode());semantic.update(b'\n')
        require(semantic.hexdigest()==revision,'Independent revision mismatch')
        proof={'status':'PASS','rows':stats['rows'],'statuses':dict(stats),'evidence_by_class':dict(classes),'sites':len(sites),'events':len(events),'semi_sites':sum(1 for p,b in sites if (p,b,'semi_N') in events or (p,b,'semi_C') in events),'scientific_projection_sha256':logical.hexdigest()}
    finally:db.close()
    require(digest(path)==before,'Database changed during verification');return proof

def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
