# Продолжение после проверки ZIP и распаковки; выполнять как protasovs на omics.
# STG_ROOT и STG_PACKAGE заданы в TXT. Все переменные относятся только к этой задаче.
set -euo pipefail
umask 077
test "$(id -un)" = 'protasovs'
command -v findmnt >/dev/null
findmnt -T "$STG_ROOT" -o TARGET,SOURCE,FSTYPE,OPTIONS
STG_FSTYPE=$(findmnt -n -T "$STG_ROOT" -o FSTYPE)
case "$STG_FSTYPE" in
    ext2|ext3|ext4|xfs|btrfs|zfs|f2fs) ;;
    *) echo "STOP: требуется обычная local persistent filesystem, получено $STG_FSTYPE"; exit 2 ;;
esac
STG_FREE_BYTES=$(df --output=avail -B1 "$STG_ROOT" | tail -n 1 | tr -d ' ')
test "$STG_FREE_BYTES" -ge 10737418240 || { echo 'STOP: свободно менее 10 GiB'; exit 2; }
mkdir "$STG_ROOT/preflight"
hostname -f > "$STG_ROOT/preflight/hostname.txt"
findmnt -T "$STG_ROOT" -o TARGET,SOURCE,FSTYPE,OPTIONS > "$STG_ROOT/preflight/mount.txt"
df -B1 "$STG_ROOT" > "$STG_ROOT/preflight/disk_before_env.txt"

# Отдельная новая среда Python 3.12; существующий semitrypguard не изменяется.
command -v micromamba >/dev/null || { echo 'STOP: micromamba отсутствует; установите её или предоставьте отдельный Python 3.12'; exit 2; }
STG_ENV="$STG_ROOT/env_py312"
test ! -e "$STG_ENV"
micromamba create -y -p "$STG_ENV" -c conda-forge python=3.12 pip
STG_PY="$STG_ENV/bin/python"
"$STG_PY" -m pip install --disable-pip-version-check -r "$STG_PACKAGE/requirements-min.txt"
"$STG_PY" -m pip freeze > "$STG_ROOT/preflight/pip_freeze.txt"
"$STG_PY" - <<'PY' > "$STG_ROOT/preflight/python_sqlite.json"
import sys,sqlite3,json,importlib.metadata
assert sys.version_info[:2] == (3,12)
print(json.dumps({'python':sys.version,'executable':sys.executable,'sqlite':sqlite3.sqlite_version,'pydantic':importlib.metadata.version('pydantic'),'lxml':importlib.metadata.version('lxml')},indent=2))
PY

# Внутренние SHA256 проверяются ДО исполнения package-кода.
# Первая проверка была выполнена stdlib-Python при распаковке (см. выше в TXT).
"$STG_PY" "$STG_PACKAGE/verify_package.py" > "$STG_ROOT/preflight/package_verification.json"
(
    cd "$STG_PACKAGE"
    "$STG_PY" -m unittest discover -s tests -v
) > "$STG_ROOT/preflight/targeted_tests.log" 2>&1
cat "$STG_ROOT/preflight/targeted_tests.log"

# Поиск существующих f01/f02 и provenance файлов по имени + SHA256.
# Только /home/protasovs; другие фракции/union не импортируются.
# Если точных bytes нет, скрипт прекращает работу. Не исправлять hashes вручную.
mkdir "$STG_ROOT/input"
"$STG_PY" "$STG_PACKAGE/bind_manifest.py" \
    --search-root /home/protasovs \
    --out "$STG_ROOT/input/manifest.json"
sha256sum "$STG_ROOT/input/manifest.json" > "$STG_ROOT/preflight/bound_manifest.sha256"
PYTHONPATH="$STG_PACKAGE/src" "$STG_PY" - "$STG_ROOT/input/manifest.json" <<'PY' > "$STG_ROOT/preflight/source_verification.json"
import sys,json
from diagnostic_policy import source_hashes
r=source_hashes(sys.argv[1]);print(json.dumps(r,indent=2));assert r['status']=='PASS'
PY

# Режим trace выбирается ЯВНО. По умолчанию подготовлен traced pair.
# При запрещённом ptrace этот блок останавливается ДО imports.
STG_TRACE_MODE=trace
STG_TRACE_ARGS=()
case "$STG_TRACE_MODE" in
    trace)
        command -v strace >/dev/null || { echo 'STOP: strace отсутствует. Нет silent fallback.'; exit 2; }
        if strace -o "$STG_ROOT/preflight/ptrace_probe.log" -e trace=close true \
            2> "$STG_ROOT/preflight/ptrace_probe.stderr"; then
            STG_TRACE_ARGS=(--trace)
        else
            echo 'STOP: ptrace запрещён. Сохраните probe. Для явного untraced запуска установите STG_TRACE_MODE=untraced и заново выполните только этот блок и блок запуска.'
            exit 2
        fi
        ;;
    untraced)
        echo 'Explicit untraced mode selected; syscall actor attribution unavailable.' \
            > "$STG_ROOT/preflight/explicit_untraced.txt"
        ;;
    *) echo 'STOP: STG_TRACE_MODE должен быть trace или untraced'; exit 2 ;;
esac

# После среды/проверок снова требуется >=10 GiB свободного места.
STG_FREE_BYTES=$(df --output=avail -B1 "$STG_ROOT" | tail -n 1 | tr -d ' ')
test "$STG_FREE_BYTES" -ge 10737418240 || { echo 'STOP: свободно менее 10 GiB'; exit 2; }
STG_PAIR="$STG_ROOT/pair_$(date -u +%Y%m%dT%H%M%SZ)"
test ! -e "$STG_PAIR"
mkdir "$STG_PAIR"

# 1. Original: original scientific pipeline + opt-in rejection/cleanup retention.
# Ни export/commit, ни compact_store здесь не подменяются.
"$STG_PY" "$STG_PACKAGE/run_external.py" \
    --manifest "$STG_ROOT/input/manifest.json" \
    --work-root "$STG_PAIR" --mode original --min-free-gib 10 \
    --forensic "${STG_TRACE_ARGS[@]}"

# 2. Observer: делегирующее наблюдение границ, STRICT completeness и forensic mode.
# Эта команда исполняется только если первый run завершился exit 0.
"$STG_PY" "$STG_PACKAGE/run_external.py" \
    --manifest "$STG_ROOT/input/manifest.json" \
    --work-root "$STG_PAIR" --mode observed --min-free-gib 10 \
    --forensic "${STG_TRACE_ARGS[@]}"

# Конечные статусы, ожидаемые hashes и результаты независимого процесса.
cat "$STG_PAIR/original_logs/RESULT.json"
cat "$STG_PAIR/observed_logs/RESULT.json"
sha256sum "$STG_PAIR/original/native.sqlite" "$STG_PAIR/observed/native.sqlite" \
    > "$STG_ROOT/preflight/final_sqlite.sha256"
sha256sum "$STG_PAIR/original_logs/RESULT.json" "$STG_PAIR/observed_logs/RESULT.json" \
    "$STG_PAIR/original_logs/independent.json" "$STG_PAIR/observed_logs/independent.json" \
    > "$STG_ROOT/preflight/result_files.sha256"
df -B1 "$STG_ROOT" > "$STG_ROOT/preflight/disk_after_pair.txt"
echo "Finished bounded original/observer pair: $STG_PAIR"
echo 'G3-B remains OPEN pending scientific review of host evidence.'
