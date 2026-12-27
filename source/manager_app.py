"""Browser-based local project intake; no changes to scientific algorithms."""
from pathlib import Path
import os,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import streamlit as st
import project_manager as pm
import studio_design as design

st.set_page_config(page_title='SemiTrypGuard: Studies',layout='wide',initial_sidebar_state='expanded')
workspace=Path(os.environ['STG_WORKSPACE']).resolve();workspace.mkdir(parents=True,exist_ok=True)
port=int(os.environ['STG_VIEWER_PORT'])
@st.cache_resource
def get_viewer():return pm.Viewer()
viewer=get_viewer()
design.apply(st)
st.sidebar.caption('STUDY MANAGEMENT')
page=st.sidebar.radio('Task',['My studies','New study','Demonstration'],key='manager_page',label_visibility='collapsed')
with st.sidebar.expander('Workspace settings'):
    st.caption(str(workspace))
design.kicker(st,'Study management / '+page)
st.title('SemiTrypGuard: Studies')
st.caption('Import, verify and explore semi-tryptic cleavage-site evidence.')
if page=='New study':
    design.note(st,'Use a supported DDA search workflow. Source confidence is retained without recalibration.')

def input_field(label,key,mode):
    if mode=='Browser upload':return st.file_uploader(label,key=key)
    return st.text_input(label,key=key)

def materialize(p,role,x,mode):
    if mode=='Browser upload':
        pm.require(x is not None,'Missing file: '+role);x.seek(0);return str(pm.save_upload(p,role,x.name,x))
    pm.require(bool(x),'Missing file path: '+role);return str(pm.source(x))

if page=='New study':
    name=st.text_input('Study name',key='name')
    fmt=st.radio('Input format',['IdentiPy + Scavager','FragPipe psm.tsv','Universal TSV v1'],key='fmt')
    mode=st.radio('Input files',['Local file paths','Browser upload'],horizontal=True,key='mode',help='Paths refer to the machine running SemiTrypGuard. Use uploads when accessing it through SSH.')
    kind={'IdentiPy + Scavager':'identipy','FragPipe psm.tsv':'fragpipe','Universal TSV v1':'universal'}[fmt]
    args={};files={};runs=[]
    if kind=='identipy':
        route=st.radio('Import route',['Single run with complete Scavager provenance','Existing multi-run manifest/config (local path)'],key='route')
        if route.startswith('Single'):
            rid=st.text_input('Run ID',value='run1',key='id_rid');prefix=st.text_input('Decoy prefix',value='DECOY_',key='id_decoy')
            for role,label in [('fasta','Search FASTA'),('xml','IdentiPy pepXML'),('full','Scavager full PSM TSV'),('filtered','Scavager filtered PSM TSV'),('log','Original Scavager validation log'),('command','Original validation command text'),('members','Original input-identification list')]:files[role]=input_field(label,'id_'+role,mode)
            st.caption('The simple wizard requires one documented invocation member. Shared validation or multiple runs use an explicit manifest. Missing validation evidence is not fabricated.')
        else:config=st.text_input('Path to native-intake-2 JSON configuration',key='config');st.caption('Relative file paths in the configuration are resolved against its location; the file graph is verified before import.')
    else:
        files['fasta']=input_field('Search FASTA','u_fasta',mode)
        n=st.number_input('Number of PSM tables',min_value=1,max_value=64,value=1,step=1,key='run_count')
        for i in range(int(n)):
            c1,c2=st.columns([1,3]);
            with c1:rid=st.text_input(f'Run ID {i+1}',value=f'run{i+1}',key=f'rid_{i}')
            with c2:x=input_field(f'PSM table {i+1}',f'psm_{i}',mode)
            runs.append((rid,x))
        prmode=st.radio('Search specificity',['Effective MSFragger .params file','Explicit protocol settings'],key='protocol_mode') if kind=='fragpipe' else 'Explicit protocol settings'
        if prmode.startswith('Effective'):
            files['params']=input_field('Effective MSFragger parameters (shared by all runs)','params_file',mode)
            st.caption('The supplied file defines the supported enzyme rules and sequence-reference settings. Search identity of the FASTA is not independently established by this file alone.')
        else:
            c1,c2,c3=st.columns(3)
            with c1:nocut=st.selectbox('Cleavage before proline',['Allowed','Blocked'],index=None,key='nocut')
            with c2:clip=st.selectbox('Initiator methionine clipping',['Allowed','Not allowed'],index=None,key='clip')
            with c3:ntt=st.selectbox('Minimum enzymatic termini',[1,2],index=None,key='ntt')
            prefix=st.text_input('Decoy prefix',key='u_decoy');c1,c2,c3=st.columns(3)
            with c1:mn=st.number_input('Reference minimum length',min_value=4,max_value=60,value=7,key='mn')
            with c2:mx=st.number_input('Reference maximum length',min_value=4,max_value=60,value=30,key='mx')
            with c3:miss=st.number_input('Reference missed cleavages',min_value=0,max_value=5,value=2,key='miss')
            st.caption('C-terminal K/R only. Explicit reference assumptions are not a mass-spectrometric observability model.')
        st.warning('Only concordant reported primary coordinates contribute to sites. Alternative mappings are diagnostic; reported probability/q-value are retained without recalibration.')
    confirmed=st.checkbox('I confirm that these files and protocol settings belong to the same search workflow and I have checked their provenance.',key='confirmed')
    if st.button('Validate and import',disabled=not confirmed,type='primary',key='import_button'):
        p=None
        try:
            p=pm.new_project(workspace,name,kind)
            with st.spinner('Importing and checking the new study…'):
                if kind=='identipy':
                    if route.startswith('Single'):
                        config=pm.single_identipy_config(p,{k:materialize(p,k,v,mode) for k,v in files.items()},rid,prefix)
                    spec={'config':str(pm.source(config))}
                else:
                    fa=materialize(p,'fasta',files['fasta'],mode)
                    protocol_source=None
                    if prmode.startswith('Effective'):
                        pp=materialize(p,'params',files['params'],mode);protocol=pm.protocol_from_params(pp);protocol_source={'path':pp,'sha256':pm.sha(pp)}
                    else:
                        pm.require(nocut is not None and clip is not None and ntt is not None,'Choose all protocol settings explicitly')
                        protocol={'nocut':'' if nocut=='Allowed' else 'P','clip':clip=='Allowed','min_ntt':ntt,'decoy_prefix':prefix,'min_length':int(mn),'max_length':int(mx),'missed':int(miss)}
                    spec={'fasta':fa,'runs':[{'run_id':r,'path':materialize(p,f'run_{i}',x,mode)} for i,(r,x) in enumerate(runs)],'protocol':protocol,'protocol_source':protocol_source}
                result=pm.import_project(p,spec)
            st.success('Study imported and independently checked. Open My studies to analyze it.');st.json(result['counts'])
        except Exception as exc:
            if p is not None and pm.read(p/'project.json')['status']!='FAIL':pm.record_failure(p,exc)
            st.error(str(exc));st.caption('No accepted database was replaced. Failed attempt and logs are retained.')
elif page=='Demonstration':
    st.warning('Constructed synthetic fixture, not experimental data or measured FDR.')
    if st.button('Create verified demonstration',type='primary',key='demo_button'):
        try:
            with st.spinner('Creating and checking the demonstration…'):p,r=pm.demo_project(workspace)
            st.success('Demonstration ready. Open My studies.');st.json(r['counts'])
        except Exception as exc:st.error(str(exc))
else:
    projects=[]
    for p in sorted(workspace.glob('study_*')):
        if p.is_symlink() or not p.is_dir() or not (p/'project.json').is_file():continue
        try:projects.append((p,pm.read(p/'project.json')))
        except Exception as exc:st.warning('Unreadable project record: '+p.name)
    if not projects:st.info('No studies yet. Select New study or Demonstration.')
    else:
        byid={p.name:(p,r) for p,r in projects};selected=st.selectbox('Study',list(byid),format_func=lambda k:byid[k][1]['name']+', '+byid[k][1]['status']+', '+k,key='study')
        p,r=byid[selected]
        st.subheader(r['name'])
        st.caption(design.FORMAT_LABELS.get(r['format'],r['format'])+', '+('Verified import' if r['status']=='PASS' else r['status']))
        with st.expander('Study record and location'):
            st.caption(str(p));st.json(r)
        if r['status']=='PASS':
            design.metrics(st,r['counts'])
            st.caption('Counts include all recorded classes, not only semi-tryptic sites.')
            st.caption('MEROPS annotation recorded' if r.get('annotation') else 'MEROPS annotation not yet attached')
            if r.get('constructed_fixture'):st.warning('Synthetic fixture; not biological evidence.')
            if st.button('Open analytical Studio',type='primary',key='open_viewer'):
                try:
                    with st.spinner('Starting read-only Studio…'):viewer.start(p,port)
                except Exception as exc:st.error(str(exc))
            if viewer.proc is not None and viewer.proc.poll() is None and viewer.project==str(p.resolve()):st.markdown(f'[Open Studio in a new tab](http://127.0.0.1:{port})')
            if viewer.proc is not None and viewer.proc.poll() is None and st.button('Stop analytical Studio',key='stop_viewer'):viewer.stop();st.rerun()
            with st.expander('Optional MEROPS annotation'):
                st.caption('Requires the pinned MEROPS dump on the machine running this application. No database is redistributed or automatically downloaded.')
                dump=st.text_input('Local MEROPS .sql.gz path',key='merops_path')
                if st.button('Compute and verify MEROPS annotation',disabled=not dump,key='annotate'):
                    try:
                        with st.spinner('Annotating known sites…'):pm.annotate_project(p,dump)
                        st.success('Verified annotation ready. Reopen Studio to load it.')
                    except Exception as exc:st.error(str(exc))
                if r.get('annotation'):st.caption('Verified annotation recorded: '+r['annotation'])
        elif r.get('error'):st.error(r['error'])
        logs=[f for f in sorted(p.glob('*.log')) if f.is_file()]
        logs += [f for f in sorted(p.glob('merops_*/*.log')) if f.is_file()]
        logs += [f for f in sorted(p.glob('merops_*/failure.txt')) if f.is_file()]
        if (p/'failure.txt').exists():logs.append(p/'failure.txt')
        if logs:
            with st.expander('Import and diagnostics logs'):
                for f in logs:
                    st.download_button('Download '+f.relative_to(p).as_posix(),f.read_bytes(),file_name=f.name,key='log_'+p.name+f.relative_to(p).as_posix())
