"""Editorial scientific UI. Presentation only; no scientific transformations."""
from html import escape
import studio_design as old
import responsive_visual as responsive

NAV=old.NAV
FORMAT_LABELS=old.FORMAT_LABELS
GROUPS={
    'Overview': ('Study summary',),
    'Cleavage sites': ('Explore cleavage sites',),
    'Motifs & reference': ('Cleavage motifs','Motif explorer','Background comparison','Protocol-aware background','Advanced motif analysis'),
    'Biological evidence': ('Known cleavage sites',),
    'Study details': ('Provenance & QC',),
}
LABELS={'Study summary':'Study overview','Explore cleavage sites':'Find sites & evidence','Cleavage motifs':'Sequence profile','Motif explorer':'Motif explorer','Background comparison':'Protein-matched background','Protocol-aware background':'Protocol-aware background','Advanced motif analysis':'Reference sensitivity','Known cleavage sites':'Known cleavage sites','Provenance & QC':'Verification & provenance'}
HELP={
'Study summary':('What is in this study?','Sites are unique protein coordinates; events distinguish recorded orientations or classes at a site. PSMs are peptide-spectrum matches, not independent samples.'),
'Explore cleavage sites':('Where is a protein cut?','Search by gene, accession or peptide. P1 is the residue before the cut and P1′ is the residue after it. Open a site to inspect the peptides and PSMs that support it.'),
'Cleavage motifs':('Which sequence patterns recur?','A sequence logo displays the frequency of amino acids around the cut. Taller letters are more frequent, not necessarily enriched. Use DXXD|X to inspect a caspase-associated motif; X means any one residue.'),
'Motif explorer':('Is a motif common relative to the reference?','Compare observed and expected site-weighted sequence profiles. The landscape is a map of all P1/P1′ pairs: each cell represents a pair immediately across the cut. Inspect the legend for sign and units. O/E above 1 is descriptive overrepresentation, not significance or proof of protease activity.'),
'Background comparison':('Could protein composition explain the pattern?','Compare complete sequence windows with opportunities in the same proteins, weighted by observed site support. This background does not model digestion or mass-spectrometric detectability.'),
'Protocol-aware background':('Could the search protocol explain the pattern?','The reference restricts theoretical peptide opportunities by enzyme specificity, peptide length and missed cleavages. These are sequence-eligibility assumptions, not an instrument detectability model.'),
'Advanced motif analysis':('Does the conclusion depend on reference assumptions?','Compare semi_N and semi_C separately and change one protocol assumption at a time. O/E = 1 means observed equals expected; above 1 means higher representation. Changes can reflect the population eligible under each scenario, not just expected frequencies.'),
'Known cleavage sites':('Has this site been described before?','MEROPS annotations connect observed coordinates to external cleavage records. Experimental physiological annotations are a subset of exact matches. A database match does not establish that the annotated protease acted in this sample.'),
'Provenance & QC':('Can I reproduce this study?','Inspect source identity, scientific revision and integrity checks. These details are retained for reproducibility and troubleshooting.'),
}
CSS='''<style>
[data-testid="stAppViewContainer"], [data-testid="stSidebar"] {font-family: "Segoe UI", Arial, sans-serif; color:#27242D;}
[data-testid="stAppViewContainer"] {background:#F7F5F2;}
[data-testid="stMainBlockContainer"] {max-width:1420px;padding-top:1.35rem;padding-bottom:2rem;}
[data-testid="stSidebar"] {border-right:1px solid #DED9D2;background:#F0EDE8;}
[data-testid="stSidebar"] [role="radiogroup"] {gap:.4rem;}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] {gap:.8rem;}
[data-testid="stHeading"] h1, [data-testid="stHeading"] h2, [data-testid="stHeading"] h3, [data-testid="stMarkdownContainer"] p, [data-testid="stCaptionContainer"] p, [data-testid="stWidgetLabel"] p, [data-testid="stMetricValue"] {font-family:"Segoe UI",Arial,sans-serif;}
[data-testid="stHeading"] h1 {font-size:2rem;font-weight:650;letter-spacing:-.03em;line-height:1.18;}
[data-testid="stHeading"] h2 {font-size:1.65rem;font-weight:650;letter-spacing:-.025em;}
[data-testid="stHeading"] h3 {font-size:1.28rem;font-weight:620;}
[data-testid="stMarkdownContainer"] p, [data-testid="stCaptionContainer"] p {font-size:1rem;line-height:1.45;}
[data-testid="stCaptionContainer"] p {color:#45414A;}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {font-size:.96rem;}
[data-testid="stMetric"] {border:1px solid #DED9D2;border-radius:12px;padding:12px 15px;background:#fff;min-height:84px;}
[data-testid="stMetricValue"] {font-variant-numeric:tabular-nums;font-size:clamp(1.35rem,2.4vw,2rem);color:#65516F;}
[data-testid="stMetricLabel"] {font-size:1rem;}
[data-testid="stDataFrame"], [data-testid="stForm"], [data-testid="stExpander"] {border-radius:10px;border-color:#DED9D2;}
[data-testid="stButton"] button, [data-testid="stDownloadButton"] button {border-radius:8px;font-weight:550;}
[data-testid="stTabs"] [role="tab"] {font-size:1rem;font-weight:550;padding:12px 16px;}
.stg-brand {display:flex;align-items:center;gap:12px;margin:0 0 1.15rem;color:#65516F;font-size:1.06rem;font-weight:650;letter-spacing:-.025em;}
.stg-brand svg {width:34px;height:34px;flex:none;}
.stg-kicker {font-size:1.02rem;font-weight:600;color:#65516F;margin:0 0 .4rem;overflow-wrap:anywhere;}
.stg-note {border-left:3px solid #65516F;padding:.65rem .9rem;background:#EDE8F0;color:#27242D;border-radius:0 8px 8px 0;font-size:1rem;}
.stg-hero {background:#fff;border:1px solid #DED9D2;border-radius:16px;padding:1.4rem 1.6rem;margin-bottom:.6rem;}
.stg-hero h1 {font-size:2.1rem;letter-spacing:-.04em;margin:0 0 .5rem;color:#27242D;}
.stg-hero p {color:#38343D;font-size:1.05rem;line-height:1.5;margin:0;}
@media (max-width:800px){[data-testid="stMainBlockContainer"]{padding-top:2rem;} .stg-hero{padding:1rem;}.stg-hero h1{font-size:1.65rem;}}
/* Semantic colors belong to controls, not nested Markdown. */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {background:#65516F!important;color:#fff!important;border-color:#65516F!important;}
[data-testid="stBaseButton-primary"] :is(p,span,div),[data-testid="stBaseButton-primaryFormSubmit"] :is(p,span,div) {color:inherit!important;}
[data-testid="stBaseButton-primary"]:is(:hover,:active), [data-testid="stBaseButton-primaryFormSubmit"]:is(:hover,:active){background:#493853!important;color:#fff!important;border-color:#493853!important;}
[data-testid="stBaseButton-primary"]:disabled,[data-testid="stBaseButton-primaryFormSubmit"]:disabled {background:#EDE8F0!important;color:#65516F!important;border-color:#DED9D2!important;}
[data-testid="stButton"] button:focus-visible,[data-testid="stFormSubmitButton"] button:focus-visible,[data-testid="stDownloadButton"] button:focus-visible {outline:3px solid #AF8051!important;outline-offset:3px;}
[data-testid="stAppDeployButton"] {display:none!important;}
[data-testid="stSidebar"] [role="radiogroup"] label {padding:8px 10px;border-radius:8px;margin:0;min-height:36px;}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background:#EDE8F0;box-shadow:inset 3px 0 #65516F;}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p {font-weight:650;color:#493853;}
[data-testid="stSidebar"] [role="radiogroup"] label:focus-within {outline:2px solid #65516F;}
[data-testid="stFileUploaderDropzone"] small,[data-testid="stFileUploaderDropzone"] span {color:#45414A;}
[data-testid="stSelectbox"] [data-baseweb="select"] input::placeholder,[data-testid="stTextInput"] input::placeholder {color:#605965;opacity:1;}
[data-testid="stWidgetLabel"] p {color:#27242D;}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] {gap:.65rem;}
[data-testid="stMarkdownContainer"] span[style*="color:#64748b"] {color:#45414A!important;}
[data-testid="stMarkdownContainer"] div[style*="color:#64748b"] {color:#45414A!important;}
[data-testid="stMarkdownContainer"] :is(div,span)[style*="font-size:12px"] {font-size:14px!important;}
[data-testid="stSliderThumbValue"] {color:#27242D!important;background:#F7F5F2!important;border-radius:4px;padding:1px 3px;}
[class*="st-key-ux_motif_result_view"] [role="radiogroup"] label,[class*="st-key-ux_sensitivity_result_view"] [role="radiogroup"] label {padding:8px 12px;border-radius:8px;border:1px solid #DED9D2;}
[class*="st-key-ux_motif_result_view"] [role="radiogroup"] label:has(input:checked),[class*="st-key-ux_sensitivity_result_view"] [role="radiogroup"] label:has(input:checked) {background:#EDE8F0;border-color:#65516F;}
/* Use one available Windows UI font; do not override icon glyph families. */
[data-testid="stAppViewContainer"] :is(button,input,textarea,label), [data-testid="stSidebar"] :is(button,input,textarea,label), [data-baseweb="select"] :is(input,div[aria-selected]), [role="option"], [data-testid="stMetricLabel"] {font-family:"Segoe UI",Arial,sans-serif;}
[data-testid="stSelectbox"] [data-baseweb="select"] input {color:#27242D!important;}
[data-testid="stSelectbox"] [data-baseweb="select"] [aria-hidden="true"] {color:#45414A;}
.stg-note {color:#27242D;background:#EDE8F0;}
/* Hierarchy: compact controls, readable result prose, restrained cautions. */
[data-testid="stMainBlockContainer"] {padding-top:max(5.5rem,88px)!important;scroll-padding-top:5.5rem;padding-left:clamp(1rem,2.1vw,2.4rem);padding-right:clamp(1rem,2.1vw,2.4rem);}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"] {gap:.55rem;}
[data-testid="stMetric"] {min-height:72px;padding:8px 11px;}
[data-testid="stMetricLabel"] p {font-size:.92rem;line-height:1.25;}
[data-testid="stExpander"] summary {font-weight:550;}
[data-testid="stCaptionContainer"] p {font-size:.9rem;line-height:1.35;}
.stg-caution {font-size:.92rem;line-height:1.4;border-left:3px solid #A37346;padding:.35rem .65rem;background:#F0EAE2;color:#27242D;border-radius:0 6px 6px 0;overflow-wrap:anywhere;}
[data-testid="stMarkdownContainer"] {overflow-wrap:anywhere;}
[data-testid="stMetric"] {height:auto;min-height:88px;overflow:visible;}
[data-testid="stMetricLabel"] {height:auto!important;min-height:1.55em;overflow:visible!important;}
[data-testid="stMetricLabel"] :is(div,label,p) {height:auto!important;max-height:none!important;overflow:visible!important;white-space:normal!important;}
[data-testid="stMetricLabel"] p {white-space:normal!important;overflow-wrap:anywhere;line-height:1.45!important;margin:0;}
[data-testid="stMetricValue"] {line-height:1.4;overflow:visible;}
[data-testid="stHeading"] :is(h1,h2,h3) {line-height:1.4;overflow-wrap:anywhere;padding-top:.12em;scroll-margin-top:5.5rem;}
[data-testid="stSidebarContent"] {padding-top:.5rem;}
[data-testid="stMetricLabel"] {padding-top:.12em;}

/* RC1.5: shared presentation contract. Keep native focus and scrolling. */
[data-testid="stMainBlockContainer"] {max-width:1700px;padding-top:5rem!important;}
[data-testid="stHeading"] h1,.stg-hero h1 {font-size:30px!important;line-height:1.25;}
[data-testid="stHeading"] h2 {font-size:30px!important;line-height:1.25;}
[data-testid="stHeading"] h3 {font-size:22px!important;line-height:1.3;}
[data-testid="stMetricValue"],[data-testid="stMetricValue"] > div {font-size:clamp(32px,2.5vw,38px)!important;line-height:1.2;white-space:normal;overflow-wrap:anywhere;}
[data-testid="stMetricLabel"] p,[data-testid="stWidgetLabel"] p,[data-testid="stCaptionContainer"] p {font-size:16px!important;line-height:1.4;}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [role="radiogroup"] label p,
[data-testid="stAppViewContainer"] :is(button,input,textarea,select),
[data-testid="stAppViewContainer"] :is(button,label) p,
[data-testid="stSidebar"] :is(button,input,textarea,label),
[data-baseweb="select"],[data-baseweb="select"] input,[role="option"],
[data-testid="stExpander"] summary p,[data-testid="stPopoverBody"] input {font-size:16px!important;line-height:1.4;}
[data-testid="stButton"] button,[data-testid="stDownloadButton"] button,
[data-testid="stFormSubmitButton"] button,[data-testid="stLinkButton"] a,
[data-testid="stPopover"] button,[data-testid="stSelectbox"] [data-baseweb="select"],
[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input,
[data-testid="stSidebar"] [role="radiogroup"] label {min-height:44px;}
[data-testid="stTabs"] [role="tab"] {min-height:44px;}
[data-testid="stButton"] button p,[data-testid="stDownloadButton"] button p,
[data-testid="stLinkButton"] a p {white-space:normal;overflow-wrap:anywhere;}
[data-testid="stMainBlockContainer"] [data-testid="stColumn"] {min-width:0;}
[data-testid="stMainBlockContainer"] [data-testid="stMetric"] {min-width:0;}
[data-testid="stAppViewContainer"] :is(button,a,input,textarea,[role="tab"]):focus-visible {outline:3px solid #A37346;outline-offset:2px;}
[data-testid="stExpander"] summary {min-height:44px;}
[data-testid="stFileUploaderDropzone"] small {font-size:14px;}
/* RC1.5.1: widget labels, including nested label text and popovers. */
[data-testid="stWidgetLabel"], [data-testid="stWidgetLabel"] :is(label,p,span,div),
[data-testid="stPopoverBody"] [data-testid="stWidgetLabel"] :is(label,p,span,div) {font-size:16px!important;line-height:1.4;}
/* Scientific plots retain their own light canvas for exported colors. */
.stg-plot summary {font-size:16px;min-height:36px;}
@media (max-width:800px) {
 [data-testid="stMainBlockContainer"] {padding-left:1rem;padding-right:1rem;padding-top:4.5rem!important;}
 [data-testid="stHeading"] h1,.stg-hero h1 {font-size:28px!important;}
}
</style>'''
BRAND='''<div class="stg-brand"><svg viewBox="0 0 32 32" aria-hidden="true"><rect x="1" y="1" width="30" height="30" rx="8" fill="#65516F"/><path d="M6 20l5-8 5 8 5-8 5 8" stroke="#fff" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="M16 5v22" stroke="#EAD6BB" stroke-dasharray="2 3" stroke-width="1.5"/></svg><span>SemiTrypGuard</span></div>'''
def apply(st):
    st.markdown(CSS+responsive.CSS,unsafe_allow_html=True)
    st.sidebar.markdown(BRAND,unsafe_allow_html=True)
def display_study_name(value):
    return str(value).replace(" — ", ": ")

def kicker(st,value):
    st.markdown('<div class="stg-kicker">'+escape(str(value))+'</div>',unsafe_allow_html=True)
def note(st,value):
    st.markdown('<div class="stg-note">'+escape(str(value))+'</div>',unsafe_allow_html=True)
def hero(st,title,body):
    st.markdown('<div class="stg-hero"><h1>'+escape(title)+'</h1><p>'+escape(body)+'</p></div>',unsafe_allow_html=True)
def metrics(st,counts):old.metrics(st,counts)
def workspace_nav(st,sections,manager_port=None):
    if set(sections)!=set(NAV) or len(sections)!=len(NAV):raise ValueError('Incomplete analytical navigation')
    primary=list(GROUPS)[:-1]
    def clear_qc():
        st.session_state['ux_show_qc']=False
        st.session_state['ux_show_methods']=False
    group=st.sidebar.radio('Workspace',primary,key='ux_group',on_change=clear_qc,label_visibility='collapsed')
    options=GROUPS[group]
    active=st.sidebar.radio('Analysis',options,format_func=LABELS.__getitem__,key='ux_section_'+str(primary.index(group)),on_change=clear_qc,label_visibility='collapsed') if len(options)>1 else options[0]
    if st.sidebar.button('Methods',key='ux_methods'):
        clear_qc();st.session_state['ux_show_methods']=True
    if st.session_state.get('ux_show_methods') and st.sidebar.button('Return to results',key='ux_methods_return'):clear_qc()
    with st.sidebar.expander('Study details'):
        if st.button('Verification & provenance',key='ux_qc'):
            clear_qc();st.session_state['ux_show_qc']=True
        if st.session_state.get('ux_show_qc') and st.button('Return to analysis',key='ux_qc_return'):clear_qc()
    return 'Methods' if st.session_state.get('ux_show_methods') else 'Provenance & QC' if st.session_state.get('ux_show_qc') else active

def help_panel(st,section,method=None,details=()):
    # Keep page-specific method text in the study-scoped session, not in the primary view.
    notes=st.session_state.setdefault('ux_method_notes',{})
    notes[section]=[x for x in (method,*details) if x]

def table(st,label,*args,**kwargs):
    with st.expander(label,expanded=False):st.dataframe(*args,**kwargs)


def ratio_text(ratio, observed, expected):
    import math
    if ratio is None or not math.isfinite(ratio) or expected<=0:
        return "No defined O/E ratio for this reference. Inspect the eligible opportunities before interpretation."
    if observed==0:return "No matching observed sites. The reference has nonzero expected weight; absence is not evidence that cleavage cannot occur."
    if ratio>1:return f"The motif occurs {ratio:.2f}× as often as expected under this reference."
    if ratio<1:return f"The observed representation is {ratio:.2f}× the expected weight under this reference."
    return "Observed support equals the expected weight under this reference."

def ratio_summary(st, ratio, observed, expected):
    st.write(ratio_text(ratio, observed, expected))



def result_view(st,key,options):
    return st.radio("Result view",options,horizontal=True,key=key,label_visibility="visible")


def plot(st,svg,key):
    responsive.plot(st,svg,key)

def method_note(st,text):
    notes=st.session_state.setdefault('ux_limit_notes',[])
    if text not in notes:notes.append(text)

def caution(st,text):
    method_note(st,text)
