"""Presentation SVGs with native-key selection targets, for screen and export."""
import math,json
from html import escape
from collections import defaultdict
import science_visual as sv
from stage63_presentation import name
from stage63_evidence import COLORS,CLASSES,signature
def short(s,n):return s if len(s)<=n else s[:n-1]+'…'
def interactive(value,title,shape):
    return '<g data-select="'+escape(json.dumps(value),quote=True)+'" tabindex="0" role="button" aria-label="'+escape(title,quote=True)+'"><title>'+escape(title)+'</title>'+shape+'</g>'
def display_protein(data,pid):
    raw=data.proteins[pid][0] or pid
    parts=raw.split('|')
    label=parts[1] if len(parts)==3 and parts[0] in ('sp','tr') else raw
    # Raw source labels/IDs in tooltips; compact label plus native identity suffix on collisions.
    if sum(1 for acc,src in data.proteins.values() if ((acc or '').split('|')[1] if len((acc or '').split('|'))==3 and (acc or '').split('|')[0] in ('sp','tr') else acc)==label)>1:
        label+=', '+pid[-6:]
    return label

def gnbu(t):
    palette=('#f7fcf0','#e0f3db','#ccebc5','#a8ddb5','#7bccc4','#4eb3d3','#2b8cbe','#0868ac','#084081')
    v=max(0,min(1,t))*8;i=min(7,int(v));f=v-i
    return '#'+''.join(f'{round(a+(b-a)*f):02x}' for a,b in zip(sv.rgb(palette[i]),sv.rgb(palette[i+1])))
def matrix_svg(data,cs,ps,rows):
    if not rows:return None
    cw=64;ch=42;x0=425;y0=150;w=max(720,x0+cw*len(ps)+100);h=y0+ch*len(cs)+62
    out=sv.start(w,h,'Protease–substrate association matrix');out.append(sv.text(15,24,'Protease–substrate association matrix',22,weight=700))
    out.append(sv.text(15,50,'Distinct sites per pair',16))
    for j,p in enumerate(ps):
        x=x0+(j+.5)*cw;label=data.protein_label(p);acc=display_protein(data,p)
        out.append(f'<g><title>{escape(label+" | "+p)}</title><text x="{x}" y="{y0-7}" transform="rotate(-65 {x} {y0-7})" font-size="16" font-family="Arial">{escape(short(acc,14))}</text></g>')
    for i,c in enumerate(cs):
        y=y0+i*ch;label=data.code_label(c)
        out.append(f'<g><title>{escape(label)}</title>'+sv.text(x0-8,y+27,short(name(data,c),38) + (', '+c if sum(name(data,x)==name(data,c) for x in cs)>1 else ''),17,'end')+'</g>')
    high=max(r['distinct_sites'] for r in rows) or 1
    for i,r in enumerate(rows):
        c,p,n=r['code'],r['protein_id'],r['distinct_sites'];x=x0+(i%len(ps))*cw;y=y0+(i//len(ps))*ch
        fill=gnbu(n/high)
        shape=f'<rect x="{x+1}" y="{y+1}" width="{cw-2}" height="{ch-2}" rx="2" fill="{fill}"/>'
        if n:shape+=sv.text(x+cw/2,y+27,n,17,'middle',sv.label_color(fill),600)
        title=f'{data.code_label(c)} / {data.protein_label(p)}: {n} distinct sites'
        out.append(interactive(['edge',c,p],title,shape) if n else f'<g><title>{escape(title)}; no included association</title>{shape}</g>')
    lx=x0+cw*len(ps)+18; ly=y0; lh=ch*len(cs)
    for i in range(60):out.append(f'<rect x="{lx}" y="{ly+i*lh/60:.3f}" width="14" height="{lh/60+.2:.3f}" fill="{gnbu(1-i/59)}"/>')
    out.extend([sv.text(lx+20,ly+12,high,16),sv.text(lx+20,ly+lh,0,16),sv.text(15,h-24,'Scale: distinct sites',16)])
    return sv.finish(out)

def network_svg(data,edges,mode='Overview'):
    if not edges:return None
    ca=defaultdict(set);pa=defaultdict(set)
    for (c,p),ss in edges.items():ca[c].update(ss);pa[p].update(ss)
    cs=sorted(ca,key=lambda x:(-len(ca[x]),x));ps=sorted(pa,key=lambda x:(-len(pa[x]),x))
    w=1120;h=max(300,112+32*max(len(cs),len(ps)))
    ys=lambda a:{v:65+(h-115)*(i+.5)/len(a) for i,v in enumerate(a)}
    cy,py=ys(cs),ys(ps);out=sv.start(w,h,mode+' association network')
    out.extend([sv.text(16,25,mode+' association network',22,weight=700),sv.text(16,50,'Proteases',16),sv.text(760,50,'Substrates',16)])
    high=max(map(len,edges.values()))
    for (c,p),ss in sorted(edges.items()):
        n=len(ss);phys=any(v==3 for v in ss.values());color='#276E76' if phys else '#A39BA6';d=f'M 450 {cy[c]} C 550 {cy[c]}, 600 {py[p]}, 760 {py[p]}'
        shape=f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{1+4*math.sqrt(n/high)}" opacity=".75"/><path d="{d}" fill="none" stroke="#ffffff" stroke-opacity="0" stroke-width="10"/>'
        out.append(interactive(['edge',c,p],f'{data.code_label(c)} → {data.protein_label(p)}: {n} distinct sites; physiological evidence {"present" if phys else "not included"}',shape))
    for kind,keys,yp,sets,x in [('code',cs,cy,ca,450),('protein',ps,py,pa,760)]:
        for k in keys:
            label=data.code_label(k) if kind=='code' else data.protein_label(k);y=yp[k];n=len(sets[k]);r=min(10,4+math.sqrt(n))
            shape=f'<rect x="{x-r}" y="{y-r}" width="{2*r}" height="{2*r}" rx="2" fill="#276E76"/>' if kind=='code' else f'<circle cx="{x}" cy="{y}" r="{r}" fill="#C6A978" stroke="#705630"/>'
            shape+=sv.text(x-15 if kind=='code' else x+15,y+5,(short(name(data,k),33) + (', '+k if sum(name(data,x)==name(data,k) for x in cs)>1 else '') if kind=='code' else short(display_protein(data,k),23))+f' ({n})',17,'end' if kind=='code' else 'start')
            out.append(interactive([kind,k],f'{label}; {n} distinct sites across displayed edges',shape))
    out.append(sv.text(16,h-18,'Teal: physiological evidence; gray: other included evidence',16))
    return sv.finish(out)

def landscape_svg(data,sites,ctx,sid,native=(),*,site_levels=None,triples=None):
    local=site_levels is not None
    site_levels=data.site_levels if site_levels is None else site_levels
    triples=data.triples if triples is None else triples
    length=ctx['sequence_length'];w=960;h=250;out=sv.start(w,h,'Protein cleavage landscape')
    out.extend([sv.text(14,24,'Protein cleavage landscape',22,weight=700),sv.text(14,45,f'{ctx["accession"]}  |  {length} residues  |  cleavage after residue bond0',16)])
    x=lambda b:35+890*b/length
    out.append(f'<rect x="35" y="88" width="890" height="14" fill="#EDE8F0" rx="4"/>')
    for s in sorted(sites,key=lambda a:(a['bond0'],a['site_id'])):
        b=s['bond0'];k=s['site_id']
        if not 0<=b<=length:continue
        color=COLORS[site_levels.get(k,0)];selected=k==sid
        shape=f'<line x1="{x(b)}" y1="70" x2="{x(b)}" y2="116" stroke="{color}" stroke-width="3"/><circle cx="{x(b)}" cy="69" r="5" fill="{color}" stroke="#493853" stroke-width="{2 if selected else 0}"/><rect x="{x(b)-6}" y="57" width="12" height="62" fill="#ffffff" fill-opacity="0"/>'
        out.append(interactive(['site',k],f'Bond {b} ({s["cleavage_pair"]}); '+('No eligible evidence' if local and not site_levels.get(k,0) else CLASSES[site_levels.get(k,0)]),shape))
    annotated={s['site_id'] for s in sites}
    for record in native:
        b=record['bond0']
        if record['site_id'] not in annotated and 0<=b<=length:
            out.append(f'<line x1="{x(b)}" x2="{x(b)}" y1="103" y2="116" stroke="#958A9B" stroke-width="2"><title>{escape(str(b))}: outside annotation scope; {escape(", ".join(record["end_classes"]))}</title></line>')
    for b in (0,length//4,length//2,3*length//4,length):
        out.append(sv.text(x(b),132,b,16,'middle'))
    selected=data.sites[sid];ori='N + C' if selected['semi_N'] and selected['semi_C'] else 'semi-N' if selected['semi_N'] else 'semi-C'
    codes=sorted({c for c,p,s in triples if s==sid})
    out.append(sv.text(14,154,f'Selected bond {ctx["bond0"]}: {ctx["cleavage_pair"]}, {ori}: '+short(', '.join(codes) or ('No eligible association' if local else 'No exact association'),48),17,weight=600))
    for i,(l,c) in enumerate(zip((('No eligible evidence' if local else 'No exact'),'Exact only','Other experimental','Physiological experimental'),COLORS)):
        a=14+(i%2)*450;y=175+(i//2)*25;out.append(f'<rect x="{a}" y="{y}" width="15" height="15" fill="{c}"/>');out.append(sv.text(a+22,y+13,l,16))
    out.append(sv.text(14,236,'Short gray marks: native bonds outside annotation scope',16))
    return sv.finish(out)


def peptide_tracks_svg(rows,bond,length):
    if not rows:return None
    lo=min([bond]+[r['start1']-1 for r in rows]);hi=max([bond]+[r['end1'] for r in rows])
    width=1080;height=112+36*len(rows);x=lambda b:470+560*(b-lo)/max(1,hi-lo)
    out=sv.start(width,height,'Mapped peptide support')
    out.extend([sv.text(14,24,'Peptide Support Tracks',22,weight=700),sv.text(14,49,'Sequence-validated spans',16)])
    for i,r in enumerate(rows):
        a,b,pep=r['start1'],r['end1'],r['peptide_sequence'];y=62+i*36
        out.append(sv.text(14,y+14,short(pep,27),16))
        out.append(sv.text(440,y+14,f'{r["distinct_psms"]} PSMs',16,'end'))
        color=sv.PLUM if r['end_class']=='semi_N' else sv.BRONZE
        out.append(f'<rect x="{x(a-1)}" y="{y}" width="{x(b)-x(a-1)}" height="15" rx="2" fill="{color}"><title>{escape(pep)}: residues {a}–{b}; {r["distinct_psms"]} distinct PSMs; {r["evidence_records"]} evidence rows</title></rect>')
    out.append(f'<line x1="{x(bond)}" x2="{x(bond)}" y1="51" y2="{height-39}" stroke="#493853" stroke-width="2" stroke-dasharray="4 3"/>')
    out.append(sv.text(470,height-15,f'Residues {lo+1}–{hi}; cleavage after {bond}; protein length {length}',16))
    return sv.finish(out)

def coverage_donut(title,entries):
    total=sum(v for _,v,_ in entries)
    if not total:return None
    out=sv.start(960,252,title);out.append(sv.text(18,30,title,22,weight=700));offset=0
    labels=['No exact match','Exact only','Other experimental','Physiological experimental']
    for i,(name_,v,color) in enumerate(entries):
        # Absolute circumference units, not normalized pathLength (unsupported by some SVG editors).
        circumference=2*math.pi*77
        length=circumference*v/total
        if v:
            dash='' if v==total else f' stroke-dasharray="{length:.12f} {circumference-length:.12f}" stroke-dashoffset="{-offset:.12f}"'
            out.append(f'<circle cx="150" cy="145" r="77" fill="none" stroke="{color}" stroke-width="33"{dash} transform="rotate(-90 150 145)"><title>{escape(name_)}: {v}</title></circle>')
        offset+=length;y=74+i*43
        out.append(f'<rect x="295" y="{y-15}" width="19" height="19" rx="3" fill="{color}"/>')
        out.extend([sv.text(326,y,labels[i],18),sv.text(925,y,f'{v:,} ({100*v/total:.1f}%)',18,'end',weight=600)])
    out.append(sv.text(150,152,f'{total:,}',30,'middle',weight=700))
    return sv.finish(out)

def coverage_bars(title,entries,unit='Distinct physical sites'):
    if not entries:return None
    high=max(1,max(v for _,v,_ in entries));w=1000;h=82+46*len(entries)
    p=sv.start(w,h,title);p.extend([sv.text(16,28,title,22,weight=700),sv.text(16,51,unit,16)])
    for i,(label,v,color) in enumerate(entries):
        y=64+i*46
        p.append(f'<g><title>{escape(str(label))}: {v}</title>')
        p.append(sv.text(16,y+22,short(str(label),42),17))
        p.append(f'<rect x="420" y="{y}" width="450" height="28" rx="3" fill="#EDE8F0"/><rect x="420" y="{y}" width="{450*v/high:.8f}" height="28" rx="3" fill="{color}"/>')
        p.append(sv.text(980,y+22,f'{v:,}' if isinstance(v,int) else f'{v:.3f}',18,'end',weight=600));p.append('</g>')
    return sv.finish(p)


def sequence_context_svg(left,right):
    """Enlarge position labels only in Biological Evidence, not the shared renderer."""
    svg=sv.context_svg(left,right)
    return svg.replace('font-size="12"','font-size="16"') if svg else None
