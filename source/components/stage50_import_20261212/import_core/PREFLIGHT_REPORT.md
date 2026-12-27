# Stage2.3 External Host Preflight — 22.10.2026

Подготовка завершена для независимого запуска на protasovs@omics.
**Полных импортов в Work: 0. Внешних запусков: 0. G3-B OPEN; scaling24/48 HOLD.**
Этот patch исправляет только два диагностических ограничения принятого checkpoint.
Причина прежних повреждений по-прежнему не установлена; repair не заявляется.

## Проверенный baseline

Источник: SemiTrypGuard_Stage2_3_Persistence_Isolation_2026-10-21.zip,
SHA256 a835d597e5217dfe5248681e2860bf3e0298eec5e9127b7aa0c6aae2a61f17e0.
Все118 файлов старого CHECKSUMS.tsv проверены. В новом пакете28 core/contract файлов
побайтно равны baseline. Изменения находятся вне этих модулей.

Frozen expected science:
- scientific revision: 5d0ad4c7fdcc3ff265ef263e6bc7219b0911155a1afc102c98b1cac1454af5fd;
- core code: ed24ebd3e2baaea6ca00c1b2a0d30f228b0b701e3402af53bc6400a00ca2034c;
- parameters: 79e00474e81a6ddc1cd2db248cb5ea75f478841bc7cfd4997fd43a19862410db;
- source manifest:21 specifications /17 native source byte identities;
- non-meta table hashes/counts взяты из принятой independent verification.

Новых PSM, identification q-values, FASTA mappings или scientific outputs не
генерировалось. Ожидаемая revision не пересчитана новым импортом, а зафиксирована
как внешний acceptance guard. Runtime metadata допускает документированную разницу
Python patch-version; scientific tables и parameter/core/revision hashes не ослаблены.
Work binary hash не навязывается иному SQLite runtime. Фактические Python/SQLite
и зависимости на omics записываются отдельно.

## Изменение 1 — strict diagnostic completeness

Поля import_status и diagnostics_status отделены. Observer не получает
DIAGNOSTIC_COMPLETE_PASS без пяти boundary checks, двух успешных согласованных
backup-проверок, domain/integrity/FK/summary checks, post-close validation,
matching boundary/post-close logical hashes и expected source/core/scientific/public
artifact hashes. Native status accepted_subset сам по себе недостаточен.

Отсутствующие/ошибочные diagnostic probes отражаются явно: imported+incomplete
возвращает exit4; установленное нарушение возвращает exit1. Original baseline
имеет NOT_APPLICABLE_ORIGINAL_CONTROL для boundary diagnostics, а не ложный
COMPLETE_PASS. Отдельный процесс контроллера повторно читает закрытый SQLite;
его PASS не повышает incomplete child до полного PASS. Сам COMPLETE_PASS ограничен
одним diagnostic run и не закрывает G3-B автоматически.

## Изменение 2 — opt-in forensic mode

Флаг --forensic включает raw capture при естественном исключении до writer close
и перед cleanup. Сохраняются SQLite, journal/WAL/SHM companions, nested/temp files,
исходный/current traceback и exception codes. Копируются также доступные собственные
regular unlinked temporary FD через pread: общий file offset pipeline не меняется.
Сохраняемые bytes не открываются SQLite на запись и не восстанавливаются.

Если копия неполная/нестабильная, automatic cleanup подавляется и original staging
остаётся на месте. Ошибка retention не маскирует первоначальное исключение.
Cleanup exception и ранняя diagnostic exception не заменяют сохранённый native
traceback. Копии маркируются REJECTED_FORENSIC_ONLY, atomic snapshot не заявляется.
Живое journal/temporary состояние может быть транзакционно несогласованным;
для анализа нужны все companions и журналы. SIGKILL/power loss/полностью недоступное
storage нельзя гарантированно перехватить. Никакого recovery, retry или изменения
scientific transformations нет. compact_store не заменён.

Baseline с forensic mode имеет только failure/cleanup hooks. Без этого opt-in
сохраняется прежняя cleanup policy и original CLI path. Основные прежние CLI flags
сохранены; exit/status стали строже по новому контракту. Parent-directory fsync
не менялся: его прежний отдельный durability gap остаётся за рамками этих двух правок.

## Короткая проверка

**34 targeted tests PASS:11 прежних +23 новых.** Runtime Work:
Python3.12.14 /SQLite3.53.1 /pydantic2.14.0 /lxml6.1.1.
Использованы только малые synthetic SQLite/byte fixtures, mock child processes
и конкретные контролируемые отказы; полного native intake не было.

Новые tests охватывают отсутствующие backups/boundaries, domain failure,
неправильные ожидаемые hashes, несовпадение post-close, source mismatch,
неповышение incomplete result независимым PASS, trace-denied/no-fallback,
pre-cleanup копии активного journal и temp files, unlinked FD/offset,
неполное копирование с сохранением staging, symlink refusal,
исходный traceback при последующем cleanup/diagnostic отказе и opt-out.
Это safeguard regression tests, не воспроизведение исторического natural mechanism.
Bash syntax проверен; CLI --help проверены. Команды хоста не исполнены.

## Команды и критерии omics

Внешний TXT содержит SHA256 ZIP, безопасную распаковку/проверку внутренних hashes,
проверку local persistent filesystem, >=10 GiB перед каждым запуском (рекомендуется
12–15 GiB для пары), отдельную Python3.12 среду, pinned dependencies и binding
реальных source files по basename+SHA256. Гигабайтный original union не нужен.
Далее ровно original и observer, последовательно, с opt-in forensic retention.

--trace выполняется только после успешного capability probe. При запрете импорт
блокируется, fallback отсутствует. Untraced pair — отдельный явный выбор со своими
новыми путями; сценарий resume есть внутри package. При первом неуспешном original
второй запуск автоматически не начинается. Не повторять до успеха.

## Текущее решение

- External preflight: READY FOR USER EXECUTION; host acceptance ещё не выполнен.
- G3-A: сохранить frozen scientific reconciliation без повторной обработки.
- G3-B: OPEN; ожидание attribution/persistent-host evidence.
- G1 Windows11: OPEN.
- G2: прежний CONDITIONAL ACCEPT f01/f02 identification-only, scope не расширен.
- 24/48 scaling: HOLD.
