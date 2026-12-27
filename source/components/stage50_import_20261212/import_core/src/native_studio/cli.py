import argparse,json,sys,tempfile,time,os
from pathlib import Path
from .common import NativeError,dump,hashfile

def main(argv=None):
 p=argparse.ArgumentParser(prog='studio-native');sub=p.add_subparsers(dest='command',required=True)
 i=sub.add_parser('import');group=i.add_mutually_exclusive_group(required=True);group.add_argument('--manifest',type=Path);group.add_argument('--kit',type=Path);i.add_argument('--out',required=True,type=Path)
 v=sub.add_parser('validate');v.add_argument('workspace',type=Path)
 recover=sub.add_parser('inspect-incomplete');recover.add_argument('workspace',type=Path)
 r=sub.add_parser('report');r.add_argument('workspace',type=Path);r.add_argument('--protein',required=True);r.add_argument('--psm');r.add_argument('--scope',choices=['selected','all'],default='selected');r.add_argument('--out',required=True,type=Path)
 a=p.parse_args(argv)
 try:
  if a.command=='inspect-incomplete':
   from .recovery import inspect_incomplete
   print(dump(inspect_incomplete(a.workspace)));return 0
  if a.command=='import':
   from .importer import import_native
   start=time.perf_counter()
   if a.kit:
    from .intake import kit_manifest
    with tempfile.TemporaryDirectory(prefix='stg-native-kit-') as tmp:result=import_native(kit_manifest(a.kit,tmp),a.out)
   else:result=import_native(a.manifest,a.out)
   print(dump(dict(status=result.status,analysis_revision=result.analysis_revision,counts=result.counts,elapsed_seconds=time.perf_counter()-start)));return 0
  if a.command=='validate':
   from .service import verify_workspace
   from .common import connect
   from .importer import validate_store
   result=verify_workspace(a.workspace)
   with connect(a.workspace/'native.sqlite',True) as db:validate_store(db)
   print(dump(dict(status='PASS_NATIVE_IMPORT_CONTRACT_ONLY',analysis_revision=result.analysis_revision,scientific_validity=result.scientific_validity)));return 0
  from .service import psm_table,verify_workspace
  from .common import connect
  from .reports import build_native_report
  from .importer import publish_directory
  verify_workspace(a.workspace)
  with connect(a.workspace/'native.sqlite',True) as db:
   row=db.execute('SELECT protein_id FROM protein WHERE protein_id=? OR accession=?',(a.protein,a.protein)).fetchone()
   if row is None:raise NativeError('UNKNOWN_PROTEIN',a.protein)
   protein_id=row[0]
  from .streaming import write_native_report
  psms=psm_table(a.workspace,protein_id,'filtered',1)
  if not psms:raise NativeError('NO_FILTERED_PSM','no retained PSM attributed selected protein')
  print(dump(write_native_report(a.workspace,protein_id,a.psm or psms[0]['psm_id'],a.scope,a.out)));return 0

 except Exception as e:
  print(dump(dict(status='failed',analysis_revision=None,reason_code=getattr(e,'code',type(e).__name__),message=str(e))),file=sys.stderr);return 2
if __name__=='__main__':raise SystemExit(main())
