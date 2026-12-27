"""Display-only labels and layout; never used to resolve scientific identities."""
import json,re
from collections import defaultdict
from pathlib import Path
from html import escape, unescape

# Explicit MEROPS holotype links (human), not taxonomy assignments to evidence.
_HOLOTYPES=json.loads((Path(__file__).parent/'stage63_protease_aliases.json').read_text(encoding='utf-8'))
METHODS = (
 ('Identifiers and search', 'Protease names and aliases are display metadata. MEROPS codes remain the stable association keys; a MEROPS entity may span organisms. Human holotype accessions are explicitly sourced from MEROPS, not inferred from substrate taxonomy. Gene aliases are from organism-qualified MEROPS names or verified UniProt references. Unmapped entities remain searchable. Protein identities are native keys; source FASTA entry names and exact accession/sequence descriptions are used where available.'),
 ('Evidence and coverage', 'Substrate organism filters original supporting MEROPS records before aggregation. Unknown is not Other organisms. Exact sequence and site matches, experimental matches, and physiological experimental matches are nested levels. Coverage denominator is all target non-decoy internal physical sites, independent of organism; two orientations can share a physical site. Database absence is not evidence of novelty.'),
 ('Matrix and network', 'Cell values and edges count distinct physical sites. Matrix ranks the full analytical scope by distinct sites, then native ID. Overview displays top 20 codes × 40 proteins; Focused displays 12 strongest edges. Squares are MEROPS entities, circles substrates. Edge width counts distinct sites; teal indicates included physiological evidence, gray does not. Node counts are distinct incident displayed sites. Zero cells are not proof of absence. Documented associations do not infer protease activity.'),
 ('Native site context', 'bond0 is the number of residues before cleavage; internal bond b lies between residues b and b+1. Native diagnostic site membership, sequence context and raw peptide evidence are not taxonomy-filtered; included MEROPS evidence follows active filters. A selected protease restricts All target sites to its eligible associations. Short gray native bonds outside annotation scope are not clickable. Additional native bonds limited to 1,000; annotated sites complete. Native evidence pages contain up to 25 events and 50 evidence records. Primary sequence-validated coordinates support tracks; alternative mappings are diagnostic, not extra sites.'),
 ('Exports and provenance', 'STRING TXT uses existing consistent normalized UniProt accessions, deduplicated and retaining isoforms; no automatic mapping. TSV retains all eligible native identities and supporting records, including unresolved identifiers. Code-specific TXT/TSV/JSON use the full filtered association set, not visible limits or selected protein. Full filtered edges include all codes. JSON records the active context, taxonomy and hashes; figure data describe displayed rows. STRING functional or physical relationships do not independently establish cleavage. Identifier recognition is not guaranteed.'),
)
CSS = '''<style>
[data-testid="stMainBlockContainer"] h1{font-size:30px!important;line-height:1.25}
[data-testid="stMainBlockContainer"] h2{font-size:30px!important;line-height:1.25}
[data-testid="stMainBlockContainer"] h3{font-size:22px!important;line-height:1.25}
[data-testid="stMainBlockContainer"] [data-testid="stMetricValue"]{font-size:36px!important;line-height:1.2}
[data-testid="stMainBlockContainer"] [data-testid="stMetricLabel"] p,
[data-testid="stMainBlockContainer"] [data-testid="stWidgetLabel"] p,
[data-testid="stMainBlockContainer"] [data-baseweb="select"],
[data-testid="stMainBlockContainer"] [data-baseweb="select"] * ,
[data-testid="stMainBlockContainer"] button p,
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] p,
[data-testid="stMainBlockContainer"] [data-testid="stAlert"] p,
[data-testid="stPopoverBody"] [data-testid="stRadio"] label,
[data-testid="stPopoverBody"] input{font-size:16px!important}
[data-baseweb="popover"] [role="option"]{font-size:16px!important;line-height:1.4}
[data-testid="stMainBlockContainer"] [data-testid="stSelectbox"] [data-baseweb="select"]{min-height:44px}
[data-testid="stMainBlockContainer"] [data-testid="stDownloadButton"] button{min-height:42px}
</style>'''

def style(st): st.markdown(CSS,unsafe_allow_html=True)

def name(full,code):
    s=' / '.join(sorted(full.names.get(code,()),key=str.casefold)).strip()
    return s[:1].upper()+s[1:] if s else 'Unidentified protease'

def gene_aliases(names):
    result=[]
    for r in names:
        m=re.fullmatch(r'([A-Za-z0-9-]+) g\.p\. \(\{Homo sapiens\}\)',r.get('name',''))
        if m:result.append((r['code'],m.group(1).upper()))
    return result

def protease_entries(full,names=()):
    genes=defaultdict(set)
    aliases=defaultdict(set)
    for row in names:
        if row.get("code") and row.get("name"):
            aliases[row["code"]].add(unescape(row["name"]))
    for code,gene in gene_aliases(names):genes[code].add(gene)
    result=[]
    for code in {c for c,p,s in full.triples}:
        verified=_HOLOTYPES.get(code,{})
        # Verify the display name against the reference label, so mismatched
        # future annotations cannot silently receive a curated alias.
        if verified and verified['merops_name'].casefold() not in {n.casefold() for n in full.names.get(code,())}:verified={}
        gs=sorted(genes[code]|set(verified.get('genes',[])))
        acc=verified.get('accession','')
        title=name(full,code)
        secondary=', '.join([*gs,*([acc+' (human reference)'] if acc else []),code])
        result.append(dict(code=code,name=title,genes=gs,accession=acc,label=title+' ('+secondary+')',aliases=sorted(aliases[code],key=str.casefold)))
    return sorted(result,key=lambda r:(r['name'].casefold(),r['code']))

def search_entries(entries,query):
    query=query.casefold().strip()
    return sorted((r for r in entries if any(query in name.casefold() for name in [r['label'],*r.get('aliases',[])])),key=lambda r:(r['name'].casefold(),r['code']))

def protein_labels(full,substrates=()):
    desc=defaultdict(set)
    for s in substrates:
        text=s.get('uniprot_desc') or ''
        # Only same accession + sequence digest and a unique description.
        match=re.search(r'(?:RecName: Full=|^)([^;{}]+?)(?=\s+(?:EC=|AltName:|Short=|Flags:|Contains:|Includes:|RecName:)|$)',text)
        if match and s.get('sequence_sha256'):desc[(s.get('uniprot_acc'),s['sequence_sha256'])].add(match.group(1).strip())
    identities=defaultdict(set)
    accessions=defaultdict(set)
    for s in full.sites.values():
        pid=s['protein_id']; acc=s.get('uniprot_accession')
        if acc and s.get('sequence_sha256'):identities[pid].update(desc[(acc,s['sequence_sha256'])])
        if acc:accessions[pid].add(acc)
    result={}
    for pid,(raw,_) in full.proteins.items():
        raw=raw or pid; parts=raw.split('|')
        accession=parts[1] if len(parts)==3 and parts[0] in ('sp','tr') else raw
        entry=parts[2] if len(parts)==3 and parts[0] in ('sp','tr') else ''
        names=identities[pid]
        title=next(iter(names)) if len(names)==1 and len(accessions[pid])==1 else entry or accession
        suffix=(', '+pid[-8:]) if full.accession_counts[raw]>1 else ''
        result[pid]=', '.join(dict.fromkeys(x for x in (title,accession,entry) if x))+suffix
    return result
