#!/usr/bin/env python3
"""DDA identification-only store. No fabricated Scavager rows, rank, PEP, or FDR families."""
import argparse, csv, hashlib, json, sqlite3, sys, zlib
from collections import Counter
from pathlib import Path
from stg_identification_intake import (sha, js, fasta, rule, inspect, boundaries,
    normalized_fp, universal_rows, req)

VERSION='universal-native-1'
POLICY='reported_primary_coordinate_only; exact sequence and flanks; NTT concordance; target noncontaminant; alternatives diagnostic only'

def ident(prefix, *v): return prefix+':'+hashlib.sha256(js(v).encode()).hexdigest()
def pack(v): return zlib.compress(js(v).encode())
def insert(db, table, values, ignore=False):
    db.execute('INSERT '+('OR IGNORE ' if ignore else '')+'INTO '+table+' VALUES('+','.join('?' for _ in values)+')',values)

def schema(stage50):
    p=Path(stage50)/'import_core/src/native_studio/schema.sql'
    s=p.read_text()
    # Separate contract, NOT the historical native-store-2 contract.
    for old,new in [('hit_rank INTEGER NOT NULL CHECK(hit_rank>0)','hit_rank INTEGER CHECK(hit_rank>0)'),
      ('filtered INTEGER NOT NULL DEFAULT 0','filtered INTEGER DEFAULT NULL'),
      ("proforma_status='unresolved_mass_representation_preserved'","proforma_status IN ('unresolved_mass_representation_preserved','raw_source_modifications_preserved')")]:
        req(s.count(old)==1,'Unexpected parent schema: '+old);s=s.replace(old,new)
    return s+'''
CREATE TABLE universal_identification(psm_id TEXT PRIMARY KEY REFERENCES psm, normalized_json TEXT NOT NULL, primary_status TEXT NOT NULL, derived_ntt INTEGER, upstream_source_sha256 TEXT NOT NULL, upstream_source_record_number INTEGER NOT NULL, upstream_source_verified INTEGER NOT NULL CHECK(upstream_source_verified IN (0,1)), reported_probability TEXT, reported_qvalue TEXT, reported_decoy TEXT NOT NULL, reported_contaminant TEXT NOT NULL);
CREATE TABLE universal_alternative(psm_id TEXT NOT NULL REFERENCES psm, ordinal INTEGER NOT NULL, accession TEXT NOT NULL, mapping_status TEXT NOT NULL, occurrences_json TEXT NOT NULL, PRIMARY KEY(psm_id,ordinal));
CREATE INDEX universal_alternative_acc ON universal_alternative(accession);
'''

def create_store(stage50, fasta_path, inputs, out, digestion, min_ntt, decoy_prefix, source_format, reference_defaults=None):
    """inputs=[(run_id, file)]. No merging searches or hidden FDR filtering."""
    req(digestion==rule(digestion['cut'],digestion['nocut'],digestion['clip_nterm_m']),'Unsupported digestion rule');req(source_format in ('fragpipe','universal'),'Unsupported input format');req(min_ntt in (1,2),'Unsupported min NTT');req(bool(decoy_prefix),'Explicit decoy prefix required')
    req(len(inputs)>0 and len({r for r,p in inputs})==len(inputs),'Duplicate/empty runs')
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    candidate=out/'candidate.sqlite'; final=out/'native.sqlite'
    fhash=sha(fasta_path); seq=fasta(fasta_path); desc={}
    with Path(fasta_path).open(encoding='utf-8-sig') as f:
        for l in f:
            if l.startswith('>'):
                h=l[1:].strip().split(maxsplit=1);desc[h[0]]=h[1] if len(h)>1 else ''
    reference_defaults=reference_defaults or {'min_length':7,'max_length':30,'max_missed_cleavages':2,'origin':'illustrative defaults; not verified search parameters'}
    req(set(reference_defaults)=={'min_length','max_length','max_missed_cleavages','origin'} and all(type(reference_defaults[k]) is int for k in ('min_length','max_length','max_missed_cleavages')) and 4<=reference_defaults['min_length']<=reference_defaults['max_length']<=60 and 0<=reference_defaults['max_missed_cleavages']<=5 and bool(reference_defaults['origin']),'Invalid reference settings')
    cfg={'reference_defaults':reference_defaults,'contract':VERSION,'policy':POLICY,'digestion':digestion,'minimum_reported_ntt':min_ntt,'decoy_prefix':decoy_prefix,'fasta_sha256':fhash,'confidence':'as reported; no FDR recalibration or claimed family scope','upstream_acceptance':'provided PSM table; no new confidence threshold','algorithm_sha256':sha(__file__),'parent_schema_sha256':sha(Path(stage50)/'import_core/src/native_studio/schema.sql'),'occurrences_definition':'all exact sequence occurrences in reported primary protein; only reported coordinate eligible'}
    db=sqlite3.connect(candidate);db.execute('PRAGMA foreign_keys=ON');db.executescript(schema(stage50))
    fasta_id='SRC:'+fhash; protein_ids={p:ident('PROT',fasta_id,p) for p in seq}
    totals=Counter();run_stats={}; input_hashes={}; semantic=hashlib.sha256();semantic.update(js(cfg).encode());seen_source=set();source_locators=set();physical_spectra=set()
    try:
        insert(db,'source',(fasta_id,fhash,Path(fasta_path).stat().st_size,'fasta',None,Path(fasta_path).name,Path(fasta_path).name,'verified_at_ingest'))
        db.executemany('INSERT INTO protein VALUES(?,?,?,?,?,?)',((protein_ids[p],fasta_id,p,s,int(p.startswith(decoy_prefix)),desc[p]) for p,s in sorted(seq.items())))
        for rid,path in sorted(inputs):
            path=Path(path);digest=sha(path);req(digest not in seen_source and digest!=fhash,'Duplicate physical input');seen_source.add(digest);input_hashes[str(path)]=digest
            sid='SRC:'+digest;stats=Counter();spectra=set();source_hashes=set(); semantic.update(js(rid).encode())
            insert(db,'source',(sid,digest,path.stat().st_size,source_format+'_psm',rid,path.name,path.name,'verified_at_ingest'))
            insert(db,'run',(rid,sid,js({**cfg,'source_format':source_format,'input_sha256':digest}),None,Path(fasta_path).name,'unverified',0))
            insert(db,'run_reference',(rid,fasta_id,fhash,'unverified'))
            for i,x in enumerate(normalized_fp(path,rid,digest) if source_format=='fragpipe' else universal_rows(path),1):
                req(x['run_id']==rid,'Run ID mismatch');req(x['spectrum_id'] not in spectra,'Duplicate spectrum in run');spectra.add(x['spectrum_id']);physical_key=(x['spectrum_file'],x['spectrum_id']);req(physical_key not in physical_spectra,'Same source spectrum in multiple runs');physical_spectra.add(physical_key);loc=(x['source_sha256'],x['source_record_number']);req(loc not in source_locators,'Duplicate original source locator');source_locators.add(loc);source_hashes.add(x['source_sha256'])
                status,actual,prior,clip,site,event,ac,alts=inspect(x,seq,digestion); n=int(x['reported_ntt']);p=x['primary_protein'];pep=x['peptide_sequence'];a=int(x['start1'])-1;b=int(x['end1']);s=seq.get(p);pid=ident('PSM',rid,x['source_sha256'],x['source_record_number']);pf=ident('PF',x['source_engine'],pep,x['modified_sequence'],x['assigned_modifications']);mods={'source_engine':x['source_engine'],'modified_sequence':x['modified_sequence'],'assigned_modifications':x['assigned_modifications']}
                semantic.update(js(x).encode());semantic.update(b'\n');stats['rows']+=1;stats['reported_ntt_'+str(n)]+=1
                if p in seq and x['is_decoy']!='unknown' and (x['is_decoy']=='true')!=p.startswith(decoy_prefix):status='primary_decoy_status_conflict'
                if n<min_ntt:status='outside_declared_search_specificity'
                stats[status]+=1;stats['with_alternatives']+=bool(alts)
                for k,v in ac.items():stats['alternative_'+k]+=v
                insert(db,'peptidoform',(pf,pep,js(mods),None,'raw_source_modifications_preserved'),True)
                # Native-compatible projection; no hit rank or Scavager decoy is invented.
                insert(db,'psm',(pid,rid,sid,str(i),x['spectrum_id'],x['spectrum_id'],int(x['charge']),None,pf,pep,js(mods),None,None,pack({'spectrum_file':x['spectrum_file']}),pack(x),pack({'reported_probability':x['reported_probability'],'reported_qvalue':x['reported_qvalue']}),1 if source_format=='fragpipe' else None,None))
                insert(db,'attribution',(pid,0,p,protein_ids.get(p),x['prev_aa'],x['next_aa'],n,'reported_primary',js({'source_protein':p,'alternatives':json.loads(x['mapped_proteins_json'])})))
                insert(db,'universal_identification',(pid,js(x),status,actual,x['source_sha256'],int(x['source_record_number']),int(source_format=='fragpipe'),x['reported_probability'] or None,x['reported_qvalue'] or None,x['is_decoy'],x['is_contaminant']))
                for j,(ap,kind,hits) in enumerate(alts,1):insert(db,'universal_alternative',(pid,j,ap,kind,js(hits)))
                mid=stid=eid=None; left=right=None;actual_prev=actual_next=None;occurrences=0
                if s is not None:
                    off=0
                    while (found:=s.find(pep,off))>=0:occurrences+=1;off=found+1
                exact=s is not None and b<=len(s) and s[a:b]==pep
                if exact:
                    left,right=boundaries(s,a,b,digestion);actual_prev=s[a-1] if a else '-';actual_next=s[b] if b<len(s) else '-';mid=ident('MAP',pf,protein_ids[p],a+1,b, digestion)
                    insert(db,'mapping',(mid,pf,protein_ids[p],fasta_id,a+1,b,int(left),int(right),js(digestion)),True)
                eligible=exact and status=='primary_concordant' and n in (1,2)
                if eligible:
                    bond=b if left else a;kind='fully_tryptic_control' if n==2 else 'semi_C' if left else 'semi_N'
                    if bond in (0,len(s)):kind='native_terminus_control'
                    stid=ident('SITE',fasta_id,protein_ids[p],bond);eid=ident('EV',stid,kind)
                    insert(db,'site',(stid,protein_ids[p],fasta_id,bond),True);insert(db,'event',(eid,stid,kind),True)
                    insert(db,'evidence',(eid,mid,pid,0,'site_verified_candidate','REPORTED_PRIMARY_COORDINATE_ONLY'))
                    stats['evidence_'+kind]+=1
                insert(db,'lineage',(ident('LINK',pid,mid,eid),pid,0,mid,stid,eid,'site_verified_candidate' if eligible else 'sequence_verified' if exact else 'reported_only','REPORTED_PRIMARY_COORDINATE_ONLY' if eligible else status,x['prev_aa'],actual_prev,x['next_aa'],actual_next,n,actual,occurrences))
                insert(db,'audit',(sid,'psm',str(i),'retained',pid,status,'Raw PSM retained; site eligibility separate'))
            req(stats['rows']>0,'Empty run');req(len(source_hashes)==1,'One reported source hash per run required')
            req(sha(path)==digest,'Input changed');run_stats[rid]=dict(stats);totals.update(stats)
        revision=semantic.hexdigest();insert(db,'meta',('summary',js({'analysis_revision':revision,'dataset_scope':sorted(run_stats),'import_contract':VERSION,'parameters':cfg})))
        counts={t:db.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('source','run','protein','psm','attribution','mapping','site','event','evidence','lineage','confidence','scv_row','universal_identification','universal_alternative','audit')}
        classes=dict(db.execute('SELECT end_class,count(*) FROM event GROUP BY end_class'));semis=db.execute("SELECT count(DISTINCT site_id) FROM event WHERE end_class IN ('semi_N','semi_C')").fetchone()[0]
        req(not db.execute('PRAGMA foreign_key_check').fetchall(),'Foreign key error');req(db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','SQLite integrity failure');db.commit()
    finally:db.close()
    req(sha(fasta_path)==fhash,'FASTA changed');req(all(sha(p)==h for p,h in input_hashes.items()),'Input changed')
    from stg_universal_verify import verify
    proof=verify(candidate,revision)
    candidate.rename(final)
    report={'status':'PASS_NATIVE_PRIMARY_ONLY','contract':VERSION,'policy':POLICY,'db':str(final.resolve()),'sha256':sha(final),'revision':revision,'runs':sorted(run_stats),'counts':counts,'event_classes':classes,'semi_sites':semis,'run_stats':run_stats,'parameters':cfg,'proof':proof,'constructed_fixture':False,'source_format':source_format,'input_hashes':input_hashes}
    (out/'report.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n');return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage50',required=True,type=Path);p.add_argument('--fasta',required=True,type=Path);p.add_argument('--input',action='append',required=True,help='RUN_ID=FILE');p.add_argument('--out',required=True,type=Path);p.add_argument('--format',choices=['fragpipe','universal'],required=True);p.add_argument('--nocut',choices=['','P'],required=True);p.add_argument('--clip-nterm-m',choices=['yes','no'],required=True);p.add_argument('--min-ntt',choices=[1,2],type=int,required=True);p.add_argument('--decoy-prefix',required=True);p.add_argument('--reference-min-length',type=int,default=7);p.add_argument('--reference-max-length',type=int,default=30);p.add_argument('--reference-missed',type=int,default=2);a=p.parse_args();pairs=[x.split('=',1) for x in a.input];req(all(len(x)==2 and all(x) for x in pairs),'Expected RUN=FILE');r=create_store(a.stage50,a.fasta,pairs,a.out,rule(nocut=a.nocut,clip=a.clip_nterm_m=='yes'),a.min_ntt,a.decoy_prefix,a.format,{'min_length':a.reference_min_length,'max_length':a.reference_max_length,'max_missed_cleavages':a.reference_missed,'origin':'user-selected reference assumptions; not independently verified'});print(json.dumps(r,indent=2))
if __name__=='__main__': main()
