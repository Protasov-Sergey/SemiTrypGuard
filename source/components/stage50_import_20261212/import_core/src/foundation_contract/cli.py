"""Headless contract validator/projection for review, not a native import command."""
import argparse,json,hashlib,sys
from pathlib import Path
from .models import CanonicalBundle
from .atomic import atomic_create
from .api import revision
from .qc import from_phase0_record

def main(argv=None):
    p=argparse.ArgumentParser(prog='studio-contract');sub=p.add_subparsers(dest='command',required=True)
    s=sub.add_parser('schema');s.add_argument('--out',required=True,type=Path)
    v=sub.add_parser('validate');v.add_argument('input',type=Path);v.add_argument('--out',type=Path,required=True)
    q=sub.add_parser('project-phase0-qc');q.add_argument('--events',type=Path,required=True);q.add_argument('--checks',type=Path,required=True);q.add_argument('--profiles',type=Path,required=True);q.add_argument('--out',type=Path,required=True)
    a=p.parse_args(argv)
    try:
        if a.out.exists():raise ValueError('output exists; refusing overwrite')
        if a.command=='schema':result=CanonicalBundle.model_json_schema()
        elif a.command=='validate':
            bundle=CanonicalBundle.model_validate_json(a.input.read_bytes());data=bundle.model_dump(mode='json')
            encoded=json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
            result=dict(status='PASS_CONTRACT_ONLY',analysis_revision=hashlib.sha256(encoded).hexdigest(),canonical=data,quantification_status=bundle.quantification_status,inference_applicability='not_evaluable')
        else:
            import pandas as pd
            events=pd.read_csv(a.events,sep='\t');checks=pd.read_csv(a.checks,sep='\t');profiles=pd.read_csv(a.profiles,sep='\t');rows=[]
            for _,e in events.iterrows():
                f=profiles[profiles.candidate_id.eq(e.candidate_id)];c=checks[checks.candidate_id.eq(e.candidate_id)].to_dict('records')
                rows.append(from_phase0_record(e.candidate_id,c,int(f.terminal_value.notna().sum()),int(f.adjusted_value.notna().sum())).model_dump())
            result=dict(status='AXES_PROJECTION_ONLY_NO_REANALYSIS',records=rows)
        atomic_create(a.out,(json.dumps(result,indent=2,ensure_ascii=False)+'\n').encode());return 0
    except (ValueError,OSError) as e:print(str(e),file=sys.stderr);return 2
if __name__=='__main__':raise SystemExit(main())
