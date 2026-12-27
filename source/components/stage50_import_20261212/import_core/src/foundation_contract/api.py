"""Typed native adapter boundary; no native parser is claimed by this checkpoint."""
from pathlib import Path
from typing import Protocol, Literal, Self

ReasonCode=Literal["SOURCE_RUN_MISMATCH","DUPLICATE_ROW","TITLE_COLLISION","UNRESOLVED_LINK","FASTA_MISMATCH","UNSUPPORTED_FORMAT","MISSING_INPUT","INVALID_VALUE","UNVERIFIED_MAPPING","UPSTREAM_SCOPE_UNKNOWN","QUANT_NOT_AVAILABLE","CONTRACT_VIOLATION","BASENAME_COLLISION","UNKNOWN_MODIFICATION","ENZYME_CONFLICT","ROW_IMPORTED","UPSTREAM_EXCLUDED","CONSTRUCTED_METADATA"]
import hashlib,json
from pydantic import Field, model_validator
from .models import CanonicalBundle, Model

class ImportRequest(Model):
    run_manifest:Path
    output_directory:Path
    source_policy:Literal['read_only']='read_only'
class Diagnostic(Model):
    code:ReasonCode
    severity:Literal['info','warning','error']
    source_id:str|None
    source_locator:str|None
    message:str=Field(min_length=1)
class RowDisposition(Model):
    source_id:str
    source_locator:str=Field(min_length=1)
    unit:Literal['query','psm_hit','validation_row','protein_record','measurement','metadata']
    disposition:Literal['retained','excluded','quarantined','rejected']
    entity_ids:list[str]
    reason_codes:list[ReasonCode]=Field(min_length=1)
class SourceLedger(Model):
    source_id:str
    unit:Literal['query','psm_hit','validation_row','protein_record','measurement','metadata']
    expected_rows:int=Field(ge=0)
    retained:int=Field(ge=0)
    excluded:int=Field(default=0,ge=0)
    quarantined:int=Field(ge=0)
    rejected:int=Field(ge=0)
    complete_input:bool
class UnresolvedLink(Model):
    source_id:str
    source_locator:str
    target_type:str
    raw_target:str
    reason_code:Literal['UNRESOLVED_LINK','TITLE_COLLISION','FASTA_MISMATCH','SOURCE_RUN_MISMATCH']
    required_for_commit:bool
class ImportProvenance(Model):
    adapter_name:str=Field(min_length=1)
    adapter_version:str=Field(min_length=1)
    code_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    manifest_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    input_sha256:dict[str,str]
    parameter_sha256:dict[str,str]
    software_versions:dict[str,str]
    validation_policy:str=Field(min_length=1)
class ImportResult(Model):
    status:Literal['complete','accepted_subset','incomplete','failed']
    bundle:CanonicalBundle|None
    source_ledgers:list[SourceLedger]
    row_dispositions:list[RowDisposition]
    unresolved_links:list[UnresolvedLink]
    diagnostics:list[Diagnostic]
    provenance:ImportProvenance
    analysis_revision:str|None=Field(pattern=r'^[0-9a-f]{64}$')

    @model_validator(mode='after')
    def accounting(self)->Self:
        keys=[(r.source_id,r.unit,r.source_locator) for r in self.row_dispositions]
        if len(keys)!=len(set(keys)):raise ValueError('duplicate row disposition identity')
        ledgerkeys=[(x.source_id,x.unit) for x in self.source_ledgers]
        if len(ledgerkeys)!=len(set(ledgerkeys)):raise ValueError('duplicate source/unit ledger')
        known=set(self.provenance.input_sha256)
        if known!={x.source_id for x in self.source_ledgers}:raise ValueError('every input source needs ledger')
        for value in [*self.provenance.input_sha256.values(),*self.provenance.parameter_sha256.values()]:
            if len(value)!=64 or any(c not in '0123456789abcdef' for c in value):raise ValueError('invalid provenance digest')
        for r in self.row_dispositions:
            if (r.source_id,r.unit) not in ledgerkeys:raise ValueError('row has no source/unit ledger')
        for l in self.source_ledgers:
            rows=[x for x in self.row_dispositions if (x.source_id,x.unit)==(l.source_id,l.unit)]
            if l.expected_rows!=len(rows) or l.expected_rows!=l.retained+l.excluded+l.quarantined+l.rejected:raise ValueError('row count conservation failed')
            if any(sum(x.disposition==d for x in rows)!=getattr(l,d) for d in ['retained','excluded','quarantined','rejected']):raise ValueError('disposition counts disagree')
        for x in [*self.unresolved_links,*self.diagnostics]:
            if x.source_id is not None and x.source_id not in known:raise ValueError('audit source unresolved')
        if self.bundle is not None:
            if {x.source_id:x.sha256 for x in self.bundle.sources}!=self.provenance.input_sha256:raise ValueError('bundle/provenance input digest disagreement')
            ids={getattr(x,k) for t,k in [('psms','psm_id'),('identification_entities','entity_id'),('proteins','protein_id'),('confidences','confidence_id'),('measurements','measurement_id'),('reference_fastas','reference_id'),('sources','source_id')] for x in getattr(self.bundle,t)}
            for row in self.row_dispositions:
                if row.disposition=='retained' and (not row.entity_ids or not set(row.entity_ids)<=ids):raise ValueError('retained row needs resolvable canonical entities')
        if self.bundle is not None:
            for table,key,unit in [('psms','psm_id','psm_hit'),('confidences','confidence_id','validation_row'),('identification_entities','entity_id','validation_row'),('measurements','measurement_id','measurement')]:
                for entity in getattr(self.bundle,table):
                    matches=[row for row in self.row_dispositions if row.disposition=='retained' and row.unit==unit and row.source_id==entity.source_id and row.source_locator==entity.source_locator and getattr(entity,key) in row.entity_ids]
                    if len(matches)!=1:raise ValueError('canonical entity lacks unique retained source-row lineage: '+getattr(entity,key))
        if self.status in ['complete','accepted_subset']:
            subset=any(l.excluded or l.quarantined or l.rejected for l in self.source_ledgers)
            if subset != (self.status=='accepted_subset'):raise ValueError('accepted_subset must explicitly declare audited exclusions/quarantines/rejections')
            if self.bundle is None or any(not l.complete_input for l in self.source_ledgers) or any(x.required_for_commit for x in self.unresolved_links) or any(x.severity=='error' for x in self.diagnostics):raise ValueError('incomplete input cannot publish successful revision')
            if self.analysis_revision!=revision(self.bundle):raise ValueError('revision not equal to canonical digest')
        elif self.analysis_revision is not None:raise ValueError('unsuccessful import must not publish revision')
        return self

def publish_import_result(path:Path,result:ImportResult):
    from .atomic import atomic_create
    checked=ImportResult.model_validate_json(result.model_dump_json())
    if checked.status not in ['complete','accepted_subset']:raise ValueError('only complete audited imports can publish')
    atomic_create(path,(checked.model_dump_json(indent=2)+'\n').encode())

def revision(bundle:CanonicalBundle)->str:
    return hashlib.sha256(json.dumps(bundle.model_dump(mode='json'),sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

class IdentiPyAdapter(Protocol):
    def inspect(self,request:ImportRequest)->list[Diagnostic]:...
    def import_identifications(self,request:ImportRequest)->ImportResult:...
class ScavagerAdapter(Protocol):
    def inspect(self,request:ImportRequest)->list[Diagnostic]:...
    def import_validation(self,request:ImportRequest)->ImportResult:...
class LinkedIdentificationImporter(Protocol):
    def link(self,search:ImportResult,validation:ImportResult,request:ImportRequest)->ImportResult:...
class QuantAdapter(Protocol):
    def attach(self,identification:ImportResult,request:ImportRequest)->ImportResult:...
