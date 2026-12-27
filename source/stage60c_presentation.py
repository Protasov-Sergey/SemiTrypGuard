"""Pure presentation helpers. Input values are committed scientific results."""
from html import escape
import math
import responsive_visual as responsive
from xml.etree import ElementTree as ET

COLORS={'semi_N':'#65516F','semi_C':'#A37346'}
SCENARIOS={'baseline':'Committed reference','toggle_KR_before_P':'Toggle K/R before P','toggle_proximity':'Toggle proximity matching'}

def _svg(title, rows, ratio=False):
    if not rows:return None
    vals=[v for _,v,_ in rows if v is not None]
    if any(not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 for v in vals):raise ValueError('Invalid chart value')
    high=max([1,*vals]); height=88+34*len(rows); left=310; width=510
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {height}" role="img"><title>{escape(title)}</title><rect width="960" height="{height}" fill="#ffffff"/>',f'<text x="20" y="27" font-family="Arial,sans-serif" font-size="20" fill="#27242D" font-weight="600">{escape(title)}</text>']
    for i,(label,v,color) in enumerate(rows):
        y=49+i*34
        parts.append(f'<text x="20" y="{y+17}" font-family="Arial,sans-serif" font-size="15" fill="#27242D">{escape(label)}</text>')
        parts.append(f'<rect x="{left}" y="{y}" width="{width}" height="23" rx="4" fill="#EDE8F0"/>')
        if v is not None:
            parts.append(f'<rect x="{left}" y="{y}" width="{width*v/high:.6f}" height="23" rx="4" fill="{color}"><title>{v}</title></rect>')
        text='undefined' if v is None else f'{v:.3f}×' if ratio else f'{v:,}'
        parts.append(f'<text x="835" y="{y+17}" font-family="Arial,sans-serif" font-size="15" fill="#27242D">{text}</text>')
    if ratio:
        x=left+width/high
        parts.append(f'<line x1="{x:.6f}" y1="44" x2="{x:.6f}" y2="{height-34}" stroke="#27242D" stroke-width="2" stroke-dasharray="4 3"/><text x="{x:.6f}" y="{height-13}" text-anchor="middle" font-size="12" font-family="Arial,sans-serif" fill="#27242D">O/E = 1</text>')
    parts.append('</svg>'); svg=''.join(parts); ET.fromstring(svg);return svg

def event_svg(rows):
    return _svg('Recorded analytical events',[(r['end_class'],r['n_events'],COLORS.get(r['end_class'],'#A29AA4')) for r in rows])

def sensitivity_svg(rows):
    return _svg('Observed / expected: reference sensitivity',[(SCENARIOS.get(r['scenario'],r['scenario'])+' ('+r['event_class']+')',r['observed_expected_ratio'],COLORS.get(r['event_class'],'#A29AA4')) for r in rows],ratio=True)

def scope(st,label,values):
    import product_reporting as reporting
    st.write(label+': '+'; '.join(f'{k}: {reporting.display(v)}' for k,v in values.items()))

def chart(st,svg,stem):
    if svg is not None:
        responsive.plot(st,svg,stem)
        st.download_button('Download chart (SVG)',svg.encode('utf-8'),file_name=stem+'.svg',mime='image/svg+xml',key=stem+'_svg')

def summary(st,design,counts,rows,overview):
    st.header('Study summary')
    design.metrics(st,counts)
    st.subheader('Recorded event classes')
    chart(st,event_svg(rows),'recorded_events')
    with st.expander('Complete recorded counts and class table'):
        st.dataframe([{'Entity':n,'Records':v} for n,v in sorted(counts.items())],hide_index=True,use_container_width=True)
        st.dataframe(rows,hide_index=True,use_container_width=True)
        st.write('All classes are retained. Physical sites may occur in multiple event classes; counts do not measure activity or independent samples.')
        st.write(f'Dataset: {overview["dataset_scope"]}; evidence: {overview["data_type"]}')
