# Stage2.3 External Host Preflight — 22.10.2026

Небольшой совместимый diagnostic patch к условно принятому Stage2.3 checkpoint.
Полные импорты в Work не запускались. G3-B OPEN, 24/48 scaling HOLD.

Изменены только внешние диагностические обёртки и safeguards. Все28 файлов
`src/native_studio/*.{py,sql}` и `src/foundation_contract/*.py` побайтно прежние.
`compact_store` не подменяется ни в observer, ни в forensic mode.
Метаданные идентификаций, FASTA attribution, parent correction и biological atlas
не пересчитывались. Scientific revision/таблицы проверяются по frozen expected policy.

## 1. Строгая полнота диагностики

`import_status`, `diagnostics_status`, `status`, post-close и expected hashes —
отдельные поля. Успешный импорт не означает COMPLETE_PASS.
Observer требует пять boundary records с domain/integrity/FK/summary checks,
две согласованные backup-проверки, matching backup hashes, неизменный logical digest,
post-close verification, source/core/public artifact hashes и frozen scientific
hashes. Отдельный внешний процесс сверяет closed DB повторно; его результат не
может повысить incomplete child до PASS.

- `DIAGNOSTIC_COMPLETE_PASS`: все проверки одного observer-run выполнены. Не repair,
  не production acceptance и не автоматическое закрытие G3-B.
- `IMPORTED_DIAGNOSTICS_INCOMPLETE`: импорт выполнен, часть диагностики отсутствует;
  exit4. Публикация может быть видима, но reliability PASS отсутствует.
- `FAIL`: определённое нарушение/отказ; exit1.
- `PREFLIGHT_FAILED`: до импорта отказал host/hash/disk/trace guard; exit2.
- `ORIGINAL_CONTROL_VERIFIED`: baseline passed closed-DB/expected/source checks;
  boundary diagnostics NOT_APPLICABLE_ORIGINAL_CONTROL, не COMPLETE_PASS.

Expected policy фиксирует scientific revision, core/parameter hashes, counts и
каждую non-meta таблицу. Runtime metadata (например patch-version Python) разрешено
отличаться от Work; ожидаемый binary SHA Work не является cross-runtime threshold.
Внутри одного запуска matching backup/logical/post-close hashes обязательны.

## 2. Opt-in forensic retention

`--forensic` в run_external.py/run_observed.py/run_original.py включает только
raw retention: при естественном исключении сначала сохраняются traceback и все
регулярные staging-файлы, включая SQLite, journal/WAL/SHM и temporary/nested files.
Затем сохраняется состояние перед автоматической очисткой после закрытия writer.
Original exception сохраняется отдельно от текущего cleanup/diagnostic exception.
Если копирование неполное/нестабильное, original staging НЕ удаляется.

Без флага сохраняется прежняя cleanup policy. Forensic mode оборачивает rejection
lifecycle callback и cleanup, не меняя successful scientific transformations.
Для baseline с --forensic нет observer export/commit hooks. Функция compact
сохраняет исходный object identity. Все raw copies помечены REJECTED_FORENSIC_ONLY;
активный writer/journal не является committed snapshot. SQLite repair, RW recovery,
immutable bypass, q recalculation и retry-until-success отсутствуют.

Нельзя гарантировать сохранение на полностью недоступном/заполненном storage,
после SIGKILL или power loss. Ошибка копирования не маскирует исходное исключение;
staging остаётся для ручной forensic-копии. Successful boundary backup bytes
обычно удаляются после проверки, как ранее. При backup exception forensic mode
копирует и временный backup до его удаления; если копия не удалась, temporary остаётся.

## Запуск

См. внешний TXT OMICS_STAGE23_COMMANDS_2026-10-22.txt: SHA256 ZIP, точные Bash-команды,
новая Python3.12 среда, pinned зависимости, source binding и original/observer pair.
Внутри ZIP: docs/OMICS_COMMANDS_BODY.sh и отдельный explicit untraced resume.
Не менять source hashes вручную. Не загружать original гигабайтный union.

```bash
python verify_package.py
python -m unittest discover -s tests -v
python run_external.py --help
```

Минимальный внешний пример после подготовки validated manifest:

```bash
python run_external.py --manifest /PERSISTENT/input.json --work-root /PERSISTENT/new_pair --mode original --forensic --trace
python run_external.py --manifest /PERSISTENT/input.json --work-root /PERSISTENT/new_pair --mode observed --forensic --trace
```

Требуется обычная local persistent Linux filesystem; overlay/tmpfs/network mounts
внешним контролем не считаются. По умолчанию >=10 GiB свободно перед каждым run;
для пары рекомендуется12–15 GiB или больше при trace/forensic copies. Если ptrace
запрещён, --trace блокирует импорт. Explicit untraced mode выбирается отдельно;
silent fallback нет. Все старые основные CLI flags сохранены, новые safeguards
делают exit/status более строгими по согласованному заданию.
