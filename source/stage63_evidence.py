"""Stage 6.3 read-only presentation aggregations. Native IDs are the keys."""
from collections import defaultdict
from contextlib import closing
import csv, io, json, zipfile, hashlib

LEVELS=('Exact matches','Experimental','Physiological experimental')
CLASSES=('No exact match','Exact only','Experimental, not classified as physiological','Physiological experimental')
COLORS=('#D5DBE1','#B58B55','#80B6BC','#276E76')

class Evidence:
    def __init__(self, sites, candidates):
        self.sites={}
        self.proteins={}
        self.names={}
        triples={}
        all_ids={s['site_id'] for s in sites}
        if len(all_ids)!=len(sites):raise ValueError('Duplicate physical site ID')
        for s in sites:
            if s['status']!='target_internal_bond' or s.get('is_decoy'): continue
            sid,pid=s['site_id'],s['protein_id']
            if sid in self.sites: raise ValueError('Duplicate physical site ID')
            self.sites[sid]=s
            identity=(s['accession'],s['reference_source_id'])
            if pid in self.proteins and self.proteins[pid]!=identity: raise ValueError('Conflicting protein identity')
            self.proteins[pid]=identity
        for r in candidates:
            if r['mapping_status']!='exact_sequence_and_site': continue
            sid,pid,code=r['site_id'],r['protein_id'],r['code']
            if sid not in all_ids:raise ValueError('Exact candidate has unknown site ID')
            if sid not in self.sites: continue
            if pid!=self.sites[sid]['protein_id'] or not code: raise ValueError('Inconsistent exact association identity')
            if r.get('reference_source_id')!=self.sites[sid]['reference_source_id']: raise ValueError('Reference mismatch')
            if r.get('protease_real_names'): self.names.setdefault(code,set()).add(r['protease_real_names'])
            level=1
            if r.get('cleavage_evidence')=='experimental':
                level=3 if r.get('cleavage_type')=='physiological' else 2
            key=(code,pid,sid)
            triples[key]=max(level,triples.get(key,0))
        self.accession_counts=defaultdict(int)
        for acc,_ in self.proteins.values():self.accession_counts[acc]+=1
        self.triples=triples
        self.site_levels=defaultdict(int)
        for (_,_,sid),level in triples.items(): self.site_levels[sid]=max(self.site_levels[sid],level)
        # Compare to native annotation flags; never silently reinterpret annotation.
        for sid,s in self.sites.items():
            for n,key in enumerate(('exact_match_count','exact_experimental_count','exact_experimental_physiological_count'),1):
                if key in s and bool(s[key])!=(self.site_levels[sid]>=n): raise ValueError('Coverage flag mismatch: '+sid+' '+key)
    def code_label(self, code):
        names=' / '.join(sorted(self.names.get(code,())))
        return f'{names} ({code})' if names else f'{code} (name unavailable)'
    def protein_label(self,pid):
        acc,src=self.proteins[pid]
        return ((acc or pid)+' — '+pid[-8:]) if self.accession_counts[acc]>1 else (acc or pid)
    def coverage(self):
        return [sum(self.site_levels.get(s,0)==i for s in self.sites) for i in range(4)]
    def links(self, level):
        minimum=LEVELS.index(level)+1
        return {(c,p,s):v for (c,p,s),v in self.triples.items() if v>=minimum}
    def edges(self, level):
        edges=defaultdict(dict)
        for (c,p,s),v in self.links(level).items(): edges[c,p][s]=v
        return dict(edges)
    @staticmethod
    def ranks(edges):
        codes=defaultdict(set); proteins=defaultdict(set)
        for (c,p),ss in edges.items():
            codes[c].update(ss);proteins[p].update(ss)
        order=lambda d:sorted(d,key=lambda k:(-len(d[k]),k))
        return order(codes),order(proteins)
    def matrix(self,level,n=10,m=15):
        edges=self.edges(level); cs,ps=self.ranks(edges)
        cs,ps=cs[:n],ps[:m]
        return cs,ps,[{'code':c,'protein_id':p,'distinct_sites':len(edges.get((c,p),{}))} for c in cs for p in ps]
    def network(self,level,mode,focus=None):
        edges=self.edges(level)
        if mode=='Focused':
            if focus is None:return {}
            selected=[(k,v) for k,v in edges.items() if focus in (('code',k[0]),('protein',k[1]))]
            selected.sort(key=lambda kv:(-len(kv[1]),kv[0][1] if focus[0]=='code' else kv[0][0]))
            return dict(selected[:12])
        cs,ps=self.ranks(edges)
        # Independently ranked axes, then intersection; <=60 incident nodes.
        cset,pset=set(cs[:20]),set(ps[:40])
        return {k:v for k,v in edges.items() if k[0] in cset and k[1] in pset}
    @staticmethod
    def edge_rows(edges):
        return [{'code':c,'protein_id':p,'distinct_sites':len(ss),'physiological_sites':sum(v==3 for v in ss.values()),'site_ids':sorted(ss)} for (c,p),ss in sorted(edges.items())]
    @staticmethod
    def totals(edges):
        return dict(codes=len({c for c,p in edges}),proteins=len({p for c,p in edges}),edges=len(edges),distinct_sites=len({s for ss in edges.values() for s in ss}),triples=sum(map(len,edges.values())))

def signature(*parts):
    return hashlib.sha256(json.dumps(parts,sort_keys=True,default=str).encode()).hexdigest()

def packet(svg, rows, metadata, extra=None):
    """Exact displayed rows, not a reconstruction from chart labels."""
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        if svg:z.writestr('figure.svg',svg)
        z.writestr('data.json',json.dumps(rows,ensure_ascii=False,indent=2))
        keys=list(dict.fromkeys(k for r in rows for k in r))
        f=io.StringIO();w=csv.DictWriter(f,fieldnames=keys);w.writeheader()
        w.writerows({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()} for r in rows)
        z.writestr('data.csv',f.getvalue())
        z.writestr('metadata.json',json.dumps(metadata,ensure_ascii=False,indent=2))
        for name,value in (extra or {}).items():z.writestr(name,json.dumps(value,ensure_ascii=False,indent=2))
    return b.getvalue()

def sequence_for_site(model,sid):
    # Same native identity join as the accepted site_context; read-only connection.
    with model.atlas.connect() as con, closing(con.cursor()) as cur:
        r=cur.execute("""SELECT p.sequence, s.protein_id,s.reference_source_id,s.bond0
        FROM site s JOIN protein p ON p.protein_id=s.protein_id AND p.source_id=s.reference_source_id
        WHERE s.site_id=?""",(sid,)).fetchone()
    return dict(r) if r else None

def validate_tracks(evidence,sequence,bond,end_class):
    """Exclude unresolved or multiply occurring sequences conservatively; keep reasons."""
    rows=[]; excluded=[]
    for e in evidence:
        a,b,pep=e.get('start1'),e.get('end1'),e.get('peptide_sequence')
        why=None
        if end_class not in ('semi_N','semi_C'):why='Only recorded semi-tryptic termini are shown in support tracks'
        elif not isinstance(pep,str) or not pep or type(a)!=int or type(b)!=int or not 1<=a<=b<=len(sequence):why='Missing or invalid coordinates/sequence'
        elif sequence[a-1:b]!=pep:why='Sequence does not match native coordinates'
        elif end_class=='semi_N' and a-1!=bond or end_class=='semi_C' and b!=bond:why='Terminus does not support selected bond'
        elif sequence.find(pep)!=sequence.rfind(pep):why='Multiple sequence occurrences in native protein; excluded from track'
        if why:excluded.append(dict(e,exclusion=why))
        else:rows.append(dict(e,end_class=end_class))
    return rows,excluded

def checked_tracks(model,sid,ev,evidence):
    source=sequence_for_site(model,sid)
    if not source or not source['sequence']:
        return [],[dict(e,exclusion='Native sequence unavailable') for e in evidence]
    # Check source identity of each mapping independently of coordinates.
    valid=[];excluded=[]
    with model.atlas.connect() as con, closing(con.cursor()) as cur:
        universal=cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='universal_alternative'").fetchone() is not None
        evidence_table=cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='evidence'").fetchone() is not None
        for e in evidence:
            r=cur.execute('SELECT protein_id, reference_source_id FROM mapping WHERE mapping_id=?',(e.get('mapping_id'),)).fetchone()
            if not r or r['protein_id']!=source['protein_id'] or r['reference_source_id']!=source['reference_source_id']:
                excluded.append(dict(e,exclusion='Mapping source or protein does not match selected site'))
            else:
                alt=[dict(x) for x in cur.execute('SELECT accession,mapping_status,occurrences_json FROM universal_alternative WHERE psm_id=? ORDER BY ordinal',(e.get('psm_id'),))] if universal else []
                other=[x['mapping_id'] for x in cur.execute('SELECT DISTINCT mapping_id FROM evidence WHERE psm_id=? AND mapping_id<>? ORDER BY mapping_id',(e.get('psm_id'),e.get('mapping_id')))] if evidence_table else []
                valid.append(dict(e,reported_alternatives=alt,other_mapping_ids=other))
    good,bad=validate_tracks(valid,source['sequence'],source['bond0'],ev['end_class'])
    return good,excluded+bad


def grouped_tracks(rows):
    groups=defaultdict(list)
    for r in rows:groups[(r['start1'],r['end1'],r['peptide_sequence'],r['end_class'])].append(r)
    return [dict(start1=a,end1=b,peptide_sequence=pep,end_class=cls,
                 evidence_records=len(rr),distinct_psms=len({r['psm_id'] for r in rr if r.get('psm_id')}),
                 psm_ids=sorted({r['psm_id'] for r in rr if r.get('psm_id')}),
                 mapping_ids=sorted({r['mapping_id'] for r in rr if r.get('mapping_id')}))
            for (a,b,pep,cls),rr in sorted(groups.items())]
