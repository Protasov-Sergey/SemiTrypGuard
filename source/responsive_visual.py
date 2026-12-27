"""Display-only SVG adapter. Publication exports always use the original SVG.

No network, no JS, no calculation of biological results. Heatmap coordinates,
colors, exact cell titles and displayed rounded labels are read from the
accepted SVG; only the layout of its *screen copy* changes.
"""
import base64
import math
import textwrap
from html import escape
from xml.etree import ElementTree as ET
import science_visual as sv

NS = '{http://www.w3.org/2000/svg}'
CSS = '''<style>
.stg-plot {width:100%;min-width:0;margin:0 auto .2rem;}
.stg-plot-fit {display:flex;justify-content:center;align-items:center;width:100%;min-width:0;background:#fff;border:1px solid #DED9D2;border-radius:10px;padding:4px;box-sizing:border-box;}
.stg-plot-fit img {display:block;width:auto;height:auto;max-width:100%;max-height:calc(100vh - 150px);max-height:calc(100dvh - 150px);object-fit:contain;}
.stg-plot details {margin:0 0 .25rem;color:#493853;font-size:.88rem;}
.stg-plot summary {cursor:pointer;width:fit-content;margin-left:auto;padding:.22rem .45rem;border-radius:5px;font-weight:600;}
.stg-plot summary:focus-visible {outline:2px solid #65516F;outline-offset:2px;}
.stg-plot details[open] summary {margin-bottom:.4rem;}
.stg-plot details .stg-close-expanded {display:none;}
.stg-plot details[open] .stg-open-expanded {display:none;}
.stg-plot details[open] .stg-close-expanded {display:inline;}
.stg-plot details[open] + .stg-plot-fit {display:none;}
.stg-plot-detail {max-width:100%;max-height:calc(100vh - 160px);max-height:calc(100dvh - 160px);overflow:auto;background:white;border:1px solid #DED9D2;border-radius:8px;box-sizing:border-box;}
.stg-plot-detail img {display:block;max-width:none;height:auto;margin:auto;}
.stg-plot-hint {font-size:.86rem;color:#45414A;margin:.2rem 0;}
/* A narrow viewport needs full-width scientific columns, not tiny logos. */
.st-key-stg_profile_pair {container-type:inline-size;min-width:0;}
@media (min-width:1800px) {[data-testid="stMainBlockContainer"] {max-width:1700px;}}
@media (max-width:1799px) {
.st-key-stg_profile_pair [data-testid="stHorizontalBlock"] {flex-wrap:wrap;}
.st-key-stg_profile_pair [data-testid="stColumn"] {flex:1 1 100%!important;width:100%!important;min-width:0!important;}
}
@container (max-width:1520px) {
.st-key-stg_profile_pair [data-testid="stHorizontalBlock"] {flex-wrap:wrap;}
.st-key-stg_profile_pair [data-testid="stColumn"] {flex:1 1 100%!important;width:100%!important;min-width:0!important;}
}
</style>'''


def as_bytes(svg):
    return svg.encode('utf-8') if isinstance(svg, str) else bytes(svg)


def dimensions(root):
    x,y,w,h = map(float, root.get('viewBox','').split())
    if not all(math.isfinite(v) for v in (x,y,w,h)) or min(w,h)<=0:
        raise ValueError('Invalid plot geometry')
    return int(math.ceil(w)),int(math.ceil(h))


def cells(root):
    out=[]
    children=list(root)
    for i,element in enumerate(children):
        title=element.find(NS+'title')
        if element.tag!=NS+'rect' or title is None or not (title.text or '').endswith(' pp'):
            continue
        left,value=title.text.rsplit(': ',1); y,x=left.split(' / ',1)
        nxt=children[i+1]
        if nxt.tag!=NS+'text':raise ValueError('Missing accepted cell label')
        out.append((x,y,title.text,element.get('fill'),nxt.text,nxt.get('fill'),float(value[:-3])))
    return out


def screen_svg(svg):
    """Return original bytes for non-heatmaps; a compact faithful screen SVG otherwise."""
    raw=as_bytes(svg);root=ET.fromstring(raw);records=cells(root)
    if not records:return raw
    xs=list(dict.fromkeys(r[0] for r in records));ys=list(dict.fromkeys(r[1] for r in records))
    grid={(r[0],r[1]):r for r in records}
    if len(grid)!=len(records) or set(grid)!={(x,y) for x in xs for y in ys}:
        raise ValueError('Incomplete screen heatmap')
    pair=len(xs)==20 and len(ys)==20
    cw=34 if pair else 75;ch=20;x0=55 if pair else 43
    w=max(720 if pair else 690,x0+cw*len(xs)+18)
    title=root.find(NS+'title').text;subtitle=root.findall(NS+'text')[1].text
    subtitle_lines=textwrap.wrap(subtitle,width=100 if pair else 93,break_long_words=False,break_on_hyphens=False)
    y0=66+13*len(subtitle_lines);bottom=y0+ch*len(ys);h=bottom+65
    p=sv.start(w,h,title);p.append(sv.text(12,21,title,17,weight=700))
    for i,line in enumerate(subtitle_lines):p.append(sv.text(12,39+13*i,line,11))
    p.append(sv.text(x0+cw*len(xs)/2,y0-20,'P1′ (right of bond)' if pair else 'Position relative to cleavage bond',12,'middle',weight=600))
    for i,x in enumerate(xs):p.append(sv.text(x0+(i+.5)*cw,y0-5,x.replace("'","′"),13,'middle',weight=600))
    for j,y in enumerate(ys):
        cy=y0+j*ch;p.append(sv.text(x0-8,cy+14,y,13,'end',weight=600))
        for i,x in enumerate(xs):
            _,_,exact,fill,label,label_fill,_=grid[x,y];cx=x0+i*cw
            p.append(f'<rect x="{cx+1}" y="{cy+1}" width="{cw-2}" height="{ch-2}" rx="1" fill="{escape(fill)}"><title>{escape(exact)}</title></rect>')
            p.append(sv.text(cx+cw/2,cy+14,label,11 if pair else 12,'middle',label_fill))
    if pair:p.append(f'<text x="12" y="{(bottom+y0)/2}" transform="rotate(-90 12 {(bottom+y0)/2})" text-anchor="middle" font-family="Arial,sans-serif" font-size="12" font-weight="600" fill="#27242D">P1 (left of bond)</text>')
    else:
        x=x0+4*cw;p.append(f'<line x1="{x}" x2="{x}" y1="{y0-3}" y2="{bottom}" stroke="#27242D" stroke-width="1.5" stroke-dasharray="4 3"/>')
    high=max(abs(r[-1]) for r in records);bx=x0;by=bottom+10;bw=330
    for k in range(101):p.append(f'<rect x="{bx+bw*k/101:.4f}" y="{by}" width="{bw/101+.1:.4f}" height="10" fill="{sv.delta_color(high*(2*k/100-1),high)}"/>')
    p += [sv.text(bx,by+23,f'−{high:.2f}' if high else '0',12),sv.text(bx+bw/2,by+23,'0',12,'middle'),sv.text(bx+bw,by+23,f'+{high:.2f}' if high else '0',12,'end'),sv.text(bx,by+39,'Observed − expected (percentage points); scale specific to this plot',12)]
    return sv.finish(p).encode('utf-8')


def uri(raw):return 'data:image/svg+xml;base64,'+base64.b64encode(raw).decode('ascii')


def markup(svg,key):
    raw=as_bytes(svg);root=ET.fromstring(raw);w,h=dimensions(root)
    screen=screen_svg(raw);sw,sh=dimensions(ET.fromstring(screen))
    title=root.find(NS+'title');title=(title.text or 'Scientific plot') if title is not None else 'Scientific plot'
    # Separate presentation bytes from the publication SVG. No scripts or external URLs.
    return (f'<section class="stg-plot" data-stg-plot="{escape(key,quote=True)}">'
            '<details><summary><span class="stg-open-expanded">Expanded view</span><span class="stg-close-expanded">Back to fit view</span></summary>'
            '<div class="stg-plot-hint">Original graph at native size. Scroll within this panel; download SVG for publication.</div>'
            f'<div class="stg-plot-detail" tabindex="0" aria-label="Expanded scientific plot"><img alt="{escape(title,quote=True)}, expanded" width="{w}" height="{h}" src="{uri(raw)}"></div></details>'
            f'<div class="stg-plot-fit"><img alt="{escape(title,quote=True)}, fit to screen" width="{sw}" height="{sh}" src="{uri(screen)}"></div></section>')


def plot(st,svg,key):
    if svg is not None:
        st.html(markup(svg,key))
        from stage63_ui import png
        png(st,svg,key)
