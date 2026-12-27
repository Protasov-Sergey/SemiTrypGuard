"""Resolve supplied native bytes by exact basename AND expected SHA; no union required."""
import argparse,json,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--template',type=Path,default=Path(__file__).parent/'evidence/INPUT_MANIFEST.json');p.add_argument('--search-root',type=Path,action='append',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();m=json.loads(a.template.read_text());wanted={Path(x['path']).name for x in m['files']};found={k:set() for k in wanted};ledger=[]
if a.out.exists():raise FileExistsError(a.out)
for root in a.search_root:
 for f in root.resolve().rglob('*'):
  if f.name in wanted and f.is_file():found[f.name].add(f)
cache={}
for spec in m['files']:
 name=Path(spec['path']).name;good=[]
 for f in sorted(found[name]):
  if f not in cache:
   with f.open('rb') as rd:cache[f]=hashlib.file_digest(rd,'sha256').hexdigest()
  if cache[f]==spec['sha256']:good.append(f)
 if not good:raise ValueError('Missing exact original bytes for '+spec['key']+' / '+name)
 spec['path']=str(good[0]);ledger.append({'key':spec['key'],'sha256':spec['sha256'],'selected':str(good[0]),'byte_identical_candidates':[str(f) for f in good]})
a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(m,indent=2));a.out.with_suffix('.binding.json').write_text(json.dumps(ledger,indent=2));print(a.out)
