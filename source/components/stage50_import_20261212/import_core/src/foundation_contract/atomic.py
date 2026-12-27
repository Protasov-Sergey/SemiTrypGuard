"""Atomic no-clobber file commit on a local filesystem supporting hard links."""
import os,tempfile
from pathlib import Path

def atomic_create(path:Path,data:bytes):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():raise ValueError('output exists; refusing overwrite')
    fd,name=tempfile.mkstemp(prefix='.studio-pending-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        # Same-filesystem link is atomic and fails if the final name already exists.
        os.link(name,path)
    finally:
        os.unlink(name)
