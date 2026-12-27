"""Real SQLite preflight and audit archive; source is read-only."""
import argparse,json,math
from pathlib import Path
from time import perf_counter
from native_reader import sha256
from stage37_reader import ProtocolSettings
from stage38_viewmodel import MotifExplorerViewModel
from stage39_analysis import analyze,export_zip


def check(condition):
    if not condition: raise ValueError("Stage 3.9 invariant failed")

def validate(result):
    for (scenario,cls),r in result['results'].items():
        rows=[x for x in result['tables']['conditional_pairs'] if x['scenario']==scenario and x['event_class']==cls]
        check(len(rows)==800)
        for side in ('P1','P1_prime'):
            for aa in 'ACDEFGHIKLMNPQRSTVWY':
                subset=[x for x in rows if x['conditioned_on']==side and x['fixed_residue']==aa]
                check(len(subset)==20)
                for field,parent in [('observed_conditional_fraction','observed_parent_sites'),('reference_conditional_fraction','expected_parent_weight')]:
                    if subset[0][parent]:
                        check(math.isclose(sum(x[field] for x in subset),1,abs_tol=1e-8))
                    else: check(all(x[field] is None for x in subset))
        for table in ('protein_contributions','window_contributions'):
            subset=[x for x in result['tables'][table] if x['scenario']==scenario and x['event_class']==cls]
            check(sum(x['observed_sites'] for x in subset)==r['n_query_observed_sites'])
        check(r['n_eligible_observed_sites']+r['n_excluded_observed_sites']==r['n_full_window_sites_before_eligibility'])
    for row in result['tables']['orientation_overlap']:
        check(row['semi_N_only']+row['semi_C_only']+row['shared_physical_sites']==row['union_sites'])


def main():
    p=argparse.ArgumentParser(); p.add_argument('--db',required=True);p.add_argument('--sha256',required=True);p.add_argument('--revision',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--motif',default='F|S');p.add_argument('--baseline-only',action='store_true'); a=p.parse_args(); start=perf_counter()
    if a.output.exists(): raise FileExistsError(a.output)
    if sha256(a.db)!=a.sha256: raise ValueError('Source checksum mismatch')
    model=MotifExplorerViewModel(a.db,a.sha256,a.revision)
    result=analyze(model,a.motif,ProtocolSettings(),sensitivity=not a.baseline_only)
    validate(result)
    bundle=export_zip(model,result)
    if sha256(a.db)!=a.sha256: raise ValueError('Source changed')
    with a.output.open('xb') as f: f.write(bundle)
    print(json.dumps(dict(stage='3.9_dev_preflight',source_sha256_unchanged=True,scientific_revision=model.revision,query=result['query'],summary=result['tables']['summary'],orientation_overlap=result['tables']['orientation_overlap'],conditional_invariants=True,contribution_invariants=True,export_sha256=sha256(a.output),duration_seconds=round(perf_counter()-start,3)),indent=2,allow_nan=False))
    print('STAGE 3.9 READ-ONLY ADVANCED MOTIF PREFLIGHT: PASS')

if __name__=='__main__': main()
