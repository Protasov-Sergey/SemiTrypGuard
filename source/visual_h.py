"""Read-only visual analytics; no changes to scientific denominators."""
import math
from collections import defaultdict
from html import escape
import science_visual as sv

def donut(title, entries):
    if any(v<0 or not math.isfinite(v) for _,v,_ in entries): raise ValueError('Invalid count')
    total=sum(v for _,v,_ in entries)
    if not total:return None
    p=sv.start(760,260,title);p.append(sv.text(18,28,title,20,weight=700));offset=0
    for i,(name,v,color) in enumerate(entries):
        if v:p.append(f'<circle cx="140" cy="143" r="78" fill="none" stroke="{color}" stroke-width="34" pathLength="100" stroke-dasharray="{100*v/total} {100-100*v/total}" stroke-dashoffset="{-offset}" transform="rotate(-90 140 143)"><title>{escape(name)}: {v}</title></circle>')
        offset+=100*v/total;y=75+i*39;p.append(f'<rect x="270" y="{y-13}" width="15" height="15" fill="{color}"/>');p.append(sv.text(295,y,name,14));p.append(sv.text(735,y,f'{v:,} ({100*v/total:.1f}%)',14,'end'))
    p.append(sv.text(140,148,f'{total:,}',21,'middle',weight=700));return sv.finish(p)

def scatter(rows):
    pts=[r for r in rows if r.get('observed_fraction') is not None and r.get('expected_fraction') is not None and r.get('difference_percentage_points') is not None and not r.get('motif_constraint','').startswith('fixed:')]
    if not pts:return None
    high=max(max(r['observed_fraction'],r['expected_fraction']) for r in pts) or 1
    p=sv.start(650,460,'Observed versus expected composition');p.append(sv.text(20,28,'Observed versus expected composition',20,weight=700));p.append('<path d="M75 390 L575 390 M75 390 L75 55 M75 390 L575 55" fill="none" stroke="#9A929D" stroke-dasharray="4 3"/>')
    for i in range(5):
        t=i/4;p.append(sv.text(75+500*t,410,f'{100*high*t:.1f}',12,'middle'));p.append(sv.text(65,394-335*t,f'{100*high*t:.1f}',12,'end'))
    for r in pts:
        x=75+500*r['expected_fraction']/high;y=390-335*r['observed_fraction']/high;name=f"{r.get('position','')} {r.get('residue',r.get('motif',''))}: observed {r['observed_fraction']:.8g}; expected {r['expected_fraction']:.8g}"
        p.append(f'<circle cx="{x}" cy="{y}" r="4" fill="{sv.PLUM if r["difference_percentage_points"]>=0 else sv.BRONZE}" opacity=".65"><title>{escape(name)}</title></circle>')
    p.append(sv.text(325,442,'Expected frequency (%)',15,'middle'));p.append('<text x="18" y="220" transform="rotate(-90 18 220)" text-anchor="middle" font-size="15">Observed frequency (%)</text>');return sv.finish(p)

def coverage(evidence,bond,length):
    if not length or not 0<=bond<=length:return None
    rows=sorted({(e['start1'],e['end1'],e.get('peptide_sequence') or '') for e in evidence if isinstance(e.get('start1'),int) and isinstance(e.get('end1'),int) and 1<=e['start1']<=e['end1']<=length})
    if not rows:return None
    lo=min([bond]+[a-1 for a,b,s in rows]);hi=max([bond]+[b for a,b,s in rows]);scale=lambda x:220+510*(x-lo)/max(1,hi-lo)
    p=sv.start(760,100+26*len(rows),'Mapped peptide support');p.append(sv.text(16,25,'Mapped peptide support',19,weight=700));p.append(f'<line x1="{scale(bond)}" x2="{scale(bond)}" y1="45" y2="{65+26*len(rows)}" stroke="{sv.BRONZE}" stroke-dasharray="4 3"/>')
    for i,(a,b,s) in enumerate(rows):
        y=55+26*i;p.append(sv.text(16,y+12,s[:24],12));p.append(f'<rect x="{scale(a-1)}" y="{y}" width="{scale(b)-scale(a-1)}" height="13" fill="{sv.PLUM}"><title>{escape(s)}: {a}–{b}</title></rect>')
    p.append(sv.text(220,85+26*len(rows),f'Residues {lo+1}–{hi}; cleavage after {bond}',13));return sv.finish(p)

def associations(matches,sites,code,level):
    lookup={r['site_id']:r for r in sites if r['status']=='target_internal_bond'};groups=defaultdict(set)
    for r in matches:
        if r['code']!=code or r['mapping_status']!='exact_sequence_and_site' or r['site_id'] not in lookup:continue
        if level!='Exact matches' and r['cleavage_evidence']!='experimental':continue
        if level=='Physiological experimental' and r['cleavage_type']!='physiological':continue
        s=lookup[r['site_id']];name=s.get('uniprot_accession') or s.get('accession')
        if name:groups[name].add(r['site_id'])
    return sorted(((k,len(v)) for k,v in groups.items()),key=lambda x:(-x[1],x[0]))

def network(name,groups):
    if not groups:return None
    top=groups[:15];h=max(210,85+32*len(top));p=sv.start(760,h,'Documented protease–substrate associations');p.append(sv.text(16,26,'Documented protease–substrate associations',19,weight=700));p.append(sv.text(16,46,f'Top {len(top)} of {len(groups)} accessions; distinct sites per edge',13));mid=(h+50)/2
    for i,(label,n) in enumerate(top):
        y=70+i*32;p.append(f'<line x1="210" y1="{mid}" x2="490" y2="{y}" stroke="#908293" stroke-width="{1+4*math.sqrt(n/top[0][1])}" opacity=".7"/>');p.append(f'<circle cx="490" cy="{y}" r="6" fill="{sv.BRONZE}"/>');p.append(sv.text(505,y+5,f'{label} ({n})',13))
    p.append(f'<rect x="12" y="{mid-18}" width="198" height="36" rx="8" fill="{sv.PLUM}"/>');p.append(sv.text(111,mid+5,name[:26],13,'middle',color='white'));return sv.finish(p)


def venn(n,c,shared):
    if min(n,c,shared)<0 or shared>min(n,c):raise ValueError('Invalid overlap')
    p=sv.start(760,300,'Orientation overlap');p.append(sv.text(18,28,'Orientation overlap (not area proportional)',19,weight=700))
    p.append('<circle cx="300" cy="150" r="105" fill="#65516F" opacity=".55"/><circle cx="460" cy="150" r="105" fill="#A37346" opacity=".55"/>')
    for x,label,v in [(270,'N only',n-shared),(380,'Both',shared),(490,'C only',c-shared)]:
        p.append(sv.text(x,145,label,14,'middle'));p.append(sv.text(x,170,f'{v:,}',18,'middle',weight=700))
    return sv.finish(p)

def dumbbell(rows):
    if not rows:return None
    high=max(max(r['observed_fraction'],r['expected_fraction']) for r in rows) or 1
    p=sv.start(760,85+32*len(rows),'Observed and expected frequencies');p.append(sv.text(18,26,'Observed (plum) and expected (bronze), %',19,weight=700))
    for i,r in enumerate(rows):
        y=55+i*32;a,b=[180+450*r[k]/high for k in ('observed_fraction','expected_fraction')];p.append(sv.text(18,y+5,f"{r['position']} / {r['residue']}",14));p.append(f'<line x1="{a}" x2="{b}" y1="{y}" y2="{y}" stroke="#908293" stroke-width="2"/><circle cx="{a}" cy="{y}" r="5" fill="{sv.PLUM}"/><circle cx="{b}" cy="{y}" r="5" fill="{sv.BRONZE}"/>');p.append(sv.text(745,y+5,f"{100*r['observed_fraction']:.2f} / {100*r['expected_fraction']:.2f}",12,'end'))
    return sv.finish(p)

def bubble(rows):
    rows=[r for r in rows if r.get('difference_percentage_points') is not None and r.get('observed_sites',0)>0 and len(r.get('motif','').split('|'))==2]
    if not rows:return None
    aa=sorted({x for r in rows for x in r['motif'].split('|')}); high=max(r['observed_sites'] for r in rows);p=sv.start(760,760,'Joint pair landscape');p.append(sv.text(18,26,'Joint pairs: size = observed sites; color = difference sign',18,weight=700));step=620/max(1,len(aa));idx={a:i for i,a in enumerate(aa)}
    for a,i in idx.items():p.append(sv.text(85+i*step,60,a,13,'middle'));p.append(sv.text(48,85+i*step,a,13,'middle'))
    for r in rows:
        a,b=r['motif'].split('|');x=85+idx[b]*step;y=85+idx[a]*step;rad=step*.44*math.sqrt(r['observed_sites']/high);color=sv.PLUM if r['difference_percentage_points']>0 else sv.BRONZE if r['difference_percentage_points']<0 else '#908293';p.append(f'<circle cx="{x}" cy="{y}" r="{rad}" fill="{color}"><title>{escape(r["motif"])}: {r["observed_sites"]} sites; {r["difference_percentage_points"]:+.3f} pp</title></circle>')
    p.append(sv.text(370,735,'P1′ (columns); P1 (rows)',14,'middle'));return sv.finish(p)
