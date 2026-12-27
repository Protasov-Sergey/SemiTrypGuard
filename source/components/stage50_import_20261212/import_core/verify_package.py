"""Read-only package/core checksum verification. Does not import data."""
import csv,hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parent
rows=list(csv.DictReader((R/'CHECKSUMS.tsv').open(),delimiter='\t'))
for row in rows:
 p=R/row['path']
 if p.resolve().is_relative_to(R) is False or p.is_symlink():raise ValueError('unsafe package member')
 with p.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
 if p.stat().st_size!=int(row['bytes']) or actual!=row['sha256']:raise ValueError('package checksum mismatch: '+row['path'])
import sys
sys.path.insert(0,str(R/'src'))
from diagnostic_policy import frozen_core
core=frozen_core(R)
if core['status']!='PASS':raise ValueError('frozen core checksum mismatch')
print(json.dumps({'package_members_verified':len(rows),'portable_core_contract_28':core['status'],'historical_unchanged':core['historical_unchanged'],'portable_overrides':core['portable_overrides'],'full_imports':0}))
