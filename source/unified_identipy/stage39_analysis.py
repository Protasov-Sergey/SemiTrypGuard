"""Descriptive advanced motif analysis over the unchanged Stage 3.8 reader."""
from collections import Counter, defaultdict
from dataclasses import asdict, replace
import io
import json
import math
import zipfile

from .stage35_reader import parse_motif
from .stage37_reader import ProtocolSettings
from .stage38_preflight import validate_motif_exploration


def ratio(a, b):
    return a / b if b else None


def conditional_pairs(rows):
    """Conditional prevalence ratios from actual joint counts, not independence."""
    out = []
    for side in ('P1', 'P1_prime'):
        totals = defaultdict(lambda: [0, 0.0])
        for r in rows:
            t = totals[r[side]]
            t[0] += r['observed_sites']; t[1] += r['expected_sites_exact']
        for r in rows:
            o, e = totals[r[side]]
            p = ratio(r['observed_sites'], o)
            q = ratio(r['expected_sites_exact'], e)
            out.append(dict(motif=r['motif'], conditioned_on=side,
                fixed_residue=r[side], observed_sites=r['observed_sites'],
                expected_sites_exact=r['expected_sites_exact'],
                observed_parent_sites=o, expected_parent_weight=e,
                observed_conditional_fraction=p, reference_conditional_fraction=q,
                conditional_difference_pp=100*(p-q) if p is not None and q is not None else None,
                conditional_ratio=ratio(p,q) if p is not None and q is not None else None))
    return out


def rank_pairs(rows, minimum=3, metric='difference_percentage_points', minimum_expected=0.0):
    metrics = {'observed_sites', 'observed_to_expected_ratio', 'difference_percentage_points', 'absolute_difference'}
    if metric not in metrics or type(minimum) is not int or minimum < 0 or not math.isfinite(minimum_expected) or minimum_expected < 0:
        raise ValueError('Invalid ranking settings')
    def value(r):
        v = r['difference_percentage_points'] if metric == 'absolute_difference' else r[metric]
        return abs(v) if metric == 'absolute_difference' and v is not None else v
    return sorted((r for r in rows if r['observed_sites'] >= minimum and r['expected_sites_exact'] >= minimum_expected and value(r) is not None), key=lambda r: (-value(r), r['motif']))


def contributions(sites):
    """Observed support only; exact source proteins and identical local windows."""
    if len({r['site_id'] for r in sites}) != len(sites):
        raise ValueError('Duplicate physical site')
    n = len(sites)
    proteins, windows = defaultdict(list), defaultdict(list)
    for r in sites:
        proteins[(r['protein_id'], r['reference_source_id'])].append(r)
        windows[r['left_flank'] + '|' + r['right_flank']].append(r)
    p = [dict(protein_id=k[0], reference_source_id=k[1], accession=rs[0]['accession'], observed_sites=len(rs), fraction=len(rs)/n) for k,rs in sorted(proteins.items())]
    w = [dict(window=k, observed_sites=len(rs), source_scoped_proteins=len({(r['protein_id'],r['reference_source_id']) for r in rs}), fraction=len(rs)/n) for k,rs in sorted(windows.items())]
    p.sort(key=lambda r: (-r['observed_sites'], r['protein_id'],r['reference_source_id']))
    w.sort(key=lambda r: (-r['observed_sites'], r['window']))
    return p,w


def scenario_settings(base, sensitivity=True):
    out = [('baseline', base)]
    if sensitivity:
        out.extend([('toggle_KR_before_P',replace(base,allow_preproline=not base.allow_preproline)),('toggle_proximity',replace(base,match_tryptic_proximity=not base.match_tryptic_proximity))])
    return out


def analyze(model, query, settings, protein_query=None, hide_decoys=True, sensitivity=True, compute=None):
    query = parse_motif(query)
    if query is None: raise ValueError('Enter a bond-anchored motif')
    scenarios = scenario_settings(settings,sensitivity)
    results = {}; summaries=[]; conditional=[]; pairs=[]; proteins=[]; windows=[]; sites=[]; exclusions=[]; opportunity_proteins=[]; observed_profiles=[]; reference_profiles=[]; position_rows=[]; overlap=[]
    for name, config in scenarios:
        for cls in ('semi_N','semi_C'):
            if compute is None:
                catalog=model.motif_catalog(event_class=cls,protein_query=protein_query,hide_decoys=hide_decoys)
                r=model.explore_motifs(catalog,config,query)
            else:
                r=compute(cls,config,query)
            validate_motif_exploration(r)
            if r['inspected_motif'] != query or r['filters'] != dict(event_class=cls, protein_query=protein_query, motif=None, hide_decoys=hide_decoys) or r['protocol_settings'] != asdict(config):
                raise ValueError('Result scope mismatch')
            results[(name,cls)] = r
            scope=dict(scenario=name,event_class=cls)
            pr,wr=contributions(r['matching_sites'])
            summaries.append(dict(**scope, **asdict(config), motif=query,
                full_window_sites=r['n_full_window_sites_before_eligibility'], eligible_sites=r['n_eligible_observed_sites'], excluded_sites=r['n_excluded_observed_sites'], reference_bonds=r['n_reference_bonds'],
                observed_sites=r['n_query_observed_sites'], expected_weight=r['expected_query_sites_exact'], observed_fraction=r['observed_query_fraction'], expected_fraction=r['expected_query_fraction'], difference_pp=r['query_difference_percentage_points'], observed_expected_ratio=r['query_observed_to_expected_ratio'],
                motif_proteins=len(pr), distinct_windows=len(wr), top_protein_fraction=pr[0]['fraction'] if pr else None, top_window_fraction=wr[0]['fraction'] if wr else None))
            for dest, rows in ((conditional,conditional_pairs(r['pair_rows'])),(pairs,r['pair_rows']),(proteins,pr),(windows,wr),(sites,r['matching_sites']),(exclusions,r['excluded_sites']),(opportunity_proteins,r['protein_opportunities']),(observed_profiles,r['observed_profile']),(reference_profiles,r['reference_profile']),(position_rows,r['position_rows'])):
                dest.extend(dict(row,**scope) for row in rows)
        a,b=({s['site_id'] for s in results[(name,c)]['matching_sites']} for c in ('semi_N','semi_C'))
        overlap.append(dict(scenario=name,semi_N_only=len(a-b),semi_C_only=len(b-a),shared_physical_sites=len(a&b),union_sites=len(a|b)))
    return dict(query=query,settings=asdict(settings),protein_query=protein_query,hide_decoys=hide_decoys,sensitivity=sensitivity,results=results,tables=dict(summary=summaries,conditional_pairs=conditional,pair_comparison=pairs,protein_contributions=proteins,window_contributions=windows,matching_sites=sites,excluded_sites=exclusions,protein_opportunities=opportunity_proteins,orientation_overlap=overlap,observed_profiles=observed_profiles,reference_profiles=reference_profiles,position_comparison=position_rows))


def export_zip(model, result):
    metadata=dict(stage='3.9',source_sqlite_sha256=model.expected_sha,scientific_revision=model.revision,query=result['query'],baseline_settings=result['settings'],protein_query=result['protein_query'],hide_decoys=result['hide_decoys'],sensitivity=result['sensitivity'],data_type='identification_only',inferential_status='descriptive_only',limitations=['Sequence eligibility is not empirical MS observability or a calibrated null.', 'Conditional ratios are not statistical interaction tests.', 'Orientation classes are not independent replicates.', 'Protein contributions describe observed counts only; identical local windows do not establish homology or shared evidence.', 'Scenario denominators and site populations can differ.'])
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('manifest.json',json.dumps(metadata,indent=2,allow_nan=False))
        for name,rows in result['tables'].items():
            # Stage 3.8 CSV exporter uses first row's keys. Normalize union here.
            cols=list(dict.fromkeys(k for row in rows for k in row))
            flat=[{k:r.get(k) for k in cols} for r in rows]
            z.writestr(name+'.csv',model.export_csv(flat).encode('utf-8-sig'))
            z.writestr(name+'.json',json.dumps({'metadata':metadata,'records':rows},ensure_ascii=False,allow_nan=False))
    return buf.getvalue()
