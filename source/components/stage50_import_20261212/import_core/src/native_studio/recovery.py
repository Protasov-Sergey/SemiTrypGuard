"""Read-only inspection; never resume incomplete SQL or guess PID liveness."""
from pathlib import Path
import json
def inspect_incomplete(out):
 out=Path(out).resolve();journal=out.with_name(out.name+'.performance.json')
 r=dict(output=str(out),published_directory_exists=out.exists(),lock_exists=out.with_name(out.name+'.lock').exists(),pending_directories=[p.name for p in sorted(out.parent.glob('.'+out.name+'-pending-*'))],automatic_resume_supported=False,automatic_lock_stealing=False)
 if journal.exists():
  j=json.loads(journal.read_text());r.update(journal_status=j.get('status'),last_active_phase=j.get('active_phase'))
 r['guidance']='A pending directory/lock is not a result. Retain forensic evidence, confirm the writer is stopped without PID-namespace guesses, then rerun to a NEW output.'
 return r
