"""Read the immutable Stage 4.1 annotation bundle; no source DB modifications."""
import hashlib
import io
import json
import os
import zipfile
from pathlib import Path
from stage41_1_merops import VERSION


def load_bundle(path, expected, db_hash, revision):
    p=Path(path)
    raw=p.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected: raise ValueError('Annotation ZIP hash mismatch')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        m=json.loads(z.read('manifest.json'))
        if m['stage']!=VERSION or m['annotation_status']!='completed_descriptive' or m['native_sha256']!=db_hash or m['scientific_revision']!=revision:
            raise ValueError('Annotation scope does not match the active native database')
        sites=json.loads(z.read('sites.json')); matches=json.loads(z.read('cleavage_candidates.json'))
        if len(sites)!=m['table_row_counts']['sites'] or len(matches)!=m['table_row_counts']['cleavage_candidates']:
            raise ValueError('Annotation bundle row count mismatch')
        ranking=json.loads(z.read('protease_summary.json')); search=json.loads(z.read('search_metadata.json'))
        if len(ranking)!=m['table_row_counts']['protease_summary'] or len(search)!=m['table_row_counts']['search_metadata']:
            raise ValueError('Annotation metadata row count mismatch')
    return m,sites,matches,ranking,search,raw


def render_known_sites(st, model, digest, revision):
    st.header('Known cleavage sites · MEROPS')
    st.warning('External recorded cleavages are not proof of protease activity in this study. No p-values or causal assignments.')
    path=os.environ.get('STG_MEROPS_ANNOTATION_ZIP'); expected=os.environ.get('STG_MEROPS_ANNOTATION_SHA')
    if not path or not expected:
        st.info('No verified annotation bundle configured. Generate the Stage 4.1.1 bundle first; other workspaces remain available.')
        return
    try: m,sites,matches,ranking,search,raw=load_bundle(path,expected,digest,revision)
    except (OSError,ValueError,KeyError,zipfile.BadZipFile) as exc:
        st.error(f'Annotation bundle unavailable: {exc}'); return
    summary=m['summary']
    st.caption('All recorded semi-N and semi-C sites; not the protocol-eligible motif subset. Both orientations may share physical sites.')
    cols=st.columns(4)
    for col,label,key in zip(cols,['Target sites','Exact database matches','Experimental exact sites','Experimental physiological sites'],['target_site_count','exact_sites','exact_experimental_sites','exact_experimental_physiological_sites']): col.metric(label,summary[key])
    st.dataframe([{'Orientation':k,**v} for k,v in summary['by_orientation'].items()],hide_index=True,use_container_width=True)
    with st.expander('Accession mapping diagnostics',expanded=not summary['exact_sites']):
        st.json(m['accession_diagnostics'])
    st.caption(f'MEROPS source: {m["merops_filename"]} · dump-internal release identity not verified.')
    st.dataframe([{'Mapping status':k,'Physical sites':v} for k,v in sorted(summary['site_mapping_status_counts'].items())],hide_index=True,use_container_width=True)
    with st.expander('Protease codes by exact mapped site support (not activity)'):
        st.dataframe(ranking,hide_index=True,use_container_width=True)
    with st.expander('Source provenance and limits'):
        st.json({k:v for k,v in m.items() if k!='summary'})
    a,b,c=st.columns(3)
    orientation=a.selectbox('Recorded class',['Both','semi_N','semi_C'],key='stg41_orientation')
    level=b.selectbox('Site status',['Exact database match','Experimental exact match','Experimental physiological exact match','Coordinate candidate unconfirmed','All target sites'],index=0 if summary['exact_sites'] else 4,key='stg411_level')
    protein=c.text_input('Filter accession (substring)',key='stg41_protein').strip().upper()
    countkey={'Exact database match':'exact_match_count','Experimental exact match':'exact_experimental_count','Experimental physiological exact match':'exact_experimental_physiological_count'}.get(level)
    selected=[r for r in sites if r['status']=='target_internal_bond' and (orientation=='Both' or r[orientation]) and protein in (r['accession'] or '').upper() and (r[countkey]>0 if countkey else r['mapping_status']=='coordinate_candidate_unconfirmed' if level=='Coordinate candidate unconfirmed' else True)]
    st.caption(f'{len(selected):,} physical sites match the filters.')
    st.dataframe([{'Accession':r['accession'],'Bond':r['bond0'],'Pair':r['cleavage_pair'],'Exact records':r['exact_match_count'],'Experimental records':r['exact_experimental_count'],'Status':r['mapping_status'],'Site ID':r['site_id']} for r in selected],hide_index=True,use_container_width=True)
    if selected:
        lookup={r['site_id']:r for r in selected}
        sid=st.selectbox('Inspect physical site',list(lookup),format_func=lambda x:f'{lookup[x]["accession"]} · {lookup[x]["bond0"]} · {x[:12]}',key='stg41_site')
        r=lookup[sid]
        st.code(f'{r["accession"]} · {r["bond0"]} · {r["cleavage_pair"]}',language=None)
        st.write('Full site ID:',sid)
        subset=[x for x in matches if x['site_id']==sid]
        if subset:
            st.caption('All coordinate candidates for this site, including theoretical and unconfirmed records.')
            st.dataframe([{k:x[k] for k in ('code','protease_real_names','protease_family','mapping_status','cleavage_evidence','cleavage_type','Ref','peptide_identification','peptidase_identification','external_taxonomy_id')} for x in subset],hide_index=True,use_container_width=True)
            with st.expander('Complete MEROPS source fields'): st.dataframe(subset,hide_index=True,use_container_width=True)
        else: st.info('No coordinate candidate in the selected MEROPS source.')
        with st.expander('Supplementary MEROPS metadata (same database, not independent evidence)'):
            sr=[x for x in search if x['site_id']==sid]
            st.dataframe(sr,hide_index=True,use_container_width=True)
        with st.expander('Native analytical events (first 25)'):
            st.dataframe(model.events_for_site(sid,limit=25,offset=0),hide_index=True,use_container_width=True)
            st.caption('For full peptide/PSM evidence, use Explore cleavage sites with the full site ID.')
    st.download_button('Download full annotation audit (all sites, not filtered)',raw,file_name='stg_stage41_1_known_sites.zip',mime='application/zip',key='stg41_export')
