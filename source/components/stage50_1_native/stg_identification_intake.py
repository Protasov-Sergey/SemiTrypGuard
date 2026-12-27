#!/usr/bin/env python3
"""DDA PSM intake v1: lossless source references, explicit digestion, descriptive QC only."""
import argparse, csv, hashlib, json, re, sys, tarfile, tempfile, traceback
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

FIELDS = ['run_id','spectrum_id','spectrum_file','peptide_sequence','modified_sequence','assigned_modifications','charge','primary_protein','mapped_proteins_json','start1','end1','prev_aa','next_aa','reported_ntt','reported_missed_cleavages','reported_probability','reported_qvalue','is_decoy','is_contaminant','is_unique','source_engine','source_sha256','source_record_number']
FP = dict(zip(FIELDS[1:8],['Spectrum','Spectrum File','Peptide','Modified Peptide','Assigned Modifications','Charge','Protein']))
FP.update(dict(zip(FIELDS[9:20],['Protein Start','Protein End','Prev AA','Next AA','Number of Enzymatic Termini','Number of Missed Cleavages','Probability','Qvalue','Is Decoy','Is Contaminant','Is Unique'])))
FP_COLUMNS=set(FP.values())|{'Mapped Proteins'}
AA=re.compile(r'[A-Z]+\Z'); SHA=re.compile(r'[0-9a-f]{64}\Z')

def req(c,msg):
    if not c: raise ValueError(msg)

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def js(v): return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def fasta(path):
    records={}; k=None; lines=[]
    def save():
        if k is not None:
            s=''.join(lines);req(bool(AA.fullmatch(s)),f'Invalid FASTA sequence: {k}');records[k]=s
    with Path(path).open(encoding='utf-8-sig') as f:
        for line in f:
            s=line.strip()
            if not s: continue
            if s.startswith('>'):
                save(); k=s[1:].split()[0];req(k not in records,f'Duplicate FASTA ID: {k}');lines=[]
            else:
                req(k is not None,'Sequence before header');lines.append(s)
        save()
    req(records,'Empty FASTA');return records

def rule(cut='KR',nocut='',clip=False):
    req(cut=='KR' and nocut in ('','P') and type(clip) is bool,'Only C-terminal trypsin-like KR (optional P block) supported')
    return {'cut':cut,'nocut':nocut,'clip_nterm_m':clip}

def boundaries(s,a,b,r):
    # a,b: 0-based half-open. Initiator excision is an allowed anchor, never evidence of protease action.
    def cut(i): return i==0 or i==len(s) or (s[i-1] in r['cut'] and s[i] not in r['nocut'])
    left=cut(a) or (r['clip_nterm_m'] and a==1 and s[0]=='M')
    return left,cut(b)

def params(p):
    d={}
    for l in Path(p).read_text().splitlines():
        l=l.split('#',1)[0].strip()
        if '=' in l:
            k,v=map(str.strip,l.split('=',1));req(k not in d,f'Duplicate parameter {k}');d[k]=v
    return d

def parse_fp_rule(d):
    req(d.get('search_enzyme_sense_1')=='C' and d.get('search_enzyme_name_2')=='null' and not d.get('search_enzyme_cut_2'),'Unsupported second enzyme or sense')
    req(d.get('clip_nTerm_M') in ('0','1'),'Explicit clip_nTerm_M required')
    req(d.get('num_enzyme_termini') in ('1','2'),'Unsupported search specificity')
    return rule(d['search_enzyme_cut_1'],d['search_enzyme_nocut_1'],d['clip_nTerm_M']=='1')

def table(path,columns):
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f,delimiter='\t');h=rd.fieldnames or []
        req(len(h)==len(set(h)) and columns<=set(h),f'Invalid header: {path}')
        for n,r in enumerate(rd,1):
            req(None not in r and all(x is not None for x in r.values()),f'Malformed record {n}: {path}')
            yield n,r

def normalized_fp(path,run_id,digest):
    for n,r in table(path,FP_COLUMNS):
        x={k:r[v] for k,v in FP.items()};x.update(run_id=run_id,mapped_proteins_json=js([v.strip() for v in r['Mapped Proteins'].split(',') if v.strip()]),source_engine='FragPipe',source_sha256=digest,source_record_number=str(n));yield x

def integer(s,lo,hi=None):
    req(bool(re.fullmatch(r'[0-9]+',s)),f'Invalid integer: {s!r}');v=int(s);req(v>=lo and (hi is None or v<=hi),f'Out of range: {s}');return v

def prob(s):
    if not s:return
    try: x=Decimal(s)
    except InvalidOperation as e:raise ValueError(f'Invalid probability: {s}') from e
    req(x.is_finite() and 0<=x<=1,f'Invalid probability: {s}')

def inspect(x,seq,r):
    req(set(x)==set(FIELDS),'Universal v1 columns mismatch')
    for k in ('run_id','spectrum_id','source_engine','primary_protein'):req(bool(x[k]),f'Missing {k}')
    req(SHA.fullmatch(x['source_sha256']),'Invalid source hash');integer(x['source_record_number'],1);integer(x['charge'],1)
    pep=x['peptide_sequence'];req(AA.fullmatch(pep),'Invalid peptide sequence')
    for k in ('reported_probability','reported_qvalue'):prob(x[k])
    for k in ('is_decoy','is_contaminant','is_unique'):req(x[k] in ('true','false','unknown'),f'Invalid {k}')
    n=integer(x['reported_ntt'],0,2);integer(x['reported_missed_cleavages'],0)
    a=integer(x['start1'],1)-1;b=integer(x['end1'],1);req(b-a==len(pep),'Coordinate length mismatch')
    alts=json.loads(x['mapped_proteins_json']);req(isinstance(alts,list) and all(isinstance(z,str) and z for z in alts) and len(alts)==len(set(alts)) and x['primary_protein'] not in alts,'Invalid alternative proteins')
    p=x['primary_protein'];status='primary_concordant';actual=None;site=None;event=None;clip_anchor=False;prior_ntt=None
    if p not in seq: status='primary_missing'
    else:
        s=seq[p]
        if b>len(s) or s[a:b]!=pep:status='primary_sequence_mismatch'
        elif (s[a-1] if a else '-',s[b] if b<len(s) else '-')!=(x['prev_aa'],x['next_aa']):status='primary_flank_mismatch'
        else:
            l,rr=boundaries(s,a,b,r);actual=int(l)+int(rr);prior_ntt=sum(boundaries(s,a,b,{**r,'clip_nterm_m':False}));clip_anchor=l and a==1 and s[0]=='M' and prior_ntt!=actual
            if actual!=n:status='primary_ntt_disagreement'
            elif x['is_decoy']!='false' or x['is_contaminant']!='false':status='primary_not_target_noncontaminant'
            elif n==1:
                bond=b if l else a
                if 0<bond<len(s):site=(p,bond);event=(*site,'semi_C' if l else 'semi_N')
    ac=Counter(); alternatives=[]
    pp=pep.replace('I','L')
    for z in alts:
        if z not in seq:ac['missing']+=1;alternatives.append((z,'missing',[]));continue
        t=seq[z];hits=[]; off=0;il=t.replace('I','L')
        while (i:=il.find(pp,off))>=0:
            j=i+len(pep);hits.append([i+1,j,'exact' if t[i:j]==pep else 'IL_only',sum(boundaries(t,i,j,r))]);off=i+1
        kind='exact' if any(h[2]=='exact' for h in hits) else 'IL_only' if hits else 'not_found';ac[kind]+=1;alternatives.append((z,kind,hits))
    return status,actual,prior_ntt,clip_anchor,site,event,ac,alternatives

def evaluate(rows,seq,r,writer=None,diag=None):
    c=Counter();ac=Counter();ids=set();locs=set();sites=set();events=set(); noalt_sites=set()
    for x in rows:
        key=(x['run_id'],x['spectrum_id']);loc=(x['source_sha256'],x['source_record_number']);req(key not in ids,'Duplicate spectrum in run');req(loc not in locs,'Duplicate source locator');ids.add(key);locs.add(loc)
        status,actual,prior,clip,site,event,alt,alts=inspect(x,seq,r);n=int(x['reported_ntt']);c['rows']+=1;c[f'reported_ntt_{n}']+=1;c[status]+=1;c['with_alternatives']+=bool(alts);c['with_assigned_modifications']+=bool(x['assigned_modifications']);ac.update(alt)
        if actual is not None and prior!=n:c['ntt_disagreement_without_clip']+=1
        if clip and actual==n:c['clip_explains_ntt']+=1
        if status=='primary_ntt_disagreement':c[f'ntt_disagreement_reported_{n}']+=1
        if site:sites.add(site);events.add(event);c['concordant_semi_psms']+=1;c[event[2]]+=1
        if site and not alts:noalt_sites.add(site)
        if writer:writer.writerow(x)
        if diag and (status!='primary_concordant' or alts or site or clip):diag.write(js({'run_id':x['run_id'],'source_record_number':x['source_record_number'],'spectrum_id':x['spectrum_id'],'primary_protein':x['primary_protein'],'status':status,'reported_ntt':n,'derived_ntt':actual,'ntt_without_clip':prior,'clip_anchor':clip,'candidate_event':event,'alternative_occurrences':alts})+'\n')
    req(c['rows']>0,'Empty identification table')
    return {'counts':dict(c),'alternative_mapping_counts':dict(ac),'primary_candidate_sites':len(sites),'primary_candidate_events':len(events),'candidate_sites_with_at_least_one_PSM_without_reported_alternatives':len(noalt_sites)},sites,events

def universal_rows(path):
    for _,x in table(path,set(FIELDS)):yield x

def from_fragpipe(path,run_id,seq,r,out,diag):
    digest=sha(path)
    with Path(out).open('x',encoding='utf-8',newline='') as f,Path(diag).open('x',encoding='utf-8') as g:
        w=csv.DictWriter(f,fieldnames=FIELDS,delimiter='\t',lineterminator='\n');w.writeheader();result,sites,events=evaluate(normalized_fp(path,run_id,digest),seq,r,w,g)
    # Second pass exercises the independent input path without FragPipe-specific columns.
    reread,s2,e2=evaluate(universal_rows(out),seq,r)
    req((result,sites,events)==(reread,s2,e2),'Universal roundtrip mismatch');req(sha(path)==digest,'Input changed')
    result.update(source_sha256=digest,universal_sha256=sha(out),diagnostics_sha256=sha(diag),roundtrip='PASS',digestion=r)
    return result,sites,events

def unpack_recovery(p,folder):
    with tarfile.open(p,'r:gz') as t:
        members=t.getmembers();req(len(members)==len({m.name for m in members}),'Duplicate members');req(len(members)<=30 and sum(m.size for m in members)<=512*1024**2,'Archive limits')
        for m in members:
            req(m.isfile() and Path(m.name).name==m.name and m.name not in ('.','..'),'Unsafe archive member')
            with t.extractfile(m) as a,(folder/m.name).open('xb') as b:
                for block in iter(lambda:a.read(1024*1024),b''):b.write(block)

def recovery(p,out):
    report={'stage':'5.0.1A','status':'FAIL','scope':'DDA PSM normalization and primary-coordinate QC, not SQLite integration or FDR recalibration'}
    try:
        archive_digest=sha(p);report['recovery_sha256']=archive_digest
        with tempfile.TemporaryDirectory(prefix='stg_intake_') as td:
            folder=Path(td);unpack_recovery(p,folder);old=json.loads((folder/'report.json').read_text());req(old['status']=='PASS','Recovery not accepted')
            fas=list(folder.glob('*.fas'));req(len(fas)==1,'Expected one FASTA');fas=fas[0];req(sha(fas) in [v for k,v in old['inputs'].items() if Path(k).name==fas.name],'FASTA hash mismatch');seq=fasta(fas);report['fasta_sha256']=sha(fas);report['fasta_records']=len(seq)
            d=params(folder/'fragger_effective_0.params');r=parse_fp_rule(d);report['effective_semi_parameters_sha256']=sha(folder/'fragger_effective_0.params');report['group_variable']=d.get('group_variable');report['tables']={};sites=set();events=set()
            # Full control: use the original workflow and verify matching search geometry, not assume new parameters.
            ow=params(folder/'original.workflow');report['original_workflow_sha256']=sha(folder/'original.workflow')
            full_keys={k:ow.get('msfragger.'+k) for k in ('search_enzyme_cut_1','search_enzyme_nocut_1','search_enzyme_sense_1','search_enzyme_name_2','search_enzyme_cut_2','clip_nTerm_M','num_enzyme_termini')}
            # Workflow key names are version-specific; recover from exact documented key names only.
            full_keys["clip_nTerm_M"]={"true":"1","false":"0"}.get(full_keys["clip_nTerm_M"],full_keys["clip_nTerm_M"])
            req(all(v is not None for v in full_keys.values()),f'Unresolved full-control rule: {full_keys}');rf=parse_fp_rule(full_keys);req(full_keys['num_enzyme_termini']=='2','Not a fully specific control')
            for name in ('fully_specific_Control_1.psm.tsv','Control_1.psm.tsv','Control_10.psm.tsv'):
                src=folder/name;profile=old['profiles'][name];req(sha(src)==profile['sha256'],'Recovery PSM hash mismatch');full=name.startswith('fully');rid=('full_' if full else 'semi_')+('Control_10' if 'Control_10' in name else 'Control_1')
                result,s,e=from_fragpipe(src,rid,seq,rf if full else r,out/(rid+'.universal.tsv'),out/(rid+'.diagnostics.jsonl'));req(result['counts']['rows']==profile['rows'],'Source row count mismatch');report['tables'][rid]=result
                if not full:sites|=s;events|=e
                print(rid,js(result),flush=True)
            report['semi_union_primary_candidate_sites']=len(sites);report['semi_union_primary_candidate_events']=len(events);req(sha(p)==archive_digest,'Recovery archive changed');report['status']='PASS_INTAKE_ONLY'
    except Exception:
        report['traceback']=traceback.format_exc();print(report['traceback'],file=sys.stderr)
    (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    # Keep normalized PSMs locally; send compact scientific report and hashes only.
    bundle=out/'stage50_1_intake_audit.tar.gz'
    with tarfile.open(bundle,'x:gz') as t:t.add(out/'report.json',arcname='report.json')
    print('AUDIT_ARCHIVE='+str(bundle));print('AUDIT_SHA256='+sha(bundle));print(report['status']);return 0 if report['status']=='PASS_INTAKE_ONLY' else 1

def main():
    a=argparse.ArgumentParser(description=__doc__);sub=a.add_subparsers(dest='command',required=True)
    b=sub.add_parser('recovery');b.add_argument('--archive',type=Path,required=True);b.add_argument('--out',type=Path,required=True)
    b=sub.add_parser('validate');b.add_argument('--tsv',type=Path,required=True);b.add_argument('--fasta',type=Path,required=True);b.add_argument('--nocut',choices=['','P'],required=True);b.add_argument('--clip-nterm-m',choices=['yes','no'],required=True)
    v=a.parse_args()
    if v.command=='recovery':v.out.mkdir(parents=True,exist_ok=False);return recovery(v.archive,v.out)
    before=(sha(v.tsv),sha(v.fasta));rep,_,_=evaluate(universal_rows(v.tsv),fasta(v.fasta),rule(nocut=v.nocut,clip=v.clip_nterm_m=='yes'));req(before==(sha(v.tsv),sha(v.fasta)),'Input changed');print(json.dumps(rep,indent=2));return 0
if __name__=='__main__':sys.exit(main())
