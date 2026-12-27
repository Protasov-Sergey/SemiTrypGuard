"""Independent QC axes with required/optional checks and explicit warning/unknown flags."""
from pydantic import Field
from .models import Status,Model

class AxisDetail(Model):
    status:Status
    has_warning:bool
    has_not_evaluable:bool
    required_checks:list[str]
    optional_checks:list[str]
    reason_codes:list[str]
class QCAxes(Model):
    candidate_id:str
    mapping_status:Status
    geometry_status:Status
    raw_quant_status:Status
    reference_status:Status
    quant_status:Status
    design_support_status:Status
    stability_status:Status
    inference_applicability:Status='not_evaluable'
    biological_attribution:Status='not_evaluable'
    policy_version:str='axes-0.1.1-rc1'
    axis_details:dict[str,AxisDetail]

def combine_within_axis(values):
    s=set(values)
    return 'fail' if 'fail' in s else 'not_evaluable' if not s or 'not_evaluable' in s else 'warn' if 'warn' in s else 'pass'

def from_phase0_record(candidate_id,checks,terminal_observed:int,adjusted_observed:int):
    policies={c['policy_version'] for c in checks if c.get('policy_version')}
    if len(policies)>1:raise ValueError('mixed QC policy scope')
    d={}
    for c in checks:
        if c['check_id'] in d:raise ValueError('duplicate QC check in candidate/policy scope: '+c['check_id'])
        d[c['check_id']]=c['status']
    specs={
        'mapping_status':(['mapping'],[]),
        'geometry_status':(['geometry'],[]),
        'reference_status':(['reference_identity','reference_support','bond_exclusion'],['reference_common_bias']),
        'design_support_status':(['group_support','point_design','plex_coverage','reporter_coverage'],['dependence_scope']),
        'stability_status':(['LOBO_coverage'],[]),
    }
    result={};details={}
    for axis,(required,optional) in specs.items():
        values=[d.get(k,'not_evaluable') for k in required]
        status=combine_within_axis(values);allvalues=values+[d[k] for k in optional if k in d]
        result[axis]=status
        details[axis]=AxisDetail(status=status,has_warning='warn' in allvalues,has_not_evaluable='not_evaluable' in allvalues,required_checks=required,optional_checks=optional,reason_codes=[k.upper()+('_MISSING' if k not in d else '_'+d[k].upper()) for k in [*required,*optional] if d.get(k)!='pass'])
    for axis,n,key in [('raw_quant_status',terminal_observed,'TERMINAL_OBSERVED'),('quant_status',adjusted_observed,'ADJUSTED_OBSERVED')]:
        status='pass' if n else 'not_evaluable';result[axis]=status
        details[axis]=AxisDetail(status=status,has_warning=False,has_not_evaluable=not bool(n),required_checks=[key],optional_checks=[],reason_codes=[key if n else key+'_NONE'])
    for axis,reason in [('inference_applicability','NO_APPROVED_BACKEND'),('biological_attribution','NO_ORTHOGONAL_BIOLOGICAL_VALIDATION')]:
        result[axis]='not_evaluable';details[axis]=AxisDetail(status='not_evaluable',has_warning=False,has_not_evaluable=True,required_checks=[reason],optional_checks=[],reason_codes=[reason])
    return QCAxes(candidate_id=candidate_id,**result,axis_details=details)
