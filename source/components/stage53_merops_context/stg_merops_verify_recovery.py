"""Independent checks of the exported tables against pinned native scope and each other."""
import argparse, csv, io, json, zipfile, hashlib
from collections import Counter, defaultdict
from pathlib import Path
from native_reader import sha256
from stage40_sources import native_scope

TABLES=('sites','cleavage_candidates','search_metadata','external_substrates','protease_codes','protease_names','protease_summary')

def check(ok,msg):
    if not ok: raise ValueError(msg)

def summary_check(t,m):
    return m['summary']['candidate_mapping_status_counts']==dict(Counter(r['mapping_status'] for r in t['cleavage_candidates']))

def verify(path,scope,db_sha,revision,merops_sha):
    with zipfile.ZipFile(path) as z:
        names=['manifest.json']+[n+'.'+ext for n in TABLES for ext in ('json','csv')]
        check(sorted(z.namelist())==sorted(names) and z.testzip() is None,'ZIP inventory/CRC')
        m=json.loads(z.read('manifest.json')); t={n:json.loads(z.read(n+'.json')) for n in TABLES}
        check(m['stage']=='stage41_2_known_sites_v1' and m['annotation_status']=='completed_descriptive','annotation not accepted')
        check(m.get('context_decoder_revision')=='noncanonical_quarantine_v2','decoder revision missing')
        check((m['native_sha256'],m['scientific_revision'],m['merops_sha256'])==(db_sha,revision,merops_sha),'provenance mismatch')
        for n,rr in t.items():
            check(len(rr)==m['table_row_counts'][n],n+' count')
            cc=list(csv.DictReader(io.StringIO(z.read(n+'.csv').decode())))
            check(len(cc)==len(rr),n+' CSV count')
            for a,b in zip(cc,rr):
                check(all(a.get(k)==('' if v is None else str(v)) for k,v in b.items()),n+' CSV values')
    original={r['site_id']:r for r in scope['records']}; sites={r['site_id']:r for r in t['sites']}
    check(len(sites)==len(t['sites']) and set(sites)==set(original),'site identity coverage')
    for sid,r in sites.items():
        check(all(r[k]==v for k,v in original[sid].items()),'native identity changed')
        raw=r['accession_raw']; norm=r['uniprot_accession']
        check(raw==r['accession'],'raw accession not preserved')
        if norm is not None:
            check(norm==(raw.split('|')[1] if raw.startswith(('sp|','tr|')) else raw),'key extraction mismatch')
    check(m['accession_diagnostics']['external']['cleavage']['intersecting_accessions']>0,'zero accession overlap')
    subs={r['uniprot_acc']:r for r in t['external_substrates']}
    check(len(subs)==len(t['external_substrates']),'duplicate substrates')
    for acc,r in subs.items():
        seq=r['sequence']; digest=hashlib.sha256(seq.encode('ascii')).hexdigest() if seq else None
        check(digest==r['sequence_sha256'] and (len(seq) if seq else None)==r['sequence_length'],'substrate digest/length')
    # Independently decode source residue names (not imported from annotation code).
    three=dict(Ala='A',Arg='R',Asn='N',Asp='D',Cys='C',Gln='Q',Glu='E',Gly='G',His='H',Ile='I',Leu='L',Lys='K',Met='M',Phe='F',Pro='P',Ser='S',Thr='T',Trp='W',Tyr='Y',Val='V')
    canonical=set(three.values())
    cols=('Site_P4','Site_P3','Site_P2','Site_P1','Site_P1prime','Site_P2prime','Site_P3prime','Site_P4prime')
    bysite=defaultdict(list); bycode=defaultdict(list); search=defaultdict(list); candidate_keys=set()
    conflicts=set(); noncanonical=set(); special=[]; compared_total=linked_total=disagreement_rows=0
    for r in t['search_metadata']:
        check(r['site_id'] in sites,'orphan search row'); search[r['site_id']].append(r)
        if r['link_status']!='same_accession_position_code':
            check(r['link_status']=='no_primary_cleavage_record' and r['context_positions_compared'] is None,'search-only status')
            continue
        linked_total+=1
        site=sites[r['site_id']]; check(r['Uniprot']==site['uniprot_accession'] and r['resnum']==site['bond0'],'search key mismatch')
        seq=subs.get(r['Uniprot'],{}).get('sequence'); b=r['resnum']; compared=0; mismatches=[]
        for i,k in enumerate(cols):
            raw=r[k]
            if raw in (None,'','-',"'-'"): continue
            if raw in ('Xaa','AMC'):
                noncanonical.add((r['site_id'],r['code']))
                special.append(dict(site_id=r['site_id'],code=r['code'],cleavageID=r['cleavageID'],position=k,raw=raw))
                continue
            aa=raw if raw in canonical else three.get(raw)
            check(aa is not None,'unsupported residue in linked context')
            j=b-4+i
            if seq and 0<=j<len(seq):
                compared+=1
                if seq[j]!=aa: mismatches.append(k)
        check((compared,','.join(mismatches))==(r['context_positions_compared'],r['context_disagreements']),'context audit mismatch')
        compared_total+=compared
        if mismatches:
            conflicts.add((r['site_id'],r['code'])); disagreement_rows+=1
    for r in t['cleavage_candidates']:
        sid=r['site_id']; check(sid in sites,'orphan candidate'); s=sites[sid]
        key=(sid,r['code']); check(key not in candidate_keys,'duplicate site/code candidate'); candidate_keys.add(key)
        check(r['uniprot_acc']==s['uniprot_accession'] and r['p1']==s['bond0'],'candidate key mismatch')
        bysite[sid].append(r)
        sub=subs.get(r['uniprot_acc'],{}); seq=sub.get('sequence'); b=r['p1']
        pair=seq[b-1]+'|'+seq[b] if seq and 0<b<len(seq) else None
        expected='coordinate_only_sequence_missing' if not seq else 'sequence_mismatch' if sub['sequence_sha256']!=s['sequence_sha256'] else 'coordinate_context_mismatch' if pair is None or pair!=s['cleavage_pair'] else 'external_context_conflict' if key in conflicts else 'external_context_noncanonical' if key in noncanonical else 'exact_sequence_and_site'
        check(r['mapping_status']==expected,'candidate mapping classification mismatch')
        if r['mapping_status']=='exact_sequence_and_site':
            sub=subs.get(r['uniprot_acc']); check(sub is not None,'exact match without substrate')
            b=r['p1']; seq=sub['sequence']; check(0<b<len(seq),'bond out of range')
            check(sub['sequence_sha256']==s['sequence_sha256']==r['external_sequence_sha256'],'exact sequence mismatch')
            check(seq[b-1]+'|'+seq[b]==s['cleavage_pair']==r['external_cleavage_pair'],'exact local pair mismatch')
            check(key not in conflicts,'exact despite external context conflict')
            bycode[r['code']].append(r)
    for sid,s in sites.items():
        rr=bysite[sid]; exact=[r for r in rr if r['mapping_status']=='exact_sequence_and_site']; exp=[r for r in exact if r['cleavage_evidence']=='experimental']; phys=[r for r in exp if r['cleavage_type']=='physiological']
        check([len(rr),len(exact),len(exp),len(phys)]==[s[k] for k in ('coordinate_candidate_count','exact_match_count','exact_experimental_count','exact_experimental_physiological_count')],'site counts mismatch')
    check(conflicts<=candidate_keys,'orphan linked context conflict')
    check(noncanonical<=candidate_keys,'orphan noncanonical context')
    check(m.get('noncanonical_linked_contexts')==sorted(special,key=lambda r:(r['site_id'],r['code'],str(r['cleavageID']),r['position'])),'noncanonical inventory mismatch')
    check(summary_check(t,m),'candidate status summary mismatch')
    summary=m['summary']; check(summary['site_count']==len(sites),'site count summary')
    check((linked_total,compared_total,disagreement_rows)==tuple(summary[k] for k in ('context_linked_rows','context_positions_compared','context_disagreement_rows')),'context summary mismatch')
    check(summary['target_site_count']==sum(s['status']=='target_internal_bond' for s in sites.values()),'target count summary')
    check(summary['site_mapping_status_counts']==dict(Counter(s['mapping_status'] for s in sites.values())),'status summary')
    check(summary['candidate_rows']==len(t['cleavage_candidates']),'candidate rows summary')
    for name,key in [('exact_sites','exact_match_count'),('exact_experimental_sites','exact_experimental_count'),('exact_experimental_physiological_sites','exact_experimental_physiological_count')]:
        check(summary[name]==sum(s[key]>0 for s in sites.values()),name+' summary')
        for cls in ('semi_N','semi_C'):
            check(summary['by_orientation'][cls][name]==sum(bool(s[cls]) and s[key]>0 for s in sites.values()),name+' orientation')
    ranking={r['code']:r for r in t['protease_summary']}; check(set(ranking)==set(bycode),'ranking codes')
    for c,rr in bycode.items():
        exp=[r for r in rr if r['cleavage_evidence']=='experimental']; phys=[r for r in exp if r['cleavage_type']=='physiological']
        for name,rows in [('exact_sites',rr),('experimental_sites',exp),('experimental_physiological_sites',phys)]:
            check(ranking[c][name]==len({r['site_id'] for r in rows}),'ranking site counts')
    return {'status':'PASS','zip_sha256':sha256(path),'sites':len(sites),'candidates':len(t['cleavage_candidates']),'exact_sites':summary['exact_sites'],'accession_diagnostics':m['accession_diagnostics']}

def main():
    p=argparse.ArgumentParser();
    for n in ('db','sha256','revision','merops-sha256','bundle'): p.add_argument('--'+n,required=True)
    a=p.parse_args(); scope=native_scope(a.db,a.sha256,a.revision)
    print(json.dumps(verify(a.bundle,scope,a.sha256,a.revision,a.merops_sha256),indent=2))
if __name__=='__main__': main()
