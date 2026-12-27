"""Stage 4.1.1: exact UniProt identifier syntax normalization, diagnostics, no coordinate remapping."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
import gzip, re
from .native_reader import sha256
from .stage40_sources import native_scope, CREATE
from .stage41_merops import CONTRACT, INSERT, CHUNK, MAX_LINE, parse_rows, annotate, export_zip, LIMITATIONS

VERSION='stage41_1_known_sites_v1'
ACCESSION=re.compile(r'(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})(?:-[1-9][0-9]*)?')


def normalize_accession(raw):
    if not isinstance(raw,str): return None
    if ACCESSION.fullmatch(raw): return raw
    parts=raw.split('|')
    if len(parts)==3 and parts[0] in ('sp','tr') and ACCESSION.fullmatch(parts[1]) and parts[2] and not any(c.isspace() for c in parts[2]):
        return parts[1]
    return None


def normalize_scope(scope):
    records=[]
    for r in scope['records']:
        raw=r['accession']; key=normalize_accession(raw)
        records.append(dict(r,accession=key,accession_raw=raw,uniprot_accession=key,
            accession_normalization_status='unsupported' if key is None else 'bare' if key==raw else 'uniprot_fasta_token'))
    return dict(scope,records=records)

def extract_with_diagnostics(path, accessions, keys):
    # The five table schemas are pinned to the DDL supplied by the operator.
    found={}; counts=Counter(); kept=defaultdict(list); current=None; cols=[]
    external_keys=defaultdict(set); matched_keys=defaultdict(set); matched_rows=Counter()
    with gzip.open(path,'rb') as f:
        while True:
            line=f.readline(CHUNK)
            if not line: break
            m=INSERT.match(line)
            if m:
                name=m[1].decode('ascii')
                if name in CONTRACT:
                    if name not in found: raise ValueError(f'INSERT before verified DDL: {name}')
                    if m[2] is not None:
                        explicit=[x.strip().strip(b'`').decode('ascii') for x in m[2].split(b',')]
                        if explicit!=CONTRACT[name]: raise ValueError('Unexpected INSERT columns')
                    if not line.endswith(b'\n') and len(line)==CHUNK:
                        line+=f.readline(MAX_LINE-CHUNK+1)
                    if len(line)>MAX_LINE or not line.rstrip().endswith(b';'): raise ValueError(f'Unbounded or multiline INSERT: {name}')
                    for row in parse_rows(line,m.end(),len(CONTRACT[name]), (CONTRACT[name].index("storable"),) if name=="code" else ()):
                        counts[name]+=1
                        r=dict(zip(CONTRACT[name],row))
                        if name in ('substrate','cleavage','Substrate_search'):
                            acc=r['Uniprot'] if name=='Substrate_search' else r['uniprot_acc']
                            external_keys[name].add(acc)
                            if acc in accessions:
                                matched_keys[name].add(acc); matched_rows[name]+=1
                            relevant=(acc,r['resnum']) in keys if name=='Substrate_search' else acc in accessions
                        else: relevant=True
                        if relevant: kept[name].append(r)
                    continue
            # Fail closed for insert variants into the selected tables.
            if re.match(rb'^\s*(?:INSERT|REPLACE)\b',line,re.I) and not m:
                if any(('`'+n+'`').encode() in line[:512] for n in CONTRACT):
                    raise ValueError('Unsupported selected-table INSERT syntax')
            if len(line)==CHUNK and not line.endswith(b'\n'):
                if current is not None: raise ValueError('Overlong selected DDL')
                while line and not line.endswith(b'\n'): line=f.readline(CHUNK)
                continue
            if current is not None:
                c=re.match(rb'^\s+`([^`]+)`\s',line)
                if c: cols.append(c[1].decode('ascii'))
                if line.rstrip().endswith(b';'):
                    if cols!=CONTRACT[current]: raise ValueError(f'DDL contract mismatch: {current}: {cols}')
                    found[current]=cols; current=None
            else:
                c=CREATE.match(line)
                if c:
                    name=next(g for g in c.groups() if g is not None).decode('ascii')
                    if name in CONTRACT:
                        if name in found: raise ValueError(f'Duplicate DDL: {name}')
                        current=name; cols=[]
    if current or set(found)!=set(CONTRACT): raise ValueError(f'Missing/incomplete selected DDL: {set(CONTRACT)-set(found)}')
    if any(counts[n]==0 for n in ('cleavage','substrate')): raise ValueError('Critical source table is empty')
    diagnostics={n:{'external_distinct_nonempty_accessions':len({x for x in external_keys[n] if x}),
        'external_accession_examples':sorted(x for x in external_keys[n] if x)[:12],
        'intersecting_accessions':len(matched_keys[n]),'rows_with_intersecting_accessions':matched_rows[n],
        'retained_rows':len(kept[n])} for n in ('substrate','cleavage','Substrate_search')}
    return kept, dict((n,counts[n]) for n in CONTRACT), diagnostics



def compute(scope,path):
    normalized=normalize_scope(scope)
    eligible=[r for r in normalized['records'] if r['status']=='target_internal_bond']
    accessions={r['accession'] for r in eligible if r['accession'] is not None}
    keys={(r['accession'],r['bond0']) for r in eligible if r['accession'] is not None}
    data,counts,diagnostics=extract_with_diagnostics(path,accessions,keys)
    summary,tables=annotate(normalized,data)
    for r in tables['sites']:
        r['accession']=r['accession_raw']
        if r['status']=='target_internal_bond' and r['uniprot_accession'] is None:
            r['mapping_status']='unsupported_native_accession'
    summary['site_mapping_status_counts']=dict(Counter(r['mapping_status'] for r in tables['sites']))
    lookup={r['site_id']:r for r in tables['sites']}
    for name in ('cleavage_candidates','search_metadata'):
        for r in tables[name]:
            native=lookup[r['site_id']]
            r.update(native_accession_raw=native['accession_raw'],native_uniprot_accession=native['uniprot_accession'])
    native_stats={'distinct_normalized_accessions':len(accessions),'distinct_accession_bond_keys':len(keys),
        'target_site_normalization_counts':dict(Counter(r['accession_normalization_status'] for r in eligible)),
        'target_sites_with_cleavage_accession':sum(r['external_accession_cleavage_rows']>0 for r in tables['sites']),
        'target_sites_with_coordinate_candidates':sum(r['coordinate_candidate_count']>0 for r in tables['sites'])}
    gate='completed_descriptive' if accessions and diagnostics['cleavage']['intersecting_accessions'] else 'blocked_no_accession_overlap'
    return summary,tables,counts,{'native':native_stats,'external':diagnostics},gate


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('db','sha256','revision','merops','merops-sha256','output'): p.add_argument('--'+name,required=True)
    a=p.parse_args(); out=Path(a.output)
    if out.exists(): raise FileExistsError(out)
    if sha256(a.merops)!=a.merops_sha256: raise ValueError('MEROPS SHA256 mismatch')
    scope=native_scope(a.db,a.sha256,a.revision)
    print('=== READ-ONLY MEROPS EXTRACTION (normalized UniProt keys) ===',flush=True)
    summary,tables,counts,diagnostics,gate=compute(scope,a.merops)
    if sha256(a.merops)!=a.merops_sha256 or sha256(a.db)!=a.sha256: raise ValueError('Input hash changed')
    manifest={'stage':VERSION,'annotation_status':gate,'native_sha256':a.sha256,'scientific_revision':a.revision,
      'merops_sha256':a.merops_sha256,'merops_filename':Path(a.merops).name,'merops_release_verified':False,
      'source_url':'https://ftp.ebi.ac.uk/pub/databases/merops/current_release/meropsweb126.sql.gz',
      'source_table_counts':counts,'accession_diagnostics':diagnostics,'summary':summary,
      'table_row_counts':{k:len(v) for k,v in tables.items()},'limitations':LIMITATIONS+[
      'Only bare UniProt and sp|accession|entry / tr|accession|entry native identifiers are supported. Original identifiers retained; isoform suffixes unchanged.',
      'Zero accession overlap is a blocked diagnostic outcome, not a validated annotation. Zero exact sites after positive accession overlap is permitted.']}
    export_zip(out,manifest,tables)
    print(json.dumps(manifest,indent=2,ensure_ascii=False)); print('OUTPUT SHA256:',sha256(out))
    print('STAGE 4.1.1 ANNOTATION:', 'PASS' if gate=='completed_descriptive' else gate)
    if gate!='completed_descriptive': raise SystemExit(3)

if __name__=='__main__': main()
