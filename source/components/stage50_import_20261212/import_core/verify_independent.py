"""Fresh-process normal mode=ro verification; no immutable bypass or repair."""
import sys,argparse,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'src'))
from stage22_harness_frozen import verify_database
p=argparse.ArgumentParser();p.add_argument('--db',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();r=verify_database(a.db);a.out.write_text(json.dumps(r,indent=2));print(json.dumps({'status':r['status'],'revision':r.get('revision'),'sha256':r.get('sha256_after'),'counts':r.get('full_logical_digest',{}).get('counts')}));sys.exit(r['status']!='PASS')
