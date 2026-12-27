"""Read the immutable Stage 4.1 annotation bundle; no source DB modifications."""
import hashlib
import io
import json
import os
import zipfile
from pathlib import Path
import ux_design as design
import science_visual as sv
from .stage41_2_merops import VERSION


def load_bundle(path, expected, db_hash, revision):
    p=Path(path)
    raw=p.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected: raise ValueError('Annotation ZIP hash mismatch')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        m=json.loads(z.read('manifest.json'))
        if m['stage']!=VERSION or m['annotation_status']!='completed_descriptive' or m['native_sha256']!=db_hash or m['scientific_revision']!=revision:
            raise ValueError('Annotation scope does not match the active native database')
        sites=json.loads(z.read('sites.json')); matches=json.loads(z.read('cleavage_candidates.json'))
        if len(sites)!=m['table_row_counts']['sites'] or len(matches)!=m['table_row_counts']['cleavage_candidates']:
            raise ValueError('Annotation bundle row count mismatch')
        ranking=json.loads(z.read('protease_summary.json')); search=json.loads(z.read('search_metadata.json'))
        if len(ranking)!=m['table_row_counts']['protease_summary'] or len(search)!=m['table_row_counts']['search_metadata']:
            raise ValueError('Annotation metadata row count mismatch')
    return m,sites,matches,ranking,search,raw


def render_known_sites(st, model, digest, revision, path, expected):
    from product_reporting import render_biology
    render_biology(st, model, digest, revision, path, expected, load_bundle)
