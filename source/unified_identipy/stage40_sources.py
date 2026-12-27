"""Local, read-only source intake. Never executes third-party SQL or extracts archives."""
import argparse
import gzip
import hashlib
import json
import re
import tarfile
from pathlib import Path
from collections import Counter
from .native_reader import NativeReader, sha256

SCHEMA_VERSION = 'stage40_source_intake_v1'
CREATE = re.compile(rb'^\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:`([^`]+)`|"([^"]+)"|([A-Za-z0-9_.$]+))', re.I)
MAX_LINE = 65536
MAX_SCHEMA = 131072


def inspect_sql(stream):
    """Collect bounded DDL only. Long INSERT lines are skipped without buffering them."""
    tables = []
    current = None
    while True:
        line = stream.readline(MAX_LINE + 1)
        if not line:
            break
        if len(line) > MAX_LINE:
            while not line.endswith(b'\n'):
                line = stream.readline(MAX_LINE + 1)
                if not line:
                    break
            if current is not None:
                raise ValueError('DDL line exceeds audit limit')
            continue
        if current is None:
            m = CREATE.match(line)
            if not m:
                continue
            name = next(g for g in m.groups() if g is not None).decode('utf-8', 'replace')
            current = (name, bytearray())
        current[1].extend(line)
        if len(current[1]) > MAX_SCHEMA:
            raise ValueError('DDL statement exceeds audit limit')
        if line.rstrip().endswith(b';'):
            tables.append({'name': current[0], 'ddl': current[1].decode('utf-8', 'replace')})
            current = None
    if current is not None:
        raise ValueError('Incomplete CREATE TABLE statement')
    return tables


def inspect_dump(path, source, origin_url, declared_release=None):
    path = Path(path)
    digest = sha256(path)
    out = dict(source=source, filename=path.name, bytes=path.stat().st_size,
               sha256=digest, origin_url=origin_url, declared_release=declared_release,
               release_verified=False, members=[], status='schema_inventory_only')
    if path.name.lower().endswith(('.tar.gz', '.tgz', '.tar')):
        with tarfile.open(path, 'r|*') as archive:
            for member in archive:
                row = dict(name=member.name, size=member.size, regular_file=member.isfile())
                if member.isfile() and member.name.lower().endswith(('.sql', '.sql.gz')):
                    with archive.extractfile(member) as f:
                        if member.name.lower().endswith('.gz'):
                            with gzip.GzipFile(fileobj=f) as g:
                                row['tables'] = inspect_sql(g)
                        else:
                            row['tables'] = inspect_sql(f)
                out['members'].append(row)
    elif path.name.lower().endswith(('.sql', '.sql.gz')):
        opener = gzip.open if path.name.lower().endswith('.gz') else open
        with opener(path, 'rb') as f:
            out['members'].append(dict(name=path.name, tables=inspect_sql(f)))
    else:
        raise ValueError('Expected .sql, .sql.gz, .tar, .tar.gz or .tgz')
    out['table_count'] = sum(len(m.get('tables', [])) for m in out['members'])
    if not out['table_count']:
        out['status'] = 'no_sql_schema_detected'
    if sha256(path) != digest:
        raise ValueError('Reference input changed during inspection')
    return out


def native_scope(db, digest, revision):
    reader = NativeReader(db, digest, revision)
    overview = reader.overview()
    with reader.connect() as con:
        rows = con.execute('''SELECT s.site_id, s.protein_id, s.reference_source_id,
                s.bond0, p.accession, p.is_decoy, p.sequence,
                EXISTS(SELECT 1 FROM event e WHERE e.site_id=s.site_id AND e.end_class='semi_N') AS semi_N,
                EXISTS(SELECT 1 FROM event e WHERE e.site_id=s.site_id AND e.end_class='semi_C') AS semi_C
            FROM site s LEFT JOIN protein p ON p.protein_id=s.protein_id AND p.source_id=s.reference_source_id
            WHERE EXISTS(SELECT 1 FROM event e WHERE e.site_id=s.site_id AND e.end_class IN ('semi_N','semi_C'))
            ORDER BY s.site_id''').fetchall()
    counts = Counter()
    proteins = set()
    records = []
    for row in rows:
        r = dict(row)
        seq = r.pop('sequence')
        bond = r['bond0']
        if r['is_decoy'] == 1:
            status = 'decoy'
        elif r['is_decoy'] != 0:
            status = 'target_status_unknown'
        elif not r['accession'] or not seq:
            status = 'reference_missing'
        elif type(bond) is not int or not 0 < bond < len(seq):
            status = 'not_internal_bond'
        else:
            status = 'target_internal_bond'
            proteins.add((r['protein_id'], r['reference_source_id']))
        counts[status] += 1
        r.update(status=status, sequence_length=len(seq) if seq else None,
                 sequence_sha256=hashlib.sha256(seq.encode('ascii')).hexdigest() if seq else None,
                 cleavage_pair=seq[bond-1]+'|'+seq[bond] if seq and type(bond) is int and 0 < bond < len(seq) else None)
        records.append(r)
    if sha256(db) != digest:
        raise ValueError('Native SQLite changed')
    return dict(scientific_revision=overview['scientific_revision'], source_sha256=digest,
                source_sha256_unchanged=True, distinct_sites=len(records),
                semi_N_sites=sum(r['semi_N'] for r in records), semi_C_sites=sum(r['semi_C'] for r in records),
                shared_sites=sum(r['semi_N'] and r['semi_C'] for r in records),
                target_internal_source_scoped_proteins=len(proteins), status_counts=dict(counts), records=records)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', required=True); p.add_argument('--sha256', required=True); p.add_argument('--revision', required=True)
    p.add_argument('--merops', type=Path); p.add_argument('--topfind', type=Path)
    p.add_argument('--output', required=True, type=Path)
    a = p.parse_args()
    if a.output.exists():
        raise FileExistsError(a.output)
    scope = native_scope(a.db, a.sha256, a.revision)
    refs = []
    for path, src, url in ((a.merops,'MEROPS','https://www.ebi.ac.uk/merops/download_list.shtml'),
                           (a.topfind,'TopFIND','https://topfind.clip.msl.ubc.ca/documentations/download')):
        if path:
            refs.append(inspect_dump(path, src, url))
    if sha256(a.db) != a.sha256:
        raise ValueError('Native SQLite changed')
    report = dict(stage=SCHEMA_VERSION, annotation_status='not_performed', scope=scope,
                  reference_inputs=refs, limitations=['Release identity requires independent verification.',
                  'No third-party SQL executed; no external records mapped or proteases assigned.'])
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False, allow_nan=False)
    summary = dict(stage=SCHEMA_VERSION, annotation_status=report['annotation_status'],
                   scope={k:v for k,v in scope.items() if k!='records'},
                   sources=[{k:v for k,v in r.items() if k!='members'} for r in refs],
                   output_sha256=sha256(a.output))
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print('STAGE 4.0 SOURCE INTAKE: PASS' if refs and all(r['table_count'] for r in refs) else 'STAGE 4.0 NATIVE SCOPE: PASS; EXTERNAL SCHEMA INTAKE NOT COMPLETE')

if __name__ == '__main__':
    main()
