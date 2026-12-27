"""Deterministic import-only namespace adapter for the two accepted viewer contracts."""
import ast, textwrap, hashlib, json
from stage60c_transform import transform
from ux_transform import transform as ux_transform
from scale_layout_transform import transform as scale_transform
from responsive_layout_transform import transform as responsive_transform
from reporting_transform import transform as reporting_transform, visual_refinement
from pathlib import Path
HERE=Path(__file__).resolve().parent
CORE=HERE/'components/stage50_import_20261212'; NATIVE=HERE/'components/stage50_1_native/universal_ui'

def sha(data):return hashlib.sha256(data).hexdigest()
def once(text,old,new):
    if text.count(old)!=1:raise ValueError(f'Expected exactly one occurrence: {old[:100]}')
    return text.replace(old,new,1)
def relative_imports(text,modules):
    tree=ast.parse(text); lines=text.splitlines(keepends=True)
    for node in ast.walk(tree):
        if isinstance(node,ast.ImportFrom) and node.level==0 and node.module in modules:
            i=node.lineno-1;lines[i]=once(lines[i],f'from {node.module} import',f'from .{node.module} import')
        if isinstance(node,ast.Import) and any(x.name in modules for x in node.names):raise ValueError('Unqualified internal import needs explicit adapter')
    return ''.join(lines)
def adapt_viewer(text):
    # Strip only path/bootstrap statements; preserve scientific bodies and function definitions.
    tree=ast.parse(text);lines=text.splitlines(keepends=True);remove=[]
    for n in tree.body:
        if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call):
            c=ast.unparse(n.value.func)
            if c in ('sys.path.insert','st.set_page_config'):remove.append((n.lineno,n.end_lineno))
        if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='STAGE50' for t in n.targets):remove.append((n.lineno,n.end_lineno))
    for a,b in reversed(remove):del lines[a-1:b]
    text=''.join(lines)
    marker='db = os.environ.get("STG_DB")'
    head,body=text.split(marker,1);body=marker+body
    for old,new in [('os.environ.get("STG_DB")','context.db'),('os.environ.get("STG_SQLITE_SHA")','context.digest'),('os.environ.get("STG_REVISION")','context.revision'),('os.environ.get("STG_STUDY_NAME","Verified imported study")','context.name'),('os.environ.get("STG_MANAGER_PORT")','None'),('render_known_sites(st, model, digest, revision)','render_known_sites(st, model, digest, revision, context.annotation, context.annotation_digest)')]:body=once(body,old,new)
    # Keep global warning and counts, move repeated cards to summary only.
    body=once(body,'design.metrics(st,counts)\nst.caption("All recorded classes · sites and events are distinct entities.")\n','')
    body=once(body,'if active_section == "Study summary":\n','if active_section == "Study summary":\n    design.metrics(st,counts)\n    st.caption("All recorded classes · sites and events are distinct entities.")\n')
    return head+'def render(context):\n'+textwrap.indent(body,'    ')
def adapt_known(text):
    text=once(text,'def render_known_sites(st, model, digest, revision):','def render_known_sites(st, model, digest, revision, path, expected):')
    return once(text,"    path=os.environ.get('STG_MEROPS_ANNOTATION_ZIP'); expected=os.environ.get('STG_MEROPS_ANNOTATION_SHA')\n",'')
def generate():
    output={}; provenance={}
    for ns,dirs,entry in [('unified_identipy',(CORE,CORE/'product_ui'),'studio_app_stage50'),('unified_native',(CORE,CORE/'product_ui',NATIVE),'studio_app_universal')]:
        modules={p.stem:p for d in dirs for p in d.glob('*.py')};seen=set();todo=[entry]
        while todo:
            name=todo.pop()
            if name in seen:continue
            seen.add(name);path=modules[name];original=path.read_text(encoding='utf-8');tree=ast.parse(original)
            for node in ast.walk(tree):
                if isinstance(node,ast.ImportFrom) and node.module in modules:todo.append(node.module)
                if isinstance(node,ast.Import):todo.extend(x.name for x in node.names if x.name in modules)
            result=relative_imports(original,modules)
            if name==entry:result=adapt_viewer(result)
            elif name=='stage41_2_ui':result=adapt_known(result)
            result=reporting_transform(name,responsive_transform(name,scale_transform(name,ux_transform(name,transform(name,result)))))
            result=visual_refinement(name,result)
            # Presentation-only study title normalization.
            if name==entry:
                result=once(result,'design.kicker(st,context.name)','design.kicker(st,design.display_study_name(context.name))')
            compile(result,name,'exec');dest=f'{ns}/{name}.py';output[dest]=result.encode();provenance[dest]={'source':path.relative_to(HERE).as_posix(),'source_sha256':sha(path.read_bytes()),'generated_sha256':sha(output[dest]),'kind':('streamed_catalog_adapter' if name=='stage35_reader' else 'viewer_adapter' if name in (entry,'stage41_2_ui','stage39_ui','stage34_1_presentation') else 'relative_import_only')}
        output[ns+'/__init__.py']=b'"""Isolated scientific viewer namespace."""\n'
        output[ns+'/merops126_columns.json']=(CORE/'merops126_columns.json').read_bytes()
    output['UNIFIED_PROVENANCE.json']=(json.dumps(provenance,indent=2,sort_keys=True)+'\n').encode()
    return output
if __name__=='__main__':
    for name,data in generate().items():
        p=HERE/name;p.parent.mkdir(exist_ok=True);p.write_bytes(data)
