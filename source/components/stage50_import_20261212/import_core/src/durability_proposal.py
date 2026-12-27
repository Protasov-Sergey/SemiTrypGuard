"""Separate POSIX durability primitive; NOT installed into native publication.
A failure here means publication visibility may already exist; never report rollback.
"""
import os
from pathlib import Path

def fsync_published_parent(output):
 if os.name!='posix':raise NotImplementedError('Requires platform-specific Windows validation')
 fd=os.open(Path(output).resolve().parent,os.O_RDONLY|os.O_DIRECTORY)
 try:os.fsync(fd)
 finally:os.close(fd)
 return {'directory_fsync':'completed','claim':'OS returned success; not power-loss evidence'}
