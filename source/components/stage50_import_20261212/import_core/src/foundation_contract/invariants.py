"""Cross-table invariants. JSON Schema alone is not the publication validator."""
from decimal import Decimal, InvalidOperation


def harden_relations(b):
    def require(ok, message):
        if not ok:
            raise ValueError(message)

    def unique(rows, key, label):
        keys = [key(x) for x in rows]
        require(len(keys) == len(set(keys)), 'duplicate ' + label)

    def members(values, table, label):
        require(bool(values) and len(values) == len(set(values)), 'empty/duplicate ' + label)
        require(set(values) <= set(table), 'unresolved ' + label)

    unique(b.sources,lambda s:s.sha256,'source content alias; reuse one source_id for identical bytes')
    src = {s.source_id: s for s in b.sources}
    runs = {r.run_id: r for r in b.runs}
    psms = {p.psm_id: p for p in b.psms}
    proteins = {p.protein_id: p for p in b.proteins}
    entities = {e.entity_id: e for e in b.identification_entities}
    for table, key in [('reference_fastas','reference_id'), ('validation_runs','validation_run_id'),
                       ('fdr_families','fdr_family_id'), ('mapping_operations','operation_id'),
                       ('transforms','transform_id')]:
        rows = getattr(b, table)
        unique(rows, lambda x: getattr(x,key), table)
        require(all(getattr(x,key).strip() for x in rows), 'empty key in ' + table)
    refs = {x.reference_id:x for x in b.reference_fastas}
    vals = {x.validation_run_id:x for x in b.validation_runs}
    fams = {x.fdr_family_id:x for x in b.fdr_families}
    ops = {x.operation_id:x for x in b.mapping_operations}
    transforms = {x.transform_id:x for x in b.transforms}
    unique(b.reference_fastas, lambda x:x.sha256, 'FASTA digest alias')
    for f in b.reference_fastas:
        require(f.source_id in src and src[f.source_id].sha256 == f.sha256, 'FASTA source digest mismatch')
    for r in b.runs:
        members(r.source_ids, src, 'run sources')
        require((r.fasta_sha256 is None) == (r.search_reference_id is None), 'search FASTA requires reference identity and digest')
        if r.search_reference_id is not None:
            require(r.search_reference_id in refs and refs[r.search_reference_id].sha256 == r.fasta_sha256, 'search FASTA reference mismatch')
    unique(b.psms, lambda p:(p.source_id,p.source_locator), 'PSM source-row identity')
    unique(b.psms, lambda p:(p.source_id,p.run_id,p.query_locator,p.hit_rank), 'PSM query/hit identity')
    for p in b.psms:
        require(p.source_id in runs[p.run_id].source_ids, 'PSM source/run composite FK mismatch')
        require(bool(p.source_locator.strip()) and bool(p.native_spectrum_id.strip()), 'empty PSM source locator/native ID')
    # Output and parameter/log provenance are explicitly distinct from input search sources.
    for v in b.validation_runs:
        members(v.source_ids,src,'validation output sources')
        members(v.input_run_ids,runs,'validation input runs')
        members(v.provenance_source_ids,src,'validation provenance sources')
        require(not set(v.source_ids) & {s for r in b.runs for s in r.source_ids}, 'validation output cannot be a search source')
    for e in b.identification_entities:
        members(e.input_run_ids,runs,'identification entity input runs')
    for f in b.fdr_families:
        require(f.validation_run_id in vals,'unresolved validation run for FDR family')
        v=vals[f.validation_run_id]
        members(f.input_run_ids,runs,'FDR family input runs')
        require(set(f.input_run_ids)<=set(v.input_run_ids),'FDR family outside validation inputs')
        table=psms if f.entity_level=='psm' else proteins if f.entity_level=='protein' else entities
        members(f.entity_ids,table,'FDR family entities')
        for eid in f.entity_ids:
            if f.entity_level=='psm':
                require(psms[eid].run_id in f.input_run_ids,'PSM outside FDR family run scope')
            elif f.entity_level!='protein':
                require(entities[eid].entity_level==f.entity_level and set(entities[eid].input_run_ids)<=set(f.input_run_ids),'family entity level/run mismatch')
                require(entities[eid].source_id in v.source_ids,'family entity not from validation output')
    unique(b.confidences,lambda c:(c.source_id,c.source_locator,c.entity_level,c.entity_id),'confidence entity/row link')
    unique(b.confidences,lambda c:(c.validation_run_id,c.fdr_family_id,c.entity_level,c.entity_id),'confidence family/entity assignment')
    for c in b.confidences:
        require(c.validation_run_id in vals,'unresolved validation run')
        v=vals[c.validation_run_id]
        require(c.source_id in v.source_ids,'confidence source is not validation output')
        require(c.fdr_family_id in fams,'unresolved FDR family')
        f=fams[c.fdr_family_id]
        require(f.validation_run_id==c.validation_run_id and f.entity_level==c.entity_level and c.entity_id in f.entity_ids,'confidence family/entity mismatch')
        members(c.input_run_ids,runs,'confidence input runs')
        require(set(c.input_run_ids)<=set(f.input_run_ids),'confidence outside family run scope')
        if c.entity_level=='psm':
            require(c.input_run_ids==[psms[c.entity_id].run_id],'confidence PSM/run composite FK mismatch')
        elif c.entity_level in ('peptide','protein_group'):
            require(set(c.input_run_ids)==set(entities[c.entity_id].input_run_ids),'confidence entity/run composite FK mismatch')
    for o in b.mapping_operations:
        require(o.reference_id in refs,'unresolved mapping FASTA')
        members(o.input_run_ids,runs,'mapping input runs')
        members(o.provenance_source_ids,src,'mapping provenance sources')
        if o.basis=='search_fasta_verification':
            require(all(runs[r].search_reference_id==o.reference_id for r in o.input_run_ids),'mapping/search FASTA disagreement requires explicit remapping')
    unique([p for p in b.proteins if p.fasta_sha256],lambda p:(p.fasta_sha256,p.accession),'protein FASTA/accession alias')
    for m in b.mappings:
        if m.verification=='verified_fasta':
            require(m.operation_id in ops,'verified mapping requires operation provenance')
            require(proteins[m.protein_id].fasta_sha256==refs[ops[m.operation_id].reference_id].sha256,'mapping FASTA digest disagrees with operation')
        elif m.operation_id is not None:
            require(m.operation_id in ops,'unresolved mapping operation')
    unique(b.mappings,lambda m:(m.operation_id,m.peptidoform_id,m.protein_id,m.start1,m.end1,m.il_equivalent),'mapping occurrence')
    unique(b.sites,lambda s:(s.protein_id,s.fasta_sha256,s.bond0),'physical bond')
    unique(b.events,lambda e:(e.site_id,e.end_class),'analytical event')
    sites={s.site_id:s for s in b.sites}
    events={e.event_id:e for e in b.events}
    maps={m.mapping_id:m for m in b.mappings}
    reported={(p.psm_id,p.protein_id) for p in b.protein_candidates}
    unique(b.protein_candidates,lambda p:(p.psm_id,p.protein_id),'reported protein candidate')
    unique(b.protein_candidates,lambda p:(p.psm_id,p.ordinal),'reported protein ordinal')
    unique(b.event_evidence,lambda e:(e.event_id,e.mapping_id,e.psm_id),'event evidence link')
    for e in b.events:
        site=sites[e.site_id]
        terminal=site.bond0 in (0,len(proteins[site.protein_id].sequence))
        require((e.end_class=='native_terminus_control')==terminal,'native terminal boundaries require native_terminus_control; internal cleavage required otherwise')
        if e.end_class=='fully_tryptic_control':require(any(link.event_id==e.event_id for link in b.event_evidence),'fully_tryptic_control requires verified supporting evidence')
    for e in b.event_evidence:
        m=maps[e.mapping_id]
        site=sites[events[e.event_id].site_id]
        require(m.verification=='verified_fasta','physical-site evidence requires verified FASTA mapping')
        o=ops[m.operation_id]
        require(psms[e.psm_id].run_id in o.input_run_ids,'mapping/PSM run composite FK mismatch')
        if e.evidence_basis=='reported_and_fasta_verified':
            require((e.psm_id,m.protein_id) in reported,'reported physical attribution lacks upstream candidate')
        else:
            require(o.basis=='independent_remapping','independent evidence requires explicit remapping operation')
        if events[e.event_id].end_class=='fully_tryptic_control':
            from .geometry import trypsin_boundaries
            run=runs[psms[e.psm_id].run_id]
            require(run.enzyme_rule_status=='verified_parameters' and run.enzyme_rule=='K/R not before P','fully_tryptic_control requires explicit verified digestion rule')
            require(site.bond0 in (m.start1-1,m.end1),'fully_tryptic_control physical bond must be a peptide boundary')
            require(all(trypsin_boundaries(proteins[m.protein_id].sequence,m.start1,m.end1)),'fully_tryptic_control requires both independently checked enzymatic boundaries')
        if events[e.event_id].end_class=='native_terminus_control':
            require(sites[events[e.event_id].site_id].bond0 in (m.start1-1,m.end1),'native terminus not a peptide boundary')
    for t in b.transforms:
        members(t.source_ids,src,'transform sources')
    for m in b.measurements:
        require(len(m.transform_ids)==len(set(m.transform_ids)),'duplicate transform chain')
        for tid in m.transform_ids:
            require(tid in transforms and m.source_id in transforms[tid].source_ids,'unresolved transform or transform/source mismatch')
        if m.value is not None and m.raw_value is not None:
            try:
                raw=Decimal(m.raw_value)
                same=raw.is_finite() and raw==m.value
            except InvalidOperation:
                same=False
            require(same or bool(m.transform_ids),'raw numeric disagreement requires explicit transform provenance')
    unique(b.quant_evidence_links,lambda x:(x.psm_id,x.feature_id),'quant evidence link')
    unique(b.parent_membership,lambda x:(x.event_id,x.reference_feature_id,x.rule_version),'parent reference membership')
    unique(b.checks,lambda x:(x.analysis_run_id,x.entity_id,x.axis,x.check_id,x.rule_version),'QC check scope')
    for c in b.checks:
        for source in c.source_ids:
            require(source in src,'unresolved QC source')
    if b.quantification_status!='not_available':
        require(bool(b.measurements) and any(m.observation_status=='observed' for m in b.measurements),'quant availability requires observed measurements')
    if b.quantification_status=='available':
        require(all(m.observation_status=='observed' for m in b.measurements),'available means all declared measurements observed; use partial otherwise')
