"""Re-evaluate the preregistered biological motif using the unified native namespace."""
import argparse,json,math
from pathlib import Path
from unified_context import context_for
from unified_native.stage38_viewmodel import MotifExplorerViewModel
from unified_native.stage37_reader import ProtocolSettings
from unified_native.stage41_2_ui import load_bundle
import project_manager as pm

def main():
    p=argparse.ArgumentParser();p.add_argument('--project',type=Path,required=True);a=p.parse_args();c=context_for(a.project)
    model=MotifExplorerViewModel(c.db,c.digest,c.revision)
    with model.atlas.connect() as con:cfg=json.loads(con.execute("SELECT value FROM meta WHERE key='summary'").fetchone()[0])['parameters']
    d=cfg['digestion'];r=cfg['reference_defaults'];settings=ProtocolSettings(min_length=r['min_length'],max_length=r['max_length'],max_missed_cleavages=r['max_missed_cleavages'],allow_preproline=d['nocut']=='',require_nontryptic_boundary=True,match_tryptic_proximity=True,allow_initiator_m_clip=d['clip_nterm_m'])
    output={}
    for cls,n,obs,exp in [('semi_N',5281,54,24.260839453634414),('semi_C',2447,86,11.707172977466628)]:
        catalog=model.motif_catalog(event_class=cls,protein_query=None,motif=None,hide_decoys=True);e=model.explore_motifs(catalog,settings,'DXXD|X')
        v={'n':e['n_eligible_observed_sites'],'observed':e['n_query_observed_sites'],'expected':e['expected_query_sites_exact'],'OE':e['query_observed_to_expected_ratio']};pm.require(v['n']==n and v['observed']==obs and math.isclose(v['expected'],exp,rel_tol=1e-10,abs_tol=1e-10),str(v));output[cls]=v
    m,sites,matches,*_=load_bundle(c.annotation,c.annotation_digest,c.digest,c.revision)
    pm.require(m['summary']['exact_sites']==943 and m['summary']['exact_experimental_physiological_sites']==336,'MEROPS summary mismatch')
    rock={s['site_id'] for s in sites if s['uniprot_accession']=='Q13464' and s['bond0']==1113};pm.require(bool(rock),'ROCK1 absent');pm.require(any(x['site_id'] in rock and x['code']=='C14.003' and x['mapping_status']=='exact_sequence_and_site' for x in matches),'ROCK1 exact caspase-3 missing')
    pm.require(pm.sha(c.db)==c.digest and pm.sha(c.annotation)==c.annotation_digest,'Data modified')
    print(json.dumps({'status':'PASS_BIOLOGICAL_REPRODUCTION','reference':output,'rock1':sorted(rock)},indent=2))
if __name__=='__main__':main()
