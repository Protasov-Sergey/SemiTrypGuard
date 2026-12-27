"""Typed canonical identification/quantification contract for scientific review."""
from decimal import Decimal
from typing import Literal,Self
from pydantic import BaseModel,ConfigDict,Field,model_validator

Status=Literal['pass','warn','fail','not_evaluable']
Digest=str
SCHEMA_VERSION='0.1.0-foundation-rc3'
class Model(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False,revalidate_instances='always')
class Source(Model):
    source_id:str
    sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    label:str
    format:str
    software:str
    version:str|None=None
    parameters_sha256:str|None=Field(default=None,pattern=r'^[0-9a-f]{64}$')
class ReferenceFASTA(Model):
    reference_id:str
    source_id:str
    sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    scope_statement:str=Field(min_length=1)
class ValidationRun(Model):
    validation_run_id:str
    source_ids:list[str]=Field(min_length=1)
    input_run_ids:list[str]=Field(min_length=1)
    software:str=Field(min_length=1)
    version:str=Field(min_length=1)
    parameters_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    provenance_source_ids:list[str]=Field(min_length=1)
class FDRFamily(Model):
    fdr_family_id:str
    validation_run_id:str
    entity_level:Literal['psm','peptide','protein','protein_group']
    input_run_ids:list[str]=Field(min_length=1)
    entity_ids:list[str]=Field(min_length=1)
    membership_status:Literal['complete','partial','unknown']
    scope_statement:str=Field(min_length=1)
class MappingOperation(Model):
    operation_id:str
    reference_id:str
    input_run_ids:list[str]=Field(min_length=1)
    basis:Literal['search_fasta_verification','independent_remapping']
    software:str=Field(min_length=1)
    version:str=Field(min_length=1)
    parameters_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    provenance_source_ids:list[str]=Field(min_length=1)
class Transform(Model):
    transform_id:str
    rule:str=Field(min_length=1)
    software:str=Field(min_length=1)
    version:str=Field(min_length=1)
    parameters_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    source_ids:list[str]=Field(min_length=1)
class Run(Model):
    run_id:str
    search_reference_id:str|None=None
    native_run_id:str
    source_ids:list[str]
    input_spectra_sha256:str|None=Field(default=None,pattern=r'^[0-9a-f]{64}$')
    fasta_sha256:str|None=Field(default=None,pattern=r'^[0-9a-f]{64}$')
    enzyme_rule:str|None=None
    enzyme_rule_status:Literal['verified_parameters','reported_only','unknown']='unknown'
    native_parameters:dict[str,str]=Field(default_factory=dict)
class Modification(Model):
    native_token:str
    positions1:list[int]=Field(default_factory=list)
    terminal:Literal['peptide_N','peptide_C','protein_N','protein_C']|None=None
    mass_basis:Literal['residue_absolute','terminal_absolute','delta','cv_accession','unknown']
    mass_value:Decimal|None=None
    cv_accession:str|None=None
    localization_status:Literal['localized','ambiguous','unlocalized','unknown']
class Peptidoform(Model):
    peptidoform_id:str
    sequence:str=Field(pattern=r'^[A-Z]+$')
    native_sequence:str
    modifications_raw:list[str]=Field(default_factory=list)
    modifications:list[Modification]=Field(default_factory=list)
    proforma:str|None=None
    proforma_status:Literal['parsed_mass','cv_resolved','unresolved','unmodified']
    conversion_rule:str|None=None
    @model_validator(mode='after')
    def modification_semantics(self)->Self:
        if self.proforma_status=='unmodified' and (self.modifications_raw or self.modifications):raise ValueError('modified input cannot be declared unmodified')
        if self.proforma_status in ['parsed_mass','cv_resolved'] and (not self.proforma or not self.conversion_rule):raise ValueError('ProForma conversion requires representation and rule')
        for m in self.modifications:
            if any(i<1 or i>len(self.sequence) for i in m.positions1):raise ValueError('residue modification position outside peptide; termini are separate')
        return self
class PSM(Model):
    psm_id:str
    source_id:str
    run_id:str
    source_locator:str
    query_locator:str=Field(min_length=1)
    native_psm_id:str|None=None
    native_spectrum_id:str
    reported_scan:str|None=None
    reported_scan_semantics:Literal['native_scan','writer_ordinal','unknown']='unknown'
    true_scan:int|None=None
    true_scan_source:str|None=None
    hit_rank:int=Field(ge=1)
    charge:int=Field(ge=1)
    peptidoform_id:str
    search_scores:dict[str,str]=Field(default_factory=dict)
    upstream_decoy:bool|None=None
    upstream_protein_state:Literal['target','decoy','mixed','unknown']='unknown'
    raw_fields:dict[str,str]=Field(default_factory=dict)
    @model_validator(mode='after')
    def scan_provenance(self)->Self:
        if self.true_scan is not None and not self.true_scan_source:raise ValueError('true_scan requires explicit source/derivation; writer ordinal is not a scan')
        return self
class Protein(Model):
    protein_id:str
    accession_raw:str
    accession:str
    isoform:str|None=None
    fasta_sha256:str|None=Field(default=None,pattern=r'^[0-9a-f]{64}$')
    sequence:str|None=None
    is_decoy:bool|None=None
class ProteinCandidate(Model):
    psm_id:str
    protein_id:str
    reported_role:Literal['primary','alternative','group_member','unknown']
    ordinal:int=Field(ge=0)
class IdentificationEntity(Model):
    entity_id:str
    source_id:str
    native_entity_id:str
    entity_level:Literal['peptide','protein_group']
    source_locator:str
    input_run_ids:list[str]=Field(min_length=1)
    raw_fields:dict[str,str]=Field(default_factory=dict)
class Confidence(Model):
    confidence_id:str
    source_id:str
    source_locator:str
    validation_run_id:str
    entity_level:Literal['psm','peptide','protein','protein_group']
    entity_id:str
    identification_q:float|None=Field(default=None,ge=0,le=1)
    identification_q_uncorrected:float|None=Field(default=None,ge=0,le=1)
    identification_pep:float|None=Field(default=None,ge=0,le=1)
    upstream_score:str|None=None
    fdr_family_id:str
    input_run_ids:list[str]=Field(min_length=1)
    upstream_filter:str|None=None
    raw_fields:dict[str,str]=Field(default_factory=dict)
class Mapping(Model):
    mapping_id:str
    operation_id:str|None=None
    peptidoform_id:str
    protein_id:str
    occurrence:int=Field(ge=0)
    start1:int=Field(ge=1)
    end1:int=Field(ge=1)
    il_equivalent:bool
    verification:Literal['verified_fasta','reported_unverified']
    @model_validator(mode='after')
    def coordinates(self)->Self:
        if self.end1<self.start1:raise ValueError('end1 < start1')
        return self
class Site(Model):
    site_id:str
    protein_id:str
    fasta_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    bond0:int=Field(ge=0)
class Event(Model):
    event_id:str
    source_event_id:str|None=None
    site_id:str
    end_class:Literal['semi_N','semi_C','fully_tryptic_control','native_terminus_control']
class EventEvidence(Model):
    event_id:str
    mapping_id:str
    psm_id:str
    evidence_basis:Literal['reported_and_fasta_verified','independent_remapping']
class Sample(Model):
    sample_id:str
    subject_id:str|None=None
    condition:str|None=None
    plex_id:str|None=None
    channel_id:str|None=None
    technical_replicate:str|None=None
    role:Literal['biological','reference_pool','technical_qc','unknown']
class QuantFeature(Model):
    feature_id:str
    level:Literal['psm_reporter','precursor','peptidoform','peptide','protein']
    peptidoform_id:str|None=None
    charge:int|None=Field(default=None,ge=1)
class Measurement(Model):
    measurement_id:str
    source_id:str
    source_locator:str
    feature_id:str
    sample_id:str
    value:Decimal|None=None
    raw_value:str|None=None
    scale:Literal['linear','log2','log10']
    unit:str=Field(min_length=1)
    observation_status:Literal['observed','missing','unknown']
    missing_reason:str|None=None
    transform_ids:list[str]=Field(default_factory=list)
    @model_validator(mode='after')
    def availability(self)->Self:
        if self.observation_status=='observed' and self.value is None:raise ValueError('observed requires value')
        if self.observation_status!='observed' and (self.value is not None or not self.missing_reason):raise ValueError('missing/unknown requires null value and explicit reason')
        if self.value is not None and not self.value.is_finite():raise ValueError('finite numeric values only')
        return self
class QuantEvidenceLink(Model):
    psm_id:str
    feature_id:str
    link_basis:str
    multiplicity_policy:Literal['evidence_only_no_abundance_expansion']='evidence_only_no_abundance_expansion'
class ParentMembership(Model):
    event_id:str
    reference_feature_id:str
    eligible:bool
    reason:str
    rule_version:str
class QCCheck(Model):
    analysis_run_id:str=Field(min_length=1)
    entity_id:str
    axis:Literal['mapping','geometry','raw_quant','reference','quant','design_support','stability','inference_applicability','biological_attribution']
    check_id:str
    status:Status
    observed:str
    denominator:str|None=None
    reason_code:str
    rule_version:str
    source_ids:list[str]=Field(default_factory=list)
class CanonicalBundle(Model):
    """Publication requires this executable cross-table validator; JSON Schema alone is insufficient."""
    schema_version:Literal['0.1.0-foundation-rc3']='0.1.0-foundation-rc3'
    dataset_id:str
    dataset_kind:Literal['synthetic_contract_fixture','real_identification','real_identification_and_quantification']
    sources:list[Source]
    runs:list[Run]
    reference_fastas:list[ReferenceFASTA]=Field(default_factory=list)
    validation_runs:list[ValidationRun]=Field(default_factory=list)
    fdr_families:list[FDRFamily]=Field(default_factory=list)
    mapping_operations:list[MappingOperation]=Field(default_factory=list)
    transforms:list[Transform]=Field(default_factory=list)
    peptidoforms:list[Peptidoform]
    psms:list[PSM]
    proteins:list[Protein]=Field(default_factory=list)
    protein_candidates:list[ProteinCandidate]=Field(default_factory=list)
    identification_entities:list[IdentificationEntity]=Field(default_factory=list)
    confidences:list[Confidence]=Field(default_factory=list)
    mappings:list[Mapping]=Field(default_factory=list)
    sites:list[Site]=Field(default_factory=list)
    events:list[Event]=Field(default_factory=list)
    event_evidence:list[EventEvidence]=Field(default_factory=list)
    samples:list[Sample]=Field(default_factory=list)
    quant_features:list[QuantFeature]=Field(default_factory=list)
    measurements:list[Measurement]=Field(default_factory=list)
    quant_evidence_links:list[QuantEvidenceLink]=Field(default_factory=list)
    parent_membership:list[ParentMembership]=Field(default_factory=list)
    checks:list[QCCheck]=Field(default_factory=list)
    quantification_status:Literal['available','partial','not_available']='not_available'
    @model_validator(mode='after')
    def relations(self)->Self:
        ids={}
        for table,key in [('sources','source_id'),('runs','run_id'),('peptidoforms','peptidoform_id'),('psms','psm_id'),('proteins','protein_id'),('identification_entities','entity_id'),('confidences','confidence_id'),('mappings','mapping_id'),('sites','site_id'),('events','event_id'),('samples','sample_id'),('quant_features','feature_id'),('measurements','measurement_id')]:
            values=[getattr(x,key) for x in getattr(self,table)]
            if any(not x for x in values) or len(values)!=len(set(values)):raise ValueError('empty/duplicate key in '+table)
            ids[table]=set(values)
        def ref(table,value):
            if value not in ids[table]:raise ValueError('foreign key not found in '+table+': '+value)
        for r in self.runs:
            for src in r.source_ids:ref('sources',src)
        for p in self.psms:ref('sources',p.source_id);ref('runs',p.run_id);ref('peptidoforms',p.peptidoform_id)
        for p in self.protein_candidates:ref('psms',p.psm_id);ref('proteins',p.protein_id)
        for e in self.identification_entities:ref('sources',e.source_id)
        identification_entities={x.entity_id:x for x in self.identification_entities}
        for c in self.confidences:
            ref('sources',c.source_id)
            if c.entity_level=='psm':ref('psms',c.entity_id)
            elif c.entity_level=='protein':ref('proteins',c.entity_id)
            else:
                ref('identification_entities',c.entity_id)
                if identification_entities[c.entity_id].entity_level!=c.entity_level:raise ValueError('identification confidence level mismatch')
        proteins={p.protein_id:p for p in self.proteins};forms={p.peptidoform_id:p for p in self.peptidoforms}
        for m in self.mappings:
            ref('peptidoforms',m.peptidoform_id);ref('proteins',m.protein_id)
            if m.verification=='verified_fasta':
                p=proteins[m.protein_id]
                if not p.sequence or not p.fasta_sha256:raise ValueError('verified mapping requires sequence and FASTA digest')
                query=forms[m.peptidoform_id].sequence;hit=p.sequence[m.start1-1:m.end1]
                if m.il_equivalent:query=query.replace('I','L');hit=hit.replace('I','L')
                if hit!=query:raise ValueError('mapping coordinates do not match sequence')
        for s in self.sites:
            ref('proteins',s.protein_id);p=proteins[s.protein_id]
            if not p.sequence or p.fasta_sha256!=s.fasta_sha256 or s.bond0>len(p.sequence):raise ValueError('site requires matching FASTA and valid bond')
        for e in self.events:ref('sites',e.site_id)
        events={e.event_id:e for e in self.events};sites={s.site_id:s for s in self.sites};maps={m.mapping_id:m for m in self.mappings};psms={p.psm_id:p for p in self.psms}
        for e in self.event_evidence:
            ref('events',e.event_id);ref('mappings',e.mapping_id);ref('psms',e.psm_id)
            event=events[e.event_id];m=maps[e.mapping_id];site=sites[event.site_id]
            if m.peptidoform_id!=psms[e.psm_id].peptidoform_id or m.protein_id!=site.protein_id:raise ValueError('inconsistent PSM/mapping/event evidence join')
            expected=m.start1-1 if event.end_class=='semi_N' else m.end1 if event.end_class=='semi_C' else None
            if expected is not None and expected!=site.bond0:raise ValueError('analytical end and physical bond disagree')
        for f in self.quant_features:
            if f.peptidoform_id is not None:ref('peptidoforms',f.peptidoform_id)
        seen=set()
        for m in self.measurements:
            ref('sources',m.source_id);ref('quant_features',m.feature_id);ref('samples',m.sample_id)
            key=(m.source_id,m.feature_id,m.sample_id)
            if key in seen:raise ValueError('duplicate raw measurement key; no event/protein expansion permitted')
            seen.add(key)
        for l in self.quant_evidence_links:ref('psms',l.psm_id);ref('quant_features',l.feature_id)
        for p in self.parent_membership:ref('events',p.event_id);ref('quant_features',p.reference_feature_id)
        if self.quantification_status=='not_available' and self.measurements:raise ValueError('quantification not_available must not create measurements')
        from .invariants import harden_relations
        harden_relations(self)
        return self
