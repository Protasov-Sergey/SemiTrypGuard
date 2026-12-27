# Только если ptrace probe уже отказал и пользователь ЯВНО выбрал untraced control.
# Выполнять в новой SSH-сессии как protasovs; первоначальные probe не удалять.
set -euo pipefail
umask 077
test "$(id -un)" = 'protasovs'
STG_ROOT=/home/protasovs/SemiTrypGuard_Stage23_External_20261022
STG_PACKAGE="$STG_ROOT/package/SemiTrypGuard_Stage23_External_Preflight"
STG_PY="$STG_ROOT/env_py312/bin/python"
test -x "$STG_PY"
"$STG_PY" "$STG_PACKAGE/verify_package.py"
echo 'Explicit user-selected untraced control; actor syscall evidence unavailable.' \
    > "$STG_ROOT/preflight/explicit_untraced.txt"
STG_PAIR="$STG_ROOT/untraced_pair_$(date -u +%Y%m%dT%H%M%SZ)"
test ! -e "$STG_PAIR"
mkdir "$STG_PAIR"
"$STG_PY" "$STG_PACKAGE/run_external.py" \
    --manifest "$STG_ROOT/input/manifest.json" --work-root "$STG_PAIR" \
    --mode original --min-free-gib 10 --forensic
"$STG_PY" "$STG_PACKAGE/run_external.py" \
    --manifest "$STG_ROOT/input/manifest.json" --work-root "$STG_PAIR" \
    --mode observed --min-free-gib 10 --forensic
cat "$STG_PAIR/original_logs/RESULT.json"
cat "$STG_PAIR/observed_logs/RESULT.json"
echo "Bounded explicitly untraced pair finished: $STG_PAIR; G3-B OPEN."
