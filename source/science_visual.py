"""Presentation only: deterministic SVGs and descriptive text; no scientific inference."""
from html import escape
from xml.etree import ElementTree as ET
import math
NS='http://www.w3.org/2000/svg'
ET.register_namespace('',NS)
INK='#27242D'; PLUM='#65516F'; BRONZE='#A37346'; NEUTRAL='#F7F5F2'; GRID='#DED9D2'
FONT='Arial, sans-serif'
AA='ACDEFGHIKLMNPQRSTVWY'
POSITIONS=('P4','P3','P2','P1',"P1'","P2'","P3'","P4'")
# Distinct biochemical classes, not the orientation palette.
RESIDUE_COLORS={'#d85253':'#A33641','#30996e':'#24724E','#d08d21':'#946218','#376fba':'#355E9C','#77749a':'#68607C'}
def text(x,y,value,size=15,anchor='start',color=INK,weight=400):
    return f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" text-anchor="{anchor}" fill="{color}" font-weight="{weight}">{escape(str(value))}</text>'
def start(w,h,title):
    return [f'<svg xmlns="{NS}" viewBox="0 0 {w} {h}" role="img"><title>{escape(title)}</title><rect width="{w}" height="{h}" fill="white"/>']
def finish(parts):
    s=''.join(parts+['</svg>']);ET.fromstring(s);return s

def rgb(hex):return tuple(int(hex[i:i+2],16) for i in (1,3,5))
def luminance(hex):
    def linear(c):
        x=c/255;return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
    return sum(a*linear(b) for a,b in zip((.2126,.7152,.0722),rgb(hex)))
def contrast(a,b):
    lo,hi=sorted((luminance(a),luminance(b)));return (hi+.05)/(lo+.05)
def label_color(fill):return max(('#000000','#FFFFFF'),key=lambda c:contrast(c,fill))
def delta_color(value,maximum):
    if not math.isfinite(value) or not math.isfinite(maximum) or maximum<0:raise ValueError('Nonfinite heatmap scale')
    t=min(1,abs(value)/maximum) if maximum else 0
    return '#'+''.join(f'{round(a+(b-a)*t):02x}' for a,b in zip(rgb('#FFFFFF'),rgb(PLUM if value>=0 else BRONZE)))

def heatmap(rows, xlabels, ylabels, *, title, subtitle, pair=False):
    if not rows:return None
    if set(rows)!={(x,y) for x in xlabels for y in ylabels}:raise ValueError('Incomplete heatmap grid')
    if any(v is None or not math.isfinite(v) for v in rows.values()):return None
    high=max(map(abs,rows.values()),default=0);cw=43 if pair else 92;ch=29; x0=78;y0=104
    w=x0+cw*len(xlabels)+24; bottom=y0+ch*len(ylabels);h=bottom+94
    p=start(w,h,title);p += [text(18,26,title,20,weight=700),text(18,49,subtitle,14),text(x0+cw*len(xlabels)/2,73,'P1′ (right of bond)' if pair else 'Position relative to cleavage bond',14,'middle',weight=600)]
    for i,x in enumerate(xlabels):p.append(text(x0+(i+.5)*cw,96,x.replace("'","′"),15,'middle',weight=600))
    for j,y in enumerate(ylabels):
        cy=y0+j*ch;p.append(text(x0-10,cy+19,y,15,'end',weight=600))
        for i,x in enumerate(xlabels):
            v=rows[x,y];fill=delta_color(v,high);cx=x0+i*cw
            p.append(f'<rect x="{cx+1}" y="{cy+1}" width="{cw-2}" height="{ch-2}" rx="2" fill="{fill}"><title>{escape(str(y))} / {escape(str(x))}: {v:.17g} pp</title></rect>')
            p.append(text(cx+cw/2,cy+19,f'{v:+.1f}' if abs(v)>=.05 else '0.0',12 if pair else 14,'middle',label_color(fill)))
    if pair:p.append(f'<text x="20" y="{(bottom+y0)/2}" transform="rotate(-90 20 {(bottom+y0)/2})" text-anchor="middle" font-family="{FONT}" font-size="15" font-weight="600" fill="{INK}">P1 (left of bond)</text>')
    else:
        x=x0+4*cw;p.append(f'<line x1="{x}" x2="{x}" y1="{y0-5}" y2="{bottom}" stroke="{INK}" stroke-width="2" stroke-dasharray="4 3"/>')
    # One shared, symmetric scale within each plot. Values in percentage points.
    bx=x0;by=bottom+18;bw=min(400,w-x0-32)
    for k in range(101):
        v=high*(2*k/100-1);p.append(f'<rect x="{bx+bw*k/101:.4f}" y="{by}" width="{bw/101+.1:.4f}" height="15" fill="{delta_color(v,high)}"/>')
    p += [text(bx,by+33,f'−{high:.2f}' if high else '0',13),text(bx+bw/2,by+33,'0',13,'middle'),text(bx+bw,by+33,f'+{high:.2f}' if high else '0',13,'end'),text(bx,by+53,'Observed − expected (percentage points); scale specific to this plot',13)]
    return finish(p)

def composition_svg(comparison,*,protocol=False):
    if not comparison['n_observed_complete_sites']:return None
    source=comparison['comparison_rows']; alphabet=sorted({r['residue'] for r in source});alphabet=[a for a in AA if a in alphabet]+[a for a in alphabet if a not in AA]
    rows={(r['position'],r['residue']):r['difference_percentage_points'] for r in source}
    if len(rows)!=len(source):raise ValueError('Duplicate composition cell')
    filters=comparison.get('filters',{}); scope='; '+str(filters['event_class']) if filters.get('event_class') else ''; motif=filters.get('motif'); scope+=('; motif '+str(motif)) if motif and len(str(motif))<=32 else ''
    s=heatmap(rows,POSITIONS,alphabet,title='Position-specific frequency differences',subtitle=f"{comparison['n_observed_complete_sites']:,} complete sites; "+('sequence-eligible' if protocol else 'protein-matched')+' reference'+scope)
    return s.encode('utf-8') if s else None

def pair_svg(exploration):
    if not exploration['n_eligible_observed_sites']:return None
    source=exploration['pair_rows'];rows={(r['P1_prime'],r['P1']):r['difference_percentage_points'] for r in source}
    if len(rows)!=len(source):raise ValueError('Duplicate joint pair')
    return heatmap(rows,AA,AA,title='Joint P1 | P1′ frequency differences',subtitle=f"{exploration['n_eligible_observed_sites']:,} sites; unrestricted protein-matched protocol reference"+('; '+str(exploration['filters']['event_class']) if exploration.get('filters',{}).get('event_class') else ''),pair=True)

def logo(svg):
    """Preserve every glyph transform/title and denominator; add a chemical color key."""
    if svg is None:return None
    root=ET.fromstring(svg);root.set('viewBox','0 0 1010 424')
    for el in root.iter():
        tag=el.tag.split('}')[-1]
        if tag=='text':
            if el.text and ' · ' in el.text:el.text=el.text.replace(' · ', ': ')
            c=el.get('fill','');el.set('fill',RESIDUE_COLORS.get(c,PLUM if c in ('#bb3b40','#be3c4b') else INK))
            if el.get('font-size')!='100':el.set('font-size',str(max(15,int(el.get('font-size','15')))))
            el.set('font-family',FONT)
        elif tag=='line':el.set('stroke',PLUM if el.get('stroke') in ('#bb3b40','#be3c4b') else GRID)
        elif tag=='rect' and el.get('width')=='1010':el.set('height','424')
    legend=ET.fromstring(f'<g xmlns="{NS}">'+''.join(f'<rect x="{x}" y="382" width="13" height="13" rx="2" fill="{c}"/>'+text(x+20,394,label,14) for x,c,label in [(22,'#A33641','Basic'),(155,'#24724E','Acidic'),(285,'#946218','Polar'),(405,'#355E9C','Hydrophobic / aromatic'),(680,'#68607C','C, G, P / other')])+'</g>')
    root.append(legend);return ET.tostring(root,encoding='unicode')

def protein_svg(sites,length,selected_id,bond,pair):
    if type(length) is not int or length<=0 or type(bond) is not int or not 0<=bond<=length:return None
    w=960;h=182;x0=55;span=850; y=83;pos=lambda b:x0+span*b/length
    p=start(w,h,'Recorded cleavage positions');p += [text(24,25,'Recorded positions along the protein',20,weight=700),f'<rect x="{x0}" y="{y-6}" width="{span}" height="12" rx="6" fill="{GRID}"/>']
    for s in sites:
        b=s.get('bond0');classes=s.get('end_classes') or []
        if type(b) is not int or not 0<=b<=length:continue
        x=pos(b);colors=[(PLUM,y-11) for c in ['semi_N'] if c in classes]+[(BRONZE,y+11) for c in ['semi_C'] if c in classes] or [('#77717A',y)]
        for c,yy in colors:p.append(f'<circle cx="{x:.6f}" cy="{yy}" r="3.5" fill="{c}"><title>bond {b}; {escape(", ".join(classes))}</title></circle>')
    x=pos(bond); label=f'{pair} at bond {bond}' if pair else f'Bond {bond}';lx=min(max(x,125),835)
    p += [f'<line x1="{x:.6f}" x2="{x:.6f}" y1="48" y2="115" stroke="{INK}" stroke-width="2"/>',f'<circle cx="{x:.6f}" cy="{y}" r="7" fill="white" stroke="{INK}" stroke-width="2"/>',text(lx,45,label,16,'middle',weight=700)]
    ticks=sorted(set([0,length]+[round(length*f/4) for f in (1,2,3) if length>=12]))
    for b in ticks:
        x=pos(b);p.append(f'<line x1="{x}" x2="{x}" y1="{y+14}" y2="{y+20}" stroke="{INK}"/>');p.append(text(x,125,'N (0)' if b==0 else f'{length} (C)' if b==length else b,14,'middle'))
    for x,c,t in [(55,PLUM,'semi_N'),(220,BRONZE,'semi_C'),(385,'#77717A','Other / control'),(625,INK,'Selected bond')]:p += [f'<circle cx="{x}" cy="155" r="5" fill="{c}"/>',text(x+12,160,t,15)]
    return finish(p)

def context_svg(left,right):
    # Exact supplied flanks only. Missing terminal residues are not invented.
    l=list(left or '');r=list(right or '');n=len(l)+len(r)
    if not n:return None
    cw=30;w=max(380,n*cw+40);x0=(w-n*cw)/2;h=94;p=start(w,h,'Sequence flanks at the selected bond')
    for i,a in enumerate(l+r):
        x=x0+i*cw;isleft=i<len(l);idx=len(l)-i if isleft else i-len(l)+1;focus=idx==1;fill=(PLUM if isleft else '#E2C7AA') if focus else '#EDE8F0';p += [f'<rect x="{x+1}" y="8" width="{cw-2}" height="36" rx="3" fill="{fill}"/>',text(x+cw/2,33,a,21,'middle','#FFFFFF' if focus and isleft else INK,700),text(x+cw/2,63,f'P{idx}'+('' if isleft else '′'),12,'middle')]
    x=x0+cw*len(l);p.append(f'<line x1="{x}" x2="{x}" y1="3" y2="48" stroke="{INK}" stroke-width="2" stroke-dasharray="3 2"/>');return finish(p)

def reference_text(rows):
    baseline={r['event_class']:r['observed_expected_ratio'] for r in rows if r['scenario']=='baseline'}
    parts=[]
    for cls in ('semi_N','semi_C'):
        vals=[r['observed_expected_ratio'] for r in rows if r['event_class']==cls]
        if not vals:continue
        valid=[v for v in vals if v is not None and math.isfinite(v)]
        if not valid:parts.append(f'{cls}: O/E is undefined in all displayed scenarios.');continue
        b=baseline.get(cls);base='undefined' if b is None or not math.isfinite(b) else f'{b:.2f}×'
        if len(valid)==1:parts.append(f'{cls}: committed reference O/E {base}.')
        else:parts.append(f'{cls}: committed O/E {base}; displayed defined ratios range from {min(valid):.2f}× to {max(valid):.2f}×.')
        if len(valid)!=len(vals):parts.append(f'{cls}: {len(vals)-len(valid)} undefined scenario(s).')
    return ' '.join(parts)

def coverage_text(s):
    n=s['target_site_count'];exact=s['exact_sites'];phys=s['exact_experimental_physiological_sites']
    if not n:return 'No target sites in the annotation scope.'
    return f'{exact:,} of {n:,} target sites ({100*exact/n:.1f}%) match the external database exactly; {phys:,} have experimental physiological annotations. Unmatched sites are not necessarily novel.'


def composition_text(rows):
    candidates=[r for r in rows if r.get('difference_percentage_points') is not None and math.isfinite(r['difference_percentage_points']) and not r.get('motif_constraint','').startswith('fixed:')]
    if not candidates:return 'No unconstrained position difference can be summarized for this reference.'
    r=max(candidates,key=lambda x:abs(x['difference_percentage_points']));v=r['difference_percentage_points']
    if v==0:return 'No frequency differences at the unconstrained positions.'
    return f"Largest descriptive position difference: {r['residue']} at {r['position']} ({v:+.2f} percentage points, observed minus expected). This is not a significance test."
