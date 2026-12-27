import ast,csv,hashlib,json,os,sqlite3,zlib
from pathlib import Path
from decimal import Decimal,InvalidOperation,ROUND_HALF_EVEN
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator

class NativeError(ValueError):
 def __init__(self,code,message):self.code=code;super().__init__(code+': '+message)
class Model(BaseModel):model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
class FileSpec(Model):
 key:str=Field(pattern=r'^[A-Za-z0-9_-]{1,128}$')
 path:Path
 sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
 role:Literal['pepxml','psms_full','psms_filtered','fasta','log','command','input_list','peptide','protein','protein_group','done']
 run_id:str|None=None
class NativeRequest(Model):
 schema_version:Literal['native-intake-1']='native-intake-1'
 files:list[FileSpec]
 decoy_prefix:str='DECOY_'
 allow_row_quarantine:bool=False
 @model_validator(mode='after')
 def manifest_identity(self):
  if not self.files or len({x.key for x in self.files})!=len(self.files):raise ValueError('empty/duplicate source manifest keys')
  xml=[f for f in self.files if f.role=='pepxml']
  if not xml or len({x.sha256 for x in xml})!=len(xml):raise ValueError('absent/duplicate physical pepXML source')
  for f in self.files:
   if f.role!='fasta' and not f.run_id:raise ValueError('every non-FASTA source requires explicit run identity')
  return self
class Ledger(Model):
 source_id:str
 unit:str
 expected:int
 retained:int=0
 excluded:int=0
 quarantined:int=0
 rejected:int=0
 complete:bool
 @model_validator(mode='after')
 def counts_conserve(self):
  if min(self.expected,self.retained,self.excluded,self.quarantined,self.rejected)<0 or self.expected!=self.retained+self.excluded+self.quarantined+self.rejected:raise ValueError('ledger count conservation')
  return self

class NativeImportResult(Model):
 schema_version:Literal['native-store-1','native-store-2']='native-store-1'
 status:Literal['complete','accepted_subset']
 parse_complete:Literal[True]=True
 scientific_validity:Literal['not_assessed']='not_assessed'
 analysis_revision:str=Field(pattern=r'^[0-9a-f]{64}$')
 source_ledgers:list[Ledger]
 artifacts:dict[str,str]
 audit_ledger:str='IMPORT_AUDIT_LEDGER.tsv'
 unresolved_links:str='UNRESOLVED_LINKS.tsv'
 diagnostics:str='DIAGNOSTICS.tsv'
 provenance:str='NATIVE_ORIGIN_MANIFEST.tsv'
 limitations:list[str]
 counts:dict[str,int]
 quantification_status:Literal['not_available']='not_available'
 reporter_status:Literal['source_observations_only_no_sample_design']='source_observations_only_no_sample_design'

 @model_validator(mode='after')
 def audit_artifacts(self):
  if not self.source_ledgers or not all(x.complete for x in self.source_ledgers):raise ValueError('source parsing incomplete')
  keys=[(x.source_id,x.unit) for x in self.source_ledgers]
  if len(set(keys))!=len(keys):raise ValueError('duplicate source/unit ledger')
  if self.status=='complete' and any(x.excluded or x.quarantined or x.rejected for x in self.source_ledgers):raise ValueError('complete cannot contain excluded/quarantined/rejected rows')
  if any(v<0 for v in self.counts.values()):raise ValueError('negative entity count')
  for name in [self.audit_ledger,self.unresolved_links,self.diagnostics,self.provenance,'native.sqlite']:
   if name not in self.artifacts:raise ValueError('missing mandatory audit artifact')
  if self.schema_version=='native-store-2' and any(n not in self.artifacts for n in ['INVOCATION_MEMBERS.tsv','SOURCE_USAGE.tsv','SOURCE_ALIASES.tsv','UNION_CONFIDENCE.tsv','IMPORT_PARAMETERS.json']):raise ValueError('missing multi-source lineage artifact')
  for sha in self.artifacts.values():
   if len(sha)!=64 or any(c not in '0123456789abcdef' for c in sha):raise ValueError('invalid artifact checksum')
  return self

def dump(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def pack(value):return zlib.compress(dump(value).encode(),6)
def unpack(value):return json.loads(zlib.decompress(value)) if isinstance(value,bytes) else json.loads(value)
def digest(data):return hashlib.sha256(data).hexdigest()
def sid(filehash):return 'SRC:'+filehash

def hashfile(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for block in iter(lambda:f.read(1<<20),b''):h.update(block)
 return h.hexdigest()

def bounded_list(token,kind=str):
 if not isinstance(token,str) or len(token)>32768:raise NativeError('INVALID_LIST','overlong or absent list cell')
 try:
  node=ast.parse(token,mode='eval')
  if sum(1 for _ in ast.walk(node))>1024:raise ValueError('too many list nodes')
  value=ast.literal_eval(node)
 except (ValueError,SyntaxError,RecursionError) as e:raise NativeError('INVALID_LIST',str(e)) from e
 if not isinstance(value,list) or len(value)>256 or any(type(x) is not kind for x in value):raise NativeError('INVALID_LIST','unexpected element type/length')
 return value

def numeric(token,probability=False):
 if token is None or token in ['','NaN','nan','NA']:return None
 try:v=Decimal(token)
 except InvalidOperation as e:raise NativeError('INVALID_NUMBER',str(token)) from e
 if not v.is_finite() or (probability and not 0<=v<=1):raise NativeError('INVALID_NUMBER',str(token))
 return str(token)

def mod_signature(modifications):
 return tuple(sorted((int(m['position']),str(Decimal(m['mass']).quantize(Decimal('.001'),rounding=ROUND_HALF_EVEN))) for m in modifications))

def scav_mods(token,length):
 out=[]
 for item in bounded_list(token):
  try:mass,pos=item.rsplit('@',1);pos=int(pos);numeric(mass)
  except (ValueError,TypeError) as e:raise NativeError('INVALID_MODIFICATION',item) from e
  if not 0<=pos<=length+1:raise NativeError('INVALID_MODIFICATION','position outside peptide')
  out.append(dict(position=pos,mass=mass))
 return mod_signature(out)

def rows(path):
 csv.field_size_limit(2**20)
 with open(path,newline='',encoding='utf-8-sig') as f:
  reader=csv.DictReader(f,delimiter='\t')
  if not reader.fieldnames or len(reader.fieldnames)!=len(set(reader.fieldnames)):raise NativeError('INVALID_HEADER','absent/duplicate TSV columns')
  for i,row in enumerate(reader,1):
   if None in row or any(v is None for v in row.values()):raise NativeError('TRUNCATED_ROW',f'row {i}')
   yield i,row

def connect(path,readonly=False):
 c=sqlite3.connect('file:'+str(Path(path).resolve())+'?mode=ro',uri=True) if readonly else sqlite3.connect(path)
 c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA cache_size=-8192');c.execute('PRAGMA temp_store=FILE')
 from .profiling import ACTIVE,ConnectionProxy
 return ConnectionProxy(c) if ACTIVE.get() is not None and not readonly else c
