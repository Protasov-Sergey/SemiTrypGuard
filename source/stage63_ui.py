"""One integrated Stage 6.3 UI, using the H3 reader and immutable exports."""
from pathlib import Path
import stage63_evidence as ev
import stage63_external_export as external
import stage63_visual as vis
import stage63_presentation as presentation
import visual_h as vh
from collections import defaultdict
from functools import lru_cache
from html import escape
import json

@lru_cache(maxsize=1)
def _chart():
    import streamlit.components.v1 as components
    return components.declare_component('stg63_figure',path=str(Path(__file__).parent/'stage63_component'))

def component(st,svg,key,scope,show=True):
    if not svg or getattr(st,'__name__',None)!='streamlit':return None
    if isinstance(svg,bytes):svg=svg.decode('utf-8')
    result=_chart()(svg=svg,scope=scope,show=show,filename=key,key='stg63_graph_'+key+'_'+scope,default=None)
    if not isinstance(result,dict) or result.get('scope')!=scope or not isinstance(result.get('selection'),list) or not result['selection']:return None
    # Consume transient events once; never persist as widget inputs.
    consumed='stg63_consumed_'+key
    event=result.get('event')
    if not isinstance(event,str) or not event:return None
    history=st.session_state.setdefault(consumed,{})
    if history.get(scope)==event:return None
    history[scope]=event
    return result.get('selection')

def figure(st,svg,key,rows,meta,extra=None):
    if not svg:return None
    meta=dict(meta,export_schema='stage63_rc1_3_1_figure_v2')
    scope=ev.signature(meta,rows,st.session_state.get('stg63_event_epoch',0))
    svg=svg.replace('</title>','</title><metadata>'+escape(json.dumps(meta,ensure_ascii=False))+'</metadata>',1)
    result=component(st,svg,key,scope)
    a,b=st.columns(2)
    a.download_button('SVG',svg.encode(),file_name=key+'.svg',mime='image/svg+xml',key=key+'_svg')
    b.download_button('Figure data (ZIP)',ev.packet(svg,rows,meta,extra),file_name=key+'_figure.zip',mime='application/zip',key=key+'_data')
    return result

def png(st,svg,key):
    if svg:
        if isinstance(svg,bytes):svg=svg.decode('utf-8')
        component(st,svg,key+'_png',ev.signature(svg),show=False)

def setup(st,digest,revision,expected,sites,matches):
    sig=ev.signature(digest,revision,expected)
    state=st.session_state
    if state.get('stg63_scope')!=sig:
        if 'stg63_scope' in state:
            for k in ('stg41_site','stg_g_protease_filter','g_event','stg63_pending_site','stg63_export_code','stg63_protease_query'):state.pop(k,None)
        for k in ('stg63_pair','stg63_focus','stg63_protein','stg63_drill_level','stg63_selected','stg63_consumed_matrix','stg63_consumed_network','stg63_consumed_landscape'):
            state.pop(k,None)
        data=ev.Evidence(sites,matches)
        state['stg63_evidence']=data
        state['stg63_scope']=sig
        state.pop('stg63_methods_context',None)
        state['stg63_event_epoch']=state.get('stg63_event_epoch',0)+1
    return state['stg63_evidence'],{'native_sha256':digest,'revision':revision,'annotation_sha256':expected,'scope':'target_internal_bond, non-decoy','ranking':'distinct sites descending, then native ID ascending'}

def coverage(st,data,summary,meta,reporting):
    counts=data.coverage();n=sum(counts);exact=sum(counts[1:]);exp=sum(counts[2:]);phys=counts[3]
    st.subheader('Annotation coverage')
    level = meta.get('evidence_filter', ev.LEVELS[0])
    numerator = (exact, exp, phys)[ev.LEVELS.index(level)]
    st.metric(level, f'{numerator:,} / {n:,}')
    st.write('Matched sites / all target physical sites')
    rows=[dict(category=k,sites=v,percent=100*v/n if n else None) for k,v in zip(ev.CLASSES,counts)]
    nested=[('Exact matches',exact,ev.COLORS[1]),('Experimental matches',exp,ev.COLORS[2]),('Physiological experimental',phys,ev.COLORS[3])]
    figure(st,vis.coverage_bars('Nested evidence coverage',nested), 'merops_coverage',
           [dict(category=k,sites=v,target_sites=n,percent=100*v/n if n else None) for k,v,_ in nested],dict(meta,plot_scope='comparison across all three levels',target_sites=n))
    with st.expander('Evidence distribution'):
        fig=vis.coverage_donut('Highest evidence per target site',list(zip(ev.CLASSES,counts,ev.COLORS)))
        if fig:figure(st,fig,'merops_evidence_donut',rows,dict(meta,plot_scope='highest evidence across all three levels',target_sites=n))
        else:st.info('No target sites; coverage percentages N/A.')
    cr = [(reporting.LABELS[orientation],
           sum(bool(s[orientation]) and data.site_levels.get(sid, 0) > 0
               for sid, s in data.sites.items()),
           sum(bool(s[orientation]) for s in data.sites.values()))
          for orientation in ('semi_N', 'semi_C')]
    with st.expander('Cleavage orientation'):
        figure(st,vis.coverage_bars('Exact matches by orientation',[(k,100*e/t,'#65516F' if k==reporting.LABELS['semi_N'] else '#A37346') for k,e,t in cr if t],'Percent of target sites in orientation'),'merops_orientation',
               [dict(orientation=k,exact_sites=e,target_sites=t,percent=100*e/t if t else None) for k,e,t in cr],dict(meta,plot_scope='exact matches only by recorded orientation'))


def label_protein(full,pid):
    acc=full.proteins[pid][0] or pid
    parts=acc.split('|')
    if len(parts)==3 and parts[0] in ('sp','tr'):
        return parts[1]+', '+parts[2]+', '+pid[-8:]
    return acc+', '+pid[-8:]

ALL_CODES='All associations'
ALL_PROTEINS='All protein IDs'

def protease_picker(st,state,entries,scope):
    """A search box plus ordered radio results in a compact popover.
    Radio has no built-in fuzzy ranking; typing a query cannot change the active code.
    """
    logical='stg_g_protease_filter'
    qkey='stg63_protease_query'
    labels={ALL_CODES:'All proteases',**{r['code']:r['label'] for r in entries}}
    current=state.get(logical,ALL_CODES)
    if current not in labels:current=ALL_CODES
    state[logical]=current
    if state.pop('stg63_clear_protease_search',False):state.pop(qkey,None)
    pop=st.popover('Protease: '+labels[current],use_container_width=True)
    query=pop.text_input('Search name, gene or identifier',key=qkey,placeholder='e.g. AEP, caspase, Q99538')
    matches=presentation.search_entries(entries,query)
    options=[ALL_CODES]+[r['code'] for r in matches]
    if not matches and query.strip():pop.info('No matching protease. Clear the search or choose All proteases.')
    key='stg63_protease_results_'+ev.signature(scope,options)
    wanted=current if current in options else None
    if state.get(key)!=wanted or key not in state:state[key]=wanted
    def commit():
        selected=state.get(key)
        if selected in options:state[logical]=selected
    value=pop.container(height=280).radio('Protease',options,index=None,key=key,
        label_visibility='collapsed',format_func=labels.__getitem__,on_change=commit)
    if value in options:state[logical]=value
    return state[logical]

def objects(st,full,reporting,meta,*,protein_query='',names=(),substrates=(),network=False):
    state=st.session_state
    scope=meta['annotation_sha256']
    entries=presentation.protease_entries(full,names)
    labels={r['code']:r['label'] for r in entries}
    codes=[ALL_CODES]+[r['code'] for r in entries]
    if 'stg_g_protease_filter' not in state and state.get('stg63_export_code') in codes:
        state['stg_g_protease_filter']=state['stg63_export_code']
    left,right=st.columns(2)
    code=protease_picker(left,state,entries,scope)
    if network:
        mode=right.radio('Network mode',['Overview','Focused'],horizontal=True,key='stg63_mode')
        state['stg63_mode_value']=mode
        if 'stg63_focus_pending' in state:state['stg63_focus_kind']=state.pop('stg63_focus_pending')
        if mode=='Focused':
            state['stg63_focus_value']=right.radio('Focus by',['MEROPS code','Protein'],horizontal=True,key='stg63_focus_kind',format_func=lambda x:'Protease' if x=='MEROPS code' else x)
    protein_labels=presentation.protein_labels(full,substrates)
    pids=[ALL_PROTEINS]+sorted((p for p in full.proteins if protein_query in (full.proteins[p][0] or '').upper() or p==state.get('stg63_protein')),key=lambda p:(protein_labels[p].casefold(),p))
    pid=reporting.scoped_select(st,'Protein',pids,container=None if network else right,key='stg63_protein',scope=(scope,protein_query),
        format_func=lambda p:'All proteins' if p==ALL_PROTEINS else protein_labels[p])
    return code,pid

def export_panel(st,data,full,level,code,candidates,meta,substrates):
    # The previously accepted serializer and provenance are untouched.
    try: result=external.build_export(data,level,code,candidates,meta,substrates)
    except ValueError as exc:
        st.error('Export unavailable: '+str(exc));return None
    m=result['metadata'];n=m['unique_associations'];valid=m['unique_exported_accessions']
    if not code:st.info('Select a protease to download its substrates.')
    else:
        st.subheader(presentation.name(full,code)+' ('+code+')')
        st.write('Full filtered set, including nodes not shown')
        a,b=st.columns(2)
        a.metric('Substrate proteins',f"{m['distinct_native_proteins']:,}")
        b.metric('Cleavage associations',f"{n:,}")
        if not n:st.info(f"No associations for {code} at {level} with substrate organism: {meta.get('substrate_organism','All organisms')}.")
        if m['excluded_native_proteins']:st.warning(f"{m['excluded_native_proteins']:,} native protein IDs excluded from TXT; retained in TSV.")
        if valid!=m['distinct_native_proteins'] and n:st.write(f'{valid:,} unique UniProt accessions in TXT.')
    a,b,c,d=st.columns(4)
    a.download_button('Protein IDs (TXT)',result['txt'],file_name=result['base']+'.txt',mime='text/plain',disabled=not valid,key='stg63_string_txt')
    b.download_button('Associations (TSV)',result['tsv'],file_name=result['base']+'.tsv',mime='text/tab-separated-values',disabled=not n,key='stg63_string_tsv')
    c.download_button('Provenance (JSON)',result['provenance'],file_name=result['base']+'_provenance.json',mime='application/json',disabled=not n,key='stg63_string_provenance')
    d.link_button('Open STRING',external.STRING_URL)
    return result

def selected_edges(edges,code,pid):
    return {k:v for k,v in edges.items() if (code==ALL_CODES or k[0]==code) and (pid==ALL_PROTEINS or k[1]==pid)}

def graph_selection(state,result,displayed):
    if not result:return False
    if result[0]=='edge' and len(result)==3 and tuple(result[1:]) in displayed:
        state['stg_g_protease_filter'],state['stg63_protein']=result[1:]
        state['stg63_focus_pending']='MEROPS code'
    elif len(result)==2 and result[0]=='code' and any(c==result[1] for c,p in displayed):
        state['stg_g_protease_filter']=result[1];state['stg63_protein']=ALL_PROTEINS
        state['stg63_focus_pending']='MEROPS code'
    elif len(result)==2 and result[0]=='protein' and any(p==result[1] for c,p in displayed):
        state['stg63_protein']=result[1];state['stg_g_protease_filter']=ALL_CODES
        state['stg63_focus_pending']='Protein'
    else:return False
    state['stg63_clear_protease_search']=True
    state['stg63_event_epoch']=state.get('stg63_event_epoch',0)+1
    return True

def associations(st,data,meta,reporting,candidates=None,substrates=(),export_meta=None, *, level=None, export_codes=None,view='Matrix',full=None,names=()):
    state=st.session_state
    full=full or data
    if level is None:level=st.radio('Evidence level',list(ev.LEVELS),horizontal=True,key='stg_g_protease_level')
    edges=data.edges(level);total=data.totals(edges)
    scope=(meta['annotation_sha256'],meta.get('substrate_organism'),level,view)
    # Epoch prevents a stale frontend graph event from being replayed when returning to an old scope.
    if state.get('stg63_drill_level')!=scope:
        state['stg63_drill_level']=scope
        state['stg63_event_epoch']=state.get('stg63_event_epoch',0)+1
    code,pid=objects(st,full,reporting,meta,names=names,substrates=substrates,network=view=='Network')
    chosen=selected_edges(edges,code,pid)
    if state.get('stg63_object_scope')!=(code,pid):
        state['stg63_object_scope']=(code,pid)
        state['stg63_event_epoch']=state.get('stg63_event_epoch',0)+1
    meta=dict(meta,evidence_filter=level,selected_merops_code=None if code==ALL_CODES else code,
              selected_protein=None if pid==ALL_PROTEINS else pid,object_selection_is_not_global_filter=True)
    state['stg63_methods_context']=dict(meta,view=view)
    exported=None
    if candidates is not None:
        exported=export_panel(st,data,full,level,None if code==ALL_CODES else code,candidates,dict(export_meta or meta,selected_protein=None,object_selection_is_not_global_filter=True),substrates)
    st.write(f"Analytical context: {total['distinct_sites']:,} sites, {total['codes']} proteases, {total['proteins']} proteins, {total['edges']:,} edges")
    explained_empty=code!=ALL_CODES and exported is not None and not exported['metadata']['unique_associations']
    if (code!=ALL_CODES or pid!=ALL_PROTEINS) and not chosen and not explained_empty:
        st.info('No eligible associations for the selected objects in this context. Change the filters or select another object.')
    cs,ps=data.ranks(edges)
    result=None; displayed={}
    if view=='Matrix':
        sizes={'Compact (5 × 10)':(5,10),'Standard (10 × 15)':(10,15),'Extended (20 × 30)':(20,30)}
        if state.get('stg63_matrix_size') not in sizes:
            state['stg63_matrix_size']='Standard (10 × 15)'
        size=st.radio('Matrix size',list(sizes),horizontal=True,key='stg63_matrix_size')
        mc,mp,rows=data.matrix(level,*sizes[size]);displayed={k:v for k,v in edges.items() if k[0] in mc and k[1] in mp}
        st.subheader('Protease–substrate association matrix')
        st.write(f"Showing {len(mc)} × {len(mp)}, {data.totals(displayed)['distinct_sites']} sites. Select a nonzero cell.")
        result=figure(st,vis.matrix_svg(data,mc,mp,rows),'matrix',rows,dict(meta,display='matrix',size=size,display_only_limits=sizes[size],total=total,displayed=data.totals(displayed),codes=mc,proteins=mp),
            {'edges.json':data.edge_rows(displayed),'labels.json':{'codes':{c:full.code_label(c) for c in mc},'proteins':{p:full.protein_label(p) for p in mp}}})
    else:
        mode=state.get('stg63_mode_value','Overview')
        focus=None
        if mode=='Focused':
            kind=state.get('stg63_focus_value','MEROPS code')
            if kind=='MEROPS code' and code!=ALL_CODES:focus=('code',code)
            elif kind=='Protein' and pid!=ALL_PROTEINS:focus=('protein',pid)
            else:st.info('Select a protease or protein for focused display.')
        displayed=data.network(level,mode,focus);dt=data.totals(displayed)
        st.subheader('Documented association network')
        st.write(f"Showing {dt['codes']} proteases, {dt['proteins']} proteins, {dt['edges']} edges, {dt['distinct_sites']} sites")
        result=figure(st,vis.network_svg(data,displayed,mode),'network',data.edge_rows(displayed),
            dict(meta,display=mode,focus=focus,total=total,displayed=dt,display_only_limits=12 if mode=='Focused' else [20,40]),
            {'labels.json':{'codes':{c:full.code_label(c) for c,p in displayed},'proteins':{p:full.protein_label(p) for c,p in displayed}}})
    if graph_selection(state,result,displayed):st.rerun()
    if not edges and not explained_empty and code==ALL_CODES and pid==ALL_PROTEINS:st.info('No included associations for this evidence filter.')
    st.write(f"{data.totals(chosen)['distinct_sites']} distinct physical sites in selected association subset.")
    def go():
        state['stg_g_biology_view']='Site explorer'
        state['stg63_site_scope']='Sites with selected evidence'
        state['stg41_orientation']='Both';state['stg41_protein']=''
    st.button('Explore associated sites',on_click=go,key='g_assoc_open',disabled=not chosen or (code==ALL_CODES and pid==ALL_PROTEINS))
    with st.expander('All filtered associations and ranking'):
        st.download_button('Download full filtered edges (ZIP)',ev.packet(None,data.edge_rows(edges),dict(meta,total=total,export_scope='full analytical scope; selected objects are not restrictions',export_schema='stage63_rc1_3_1_figure_v2')),file_name='all_filtered_associations.zip',key='stg63_all_edges')
        counts=defaultdict(set)
        for (c,p),ss in edges.items():counts[c].update(ss)
        figure(st,vis.coverage_bars('Leading protease associations',[(presentation.name(full,c),len(counts[c]),'#65516F') for c in cs[:10]]),'merops_proteases',
            [dict(code=c,distinct_sites=len(counts[c])) for c in cs[:10]],dict(meta,plot_scope='top 10 codes in full filtered set',display_only_limits=10))
        st.dataframe([{'MEROPS entity':full.code_label(c),'Distinct sites':len(counts[c])} for c in cs],hide_index=True,width='stretch')
    st.write('Documented cleavage associations, not measured protease activity.')
