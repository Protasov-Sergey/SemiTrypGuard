"""Stage 4.1.1: exact UniProt identifier syntax normalization, diagnostics, no coordinate remapping."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
import gzip, re
from native_reader import sha256
from stage40_sources import native_scope, CREATE
from stage41_merops import export_zip, LIMITATIONS
from stage41_1_merops import normalize_scope, extract_with_diagnostics
from stg_merops_context_recovery import annotate, decode_residue

VERSION='stage41_2_known_sites_v1'
ACCESSION=re.compile(r'(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})(?:-[1-9][0-9]*)?')


def compute(scope,path):
    normalized=normalize_scope(scope)
    eligible=[r for r in normalized['records'] if r['status']=='target_internal_bond']
    accessions={r['accession'] for r in eligible if r['accession'] is not None}
    keys={(r['accession'],r['bond0']) for r in eligible if r['accession'] is not None}
    data,counts,diagnostics=extract_with_diagnostics(path,accessions,keys)
    # Inventory all linked context tokens before classification; no silent coercion.
    from stage41_merops import unique
    primary=set(unique(data['cleavage'],lambda r:(r['uniprot_acc'],r['p1'],r['code'])))
    cols=('Site_P4','Site_P3','Site_P2','Site_P1','Site_P1prime','Site_P2prime','Site_P3prime','Site_P4prime')
    tokens=Counter(); unsupported=Counter()
    for r in unique(data['Substrate_search'],lambda r:r['cleavageID']).values():
        if (r['Uniprot'],r['resnum'],r['code']) not in primary: continue
        for k in cols:
            raw=r[k];tokens[repr(raw)]+=1
            try: decode_residue(raw)
            except ValueError: unsupported[repr(raw)]+=1
    print('LINKED_CONTEXT_TOKEN_INVENTORY='+json.dumps(dict(tokens),sort_keys=True),flush=True)
    if unsupported: raise ValueError('Unsupported linked context tokens: '+json.dumps(dict(unsupported),sort_keys=True))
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


def noncanonical_contexts(rows):
    cols=('Site_P4','Site_P3','Site_P2','Site_P1','Site_P1prime','Site_P2prime','Site_P3prime','Site_P4prime')
    return sorted([{'site_id':r['site_id'],'code':r['code'],'cleavageID':r['cleavageID'],'position':k,'raw':r[k]}
       for r in rows if r['link_status']=='same_accession_position_code' for k in cols if r[k] in ('Xaa','AMC')],
       key=lambda r:(r['site_id'],r['code'],str(r['cleavageID']),r['position']))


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
      'context_decoder_revision':'noncanonical_quarantine_v2',
      'noncanonical_linked_contexts':noncanonical_contexts(tables['search_metadata']),
      'table_row_counts':{k:len(v) for k,v in tables.items()},'limitations':LIMITATIONS+[
      'Only bare UniProt and sp|accession|entry / tr|accession|entry native identifiers are supported. Original identifiers retained; isoform suffixes unchanged.',
      'Zero accession overlap is a blocked diagnostic outcome, not a validated annotation. Zero exact sites after positive accession overlap is permitted.',
      'Linked MEROPS context fields are compared using canonical one- or three-letter residues; missing values (including literal quoted dash) are not compared, linked Xaa and AMC tokens are retained verbatim and quarantine the entire site/protease candidate from exact matches; canonical conflicts and sequence mismatches retain precedence. Other unsupported nonmissing values fail closed. Search-only rows are not promoted.']}
    export_zip(out,manifest,tables)
    print(json.dumps(manifest,indent=2,ensure_ascii=False)); print('OUTPUT SHA256:',sha256(out))
    print('STAGE 4.1.2 ANNOTATION:', 'PASS' if gate=='completed_descriptive' else gate)
    if gate!='completed_descriptive': raise SystemExit(3)

if __name__=='__main__': main()
