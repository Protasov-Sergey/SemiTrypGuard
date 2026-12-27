"""Explicit, verified study context; no process-global dataset environment."""
from dataclasses import dataclass
from pathlib import Path
import project_manager as pm
@dataclass(frozen=True)
class StudyContext:
    project: str
    name: str
    format: str
    db: str
    digest: str
    revision: str
    annotation: str|None
    annotation_digest: str|None

def context_for(project):
    p=Path(project).resolve(strict=True);state,report,db=pm.checked_project(p)
    annotation=expected=None
    if state.get('annotation'):
        a=(p/state['annotation']).resolve(strict=True)
        pm.require(a.is_relative_to(p) and pm.sha(a)==state['annotation_sha256'],'Annotation modified')
        annotation=str(a);expected=state['annotation_sha256']
    return StudyContext(str(p),state['name'],state['format'],str(db),report['sha256'],report['revision'],annotation,expected)

def local_project(workspace,study_id):
    pm.require(isinstance(study_id,str) and study_id.startswith('study_') and Path(study_id).name==study_id and '/' not in study_id and '\\' not in study_id,'Invalid study identifier')
    base=Path(workspace).resolve(strict=True);p=base/study_id
    pm.require(not p.is_symlink() and p.is_dir() and p.resolve().parent==base,'Study outside workspace')
    return p

def switch(state,study_id=None):
    # Drop every committed filter, widget value, and computed result from the prior study.
    for k in list(state):del state[k]
    if study_id is not None:state['unified_study']=study_id
