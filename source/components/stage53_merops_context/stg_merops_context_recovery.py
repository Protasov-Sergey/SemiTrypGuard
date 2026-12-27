"""Correct MEROPS residue representation; no change to mapping coordinates or evidence criteria."""
from collections import Counter, defaultdict
from stage41_merops import AA, unique, sequence_info
THREE=dict(zip('Ala Cys Asp Glu Phe Gly His Ile Lys Leu Met Asn Pro Gln Arg Ser Thr Val Trp Tyr'.split(), 'ACDEFGHIKLMNPQRSTVWY'))
def decode_residue(raw):
    if raw in (None, '', '-', "'-'"): return None
    if raw in ('Xaa', 'AMC'): return None  # quarantined explicitly at candidate level; never counted as a match
    if raw in AA: return raw
    if raw in THREE: return THREE[raw]
    raise ValueError(f'Unsupported MEROPS context residue: {raw!r}')

def annotate(scope, data):
    sub=unique(data['substrate'],lambda r:r['uniprot_acc'])
    cleavage=unique(data['cleavage'],lambda r:(r['uniprot_acc'],r['p1'],r['code']))
    codes=unique(data['code'],lambda r:r['code'])
    names=defaultdict(set)
    for r in data['protein_name']:
        if r['type']=='real': names[r['code']].add(r['name'])
    searches=defaultdict(list)
    for r in unique(data['Substrate_search'],lambda r:r['cleavageID']).values():
        searches[(r['Uniprot'],r['resnum'],r['code'])].append(r)
    search_by_site=defaultdict(list)
    for key,rr in searches.items(): search_by_site[key[:2]].extend(rr)
    by_acc=Counter(); by_site=defaultdict(list)
    for (acc,p1,code),r in cleavage.items():
        by_acc[acc]+=1; by_site[acc,p1].append(r)
    sites=[]; matches=[]; search_rows=[]; substrate_rows=[]
    seen_sub=set(); used_codes=set()
    context_cols=['Site_P4','Site_P3','Site_P2','Site_P1','Site_P1prime','Site_P2prime','Site_P3prime','Site_P4prime']
    for r in scope['records']:
        acc=r['accession']; b=r['bond0']; native_status=r['status']; seqrec=sub.get(acc) if native_status=='target_internal_bond' else None
        seq=seqrec['sequence'] if seqrec else None
        digest,length=sequence_info(seq)
        if seqrec and acc not in seen_sub:
            seen_sub.add(acc); substrate_rows.append({**seqrec,'sequence_sha256':digest,'sequence_length':length})
        seq_match=bool(digest and digest==r['sequence_sha256'])
        pair=seq[b-1]+'|'+seq[b] if seq and type(b) is int and 0<b<len(seq) else None
        candidates=by_site.get((acc,b),[]) if native_status=='target_internal_bond' else []
        n_exact=n_exp=n_phys=0
        for c in sorted(candidates,key=lambda x:x['code']):
            code=c['code']; used_codes.add(code); linked=searches.get((acc,b,code),[])
            conflict=False; noncanonical=False
            for s in linked:
                fields=[s[k] for k in context_cols]
                # Compare canonical one- or three-letter residues; retain original source fields.
                disagreements=[]; compared=0
                for i,raw in enumerate(fields):
                    if raw in ('Xaa', 'AMC'): noncanonical=True
                    aa=decode_residue(raw)
                    j=b-4+i
                    if seq and 0<=j<len(seq) and aa in AA:
                        compared+=1
                        if aa!=seq[j]: disagreements.append(context_cols[i])
                if disagreements: conflict=True
                search_rows.append({'site_id':r['site_id'],**s,'link_status':'same_accession_position_code','context_positions_compared':compared,'context_disagreements':','.join(disagreements)})
            if not digest: status='coordinate_only_sequence_missing'
            elif not seq_match: status='sequence_mismatch'
            elif pair!=r['cleavage_pair'] or pair is None: status='coordinate_context_mismatch'
            elif conflict: status='external_context_conflict'
            elif noncanonical: status='external_context_noncanonical'
            else: status='exact_sequence_and_site'
            exact=status=='exact_sequence_and_site'
            exp=exact and c['cleavage_evidence']=='experimental'
            phys=exp and c['cleavage_type']=='physiological'
            n_exact+=int(exact); n_exp+=int(exp); n_phys+=int(phys)
            meta=codes.get(code,{})
            matches.append({'site_id':r['site_id'],'protein_id':r['protein_id'],'reference_source_id':r['reference_source_id'],
              'semi_N':r['semi_N'],'semi_C':r['semi_C'],'mapping_status':status,'native_sequence_sha256':r['sequence_sha256'],
              'external_sequence_sha256':digest,'native_cleavage_pair':r['cleavage_pair'],'external_cleavage_pair':pair,
              'external_taxonomy_id':seqrec.get('taxonomy_id') if seqrec else None,'protease_real_names':'; '.join(sorted(names[code])),
              'protease_family':meta.get('family'),'protease_subfamily':meta.get('subfamily'),'protease_ec':meta.get('ec'),
              'protease_code_present':code in codes,'linked_search_rows':len(linked),**c})
        search_only=[s for s in search_by_site.get((acc,b),[]) if (acc,b,s['code']) not in cleavage] if native_status=='target_internal_bond' else []
        for s in search_only:
            search_rows.append({'site_id':r['site_id'],**s,'link_status':'no_primary_cleavage_record','context_positions_compared':None,'context_disagreements':None})
        if native_status!='target_internal_bond': status='out_of_scope_'+native_status
        elif n_exact: status='exact_sequence_and_site'
        elif candidates: status='coordinate_candidate_unconfirmed'
        elif by_acc[acc]: status='accession_present_no_coordinate_match'
        else: status='no_cleavage_accession_match'
        sites.append({**r,'mapping_status':status,'external_sequence_sha256':digest,'external_sequence_length':length,
          'external_taxonomy_id':seqrec.get('taxonomy_id') if seqrec else None,'external_sequence_identical':seq_match,
          'external_accession_cleavage_rows':by_acc[acc],'coordinate_candidate_count':len(candidates),
          'search_only_row_count':len(search_only),'exact_match_count':n_exact,'exact_experimental_count':n_exp,'exact_experimental_physiological_count':n_phys})
    exact=[m for m in matches if m['mapping_status']=='exact_sequence_and_site']
    summary={'site_count':len(sites),'target_site_count':sum(s['status']=='target_internal_bond' for s in sites),
      'site_mapping_status_counts':dict(Counter(s['mapping_status'] for s in sites)),
      'candidate_mapping_status_counts':dict(Counter(m['mapping_status'] for m in matches)),
      'exact_sites':sum(s['exact_match_count']>0 for s in sites),'exact_experimental_sites':sum(s['exact_experimental_count']>0 for s in sites),
      'exact_experimental_physiological_sites':sum(s['exact_experimental_physiological_count']>0 for s in sites),
      'exact_codes_present':len({m['code'] for m in exact if m['protease_code_present']}),
      'candidate_rows':len(matches),'search_metadata_rows':len(search_rows),
      'search_only_rows':sum(s['link_status']=='no_primary_cleavage_record' for s in search_rows),
      'context_linked_rows':sum(s['link_status']=='same_accession_position_code' for s in search_rows),
      'context_positions_compared':sum(s['context_positions_compared'] or 0 for s in search_rows),
      'context_disagreement_rows':sum(bool(s['context_disagreements']) for s in search_rows),
      'by_orientation':{cls:{'target_sites':sum(s[cls] and s['status']=='target_internal_bond' for s in sites),
         'exact_sites':sum(s[cls] and s['exact_match_count']>0 for s in sites),
         'exact_experimental_sites':sum(s[cls] and s['exact_experimental_count']>0 for s in sites),
         'exact_experimental_physiological_sites':sum(s[cls] and s['exact_experimental_physiological_count']>0 for s in sites)} for cls in ('semi_N','semi_C')}}
    per_code=defaultdict(list)
    for r in exact: per_code[r['code']].append(r)
    ranking=[]
    for code,rr in sorted(per_code.items()):
        exp=[r for r in rr if r['cleavage_evidence']=='experimental']
        ranking.append({'code':code,'protease_code_present':rr[0]['protease_code_present'],'protease_real_names':rr[0]['protease_real_names'],
          'protease_family':rr[0]['protease_family'],'exact_sites':len({r['site_id'] for r in rr}),
          'experimental_sites':len({r['site_id'] for r in exp}),
          'experimental_physiological_sites':len({r['site_id'] for r in exp if r['cleavage_type']=='physiological'}),
          'semi_N_sites':len({r['site_id'] for r in rr if r['semi_N']}),'semi_C_sites':len({r['site_id'] for r in rr if r['semi_C']})})
    ranking.sort(key=lambda r:(-r['experimental_physiological_sites'],-r['exact_sites'],r['code']))
    return summary, {'sites':sites,'cleavage_candidates':matches,'search_metadata':search_rows,'external_substrates':substrate_rows,
      'protease_codes':[ {k:v for k,v in codes[c].items() if k!='storable'} for c in sorted(used_codes & codes.keys())],
      'protease_names':[r for r in data['protein_name'] if r['code'] in used_codes],'protease_summary':ranking}


