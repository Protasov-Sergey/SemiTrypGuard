"""Bounded-memory cohort ZIP, SQL cursor and one-row encoding; no global DataFrame."""
import csv,io,json,zipfile,hashlib,tempfile,time,os,threading
from pathlib import Path
from .common import connect,hashfile,NativeError
PSM_QUERY='SELECT p.psm_id,p.run_id,p.native_spectrum_id,p.peptide,p.charge,p.hit_rank,p.filtered,p.scavager_decoy,c.q AS identification_q,c.pep AS identification_pep,c.family_id,p.peptidoform_id FROM psm p LEFT JOIN confidence c USING(psm_id) ORDER BY p.run_id,p.source_locator'
def info(name):
 i=zipfile.ZipInfo(name,date_time=(2026,10,17,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;i.external_attr=0o600<<16;return i
def write_query(z,name,db,query):
 h=hashlib.sha256();n=0;cur=db.execute(query);buf=io.StringIO(newline='');writer=csv.writer(buf,delimiter='\t',lineterminator='\n')
 with z.open(info(name),'w',force_zip64=True) as f:
  writer.writerow([x[0] for x in cur.description]);b=buf.getvalue().encode();f.write(b);h.update(b);buf.seek(0);buf.truncate(0)
  for row in cur:
   writer.writerow(row);b=buf.getvalue().encode();f.write(b);h.update(b);buf.seek(0);buf.truncate(0);n+=1
 return h.hexdigest(),n
def copy_member(z,name,path):
 h=hashlib.sha256()
 with Path(path).open('rb') as src,z.open(info(name),'w',force_zip64=True) as dst:
  for b in iter(lambda:src.read(1<<20),b''):dst.write(b);h.update(b)
 return h.hexdigest()
def write_native_report(workspace,protein_id,psm_id,scope,out):
 from .reports import build_native_report
 from .service import verify_workspace
 from .importer import publish_directory
 from .profiling import rss_bytes
 workspace=Path(workspace);out=Path(out).resolve();out.parent.mkdir(parents=True,exist_ok=True)
 if out.exists():raise NativeError('OUTPUT_EXISTS','refusing overwrite')
 verify_workspace(workspace);start=time.perf_counter();initial=rss_bytes();peak=[initial];stop=threading.Event()
 def sample():
  while not stop.is_set():peak[0]=max(peak[0],rss_bytes());stop.wait(.02)
 sampler=threading.Thread(target=sample,daemon=True);sampler.start()
 try:
  html,base,manifest=build_native_report(workspace,protein_id,psm_id,scope,_file_export=True);counts={}
  with tempfile.TemporaryDirectory(prefix='.'+out.name+'-pending-',dir=out.parent) as tmp:
   stage=Path(tmp);(stage/'report.html').write_bytes(html)
   if scope=='selected':(stage/'report.zip').write_bytes(base)
   else:
    hashes={}
    with zipfile.ZipFile(stage/'report.zip','w',compression=zipfile.ZIP_DEFLATED,allowZip64=True) as z,zipfile.ZipFile(io.BytesIO(base)) as old:
     for name in sorted(old.namelist()):
      if name=='SHA256SUMS.txt':continue
      b=old.read(name);z.writestr(info(name),b);hashes[name]=hashlib.sha256(b).hexdigest()
     with connect(workspace/'native.sqlite',True) as db:hashes['all_psm_confidence.tsv'],counts['all_psm_confidence.tsv']=write_query(z,'all_psm_confidence.tsv',db,PSM_QUERY)
     for original,name in [('IMPORT_PARAMETERS.json','import_parameters.json'),('RAW_TO_SITE_LINEAGE.tsv','all_lineage.tsv'),('IMPORT_AUDIT_LEDGER.tsv','all_import_audit_ledger.tsv'),('DIAGNOSTICS.tsv','all_diagnostics.tsv'),('EXTERNAL_MEMBERS.tsv','all_external_members.tsv'),('INVOCATION_MEMBERS.tsv','all_invocation_members.tsv'),('SOURCE_USAGE.tsv','all_source_usage.tsv'),('UNION_CONFIDENCE.tsv','all_union_confidence.tsv')]:
      if (workspace/original).exists():hashes[name]=copy_member(z,name,workspace/original)
     z.writestr(info('SHA256SUMS.txt'),''.join(h+'  '+n+'\n' for n,h in sorted(hashes.items())).encode())
   (stage/'manifest.json').write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+'\n')
   profile=dict(schema_version='native-export-profile-1',scope=scope,elapsed_seconds=time.perf_counter()-start,baseline_rss_mib=initial/2**20,peak_sampled_rss_mib=peak[0]/2**20,incremental_peak_rss_mib=(peak[0]-initial)/2**20,report_zip_bytes=(stage/'report.zip').stat().st_size,streamed_counts=counts,notes=['SQL cursor, one row, 1MiB file chunks; selected preview <=1000 rows.','Timing excludes workspace hash verification and final fsync/publication; dependency imports precede RSS baseline.'])
   (stage/'EXPORT_PROFILE.json').write_text(json.dumps(profile,indent=2)+'\n')
   for p in stage.iterdir():
    with p.open('r+b') as f:os.fsync(f.fileno())
   publish_directory(stage,out)
  return dict(status='REPORT_READY_NO_NEW_INFERENCE',html_sha256=hashfile(out/'report.html'),zip_sha256=hashfile(out/'report.zip'),export_profile=profile)
 finally:stop.set();sampler.join()
