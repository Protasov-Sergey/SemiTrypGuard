#!/usr/bin/env python3
"""Frozen real-data acceptance: two input paths, separate fully specific control."""
import argparse,json,sys,sqlite3,math
from pathlib import Path
from stg_identification_intake import sha,req,unpack_recovery,recovery,params,parse_fp_rule
from stg_universal_native import create_store
HERE=Path(__file__).resolve().parent

def reader_check(stage50,report,advanced=False):
    sys.path[:0]=[str(HERE/'universal_ui'),str(stage50/'product_ui'),str(stage50)]
    from stage38_viewmodel import MotifExplorerViewModel
    from stage37_reader import ProtocolSettings
    from stage39_analysis import analyze,export_zip
    from stage39_preflight import validate
    model=MotifExplorerViewModel(report['db'],report['sha256'],report['revision']);overview=model.overview()
    req(overview['run_ids']==report['runs'],'Reader run scope');req(all(overview['counts'][k]==report['counts'][k] for k in ('site','event','evidence','psm')),'Reader counts');req(all(v==0 for v in model.atlas.relation_audit().values()),'Reader relation audit')
    checks={}
    for cls in ('semi_N','semi_C'):
        c=model.motif_catalog(event_class=cls);expected=report['event_classes'].get(cls,0);req(len(c['records'])==expected,'Motif catalog denominator');checks[cls]={'sites':len(c['records']),'full_windows':c['n_full_window_sites']}
    if advanced:
        p=report['parameters'];r=p['reference_defaults'];cfg=ProtocolSettings(r['min_length'],r['max_length'],r['max_missed_cleavages'],p['digestion']['nocut']=='',True,True,p['digestion']['clip_nterm_m']);result=analyze(model,'F|S',cfg,sensitivity=True);validate(result);checks['advanced']={'settings':result['settings'],'summary':result['tables']['summary']};out=Path(report['db']).parent/'advanced.zip';out.write_bytes(export_zip(model,result));checks['advanced']['sha256']=sha(out)
    req(sha(report['db'])==report['sha256'],'Reader changed SQLite');return checks

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage50',type=Path,required=True);p.add_argument('--archive',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--skip-advanced',action='store_true');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    expected=json.loads((HERE/'EXPECTED_REAL_INTAKE.json').read_text());req(sha(a.archive)==expected['recovery_sha256'],'Recovery archive mismatch')
    src=a.out/'source';src.mkdir();unpack_recovery(a.archive,src);norm=a.out/'normalized';norm.mkdir();req(recovery(a.archive,norm)==0,'Intake failed');req(json.loads((norm/'report.json').read_text())==expected,'Intake report differs')
    fas=next(src.glob('*.fas'));req(sha(fas)==expected['fasta_sha256'],'FASTA hash mismatch');semi_params=params(src/'fragger_effective_0.params');r=parse_fp_rule(semi_params);req(semi_params['num_enzyme_termini']=='1','Expected semi-specific search')
    full_params=params(src/'original.workflow');keys={k:full_params['msfragger.'+k] for k in ('search_enzyme_cut_1','search_enzyme_nocut_1','search_enzyme_sense_1','search_enzyme_name_2','search_enzyme_cut_2','clip_nTerm_M','num_enzyme_termini')};keys['clip_nTerm_M']={'true':'1','false':'0'}.get(keys['clip_nTerm_M'],keys['clip_nTerm_M']);rf=parse_fp_rule(keys);req(keys['num_enzyme_termini']=='2','Expected full-specific search')
    def defaults(d,prefix=''):
        return {'min_length':int(d[prefix+'digest_min_length']),'max_length':int(d[prefix+'digest_max_length']),'max_missed_cleavages':int(d[prefix+'allowed_missed_cleavage_1']),'origin':'recorded effective parameters' if not prefix else 'recorded original workflow (historical effective settings unverified)'}
    rs=defaults(semi_params);rf_defaults=defaults(full_params,'msfragger.');decoy='rev_';semi=[('semi_Control_1',src/'Control_1.psm.tsv'),('semi_Control_10',src/'Control_10.psm.tsv')]
    for rid,f in semi: req(sha(f)==expected['tables'][rid]['source_sha256'],'Semi PSM hash')
    req(sha(src/'fully_specific_Control_1.psm.tsv')==expected['tables']['full_Control_1']['source_sha256'],'Full PSM hash')
    direct=create_store(a.stage50,fas,semi,a.out/'direct',r,1,decoy,'fragpipe',rs);print('DIRECT NATIVE:',json.dumps({k:direct[k] for k in ('counts','event_classes','semi_sites','revision')}),flush=True)
    req(direct['counts']['psm']==106567 and direct['semi_sites']==1310 and direct['event_classes']['semi_N']+direct['event_classes']['semi_C']==1329,'Direct semi baseline mismatch')
    req(direct['proof']['evidence_by_class']['semi_N']==1987 and direct['proof']['evidence_by_class']['semi_C']==425 and direct['proof']['statuses']['primary_ntt_disagreement']==198,'Direct semi evidence mismatch')
    for rid,f in semi: req(sha(norm/(rid+'.universal.tsv'))==expected['tables'][rid]['universal_sha256'],'Universal source hash')
    uv=create_store(a.stage50,fas,[(rid,norm/(rid+'.universal.tsv')) for rid,_ in semi],a.out/'universal',r,1,decoy,'universal',rs);req(uv['revision']==direct['revision'] and uv['proof']==direct['proof'] and uv['counts']==direct['counts'],'Direct/Universal equivalence failed');print('DIRECT / UNIVERSAL: SCIENTIFIC EQUIVALENCE PASS',flush=True)
    control=create_store(a.stage50,fas,[('full_Control_1',src/'fully_specific_Control_1.psm.tsv')],a.out/'control',rf,2,decoy,'fragpipe',rf_defaults);req(control['counts']['psm']==52886 and control['semi_sites']==0 and control['proof']['statuses']['primary_concordant']==52886,'Full control failed');print('FULL CONTROL: PASS',flush=True)
    checks=reader_check(a.stage50,direct,not a.skip_advanced);checks['control']=reader_check(a.stage50,control);req(sha(a.archive)==expected['recovery_sha256'],'Source changed');local=json.loads((HERE/'EXPECTED_NATIVE_LOCAL.json').read_text())
    for key,actual in [('direct',direct),('universal',uv),('control',control)]:
        req(all(actual[k]==v for k,v in local[key].items()),'Local native reference mismatch: '+key)
    req(all(checks[k]==v for k,v in local['reader'].items()),'Local reader reference mismatch')
    if not a.skip_advanced:
        req(checks['advanced']['settings']==local['advanced_settings'],'Local advanced settings mismatch')
        for left,right in zip(checks['advanced']['summary'],local['advanced_summary'],strict=True):
            req(set(left)==set(right),'Advanced summary columns mismatch')
            req(all(math.isclose(left[k],v,rel_tol=1e-10,abs_tol=1e-10) if isinstance(v,float) and isinstance(left[k],(int,float)) else left[k]==v for k,v in right.items()),'Local advanced summary mismatch')
    report={'status':'PASS_NATIVE_PRIMARY_ONLY','direct':direct,'universal':uv,'control':control,'reader_checks':checks,'group_variable':semi_params['group_variable'],'intake_report_exact_match':True,'local_native_reference_match':True,'limitations':['Reported primary coordinates only; alternatives kept separately.','No recalibrated FDR, event-level inference or quantitative support.','Protocol reference uses sequence length/missed cleavages and N-terminal clipping, not mass range or MS response.']};(a.out/'native_acceptance.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n');print('REAL NATIVE ACCEPTANCE: PASS',flush=True)
if __name__=='__main__':main()
