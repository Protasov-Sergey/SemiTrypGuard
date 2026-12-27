"""Read-only MEROPS known-site annotation. No external SQL is executed.
Strict MySQL dump subset: mysqldump extended INSERT, single physical line,
quoted strings with MySQL escapes, numeric literals, NULL, hexadecimal blobs.
Unsupported syntax in selected tables aborts rather than dropping records.
"""
import argparse
import csv
import gzip
import hashlib
import io
import json
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from .native_reader import sha256
from .stage40_sources import native_scope, CREATE

VERSION = 'stage41_known_sites_v1'
CONTRACT = json.loads(Path(__file__).with_name('merops126_columns.json').read_text())
MAX_LINE = 64 * 1024 * 1024
CHUNK = 65536
INSERT = re.compile(rb'^INSERT INTO `([^`]+)`(?:\s*\(([^)]*)\))? VALUES\s*')
TOKEN = re.compile(rb"\s*(NULL|0[xX][0-9a-fA-F]+|[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|(?:_binary\s+)?'(?:[^'\\]|\\.|'')*'|[(),;])", re.S)
ESC = {ord('0'): b'\0', ord('b'): b'\b', ord('n'): b'\n', ord('r'): b'\r',ord('t'): b'\t',ord('Z'): b'\x1a',ord('\\'): b'\\',ord("'"):b"'",ord('"'):b'"',ord('%'):b'\\%',ord('_'):b'\\_'}
AA = set('ACDEFGHIKLMNPQRSTVWY')
LIMITATIONS = ['Database matches are external recorded evidence, not proof of protease activity in this study.',
 'Exact accession (including isoform), P1 coordinate, full sequence SHA256 and local cleavage pair are required. No accession remapping or homology inference.',
 'MEROPS evidence and cleavage type are retained separately; theoretical and synthetic records are not experimental physiological evidence.',
 'Substrate_search records are corroborating metadata from the same database, not independent confirmations. Context conflicts are flagged conservatively.',
 'MEROPS release label is inferred from the source filename; dump-internal release identity was not established.',
 'No p-values, protease activity scores or causal assignment. Whole native semi_N/semi_C scope, not the Stage 3.9 eligibility subset.']

def unescape(raw):
    def sub(m):
        c=m.group(0)
        if c==b"''": return b"'"
        if c[1] not in ESC: raise ValueError(f'Unsupported MySQL escape: {c!r}')
        return ESC[c[1]]
    return re.sub(rb"\\.|''", sub, raw, flags=re.S).decode('utf-8', 'strict')

def value(tok):
    if tok == b'NULL': return None
    if tok.startswith(b"'"): return unescape(tok[1:-1])
    if tok.startswith(b'_binary'): raise ValueError('Unexpected binary literal outside excluded blob field')
    if tok.lower().startswith(b'0x'): return tok.decode('ascii')
    return int(tok) if re.fullmatch(rb'[+-]?\d+',tok) else tok.decode('ascii')

def parse_rows(line, start, ncols, skip_fields=()):
    pos=start
    def take():
        nonlocal pos
        m=TOKEN.match(line,pos)
        if not m: raise ValueError(f'Unsupported SQL token at byte {pos}')
        pos=m.end(); return m[1]
    while True:
        if take()!=b'(': raise ValueError('Expected opening tuple')
        row=[]
        for i in range(ncols):
            v=take()
            if v in (b'(',b')',b',',b';'): raise ValueError('Missing field')
            row.append(None if i in skip_fields else value(v))
            if take()!=(b',' if i<ncols-1 else b')'): raise ValueError('INSERT field count mismatch')
        yield row
        delim=take()
        if delim==b';':
            if line[pos:].strip(): raise ValueError('Unexpected trailing SQL')
            return
        if delim!=b',': raise ValueError('Invalid tuple delimiter')


def extract(path, accessions, keys):
    # The five table schemas are pinned to the DDL supplied by the operator.
    found={}; counts=Counter(); kept=defaultdict(list); current=None; cols=[]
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
                        if name=='substrate': relevant=r['uniprot_acc'] in accessions
                        elif name=='cleavage': relevant=r['uniprot_acc'] in accessions
                        elif name=='Substrate_search': relevant=(r['Uniprot'],r['resnum']) in keys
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
    return kept, dict((n,counts[n]) for n in CONTRACT)


def unique(rows, key):
    out={}
    for r in rows:
        k=key(r)
        if k in out: raise ValueError(f'Duplicate source primary key: {k!r}')
        out[k]=r
    return out


def sequence_info(s):
    if not s: return None,None
    return hashlib.sha256(s.encode('ascii')).hexdigest(),len(s)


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
            conflict=False
            for s in linked:
                fields=[s[k] for k in context_cols]
                # Compare only unambiguous single-letter residues with available coordinates.
                disagreements=[]; compared=0
                for i,aa in enumerate(fields):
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


def export_zip(path, manifest, tables):
    # Exclusive creation; failed temporary output is not presented as a completed result.
    part=path.with_name(path.name+'.part')
    if path.exists() or part.exists(): raise FileExistsError(path)
    try:
        with zipfile.ZipFile(part,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for name,rows in tables.items():
                z.writestr(name+'.json',json.dumps(rows,ensure_ascii=False,allow_nan=False))
                buf=io.StringIO(newline=''); fields=list(dict.fromkeys(k for r in rows for k in r))
                w=csv.DictWriter(buf,fieldnames=fields)
                if fields: w.writeheader(); w.writerows(rows)
                z.writestr(name+'.csv',buf.getvalue())
            z.writestr('manifest.json',json.dumps(manifest,indent=2,ensure_ascii=False,allow_nan=False))
        with zipfile.ZipFile(part) as z:
            if z.testzip() is not None: raise ValueError('ZIP CRC check failed')
        # avoid overwriting existing artifact even under concurrent launch
        import os
        os.link(part,path)
    finally:
        if part.exists(): part.unlink()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('db','sha256','revision','merops','merops-sha256','output'): p.add_argument('--'+name,required=True)
    a=p.parse_args(); out=Path(a.output)
    if out.exists(): raise FileExistsError(out)
    if sha256(a.merops)!=a.merops_sha256: raise ValueError('MEROPS SHA256 mismatch')
    scope=native_scope(a.db,a.sha256,a.revision)
    eligible=[r for r in scope['records'] if r['status']=='target_internal_bond']
    print('=== READ-ONLY MEROPS EXTRACTION ===',flush=True)
    data,counts=extract(a.merops,{r['accession'] for r in eligible},{(r['accession'],r['bond0']) for r in eligible})
    print('Selected table row counts:',json.dumps(counts),flush=True)
    summary,tables=annotate(scope,data)
    if sha256(a.merops)!=a.merops_sha256 or sha256(a.db)!=a.sha256: raise ValueError('Input hash changed')
    manifest={'stage':VERSION,'annotation_status':'completed_descriptive','native_sha256':a.sha256,'scientific_revision':a.revision,
      'merops_sha256':a.merops_sha256,'merops_filename':Path(a.merops).name,'merops_release_verified':False,
      'source_url':'https://ftp.ebi.ac.uk/pub/databases/merops/current_release/meropsweb126.sql.gz',
      'source_table_counts':counts,'summary':summary,'table_row_counts':{k:len(v) for k,v in tables.items()},'limitations':LIMITATIONS}
    export_zip(out,manifest,tables)
    print(json.dumps(manifest,indent=2,ensure_ascii=False)); print('OUTPUT SHA256:',sha256(out)); print('STAGE 4.1 KNOWN SITE ANNOTATION: PASS')

if __name__=='__main__': main()
