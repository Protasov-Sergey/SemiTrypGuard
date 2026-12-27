"""Stage 5.0: explicit manifest import orchestration; frozen core is not changed."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
CORE = ROOT / 'import_core'
sys.path.insert(0, str(CORE / 'src'))
from native_studio.manifest import MultiRequest, read_json
from native_studio.common import hashfile
from native_studio.service import verify_workspace
from diagnostic_policy import published_hashes, expected_hashes


def require(condition, message):
    if not condition:
        raise ValueError(message)


def write_json(path, value):
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write('\n')


def build_manifest(config, output):
    """Explicit file graph; hash bytes, never fabricate upstream evidence."""
    config = Path(config).resolve(strict=True)
    data = read_json(config)
    require(data.get('schema_version') == 'native-intake-2', 'native-intake-2 required')
    require(data.get('allow_row_quarantine', False) is False, 'quarantine disabled in Stage 5.0')
    files = {}
    for spec in data['files']:
        p = Path(spec['path'])
        p = (config.parent / p).resolve(strict=True) if not p.is_absolute() else p.resolve(strict=True)
        require(p.is_file(), f'Not a regular input file: {p}')
        actual = hashfile(p)
        require('sha256' not in spec or spec['sha256'] == actual, f'Input hash mismatch: {spec["key"]}')
        spec['path'], spec['sha256'] = str(p), actual
        files[spec['key']] = spec
    for run in data['runs']:
        actual = files[run['fasta']]['sha256']
        require('supplied_reference_sha256' not in run or run['supplied_reference_sha256'] == actual,
                'Reference hash mismatch')
        run['supplied_reference_sha256'] = actual
    req = MultiRequest.model_validate(data)
    write_json(output, req.model_dump(mode='json'))
    return req


def import_verified(manifest, workspace, expected=None, forensic=False):
    manifest = Path(manifest).resolve(strict=True)
    workspace = Path(workspace).absolute()
    require(not workspace.exists() and not workspace.is_symlink(), 'Output already exists; no overwrite')
    req = MultiRequest.model_validate(read_json(manifest))
    require(not req.allow_row_quarantine, 'quarantine disabled in Stage 5.0')
    # The frozen importer retains constructed-fixture provenance; no inference is promoted.
    subprocess.run([sys.executable, str(CORE/'verify_package.py')], check=True)
    env = dict(os.environ, PYTHONPATH=str(CORE/'src'), PYTHONDONTWRITEBYTECODE='1')
    if forensic:
        # Same core call, optional preservation of naturally rejected candidates; no retry or repair.
        from forensic_mode import ForensicMode
        from native_studio.pipeline import import_native
        with ForensicMode(workspace, workspace.with_name(workspace.name+'.forensics')):
            import_native(manifest, workspace)
    else:
        subprocess.run([sys.executable, '-m', 'native_studio.cli', 'import', '--manifest', str(manifest), '--out', str(workspace)], env=env, check=True)
    result = verify_workspace(workspace)
    guards = published_hashes(workspace)
    require(guards['status']=='PASS', 'Published artifact verification failed')
    proof_path = workspace.with_name(workspace.name+'.verification.json')
    subprocess.run([sys.executable, str(CORE/'verify_independent.py'), '--db', str(workspace/'native.sqlite'), '--out', str(proof_path)], env=env, check=True)
    proof = read_json(proof_path)
    require(proof['status']=='PASS' and proof['bytes_unchanged'], 'Independent reopened verification failed')
    require(proof['revision']==result.analysis_revision, 'Revision mismatch')
    policy = expected_hashes(proof, read_json(expected)) if expected else None
    if policy is not None:
        require(policy['status']=='PASS', f'Expected scientific digest mismatch: {policy}')
    for spec in req.files:
        p = spec.path if spec.path.is_absolute() else manifest.parent/spec.path
        require(hashfile(p)==spec.sha256, f'Input changed: {spec.key}')
    report = dict(status='PASS_IMPORT_CONTRACT', upstream_status=result.status,
                  scientific_validity=result.scientific_validity, db=str((workspace/'native.sqlite').resolve()),
                  sha256=proof['sha256_after'], revision=proof['revision'], counts=proof['full_logical_digest']['counts'],
                  table_sha256=proof['full_logical_digest']['table_sha256'], expected_science=policy,
                  artifact_checks=guards, runs=sorted(r.run_id for r in req.runs),
                  constructed_fixture=any(i.provenance_kind=='constructed_contract_fixture' for i in req.invocations),
                  limitations='Import and persisted-data contract only; no recalculated FDR or biological inference.')
    write_json(workspace.with_name(workspace.name+'.stage50.json'),report)
    return report


def launch_command(report, python, port, annotation=None):
    require(report['status']=='PASS_IMPORT_CONTRACT', 'No accepted workspace')
    require(1024 <= port <= 65535, 'Invalid port')
    q=shlex.quote
    # Separate process, no annotation bundle inherited from an unrelated study.
    return ('#!/usr/bin/env bash\nset -euo pipefail\n'
            'unset STG_MEROPS_ANNOTATION_ZIP STG_MEROPS_ANNOTATION_SHA\n'
            + ''.join('export '+k+'='+q(str(report[v]))+'\n' for k,v in [('STG_DB','db'),('STG_SQLITE_SHA','sha256'),('STG_REVISION','revision')])
            + (('export STG_MEROPS_ANNOTATION_ZIP='+q(str(annotation))+'\nexport STG_MEROPS_ANNOTATION_SHA='+q(hashfile(annotation))+'\n') if annotation else '')
            + 'exec '+q(str(python))+' -m streamlit run '+q(str(ROOT/'product_ui'/'studio_app_stage50.py'))
            + f' --server.address 127.0.0.1 --server.port {port} --server.headless true --server.fileWatcherType none --browser.gatherUsageStats false\n')


def main():
    p=argparse.ArgumentParser(description=__doc__); s=p.add_subparsers(dest='command',required=True)
    m=s.add_parser('manifest');m.add_argument('--config',required=True);m.add_argument('--out',required=True)
    i=s.add_parser('import');i.add_argument('--manifest',required=True);i.add_argument('--out',required=True);i.add_argument('--expected-science');i.add_argument('--forensic',action='store_true')
    a=p.parse_args()
    if a.command=='manifest':
        req=build_manifest(a.config,a.out);print(json.dumps({'status':'MANIFEST_READY','runs':len(req.runs),'files':len(req.files)}))
    else:
        print(json.dumps(import_verified(a.manifest,a.out,a.expected_science,a.forensic),indent=2))

if __name__=='__main__':main()
