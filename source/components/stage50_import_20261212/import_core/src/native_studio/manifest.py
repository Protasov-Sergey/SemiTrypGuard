"""Shared-validation intake. The file graph describes scope, never estimates FDR."""
import json
from pathlib import Path
from typing import Literal
from pydantic import Field,model_validator
from .common import Model,NativeRequest,NativeError,digest,dump

KEY=r'^[A-Za-z0-9_-]{1,128}$'
class SourceSpec(Model):
 key:str=Field(pattern=KEY)
 path:Path
 sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
 role:Literal['pepxml','psms_full','psms_filtered','fasta','log','command','input_list','peptide','protein','protein_group','done','union_psms']
class RunSpec(Model):
 run_id:str=Field(pattern=KEY)
 pepxml:str
 psms_full:str
 psms_filtered:str
 fasta:str
 supplied_reference_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
 auxiliary:list[str]=Field(default_factory=list)
class UnionSpec(Model):
 source:str
 format:Literal['explicit-column-contract-1']='explicit-column-contract-1'
 columns:dict[str,str]
 aliases:dict[str,str]
 @model_validator(mode='after')
 def check(self):
  if set(self.columns)!={'source_alias','spectrum','assumed_charge','peptide','modifications','q','q_uncorrected','PEP'}:raise ValueError('complete explicit union columns required')
  if len(set(self.columns.values()))!=len(self.columns):raise ValueError('duplicate union column mapping')
  return self
class InvocationSpec(Model):
 invocation_id:str=Field(pattern=KEY)
 log:str
 command:str
 input_list:str
 member_bindings:dict[str,str]
 missing_policy:Literal['declare_external','require_all']='declare_external'
 provenance_kind:Literal['historical_source_documents','constructed_contract_fixture']='historical_source_documents'
 union:UnionSpec|None=None
class MultiRequest(Model):
 schema_version:Literal['native-intake-2']='native-intake-2'
 files:list[SourceSpec]
 runs:list[RunSpec]
 invocations:list[InvocationSpec]
 decoy_prefix:str='DECOY_'
 allow_row_quarantine:bool=False
 mapping_cache_entries:int=Field(default=2048,ge=1,le=8192)
 @model_validator(mode='after')
 def graph(self):
  files={f.key:f for f in self.files};runs={r.run_id:r for r in self.runs}
  if not files or len(files)!=len(self.files):raise ValueError('empty/duplicate source keys')
  if not runs or len(runs)!=len(self.runs):raise ValueError('empty/duplicate run IDs')
  if not self.invocations or len({i.invocation_id for i in self.invocations})!=len(self.invocations):raise ValueError('empty/duplicate invocation IDs')
  used=set();owners={};references=set();xmls=set();documents=set();assigned=[]
  def role(key,expected):
   if key not in files or files[key].role not in expected:raise ValueError('source role/link mismatch: '+key)
   used.add(key);return files[key]
  for r in self.runs:
   for key,expected in [(r.pepxml,['pepxml']),(r.psms_full,['psms_full']),(r.psms_filtered,['psms_filtered'])]:
    f=role(key,expected)
    if owners.setdefault(f.sha256,r.run_id)!=r.run_id:raise ValueError('physical identification source reused across search runs')
   h=files[r.pepxml].sha256
   if h in xmls:raise ValueError('duplicate physical pepXML run')
   xmls.add(h);fa=role(r.fasta,['fasta']);references.add(fa.sha256)
   if fa.sha256!=r.supplied_reference_sha256:raise ValueError('FASTA binding SHA mismatch')
   for key in r.auxiliary:
    f=role(key,['peptide','protein','protein_group','done'])
    # Completion markers describe validation execution, not run-scoped identifications.
    if f.role!='done' and owners.setdefault(f.sha256,r.run_id)!=r.run_id:raise ValueError('auxiliary source reused across runs')
  if len(references)!=1:raise ValueError('one supplied reference required; independent remapping is a separate operation')
  for i in self.invocations:
   for key,expected in [(i.log,['log']),(i.command,['command']),(i.input_list,['input_list'])]:role(key,expected)
   signature=tuple(files[k].sha256 for k in [i.log,i.command,i.input_list])
   if signature in documents:raise ValueError('same validation provenance documents cannot create independent invocations')
   documents.add(signature)
   if not i.member_bindings or len(set(i.member_bindings.values()))!=len(i.member_bindings):raise ValueError('empty/duplicate observed membership')
   for path,rid in i.member_bindings.items():
    if rid not in runs:raise ValueError('unknown observed run')
    if Path(path).name!=files[runs[rid].pepxml].path.name:raise ValueError('member filename/source mismatch')
    assigned.append(rid)
   if i.union:role(i.union.source,['union_psms'])
  if sorted(assigned)!=sorted(runs):raise ValueError('each observed run needs exactly one invocation')
  used_roles={(files[k].sha256,files[k].role) for k in used}
  if any((f.sha256,f.role) not in used_roles for f in self.files):raise ValueError('unreferenced source entry')
  return self

def read_json(path):
 def unique(pairs):
  d={}
  for k,v in pairs:
   if k in d:raise NativeError('DUPLICATE_JSON_KEY',k)
   d[k]=v
  return d
 return json.loads(Path(path).read_text(),object_pairs_hook=unique)

def load_request(path):
 data=read_json(path)
 if data.get('schema_version','native-intake-1')=='native-intake-2':return MultiRequest.model_validate(data),False
 old=NativeRequest.model_validate(data);files={f.key:f for f in old.files};runs=[];groups={}
 fastas=[f for f in old.files if f.role=='fasta']
 if len({f.sha256 for f in fastas})!=1:raise NativeError('FASTA_COUNT','one supplied reference required')
 fasta=fastas[0]
 for rid in sorted({f.run_id for f in old.files if f.role=='pepxml'}):
  group=[f for f in old.files if f.run_id==rid]
  def one(role):
   found=[f for f in group if f.role==role]
   if len(found)!=1:raise NativeError('INPUT_COMPLETENESS',rid+' requires one '+role)
   return found[0]
  xml,full,filtered,log,command,inputs=[one(x) for x in ['pepxml','psms_full','psms_filtered','log','command','input_list']]
  runs.append(RunSpec(run_id=rid,pepxml=xml.key,psms_full=full.key,psms_filtered=filtered.key,fasta=fasta.key,supplied_reference_sha256=fasta.sha256,auxiliary=[f.key for f in group if f.role in ['peptide','protein','protein_group','done']]))
  sig=(log.sha256,command.sha256,inputs.sha256);g=groups.setdefault(sig,dict(log=log.key,command=command.key,input_list=inputs.key,run_ids=[]));g['run_ids'].append(rid)
 inv=[]
 for sig,g in sorted(groups.items()):
  bindings={files[next(r.pepxml for r in runs if r.run_id==rid)].path.name:rid for rid in g['run_ids']}
  if len(bindings)!=len(g['run_ids']):raise NativeError('BASENAME_COLLISION','use v2 exact member paths')
  inv.append(InvocationSpec(invocation_id='SCV_'+digest(dump(sig).encode())[:24],log=g['log'],command=g['command'],input_list=g['input_list'],member_bindings=bindings))
 return MultiRequest(files=[SourceSpec(**{k:v for k,v in f.model_dump().items() if k!='run_id'}) for f in old.files],runs=runs,invocations=inv,decoy_prefix=old.decoy_prefix,allow_row_quarantine=old.allow_row_quarantine),True
