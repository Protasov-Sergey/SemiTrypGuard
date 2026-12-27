"""Stage 6.3 RC1.2: presentation-only, offline exports of authoritative links."""
import csv
import io
import json
import re
from collections import defaultdict
from stage63_evidence import LEVELS
from stage63_context import taxonomy_id

# Same syntax as frozen Stage 4.1.1 normalization. Validate the existing
# normalized field, never normalize raw identifiers again or strip isoforms.
_ACCESSION = re.compile(r'(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})(?:-[1-9][0-9]*)?')
_FIELDS = ('merops_code','protease_name','protein_id','reference_source_id',
           'protein_accession','raw_accession','identifier_status','protein_description',
           'taxonomy_id','physical_site_id','cleavage_position','cleavage_pair',
           'experimental_evidence','physiological_evidence',
           'included_merops_record_count','included_merops_records_json',
           'legacy_site_taxonomy_id','eligible_substrate_taxonomy_ids_json','eligible_substrate_taxonomy_unknown','eligible_substrate_taxonomy_multiple')
_FILTER_SLUG = dict(zip(LEVELS, ('exact','experimental','physiological_experimental')))
STRING_URL = 'https://string-db.org/'

def _json(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def _record_level(row):
    # This is used only to select traceability rows for already-authoritative
    # triples; never to generate or count associations.
    if row.get('cleavage_evidence') != 'experimental':
        return 1
    return 3 if row.get('cleavage_type') == 'physiological' else 2

def _identifier(site):
    acc=site.get('uniprot_accession')
    status=site.get('accession_normalization_status')
    if not isinstance(acc,str) or not _ACCESSION.fullmatch(acc):
        return None
    raw=site.get('accession_raw',site.get('accession'))
    if raw==acc and status in (None,'bare'):
        return acc
    if isinstance(raw,str) and status in (None,'uniprot_fasta_token'):
        parts=raw.split('|')
        if len(parts)==3 and parts[0] in ('sp','tr') and parts[1]==acc and parts[2] and not any(c.isspace() for c in parts[2]):
            return acc
    return None

def build_export(data, level, code, candidates, meta, substrates=()):
    """No DB/network access. One row per selected authoritative triple.
    Native IDs remain distinct even when their accessions collide.
    """
    minimum=LEVELS.index(level)+1
    triples={k:v for k,v in data.links(level).items() if k[0]==code} if code else {}
    records=defaultdict(list)
    for r in candidates:
        key=(r.get('code'),r.get('protein_id'),r.get('site_id'))
        if key in triples and r.get('mapping_status')=='exact_sequence_and_site' and _record_level(r)>=minimum:
            records[key].append(r)
    by_protein=defaultdict(set)
    # Check identifier consistency within the entire selected native identity.
    selected_proteins={p for _,p,_ in triples}
    for _,p,s in triples:
        by_protein[p].add(_identifier(data.sites[s]))
    # Source metadata is from the exact same already-verified annotation ZIP.
    descriptions=defaultdict(set)
    for r in substrates:
        if r.get('uniprot_desc'):
            descriptions[(r.get('uniprot_acc'),r.get('taxonomy_id'),r.get('sequence_sha256'))].add(r['uniprot_desc'])
    identifiers={p:next(iter(ids)) if len(ids)==1 and None not in ids else None for p,ids in by_protein.items()}
    rows=[];taxa=set();unknown_taxa=set();legacy_taxa=set();protein_taxa=defaultdict(set)
    for (c,p,s),highest in sorted(triples.items()):
        site=data.sites[s]
        trace=records[c,p,s]
        if not trace or max(map(_record_level,trace))!=highest:
            raise ValueError('Missing or inconsistent exact MEROPS trace: '+s)
        acc=identifiers[p]
        legacy_tax = site.get('external_taxonomy_id')
        tax = legacy_tax
        trace_taxa = {taxonomy_id(record) for record in trace}
        known = sorted(trace_taxa - {None})
        taxa.update(known)
        if None in trace_taxa: unknown_taxa.add(p)
        protein_taxa[p].update(known)
        if legacy_tax not in (None,''): legacy_taxa.add(str(legacy_tax))
        # Historical taxonomy_id is retained with its original semantics;
        # the named eligible-record columns are the authoritative trace.
        if meta.get('substrate_organism') not in (None, 'All organisms'):
            tax = int(known[0]) if len(known)==1 and None not in trace_taxa else None
        desc=descriptions[(acc,tax,site.get('sequence_sha256'))]
        names=sorted({r['protease_real_names'] for r in trace if r.get('protease_real_names')})
        # Keep every eligible original candidate row, including duplicate
        # records, as traceability metadata, not independent observations.
        rows.append(dict(merops_code=c,protease_name=' / '.join(names),
            protein_id=p,reference_source_id=site.get('reference_source_id'),
            protein_accession=site.get('uniprot_accession'),raw_accession=site.get('accession_raw',site.get('accession')),
            identifier_status='included' if acc else 'unresolved_or_inconsistent',
            protein_description=next(iter(desc)) if len(desc)==1 else '',
            taxonomy_id=tax,physical_site_id=s,cleavage_position=site.get('bond0'),
            cleavage_pair=site.get('cleavage_pair'),experimental_evidence=highest>=2,
            physiological_evidence=highest>=3,included_merops_record_count=len(trace),
            included_merops_records_json='['+','.join(sorted(_json(r) for r in trace))+']',
            legacy_site_taxonomy_id=legacy_tax,eligible_substrate_taxonomy_ids_json=_json(known),
            eligible_substrate_taxonomy_unknown=None in trace_taxa,eligible_substrate_taxonomy_multiple=len(known)>1))
    accessions=sorted({acc for acc in identifiers.values() if acc})
    excluded=sorted(p for p,acc in identifiers.items() if not acc)
    f=io.StringIO(newline='')
    writer=csv.DictWriter(f,fieldnames=_FIELDS,delimiter='\t',lineterminator='\n')
    writer.writeheader();writer.writerows(rows)
    provenance=dict(meta,export_schema='stage63_rc1_3_1_external_network_v2',
        selected_merops_code=code,active_analytical_filters={'evidence':level,'mapping_status':'exact_sequence_and_site','site_status':'target_internal_bond','is_decoy':False},
        export_scope='all associations of selected MEROPS code under active analytical filters; no visual limits',
        ranking='TXT accession lexicographic; TSV MEROPS code, native protein ID, physical site ID lexicographic',
        distinct_native_proteins=len(selected_proteins),unique_exported_accessions=len(accessions),
        unique_associations=len(rows),excluded_native_proteins=len(excluded),excluded_protein_ids=excluded,
        included_native_proteins=len(selected_proteins)-len(excluded),
        taxonomy_ids=sorted(taxa),native_proteins_with_unknown_taxonomy=len(unknown_taxa),
        eligible_substrate_taxonomy_ids=sorted(taxa),legacy_site_taxonomy_ids=sorted(legacy_taxa),
        native_proteins_with_multiple_eligible_substrate_taxonomy=sum(len(ids)>1 for ids in protein_taxa.values()),
        taxonomy_role='MEROPS substrate reference; eligible exact supporting records',
        taxonomy_id_legacy_semantics='All: site reference taxonomy; other scopes: single eligible record taxon or blank; use eligible_substrate_taxonomy_ids_json',
        cleavage_position_definition='bond0: number of residues before cleavage; between 1-based positions bond0 and bond0+1',
        record_semantics='eligible original exact MEROPS candidate records, not independent PSMs; no PSM count available',
        identifier_semantics='existing syntax-valid normalized UniProt accession consistent with native raw token; isoforms retained; no external mapping')
    if 'substrate_organism' in meta:
        provenance['active_analytical_filters']['substrate_organism'] = meta['substrate_organism']
    slug=re.sub(r'[^A-Za-z0-9._-]+','_',str(code or 'unselected'))[:64].strip('._-') or 'entity'
    base='STG_'+slug+'_substrates_'+_FILTER_SLUG[level]
    organism = meta.get('substrate_organism')
    if organism and organism != 'All organisms':
        base += '_' + organism.lower().replace(' ', '_')
    return dict(txt=('\n'.join(accessions)+'\n' if accessions else '').encode('utf-8'),
                tsv=f.getvalue().encode('utf-8'),rows=rows,metadata=provenance,
                provenance=(json.dumps(provenance,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode('utf-8'),base=base)

def selected_code(mode, focus, selection):
    """Use the code-focused graph first; otherwise the explicit drill-down.
    An edge selection chooses its code, not just its visible protein.
    """
    if mode=='Focused' and focus and focus[0]=='code':
        return focus[1]
    if selection and selection[0] in ('code','edge'):
        return selection[1]
    return None

def render(st,data,level,code,candidates,meta,substrates=()):
    st.markdown('**External network export**')
    st.caption('Export the unique substrate protein identifiers for downstream functional association analysis in STRING.')
    try:
        result=build_export(data,level,code,candidates,meta,substrates)
    except ValueError as exc:
        st.error('External export unavailable: '+str(exc))
        return None
    m=result['metadata'];n=m['unique_associations'];valid=m['unique_exported_accessions']
    if not code:
        st.info('Choose a MEROPS code for STRING export.' if 'substrate_organism' in meta else 'Choose a MEROPS entity in Focused mode, or select a MEROPS entity or edge in the association explorer.')
    elif not n:
        st.info(f"No associations for {code} at {level} with substrate organism: {meta.get('substrate_organism', 'All organisms')}.")
    else:
        st.caption(f"Selected MEROPS code: {code} | Unique substrate proteins: {m['distinct_native_proteins']:,} native IDs | Unique site associations: {n:,}")
        st.caption(f"Export scope: full filtered set, not just visible nodes. TXT: {valid:,} unique UniProt accessions (no automatic mapping).")
        if m['excluded_native_proteins']:
            st.warning(f"{m['excluded_native_proteins']:,} native protein IDs excluded from TXT: unresolved or inconsistent UniProt identifier. Original identifiers retained in TSV.")
        if m['included_native_proteins']>valid:
            st.caption('Some distinct native protein IDs share an accession; TXT contains each accession once. TSV retains all native identities.')
        if len(m['taxonomy_ids'])>1 or m['native_proteins_with_unknown_taxonomy']:
            st.caption('Eligible substrate taxon IDs and unknown records are documented in the provenance JSON and TSV.')
    st.download_button('Download substrate list (.txt)',result['txt'],file_name=result['base']+'.txt',mime='text/plain',disabled=not valid,key='stg63_string_txt')
    st.download_button('Download associations (.tsv)',result['tsv'],file_name=result['base']+'.tsv',mime='text/tab-separated-values',disabled=not n,key='stg63_string_tsv')
    st.download_button('Download provenance (.json)',result['provenance'],file_name=result['base']+'_provenance.json',mime='application/json',disabled=not n,key='stg63_string_provenance')
    st.link_button('Open STRING',STRING_URL)
    st.caption('STRING associations represent functional or physical relationships between proteins and do not independently establish protease–substrate cleavage. Identifier recognition is not guaranteed.')
    return result
