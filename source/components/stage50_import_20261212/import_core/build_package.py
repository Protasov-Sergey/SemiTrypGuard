from pathlib import Path
import csv,hashlib,zipfile,json
R=Path(__file__).resolve().parent;selected=[]
for p in R.rglob('*'):
 if not p.is_file():continue
 rel=p.relative_to(R)
 if '__pycache__' in rel.parts or 'deliverables' in rel.parts or rel.name=='CHECKSUMS.tsv':continue
 selected.append(p)
selected.sort()
with (R/'CHECKSUMS.tsv').open('w') as f:
 w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(['path','bytes','sha256'])
 for p in selected:w.writerow([str(p.relative_to(R)),p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest()])
selected.append(R/'CHECKSUMS.tsv');name='SemiTrypGuard_Stage2_3_External_Preflight_2026-10-22.zip';out=R/'deliverables'/name;prefix='SemiTrypGuard_Stage23_External_Preflight/'
with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for p in selected:z.write(p,prefix+str(p.relative_to(R)))
with zipfile.ZipFile(out) as z:
 if z.testzip() is not None:raise ValueError('ZIP CRC failure')
 for p in selected:
  if hashlib.sha256(z.read(prefix+str(p.relative_to(R)))).digest()!=hashlib.sha256(p.read_bytes()).digest():raise ValueError('ZIP SHA failure')
sha=hashlib.sha256(out.read_bytes()).hexdigest()
start=f'''# SemiTrypGuard Stage2.3 — External Host Preflight, 22.10.2026
# ZIP: {name}
# SHA256: {sha}
# G3-B OPEN. В Work полных импортов не было. На omics пока ничего не исполнено.
# Рекомендуется 12–15 GiB свободно; runner требует минимум 10 GiB перед каждым run.
# Загрузите ZIP в /home/protasovs/{name} на сервер omics.
# Затем SSH: ssh protasovs@omics
# Ниже один основной Bash-блок: original + observer, ровно последовательно.
# При любом отказе остановиться, сохранить журналы; не повторять до успеха.

```bash
set -euo pipefail
umask 077
test "$(id -un)" = 'protasovs'
STG_ARCHIVE=/home/protasovs/{name}
STG_ARCHIVE_SHA256={sha}
printf '%s  %s\\n' "$STG_ARCHIVE_SHA256" "$STG_ARCHIVE" | sha256sum -c -
STG_ROOT=/home/protasovs/SemiTrypGuard_Stage23_External_20261022
test ! -e "$STG_ROOT" || {{ echo 'STOP: требуется новый каталог; существующие результаты не перезаписывать'; exit 2; }}
mkdir -m 700 "$STG_ROOT"
STG_FSTYPE=$(findmnt -n -T "$STG_ROOT" -o FSTYPE)
case "$STG_FSTYPE" in
    ext2|ext3|ext4|xfs|btrfs|zfs|f2fs) ;;
    *) echo "STOP: persistent local filesystem required; found $STG_FSTYPE"; exit 2 ;;
esac
STG_FREE_BYTES=$(df --output=avail -B1 "$STG_ROOT" | tail -n 1 | tr -d ' ')
test "$STG_FREE_BYTES" -ge 10737418240 || {{ echo 'STOP: свободно менее 10 GiB'; exit 2; }}

# Проверка и безопасная распаковка stdlib-Python; package-код пока не исполняется.
python3 - "$STG_ARCHIVE" "$STG_ROOT/package" <<'PY_VERIFY'
import csv,hashlib,io,stat,sys,zipfile
from pathlib import Path,PurePosixPath
archive=Path(sys.argv[1]);destination=Path(sys.argv[2]);prefix='SemiTrypGuard_Stage23_External_Preflight/'
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None:raise ValueError('ZIP CRC failure')
    names=z.namelist()
    if len(names)!=len(set(names)):raise ValueError('duplicate ZIP members')
    for i in z.infolist():
        p=PurePosixPath(i.filename)
        if not i.filename.startswith(prefix) or p.is_absolute() or '..' in p.parts or stat.S_ISLNK(i.external_attr>>16):raise ValueError('unsafe ZIP member')
    rows=list(csv.DictReader(io.StringIO(z.read(prefix+'CHECKSUMS.tsv').decode()),delimiter='\\t'))
    expected={{prefix+r['path'] for r in rows}}|{{prefix+'CHECKSUMS.tsv'}}
    if set(names)!=expected:raise ValueError('ZIP inventory mismatch')
    for row in rows:
        data=z.read(prefix+row['path'])
        if len(data)!=int(row['bytes']) or hashlib.sha256(data).hexdigest()!=row['sha256']:raise ValueError('member SHA mismatch '+row['path'])
    destination.mkdir(parents=True,exist_ok=False)
    z.extractall(destination)
print('Verified ZIP and',len(rows),'member checksums')
PY_VERIFY
STG_PACKAGE="$STG_ROOT/package/SemiTrypGuard_Stage23_External_Preflight"
'''
body=(R/'docs/OMICS_COMMANDS_BODY.sh').read_text()
end='''
```

Ожидаемые итоги:
- original_logs/RESULT.json: ORIGINAL_CONTROL_VERIFIED;
- observed_logs/RESULT.json: DIAGNOSTIC_COMPLETE_PASS, diagnostics_status=COMPLETE_PASS;
- каждый independent.json: PASS, expected_scientific_hashes=PASS;
- G3-B везде остаётся OPEN до отдельного научного ревью.

IMPORTED_DIAGNOSTICS_INCOMPLETE /exit4 — импорт может быть выполнен, но это НЕ полный
reliability PASS. FAIL /exit1 и PREFLIGHT_FAILED /exit2 останавливают последовательность.

При естественном отказе не удаляйте *_forensics, .*-pending-*, journals/WAL,
*.failure.* и исходные stderr/trace. Сохраните всё для разбора. Opt-in forensic mode
создаёт raw copies до автоматической очистки; при неполной копии staging остаётся.
Это не repair. Не выполнять recovery или immutable=1.

Если ptrace probe запрещён: основной блок остановится ДО imports. Сохраните probe.
Только после явного выбора untraced контроля можно в новой SSH-сессии выполнить:
    bash /home/protasovs/SemiTrypGuard_Stage23_External_20261022/package/SemiTrypGuard_Stage23_External_Preflight/docs/EXPLICIT_UNTRACED_RESUME.sh
Это отдельное ручное решение, не автоматическое продолжение основного блока.
Если traced pair уже успешно выполнен, untraced resume НЕ запускать.

Передайте для review preflight/*, *_logs/*, *_boundaries/*, *_forensics/*,
*.performance.json и канонические failed DB/companions при отказе.
Большие SQLite/forensics остаются на сервере до согласования передачи;
original union повторно не нужен. Full 24/48 scaling запрещён.
'''
txt=R/'deliverables/OMICS_STAGE23_COMMANDS_2026-10-22.txt';txt.write_text(start+body+end)
(R/'deliverables/DELIVERY_MANIFEST.json').write_text(json.dumps({'archive':out.name,'bytes':out.stat().st_size,'sha256':sha,'members':len(selected),'zip_validation':'CRC and every decoded member SHA PASS','commands':txt.name,'commands_sha256':hashlib.sha256(txt.read_bytes()).hexdigest()},indent=2))
print(json.dumps({'zip':str(out),'bytes':out.stat().st_size,'sha256':sha,'members':len(selected),'txt':str(txt),'txt_bytes':txt.stat().st_size}))
