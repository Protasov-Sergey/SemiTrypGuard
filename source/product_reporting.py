"""Read-only presentation helpers for Stage 6.2G. No inference or data mutation."""
from collections import Counter, defaultdict
from contextlib import closing
from html import escape
import json, math, textwrap, zipfile, hashlib, io
import science_visual as sv
import visual_h as vh
import responsive_visual as rv
import stage63_ui as stage63
import stage63_context as biology_context
import stage63_evidence as biology_evidence

LABELS={'n_observed_complete_sites':'Complete observed windows','n_eligible_observed_sites':'Eligible observed sites','n_observed_excluded_by_protocol':'Excluded observed sites','n_reference_bonds':'Reference bonds','n_effective_matched_opportunities':'Matched reference opportunities','inspected_motif':'Inspected motif','semi_N':'Semi-tryptic N','semi_C':'Semi-tryptic C','fully_tryptic_control':'Fully tryptic control','native_terminus_control':'Native terminus control','event_class':'Recorded orientation','protein_query':'Protein selection','peptide_fragment':'Peptide contains','bond0':'Cleavage bond','hide_decoys':'Exclude explicit decoys','motif':'Motif','query':'Motif','min_length':'Minimum length (aa)','max_length':'Maximum length (aa)','max_missed_cleavages':'Maximum missed cleavages','allow_preproline':'Cleavage before proline','require_nontryptic_boundary':'Require nontryptic boundary','match_tryptic_proximity':'Match tryptic proximity','allow_initiator_m_clip':'Initiator methionine clipping','clip_nterm_m':'Initiator methionine clipping','sensitivity':'Sensitivity scenarios','cut':'Cleavage residues','nocut':'Blocked following residues','min_ntt':'Minimum enzymatic termini','decoy_prefix':'Decoy prefix'}

def display(x):
    if x is None:return 'Not selected'
    if isinstance(x,bool):return 'Enabled' if x else 'Disabled'
    if isinstance(x,str):return LABELS.get(x,x or 'None')
    if isinstance(x,(tuple,list)):return ', '.join(display(y) for y in x)
    return str(x)

def rows(values):
    return [{'Parameter':LABELS.get(k,k.replace('_',' ').capitalize()),'Setting':display(v)} for k,v in values.items() if not isinstance(v,dict)]

def table(st,values):st.dataframe(rows(values),hide_index=True,width='stretch')

def methods(st, context, cfg=None):
    import ux_design as design
    st.header('Methods')
    st.subheader('Search protocol and mapping policy')
    st.write('Source search: '+design.FORMAT_LABELS.get(context.format,context.format))
    if cfg:
        table(st,cfg.get('digestion',{}));st.write('Reported primary coordinates with exact sequence verification. Alternative occurrences are retained as diagnostics.')
        st.subheader('Default sequence reference settings');table(st,cfg.get('reference_defaults',{}))
    else:
        st.write('IdentiPy–Scavager native contract: source confidence and recorded mapping provenance are preserved. Search settings not explicitly supplied by the contract are not inferred.')
    st.subheader('Committed selections')
    for key,label in [('stage34_filters','Cleavage sites'),('stage35_filters','Sequence profile')]:
        if key in st.session_state:st.write('**'+label+'**');table(st,st.session_state[key])
    for key,label in [('stage37_request','Last requested protocol comparison'),('stage38_reference_signature','Last requested motif landscape')]:
        record=st.session_state.get(key)
        if record:
            st.write('**'+label+'**');table(st,dict(zip(('min_length','max_length','max_missed_cleavages','allow_preproline','require_nontryptic_boundary','match_tryptic_proximity'),record[-1])))
            st.write('These are the last submitted settings, not a guarantee of a current computed result.')
            filters=record[0] if key=='stage37_request' else record[:3]
            table(st,dict(zip(('event_class','protein_query','motif','hide_decoys') if key=='stage37_request' else ('event_class','protein_query','hide_decoys'),filters)))
    if st.session_state.get('stage38_committed_query') is not None:st.write('Last inspected motif: '+display(st.session_state['stage38_committed_query']))
    rec=st.session_state.get('stage39_result')
    if rec:
        st.write('**Last completed sensitivity analysis**');table(st,{'protein_query':rec[1]['protein_query'],'hide_decoys':rec[1]['hide_decoys'],'query':rec[1]['query'],'sensitivity':rec[1]['sensitivity'],**rec[1]['settings']})
    completed=st.session_state.get('ux_completed_methods',{})
    if completed:
        st.subheader('Last completed comparisons')
        for name,value in completed.items():
            st.write('**'+name+'**');table(st,{**value['filters'],**value['settings'],**value['denominators']})
    biology=st.session_state.get('stg63_methods_context')
    if biology and biology.get('native_sha256')==getattr(context,'digest',None) and biology.get('revision')==getattr(context,'revision',None) and biology.get('annotation_sha256')==getattr(context,'annotation_digest',None):
        st.subheader('Biological Evidence: last active context');table(st,biology)
    else:biology=None
    st.subheader('Biological Evidence methods')
    for title,body in stage63.presentation.METHODS:
        st.markdown('**'+title+'**');st.write(body)
    st.subheader('Analysis methods')
    for section,(title,body) in design.HELP.items():
        if section=='Provenance & QC':continue
        st.markdown('**'+design.LABELS[section]+': '+title+'**');st.write(body)
        for note in st.session_state.get('ux_method_notes',{}).get(section,[]):st.write(note)
    for note in st.session_state.get('ux_limit_notes',[]):st.write(note)
    st.latex(r'O/E = N_{observed}/E_{reference}')
    st.write('Identification evidence alone does not establish endogenous proteolysis or protease activity. Undefined ratios are not zero. Database absence is not evidence of novelty.')
    lines=['SemiTrypGuard Methods report',context.name,'Source format: '+design.FORMAT_LABELS.get(context.format,context.format),'']
    def add(title,data):
        lines.extend([title,*[f"{r['Parameter']}: {r['Setting']}" for r in rows(data)],''])
    if cfg:
        add('Search protocol',cfg.get('digestion',{}));add('Default reference settings',cfg.get('reference_defaults',{}));lines.append('Reported primary coordinates; exact sequence verification.')
    else:lines.append('IdentiPy–Scavager native contract; source confidence and mapping provenance retained.')
    for key,label in [('stage34_filters','Cleavage sites selection'),('stage35_filters','Sequence profile selection')]:
        if key in st.session_state:add(label,st.session_state[key])
    for name,value in completed.items():add('Last completed: '+name,{**value['filters'],**value['settings'],**value['denominators']})
    if rec:add('Last completed sensitivity analysis',{'query':rec[1]['query'],'protein_query':rec[1]['protein_query'],'hide_decoys':rec[1]['hide_decoys'],'sensitivity':rec[1]['sensitivity'],**rec[1]['settings']})
    if biology:add('Biological Evidence: last active context',biology)
    lines.extend(title+': '+body for title,body in stage63.presentation.METHODS)
    lines.extend(title+': '+body for section,(title,body) in design.HELP.items() if section!='Provenance & QC')
    for section,notes in st.session_state.get('ux_method_notes',{}).items():lines.extend(notes)
    lines.extend(st.session_state.get('ux_limit_notes',[]));lines.append('O/E = observed matching sites / exact expected weight; undefined ratios are not zero.')
    st.download_button('Download methods report (TXT)','\n'.join(lines).encode('utf-8'),file_name='semitrypguard_methods.txt',mime='text/plain',key='g_methods_export')

def orientation_counts(model):
    with model.atlas.connect() as con, closing(con.cursor()) as cur:
        r=cur.execute("""SELECT COUNT(*) AS union_sites,COALESCE(SUM(n),0) AS semi_N,COALESCE(SUM(c),0) AS semi_C,COALESCE(SUM(n*c),0) AS shared FROM (SELECT site_id,MAX(end_class='semi_N') AS n,MAX(end_class='semi_C') AS c FROM event WHERE end_class IN ('semi_N','semi_C') GROUP BY site_id)""").fetchone()
    return dict(r)

def bars(title,entries,unit='Distinct physical sites'):
    # Compact human-readable names, full names/values retained in SVG titles.
    if not entries:return None
    if any(not isinstance(v,(int,float)) or not math.isfinite(v) or v<0 for _,v,_ in entries):raise ValueError('Invalid plotted value')
    high=max(1,max(v for _,v,_ in entries));w=860;h=74+43*len(entries)
    p=sv.start(w,h,title);p.append(sv.text(16,25,title,19,weight=700));p.append(sv.text(16,45,unit,13))
    for i,(label,v,color) in enumerate(entries):
        y=57+i*43;label=str(label); short=textwrap.shorten(label,width=41,placeholder='…')
        p.append(f'<g><title>{escape(label)}: {v}</title>');p.append(sv.text(16,y+19,short,13))
        p.append(f'<rect x="350" y="{y}" width="405" height="25" rx="3" fill="#EDE8F0"/><rect x="350" y="{y}" width="{405*v/high:.8f}" height="25" rx="3" fill="{color}"/>')
        p.append(sv.text(770,y+19,f'{v:,}' if isinstance(v,int) else f'{v:.3f}',14));p.append('</g>')
    return sv.finish(p)

def plot(st,svg,key,label):
    if svg:
        rv.plot(st,svg,key);st.download_button(label,svg.encode('utf-8'),file_name=key+'.svg',mime='image/svg+xml',key=key+'_download')


def overview(st,model,context,counts,event_rows,old_chart,annotation_loader):
    st.header('Study summary');scope=orientation_counts(model);ann=None
    if context.annotation and context.annotation_digest:
        try:ann=annotation_loader(context.annotation,context.annotation_digest,context.digest,context.revision)[0]['summary']
        except (ValueError,OSError,KeyError,zipfile.BadZipFile):st.warning('MEROPS annotation unavailable. Open Biological evidence for details.')
    a,b,c,d=st.columns(4);a.metric('Peptide-spectrum matches',f"{counts['psm']:,}");b.metric('Recorded semi-tryptic sites',f"{scope['union_sites']:,}");c.metric('MEROPS exact sites',f"{ann['exact_sites']:,}" if ann else 'Not annotated');d.metric('Physiological experimental',f"{ann['exact_experimental_physiological_sites']:,}" if ann else 'Not annotated')
    st.subheader('Cleavage landscape')
    plot(st,bars('Recorded semi-tryptic site support',[('N-terminal only',scope['semi_N']-scope['shared'],'#65516F'),('C-terminal only',scope['semi_C']-scope['shared'],'#A37346'),('Both orientations',scope['shared'],'#908293')]),'overview_orientation','Download orientation summary (SVG)')
    plot(st,vh.donut('Orientation overlap',[('N only',scope['semi_N']-scope['shared'],sv.PLUM),('C only',scope['semi_C']-scope['shared'],sv.BRONZE),('Both',scope['shared'],'#908293')]),'orientation_donut','Download orientation distribution (SVG)')
    plot(st,vh.venn(scope['semi_N'],scope['semi_C'],scope['shared']),'orientation_venn','Download orientation overlap (SVG)')
    st.write(f"{scope['union_sites']:,} distinct recorded sites across both orientations. MEROPS totals refer to the annotated target-site population.")
    with st.expander('All recorded classes'):
        old_chart(st,event_rows)

def coverage_rows(summary):
    return [(LABELS[k],v['exact_sites'],v['target_sites']) for k,v in summary['by_orientation'].items() if k in ('semi_N','semi_C')]

def protease_rows(ranking,field):
    if field not in ('exact_sites','experimental_sites','experimental_physiological_sites'):raise ValueError('Unknown evidence level')
    return sorted([r for r in ranking if r.get(field,0)>0],key=lambda r:(-r[field],r['code']))

def motif_chart(st,exploration):
    plot(st,bars('Observed and expected motif support',[('Observed sites',exploration['n_query_observed_sites'],'#65516F'),('Expected weight',exploration['expected_query_sites_exact'],'#A37346')], 'Physical sites / expected weight'),'motif_support','Download motif support (SVG)')

def diagnostics(st,context,loader):
    if not context.annotation:return
    st.subheader('MEROPS reference and mapping diagnostics')
    try:m,sites,matches,ranking,search,raw=loader(context.annotation,context.annotation_digest,context.digest,context.revision)
    except (ValueError,OSError,KeyError,zipfile.BadZipFile) as exc:st.error(str(exc));return
    st.json(m['accession_diagnostics'],expanded=False);st.json({k:v for k,v in m.items() if k!='summary'},expanded=False)
    st.dataframe([{'Mapping status':k,'Physical sites':v} for k,v in sorted(m['summary']['site_mapping_status_counts'].items())],hide_index=True)
    st.write('Complete source fields and candidate metadata are retained in the annotation archive.')
    st.download_button('Download raw annotation archive (all sites, not filtered)',raw,file_name='stg_stage41_2_known_sites.zip',mime='application/zip',key='diag_merops_export')

def scoped_select(st, label, options, *, key, format_func=str, scope=None, container=None):
    """Keep a valid logical selection; bind the widget to its current option set.
    
    The logical key is deliberately not a Streamlit widget key. Frontend values
    from a previous filter cannot be applied to a different option universe.
    """
    widget_host=st if container is None else container
    options=list(options)
    if not options:
        st.session_state.pop(key,None)
        return None
    state=st.session_state
    previous=state.get(key,options[0])
    if previous not in options:
        previous=options[0]
    fingerprint=hashlib.sha256(json.dumps([scope,options],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    widget_key=key+'__options_'+fingerprint
    # Option-specific widgets are not retained across navigation. The logical
    # value is retained separately, including when a navigation callback sets it.
    if widget_key not in state or state[widget_key]!=previous:
        state[widget_key]=previous
    labels={v:str(format_func(v)) for v in options}
    counts=Counter(labels.values()); seen=Counter()
    for v,l in labels.items():
        seen[l]+=1
        if counts[l]>1:labels[v]=f'{l} (record {seen[l]})'
    def commit():
        value=state.get(widget_key)
        if value in labels:state[key]=value
    value=widget_host.selectbox(label,options,index=None,key=widget_key,
                       format_func=lambda v:labels.get(v,'Unavailable selection'),
                       on_change=commit)
    if value not in labels:
        # Never dereference a stale frontend value or display a different site
        # under an incorrect widget selection.
        state.pop(key,None)
        st.warning('The selection changed. Please select a current record.')
        st.stop()
    state[key]=value
    return value

def render_biology(st,model,digest,revision,path,expected,loader):
    stage63.presentation.style(st)
    st.header('Biological Evidence')
    if not path or not expected:
        st.info('No MEROPS annotation yet.');st.write('Connect a MEROPS reference in My studies to explore known cleavage sites.');return
    try:m,sites,matches,ranking,search,raw=loader(path,expected,digest,revision)
    except (ValueError,OSError,KeyError,zipfile.BadZipFile) as exc:st.error('Annotation unavailable. See Verification & provenance.');return
    summary=m['summary']
    try:data,meta=stage63.setup(st,digest,revision,expected,sites,matches)
    except ValueError as exc:st.error('Inconsistent annotation: '+str(exc));return
    exclusive=data.coverage()
    if (sum(exclusive),sum(exclusive[1:]),sum(exclusive[2:]),exclusive[3])!=tuple(summary[k] for k in ('target_site_count','exact_sites','exact_experimental_sites','exact_experimental_physiological_sites')):
        st.error('Coverage totals disagree with native annotation summary.');return
    state=st.session_state
    def reset():
        for key in ('stg63_substrate_organism','stg_g_protease_level','stg_g_protease_filter','stg63_export_code','stg63_protein','stg41_site','stg41_protein','stg41_orientation','stg63_site_scope','g_event','stg63_focus_kind','stg63_focus_pending','stg63_protease_query'):
            state.pop(key,None)
        for key in list(state):
            if key.startswith(('g_peptide_page_','g_event_page_','stg63_consumed_')):
                state.pop(key,None)
        state['stg63_event_epoch']=state.get('stg63_event_epoch',0)+1
    a,b,c=st.columns(3)
    organism = a.selectbox('Substrate organism', biology_context.ORGANISMS, key='stg63_substrate_organism')
    level = b.selectbox('Evidence level', biology_evidence.LEVELS, key='stg_g_protease_level')
    c.button('Reset analytical context',on_click=reset,key='stg63_reset')
    full = data
    original_matches = matches
    data, matches = biology_context.project(full, original_matches, organism)
    meta.update(substrate_organism=organism,evidence_filter=level,
                taxonomy_role='MEROPS substrate reference',taxonomy_source='MEROPS substrate reference',
                study_identifier=state.get('stg63_study_identifier') or state.get('unified_study') or digest,
                study_name=state.get('stg63_study_name'),merops_sha256=m.get('merops_sha256'))
    if state.get('stg_g_biology_view')=='Protease associations':state['stg_g_biology_view']='Matrix'
    view=st.radio('Biological view',['Coverage','Matrix','Network','Site explorer'],horizontal=True,key='stg_g_biology_view')
    epoch_scope=(digest,revision,expected,organism,level,view)
    if state.get('stg63_view_epoch_scope')!=epoch_scope:
        state['stg63_view_epoch_scope']=epoch_scope
        state['stg63_event_epoch']=state.get('stg63_event_epoch',0)+1
    state['stg63_methods_context']=dict(meta,view=view,selected_merops_code=state.get('stg_g_protease_filter'),selected_protein=state.get('stg63_protein'),object_selection_is_not_global_filter=True)
    substrates=[];names=[]
    if view!='Coverage' and zipfile.is_zipfile(io.BytesIO(raw)):
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            substrates=json.loads(archive.read('external_substrates.json')) if 'external_substrates.json' in archive.namelist() else []
            names=json.loads(archive.read('protease_names.json')) if 'protease_names.json' in archive.namelist() else []
    if view=='Coverage':
        stage63.coverage(st,data,summary,meta,__import__(__name__))
    elif view in ('Matrix','Network'):
        stage63.associations(st,data,meta,__import__(__name__),matches,substrates,meta,
                             level=level,view=view,full=full,names=names)
    else:
        a,b=st.columns(2)
        orientation=a.selectbox('Recorded class',['Both','semi_N','semi_C'],key='stg41_orientation',format_func=display)
        site_scope=b.selectbox('Site scope',['Sites with selected evidence','Coordinate candidate unconfirmed','All target sites'],key='stg63_site_scope')
        with st.expander('Advanced: multiple accession matches'):
            protein=st.text_input('Accession substring (all matching proteins)',key='stg41_protein').strip().upper()
        all_associations=stage63.ALL_CODES
        all_proteins=stage63.ALL_PROTEINS
        association,pid=stage63.objects(st,full,__import__(__name__),meta,protein_query=protein,names=names,substrates=substrates)
        if site_scope!='Sites with selected evidence':
            st.info('Native site membership is not taxonomy-filtered; MEROPS evidence follows the active context.')
        meta_local=dict(meta,selected_merops_code=None if association==all_associations else association,selected_protein=None if pid==all_proteins else pid,orientation=orientation,site_scope=site_scope,accession_query=protein,association=association)
        state['stg63_methods_context']=dict(meta_local,view=view)
        minimum = biology_evidence.LEVELS.index(level) + 1
        included_by_site = defaultdict(list)
        for record in matches:
            if association != all_associations and record['code'] != association:
                continue
            if biology_context.record_level(record) >= minimum:
                included_by_site[record['site_id']].append(record)
        selected = []
        for r in data.sites.values():
            if orientation != 'Both' and not r[orientation]:
                continue
            if protein not in (r['accession'] or '').upper():
                continue
            active = included_by_site[r['site_id']]
            if site_scope == 'Sites with selected evidence' and not active:
                continue
            if site_scope == 'Coordinate candidate unconfirmed' and (
                    association != all_associations or r['mapping_status'] != 'coordinate_candidate_unconfirmed'):
                continue
            if site_scope == 'All target sites' and association != all_associations and not active:
                continue
            selected.append(r)
        if site_scope == 'Coordinate candidate unconfirmed' and association != all_associations:
            st.info('Choose All proteases to browse unconfirmed coordinate candidates.')
        if pid!=all_proteins:selected=[r for r in selected if r['protein_id']==pid]
        st.metric('Matching physical sites',f'{len(selected):,}')
        st.dataframe([{'Accession':r['uniprot_accession'] or r['accession'],'Bond':r['bond0'],'Pair':r['cleavage_pair'],'Included exact records':len(included_by_site[r['site_id']]),'Experimental records':sum(biology_context.record_level(x)>=2 for x in included_by_site[r['site_id']])} for r in selected],hide_index=True,width='stretch')
        sid=None
        if selected:
            lookup={r['site_id']:r for r in selected};labels={k:f"{r['uniprot_accession'] or r['accession']}, bond {r['bond0']} ({r['cleavage_pair']})" for k,r in lookup.items()}
            labels['']='Choose a physical site'
            # Avoid silently replacing a selected site when it becomes incompatible.
            sid=scoped_select(st,'Inspect physical site',['']+list(lookup),format_func=labels.__getitem__,key='stg41_site',scope=(revision,expected,organism,orientation,level,site_scope,protein,association,pid))
            if not sid:st.info('Select a physical site to inspect its evidence.')
        else:
            state.pop('stg41_site',None)
            st.info('No physical sites match these filters.')
        local_epoch=(organism,level,orientation,site_scope,protein,association,pid,sid)
        if state.get('stg63_local_scope')!=local_epoch:
            state['stg63_local_scope']=local_epoch
            state['stg63_event_epoch']=state.get('stg63_event_epoch',0)+1
        if sid:
            r=lookup[sid]
            st.subheader(f'{r["uniprot_accession"] or r["accession"]}, bond {r["bond0"]}');st.write(f'Cleavage pair: {r["cleavage_pair"]}')
            ctx=model.site_context(sid,flank=8);stats=model.site_stats(sid)
            meta_site=dict(meta_local,site_id=sid,protein_id=r['protein_id'],selected_protein=r['protein_id'],selected_merops_code=None if association==all_associations else association,display_only_limits={'native_bonds':1000,'peptide_records_per_page':50,'recorded_events_per_page':25})
            state['stg63_methods_context']=dict(meta_site,view=view)
            if ctx and ctx['context_status']=='sequence_located':
                from stage63_visual import landscape_svg
                protein_sites=[x for x in selected if x['protein_id']==r['protein_id'] and x['reference_source_id']==r['reference_source_id']]
                # Local association and evidence projection is from eligible original records, not global site maxima.
                site_levels={x['site_id']:max((biology_context.record_level(y) for y in included_by_site[x['site_id']]),default=0) for x in protein_sites}
                local_triples={(y['code'],y['protein_id'],x['site_id']) for x in protein_sites for y in included_by_site[x['site_id']]}
                track=model.protein_track(sid,limit=1000)
                if track['truncated']:st.info('Showing 1,000 additional native bonds; annotated sites are complete.')
                choice=stage63.figure(st,landscape_svg(data,protein_sites,ctx,sid,track['sites'],site_levels=site_levels,triples=local_triples),'landscape',
                    [dict(site_id=x['site_id'],bond0=x['bond0'],cleavage_pair=x['cleavage_pair'],semi_N=x['semi_N'],semi_C=x['semi_C'],highest_evidence=site_levels[x['site_id']],merops_codes=sorted({c for c,p,k in local_triples if k==x['site_id']})) for x in protein_sites],dict(meta_site,native_track_scope='raw native bonds, not taxonomy-filtered'),{'native_track.json':track})
                if choice and len(choice)==2 and choice[0]=='site':
                    if choice[1] in lookup:
                        state['stg41_site']=choice[1];st.rerun()
                stage63.figure(st,stage63.vis.sequence_context_svg(ctx['left_flank'],ctx['right_flank']),'merops_context',[dict(site_id=sid,bond0=ctx['bond0'],left_flank=ctx['left_flank'],right_flank=ctx['right_flank'])],dict(meta_site,plot_scope='native sequence context; not taxonomy-filtered'))

            if stats:st.metric('Supporting PSMs (all recorded classes)',stats['n_distinct_psm_ids'])
            subset = included_by_site[sid]
            def candidate_table(records):
                return [{'Protease': x['protease_real_names'], 'MEROPS code': x['code'],
                         'Match': x['mapping_status'], 'Evidence': x['cleavage_evidence'],
                         'Type': x['cleavage_type'], 'Reference': x['Ref'],
                         'Substrate taxonomy ID': biology_context.taxonomy_id(x)}
                        for x in records]
            if subset:
                st.dataframe(candidate_table(subset),hide_index=True,width='stretch')
            else:
                st.info('No MEROPS evidence for this site in the selected context.')
            active_ids = {id(record) for record in subset}
            other = [record for record in original_matches
                     if record['site_id'] == sid and id(record) not in active_ids]
            if other:
                with st.expander('Other MEROPS candidate records for this site'):
                    st.dataframe(candidate_table(other),hide_index=True,width='stretch')
            with st.expander('Peptide & PSM evidence',expanded=True):
                event_count=model.count_events_for_site(sid)
                event_page=1
                if isinstance(event_count,int) and event_count>25:
                    event_page=st.number_input('Recorded event page',min_value=1,max_value=(event_count+24)//25,step=1,key='g_event_page_'+sid)
                events=model.events_for_site(sid,limit=25,offset=(int(event_page)-1)*25)
                st.write('Native peptide evidence (not filtered by substrate organism)')
                if events:
                    event_lookup={e['event_id']:e for e in events}
                    ev=scoped_select(st,'Recorded terminus',list(event_lookup),format_func=lambda k:f"{display(event_lookup[k]['end_class'])}, {event_lookup[k]['n_distinct_psm_ids']} PSMs",key='g_event',scope=(revision,sid,event_page))
                    ev_count=event_lookup[ev]['n_evidence_records'];page=st.number_input('Peptide evidence page',min_value=1,max_value=max(1,(ev_count+49)//50),step=1,key='g_peptide_page_'+ev)
                    evidence=model.event_evidence_display(ev,offset=(int(page)-1)*50)
                    if ctx and ctx['context_status']=='sequence_located':
                        from stage63_evidence import checked_tracks,grouped_tracks
                        from stage63_visual import peptide_tracks_svg
                        good,bad=checked_tracks(model,sid,event_lookup[ev],evidence)
                        tracks=grouped_tracks(good)
                        svg=peptide_tracks_svg(tracks,ctx['bond0'],ctx['sequence_length'])
                        if svg:
                            stage63.figure(st,svg,'merops_peptide_coverage',tracks,dict(meta_site,event_id=ev,page=int(page),recorded_event_page=int(event_page),event_class=event_lookup[ev]['end_class'],excluded_records=len(bad),plot_scope='native PSM evidence page; not taxonomy-filtered'),{'excluded.json':bad,'evidence.json':good})
                        else:st.info('No sequence-validated peptide spans on the displayed page.')
                        ambiguous=[e for e in good if e['reported_alternatives'] or e['other_mapping_ids']]
                        if ambiguous:
                            st.write('Alternative mappings (diagnostic)')
                            st.dataframe([{'Peptide':e['peptide_sequence'],'Reported alternatives':str(e['reported_alternatives']),'Other mapping IDs':str(e['other_mapping_ids'])} for e in ambiguous],hide_index=True)
                        if bad:
                            st.warning(f'{len(bad)} evidence records excluded from peptide tracks; original evidence retained below.')
                            st.dataframe([{'Peptide':e.get('peptide_sequence'),'Reason':e['exclusion']} for e in bad],hide_index=True)
                    st.dataframe([{'Peptide':e.get('peptide_sequence'),'Start':e.get('start1'),'End':e.get('end1'),'Charge':e.get('charge'),'Run':e.get('run_id')} for e in evidence],hide_index=True,width='stretch')
                    st.write(f'{ev_count:,} evidence records for this event; {event_count:,} recorded events at this site.')
                    st.download_button('Download displayed peptide evidence (ZIP)',model.export_filtered_page_zip('annotated_site_evidence_page',evidence,'merops_site_evidence',dict(meta_site,event_id=ev,page=int(page),recorded_event_page=int(event_page),export_scope='native PSM evidence page; not taxonomy-filtered',export_schema='stage63_rc1_3_1_native_page_v2')),file_name='merops_site_evidence.zip',mime='application/zip',key='g_evidence_export_'+ev)
                else:st.info('No recorded analytical events.')

    with st.expander('Technical details and original annotation audit'):
        if view=='Site explorer' and sid:
            st.write('Full site ID:',sid);st.dataframe(model.events_for_site(sid,limit=25,offset=0),hide_index=True,width='stretch')
        st.download_button('Download full annotation audit (all sites, not filtered)',raw,file_name='stg_stage41_2_known_sites.zip',mime='application/zip',key='stg41_export')

PERSISTENT_INPUT_KEYS = frozenset(('stg63_substrate_organism','stg63_site_scope','stg63_matrix_size','stg63_mode','stg63_focus_kind','stage34_page', 'stage35_page', 'stage36_2_form_class', 'stage36_2_form_decoys', 'stage36_2_form_motif', 'stage36_2_form_protein', 'stage36_2_search_bond', 'stage36_2_search_class', 'stage36_2_search_decoys', 'stage36_2_search_peptide', 'stage36_2_search_protein', 'stage37_max_length', 'stage37_min_length', 'stage37_missed', 'stage37_nontryptic', 'stage37_preproline', 'stage37_proximity', 'stage38_max_length', 'stage38_min_length', 'stage38_missed', 'stage38_nontryptic', 'stage38_preproline', 'stage38_proximity', 'stage38_query_text', 'stage39_input_allow_preproline', 'stage39_input_match_tryptic_proximity', 'stage39_input_max_length', 'stage39_input_max_missed_cleavages', 'stage39_input_min_length', 'stage39_input_query', 'stage39_input_require_nontryptic_boundary', 'stage39_input_sensitivity', 'stage39_min_e', 'stage39_min_rank', 'stage39_orientation', 'stage39_rank_metric', 'stage39_residue', 'stage39_side', 'stg411_level', 'stg41_orientation', 'stg41_protein', 'stg_g_biology_view', 'stg_g_protease_level', 'stg_landscape_view', 'ux_motif_result_view', 'ux_profile_evidence', 'ux_sensitivity_result_view', 'ux_site_evidence'))

def preserve_analysis_widgets(st):
    # Only explicitly audited input widgets; never buttons or downloads.
    for key in PERSISTENT_INPUT_KEYS:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]

def remember(st,name,result):
    keys=('n_observed_complete_sites','n_eligible_observed_sites','n_observed_excluded_by_protocol','n_reference_bonds','n_effective_matched_opportunities','inspected_motif')
    st.session_state.setdefault('ux_completed_methods',{})[name]={'filters':dict(result.get('filters',{})), 'settings':dict(result.get('protocol_settings',{})), 'denominators':{k:result[k] for k in keys if k in result}}

def signed_bars(title,entries):
    if not entries:return None
    if any(not math.isfinite(v) for _,v in entries):raise ValueError('Nonfinite difference')
    high=max(1e-12,max(abs(v) for _,v in entries));w=760;h=90+34*len(entries);x0=370;half=225
    p=sv.start(w,h,title);p.append(sv.text(16,25,title,19,weight=700));p.append(sv.text(16,45,'Observed − expected (percentage points)',13))
    p.append(f'<line x1="{x0}" y1="55" x2="{x0}" y2="{h-20}" stroke="#27242D" stroke-width="1"/>')
    for i,(name,v) in enumerate(entries):
        y=58+i*34;length=half*abs(v)/high;left=x0 if v>=0 else x0-length
        p.append(f'<g><title>{escape(str(name))}: {v:.17g} pp</title>');p.append(sv.text(16,y+18,name,14));p.append(f'<rect x="{left:.8f}" y="{y}" width="{length:.8f}" height="23" fill="{"#65516F" if v>=0 else "#A37346"}" rx="2"/>');p.append(sv.text(735,y+18,f'{v:+.3f}',14,'end'));p.append('</g>')
    p.append(sv.text(x0,h-8,'0',12,'middle'));return sv.finish(p)

def comparison_chart(st,data,key):
    plot(st,vh.scatter(data),key+'_scatter','Download observed versus expected (SVG)')
    selected=sorted((r for r in data if r['difference_percentage_points'] is not None and not r['motif_constraint'].startswith('fixed:')),key=lambda r:(-abs(r['difference_percentage_points']),r['position'],r['residue']))[:8]
    plot(st,vh.dumbbell([r for r in selected if r.get('observed_fraction') is not None and r.get('expected_fraction') is not None]),key+'_dumbbell','Download frequency comparison (SVG)')
    plot(st,signed_bars('Largest composition differences',[(f"{r['position']} / {r['residue']}",r['difference_percentage_points']) for r in selected]),key,'Download largest composition differences (SVG)')

def pair_chart(st,data):
    plot(st,vh.bubble(data),'pair_bubble','Download joint pair bubble plot (SVG)')
    selected=sorted((r for r in data if r['observed_sites']>=3 and r['difference_percentage_points'] is not None and r['difference_percentage_points']>0),key=lambda r:(-r['difference_percentage_points'],-r['observed_sites'],r['motif']))[:8]
    plot(st,signed_bars('Leading positive pair differences',[(r['motif'],r['difference_percentage_points']) for r in selected]),'pair_ranking','Download leading pair differences (SVG)')
