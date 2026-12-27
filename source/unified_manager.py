"""Local-only study intake. UI layout changes; accepted import functions unchanged."""
from pathlib import Path
import hashlib, json, os, subprocess, sys, tempfile
import streamlit as st
import project_manager as pm
import ux_design as design

FORMATS={'IdentiPy + Scavager':'identipy','FragPipe psm.tsv':'fragpipe','Universal TSV v1':'universal'}
ROLES=[('fasta','Search FASTA'),('xml','IdentiPy pepXML'),('full','Scavager full PSM TSV'),('filtered','Scavager filtered PSM TSV')]
PROVENANCE=[('log','Original Scavager validation log'),('command','Original validation command text'),('members','Original input-identification list')]
PICKER='import tkinter as t; from tkinter import filedialog; r=t.Tk(); r.withdraw(); r.attributes("-topmost",True); p=filedialog.askopenfilename(parent=r); r.destroy(); print(p)'

def can_pick():
    return sys.platform=='win32' and os.environ.get('STG_DESKTOP_PICKER')=='1' and os.environ.get('STG_UNIFIED_MODE')=='local'
def pick(key):
    try:
        result=subprocess.run([sys.executable,'-c',PICKER],capture_output=True,text=True,encoding='utf-8',env=dict(os.environ,PYTHONIOENCODING='utf-8'),timeout=300,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode:raise RuntimeError('File dialog could not open. Paste the path instead.')
        if result.stdout.strip():st.session_state[key]=result.stdout.strip()
    except (OSError,subprocess.TimeoutExpired,RuntimeError) as exc:st.session_state['ux_picker_error']=str(exc)
def field(label,key,mode):
    if mode=='Browser upload':return st.file_uploader(label,key=key)
    if can_pick():
        a,b=st.columns([5,1],vertical_alignment="bottom");a.text_input(label,key=key,placeholder="Select file or paste path");b.button('Browse…',key='browse_'+key,on_click=pick,args=(key,))
        return st.session_state.get(key,'')
    return st.text_input(label,key=key,placeholder='Path on this computer')
def local_path(x):
    x=str(x).strip()
    return x[1:-1] if len(x)>=2 and x[0]==x[-1]=='"' else x
def file_state(x,mode):
    if mode=='Browser upload':return (x.name,int(x.size),getattr(x,"file_id",None)) if x is not None and x.size>0 else None
    if not x:return None
    try:
        p=pm.source(local_path(x));size=p.stat().st_size
        return (str(p),size,p.stat().st_mtime_ns) if size>0 else None
    except (OSError,ValueError):return None
def materialize(p,role,x,mode):
    if mode=='Browser upload':
        pm.require(x is not None,'Missing file: '+role);x.seek(0);return str(pm.save_upload(p,role,x.name,x))
    pm.require(bool(x),'Missing file path: '+role);return str(pm.source(local_path(x)))
def preview_params(value,mode):
    if mode=='Local file paths':return pm.protocol_from_params(pm.source(local_path(value)))
    with tempfile.TemporaryDirectory(prefix='stg_params_') as tmp:
        p=Path(tmp)/'effective.params';p.write_bytes(value.getvalue());return pm.protocol_from_params(p)
def protocol_rows(pr):
    return [('Enzyme','Trypsin (C-terminal K/R)'),('Cleavage before proline','Allowed' if pr['nocut']=='' else 'Blocked'),('Initiator methionine clipping','Allowed' if pr['clip'] else 'Not allowed'),('Minimum enzymatic termini',pr['min_ntt']),('Peptide length',f"{pr['min_length']}–{pr['max_length']} aa"),('Missed cleavages',pr['missed']),('Decoy prefix',pr['decoy_prefix'])]
def show_protocol(pr):
    for key,value in protocol_rows(pr):st.write(f'**{key}:** {value}')

def new_study(workspace,open_study):
    st.title('New study')

    setup,inputs,settings,review=st.tabs(['1. Setup','2. Files','3. Search settings','4. Review & import'])
    files={};runs=[];route=None;config=None;prmode=None;protocol=None;preview_error=None
    with setup:
        with st.container(border=True):
            st.subheader('Study and search format')
            name=st.text_input('Study name',key='name')
            fmt=st.radio('Input format',list(FORMATS),key='fmt');kind=FORMATS[fmt]
            mode=st.radio('Input files',['Local file paths','Browser upload'] if can_pick() else ['Browser upload','Local file paths'],horizontal=True,key='mode')
            st.write('Local files bypass the 200 MB browser upload limit.')
            if kind=='identipy':route=st.radio('Import route',['Single run with complete Scavager provenance','Existing multi-run manifest/config (local path)'],key='route')
    with inputs:
        if st.session_state.get('ux_picker_error'):st.error(st.session_state.pop('ux_picker_error'))
        with st.container(border=True):
            st.subheader('Search results and protein sequences')
            if kind=='identipy':
                if route.startswith('Single'):
                    rid=st.text_input('Run ID',value='run1',key='id_rid')
                    for role,label in ROLES:files[role]=field(label,'id_'+role,mode)
                    with st.expander('Scavager validation files (required)',expanded=False):
                        st.write('Provide the three original Scavager documents to verify the reported confidence. Do not substitute generated logs.')
                        for role,label in PROVENANCE:files[role]=field(label,'id_'+role,mode)
                else:
                    config=field('Path to native-intake-2 JSON configuration','config','Local file paths')
                    st.write('Use an existing configuration with original provenance for shared or multi-run validation.')
            else:
                files['fasta']=field('Search FASTA','u_fasta',mode)
                n=st.number_input('Number of PSM tables',min_value=1,max_value=64,value=1,step=1,key='run_count')
                for i in range(int(n)):
                    a,b=st.columns([1,3]);rid_i=a.text_input(f'Run ID {i+1}',value=f'run{i+1}',key=f'rid_{i}')
                    with b:x=field(f'PSM table {i+1}',f'psm_{i}',mode)
                    runs.append((rid_i,x))
    with settings:
        with st.container(border=True):
            st.subheader('Search protocol')
            if kind=='identipy':
                if route.startswith('Single'):
                    prefix=st.text_input('Decoy prefix',value='DECOY_',key='id_decoy');st.write('Use the exact prefix from the original search. Other assumptions are defined by the accepted IdentiPy import contract.')
                else:st.write('The existing configuration supplies the original search provenance.')
            else:
                prmode=st.radio('Search specificity',['Effective MSFragger .params file','Explicit protocol settings'],key='protocol_mode') if kind=='fragpipe' else 'Explicit protocol settings'
                if prmode.startswith('Effective'):
                    st.write('Choose the effective .params from the search output (shared by all runs).')
                    files['params']=field('Effective MSFragger parameters (shared by all runs)','params_file',mode)
                    if file_state(files['params'],mode):
                        try:
                            protocol=preview_params(files['params'],mode)
                            pm.require(4<=protocol['min_length']<=protocol['max_length']<=60 and 0<=protocol['missed']<=5 and bool(protocol['decoy_prefix']),'Protocol outside supported reference settings')
                            show_protocol(protocol)
                        except Exception as exc:protocol=None;preview_error=str(exc);st.error('Parameters cannot be read: '+preview_error)
                else:
                    st.write('Enter the actual search settings. Do not select defaults simply to make the import pass.')
                    a,b,c=st.columns(3)
                    nocut=a.selectbox('Cleavage before proline',['Allowed','Blocked'],index=None,key='nocut',help='Trypsin usually blocks K/R before P; strict trypsin permits it. Match your search.')
                    clip=b.selectbox('Initiator methionine clipping',['Allowed','Not allowed'],index=None,key='clip')
                    ntt=c.selectbox('Minimum enzymatic termini',[1,2],index=None,key='ntt',help='1 = semi-specific; 2 = fully specific.')
                    prefix=st.text_input('Decoy prefix',key='u_decoy');a,b,c=st.columns(3)
                    mn=a.number_input('Reference minimum length',min_value=4,max_value=60,value=7,key='mn');mx=b.number_input('Reference maximum length',min_value=4,max_value=60,value=30,key='mx');miss=c.number_input('Reference missed cleavages',min_value=0,max_value=5,value=2,key='miss')
                    if None not in (nocut,clip,ntt) and prefix and mn<=mx:protocol={'nocut':'' if nocut=='Allowed' else 'P','clip':clip=='Allowed','min_ntt':ntt,'decoy_prefix':prefix,'min_length':int(mn),'max_length':int(mx),'missed':int(miss)}
                with st.expander('What do these settings affect?'):
                    st.write('The search FASTA and enzyme settings determine cleavage classification and the theoretical sequence reference. They do not model peptide ionization or detectability. Only concordant reported primary coordinates contribute to sites. Source confidence is retained without recalibration.')
    with review:
        st.subheader('Review your study')
        st.write(f'**{name or "Untitled study"}** ({fmt})')
        pending=[];signature=[]
        if not name.strip() or len(name.strip())>120:pending.append('Study name')
        if kind=='identipy' and not route.startswith('Single'):
            pairs=[('Configuration',config,'Local file paths')]
        else:pairs=[(k,v,mode) for k,v in files.items()]+[(f'PSM: {r}',v,mode) for r,v in runs]
        for label,x,filemode in pairs:
            info=file_state(x,filemode);signature.append((label,info))
            if info is None:pending.append(label)
        if kind=='identipy' and route.startswith('Single') and (not rid or not prefix):pending.append('Run ID / decoy prefix')
        if kind!='identipy':
            if protocol is None:pending.append('Complete and valid search settings')
            if any(not r.strip() for r,v in runs) or len({r for r,v in runs})!=len(runs):pending.append('Unique nonempty run IDs')
            if protocol:
                with st.expander('Review effective settings',expanded=True):show_protocol(protocol)
        with st.expander('Input file checklist',expanded=bool(pending)):
            for label,info in signature:st.write(f'**{label}:** '+(f'{Path(info[0]).name} ({info[1]/1048576:.2f} MB)' if info else 'Not supplied'))
        if pending:st.info('Complete: '+', '.join(pending))
        else:st.success('Required inputs are present. Full verification runs during import.')
        ck=hashlib.sha256(json.dumps([name,fmt,route,mode,signature,protocol,locals().get('prefix'),locals().get('rid')],sort_keys=True,default=str).encode()).hexdigest()[:20]
        confirmed=st.checkbox('I confirm that these files and protocol settings belong to the same search workflow and I have checked their provenance.',key='confirmed_'+ck,disabled=bool(pending))
        if st.button('Validate and import',disabled=bool(pending) or not confirmed,type='primary',key='import_button'):
            p=None
            try:
                p=pm.new_project(workspace,name,kind)
                with st.spinner('Importing and checking the new study…'):
                    if kind=='identipy':
                        if route.startswith('Single'):config=pm.single_identipy_config(p,{k:materialize(p,k,v,mode) for k,v in files.items()},rid,prefix)
                        spec={'config':str(pm.source(local_path(config)))}
                    else:
                        fa=materialize(p,'fasta',files['fasta'],mode);protocol_source=None
                        if prmode.startswith('Effective'):
                            pp=materialize(p,'params',files['params'],mode);actual=pm.protocol_from_params(pp);pm.require(actual==protocol,'Search settings changed since review');protocol_source={'path':pp,'sha256':pm.sha(pp)}
                        spec={'fasta':fa,'runs':[{'run_id':r,'path':materialize(p,f'run_{i}',x,mode)} for i,(r,x) in enumerate(runs)],'protocol':protocol,'protocol_source':protocol_source}
                    result=pm.import_project(p,spec)
                st.success('Study imported and independently checked.');design.metrics(st,result['counts']);st.session_state['ux_imported']=p.name
            except Exception as exc:
                if p is not None and pm.read(p/'project.json')['status']!='FAIL':pm.record_failure(p,exc)
                st.error('Import failed. No accepted study was replaced.');st.write(str(exc));st.write('Open My studies to retrieve the diagnostic log.')
        if st.session_state.get('ux_imported') and st.button('Open imported study',type='primary'):open_study(st.session_state['ux_imported'])

def is_builtin_example(p,r):
    if r.get('name')!='Synthetic IdentiPy demonstration' or r.get('format')!='identipy' or r.get('constructed_fixture') is not True or r.get('status')!='PASS':return False
    try:
        spec=pm.read(p/'request.json')
        config=p/'demo_inputs/config.json'
        return not p.is_symlink() and config.is_file() and config.resolve().is_relative_to(p.resolve()) and Path(spec['config']).resolve()==config.resolve()
    except (OSError,ValueError,KeyError,TypeError):return False

def open_or_create_example(workspace):
    for p in sorted(workspace.glob('study_*')):
        if p.is_symlink() or not p.is_dir():continue
        try:
            r=pm.read(p/'project.json')
            if is_builtin_example(p,r):
                state,report,db=pm.checked_project(p)
                if report.get('constructed_fixture') is True:return p,state
        except (OSError,ValueError,KeyError,TypeError):continue
    return pm.demo_project(workspace)

def render(workspace,open_study):
    design.apply(st)
    page=st.sidebar.radio('Workspace',['Home','My studies','New study','Demonstration'],key='manager_page',label_visibility='collapsed')
    if page=='New study':new_study(workspace,open_study);return
    if page=='Home':
        design.hero(st,'Explore the biology of proteolysis','Inspect cleavage sites, sequence motifs and biological evidence in one reproducible workspace.')
        a,b=st.columns(2)
        for col,label,body,dest in [(a,'Analyze your data','Import a supported proteomics search.','New study'),(b,'Explore an example','Try the built-in synthetic dataset.','Demonstration')]:
            with col:
                with st.container(border=True):
                    st.subheader(label);st.write(body);st.button('Start '+dest.lower(),key='home_'+dest,on_click=lambda d=dest:st.session_state.update(manager_page=d),type='primary')
        with st.container(border=True):
            st.subheader('Your studies');st.write('Continue working with verified local studies.');st.button('Browse studies',on_click=lambda:st.session_state.update(manager_page='My studies'))
        with st.container(border=True):
            st.subheader('From sequence to biological evidence')
            for col,heading,body in zip(st.columns(3),('Find a site','Compare motifs','Trace evidence'),('Locate a cleavage bond in a protein.','Compare observed and expected sequence patterns.','Inspect known annotations and peptide identifications.')):
                with col:
                    st.markdown('**'+heading+'**');st.write(body)
        st.write('Your study data stay on this computer.');return
    if page=='Demonstration':
        st.title('Demonstration');st.write('Try the workflow with a small synthetic dataset. It is not experimental evidence.')
        if st.button('Prepare or reopen tutorial',type='primary',key='demo_button'):
            try:
                with st.spinner('Creating and checking the demonstration…'):p,r=open_or_create_example(workspace)
                st.success('Demonstration ready.');st.session_state['ux_demo']=p.name;design.metrics(st,r['counts'])
            except Exception as exc:st.error(str(exc))
        if st.session_state.get('ux_demo') and st.button('Open demonstration',type='primary'):open_study(st.session_state['ux_demo'])
        return
    st.title('My studies')
    projects=[]
    for p in sorted(workspace.glob('study_*')):
        if p.is_symlink() or not p.is_dir() or not (p/'project.json').is_file():continue
        try:projects.append((p,pm.read(p/'project.json')))
        except Exception:st.warning('Unreadable project record: '+p.name)
    if not projects:st.info('No studies yet. Select New study or Demonstration.');return
    examples=[(p,r) for p,r in projects if is_builtin_example(p,r)]
    if examples:
        show=st.radio('Study collection',['My research','Tutorial examples'],horizontal=True,key='study_collection',index=0 if len(projects)>len(examples) else 1)
        projects=examples if show=='Tutorial examples' else [(p,r) for p,r in projects if not is_builtin_example(p,r)]
        if show=='Tutorial examples':st.write('Synthetic tutorial studies. Existing copies are preserved.')
    if not projects:st.info('No research studies yet. Create a new study.');return
    byid={p.name:(p,r) for p,r in projects};names={k:r['name'] for k,(p,r) in byid.items()}
    from collections import Counter
    multiplicity=Counter(names.values());seen=Counter()
    for k,n in names.items():
        seen[n]+=1
        if multiplicity[n]>1:names[k]=f'{n} (copy {seen[n]})'
    selected=st.selectbox('Study',list(byid),format_func=lambda k:design.display_study_name(names[k]),key='study');p,r=byid[selected]
    with st.container(border=True):
        st.subheader(design.display_study_name(r['name']));st.write(design.FORMAT_LABELS.get(r['format'],r['format'])+' / '+('Verified import' if r['status']=='PASS' else r['status']))
        if r['status']=='PASS':
            a,b=st.columns(2);a.metric('Peptide-spectrum matches',f"{r['counts']['psm']:,}");b.metric('Recorded physical sites',f"{r['counts']['site']:,}")
            if r.get('constructed_fixture'):st.warning('Synthetic fixture; not biological evidence.')
            if st.button('Open analytical Studio',type='primary',key='open_viewer'):open_study(p.name)
            with st.expander('Known sites (MEROPS)',expanded=not bool(r.get('annotation'))):
                st.write('Annotation available.' if r.get('annotation') else 'No MEROPS annotation yet. Select the verified MEROPS 12.6 SQL dump to match known cleavage sites.')
                dump=field('Local MEROPS .sql.gz path','merops_path','Local file paths')
                if st.button('Compute and verify MEROPS annotation',disabled=not dump,key='annotate'):
                    try:
                        with st.spinner('Annotating known sites…'):pm.annotate_project(p,local_path(dump))
                        st.success('Verified annotation ready. Reopen Studio to load it.')
                    except Exception as exc:st.error(str(exc))
        elif r.get('error'):st.error(r['error'])
    with st.expander('Verification & support'):
        st.write(str(p));st.json(r,expanded=False)
        logs=[f for f in sorted(p.glob('*.log')) if f.is_file()]+[f for f in sorted(p.glob('merops_*/*.log')) if f.is_file()]+[f for f in sorted(p.glob('merops_*/failure.txt')) if f.is_file()]
        if (p/'failure.txt').exists():logs.append(p/'failure.txt')
        for f in logs:st.download_button('Download '+f.relative_to(p).as_posix(),f.read_bytes(),file_name=f.name,key='log_'+p.name+f.relative_to(p).as_posix())
