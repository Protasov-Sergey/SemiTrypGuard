"""Presentation only. No scientific imports or database access."""
from html import escape

NAV = (
    'Study summary', 'Explore cleavage sites', 'Cleavage motifs',
    'Motif explorer', 'Background comparison', 'Protocol-aware background',
    'Advanced motif analysis', 'Known cleavage sites', 'Provenance & QC',
)
FORMAT_LABELS = {'identipy':'IdentiPy + Scavager','fragpipe':'FragPipe','universal':'Universal TSV'}
THEME = {'STREAMLIT_THEME_BASE':'light','STREAMLIT_THEME_PRIMARY_COLOR':'#65516F',
         'STREAMLIT_THEME_BACKGROUND_COLOR':'#F7F5F2','STREAMLIT_THEME_SECONDARY_BACKGROUND_COLOR':'#EDE8F0',
         'STREAMLIT_THEME_TEXT_COLOR':'#27242D','STREAMLIT_THEME_FONT':'sans serif'}
CSS = '''<style>
[data-testid="stMainBlockContainer"] {max-width: 1440px; padding-top: 1.65rem; padding-bottom: 3rem;}
[data-testid="stSidebar"] {border-right: 1px solid #DCE5E8;}
[data-testid="stSidebar"] [role="radiogroup"] {gap: .35rem;}
[data-testid="stMetric"] {border: 1px solid #DCE5E8; border-radius: 12px; padding: 10px 14px; background: #F7FAFA; min-height: 74px;}
[data-testid="stMetricValue"] {font-variant-numeric: tabular-nums; font-size: clamp(1.35rem, 2.3vw, 2rem);}
[data-testid="stMetricLabel"] {font-size: .83rem;}
[data-testid="stHeading"] h1 {font-weight: 680; letter-spacing: -.035em;}
[data-testid="stHeading"] h2 {font-weight: 620; letter-spacing: -.022em;}
[data-testid="stDataFrame"] {border: 1px solid #DCE5E8; border-radius: 9px;}
[data-testid="stForm"] {border-radius: 12px; border-color: #DCE5E8;}
[data-testid="stButton"] button, [data-testid="stDownloadButton"] button {border-radius: 8px;}
.stg-brand {display:flex; align-items:center; gap:10px; margin:0 0 .65rem; color:#176B73;}
.stg-brand svg {flex:none; width:32px;height:32px;}
.stg-brand strong {font-size: .95rem; letter-spacing:.04em;}
.stg-brand small {display:block; color:#526773;font-size:.72rem;letter-spacing:.025em;}
.stg-kicker {font-size:.72rem;font-weight:650;letter-spacing:.10em;color:#176B73;text-transform:uppercase; margin:0 0 .4rem;}
.stg-note {border-left:3px solid #176B73;padding:.5rem .85rem;color:#364F5B;background:#F2F6F7;border-radius:0 7px 7px 0;font-size:.88rem;margin:.5rem 0 1rem;}
@media (max-width: 800px) {[data-testid="stMainBlockContainer"] {padding-top:2rem;} [data-testid="stMetric"] {padding:10px;min-height:0;}}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] {gap: .75rem;}
[data-testid="stSidebar"] [role="radiogroup"] label {font-size: .91rem;}
[data-testid="stCaptionContainer"] {line-height: 1.45;}
</style>''' 
BRAND = '''<div class="stg-brand"><svg viewBox="0 0 32 32" aria-hidden="true"><rect x="1" y="1" width="30" height="30" rx="8" fill="#176B73"/><path d="M6 20l5-8 5 8 5-8 5 8" stroke="#fff" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="M16 5v22" stroke="#C1E5DE" stroke-dasharray="2 3" stroke-width="1.5"/></svg><div><strong>SEMITRYPGUARD</strong><small>Proteolytic site exploration</small></div></div>'''

def apply(st):
    st.markdown(CSS, unsafe_allow_html=True)
    st.sidebar.markdown(BRAND, unsafe_allow_html=True)

def kicker(st, value):
    st.markdown('<div class="stg-kicker">'+escape(str(value))+'</div>',unsafe_allow_html=True)

def note(st,value):
    st.markdown('<div class="stg-note">'+escape(str(value))+'</div>',unsafe_allow_html=True)

def metrics(st, counts):
    for col,(label,key) in zip(st.columns(4), [('PSMs','psm'),('Physical sites','site'),('Analytical events','event'),('Evidence records','evidence')]):
        col.metric(label, f'{counts.get(key,0):,}')

def workspace_nav(st, sections, manager_port=None):
    if set(sections)!=set(NAV) or len(sections)!=len(NAV):
        raise ValueError('Navigation must expose every scientific workspace exactly once')
    if manager_port is not None and str(manager_port).isdigit() and 1024<=int(manager_port)<=65535:
        st.sidebar.markdown(f'[← Study manager](http://127.0.0.1:{int(manager_port)})')
    st.sidebar.caption('ANALYSIS WORKSPACES')
    active=st.sidebar.radio('Workspace', NAV, key='stage36_2_active_section',label_visibility='collapsed')
    st.sidebar.caption('Read-only analysis of DDA identification evidence')
    return active
