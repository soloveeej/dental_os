# Команди розділу «У dental-ceph» з прикладом виводу

Знімок на 10.12.2026, `main` @ `aa95b09`; правду кажуть файли пакета. Кожну команду запущено з кореня клону
`dental_os` під час написання скіла; вивід скорочено. `<тека>` — тимчасова тека того запуску, `<порятунок>` —
робоча тека сесії (там лежали файл повідомлення коміту й сторінки історії). Числа у виводі — стан того дня.

`break_and_test.sh` від 10.12.2026 (чат dental-seg) спершу проганяє ті самі тести на незміненій копії — рядок
`before the breakage: …` — і, якщо вони там не проходять, зупиняється з кодом 2; раніше на всьому файлі тестів
dental-ceph він казав хибне `CAUGHT`. Код виходу в заголовку кожного запуску — справжній, у дужках — очікуваний.

## що лишилося з аудиту dental-ceph і чиє рішення

```bash
bash skills/dental-os-audit-fix/scripts/audit_left.sh packages/dental-ceph
```

Код виходу 0, 0.0 с. Вивід:

```text
== записи аудиту в packages/dental-ceph:
packages/dental-ceph/docs/audit_17_11.md
packages/dental-ceph/docs/reviews/audit_17_11_batch_25_11.md
packages/dental-ceph/docs/reviews/audit_17_11_p2_08_p2_03_p2_11.md
…
| P2-10 — CI | згода на хвилини GitHub Actions приватного репозиторію | лікар |
| P2-12 | РЛ-6 — підтвердити Р16 «(б)» (відповідь з іншої розмови 13.11) | лікар |
| P3-03 — переписати `bilateral.analyse` і `measure.measure_case` | згода на велику переробку найризикованішого коду (розмір L) | лікар |
| РЛ-7 | підтвердити (а): SNA, ANB, SN–GoGn і Wits — `verify`, доки немає сторінки джерела (діє тимчасово; z і статуси ті самі) | лікар |
| РЛ-8 | результат без перегляду лікаря | лікар |
| РГ-1, РГ-2 | статус і клас ПЗ, тяжкість і імовірність небезпек `docs/risks.md` | регуляторний консультант |
| мої прочитання | `docs/assumptions.md`, п. 92–105 (`verify`) | лікар |

Звіт HTML/PDF (крок 6 етапу 2) і нові правила для Ar з одним контуром відкладено рішенням 18.11.
```

## те саме для пакета, де запис аудиту — розділ файла стану

```bash
bash skills/dental-os-audit-fix/scripts/audit_left.sh packages/dental-seg
```

Код виходу 0, 0.0 с. Вивід:

```text
у packages/dental-seg/docs окремого запису аудиту немає; заголовки файлів стану, де згадано аудит:
packages/dental-seg/docs/STATUS.md:43:## The independent audit of 8.11.2026 (main @ eaad433): fixes from 12.11.2026
```

## пакет без запису аудиту й без заголовка про аудит - код 1

```bash
bash skills/dental-os-audit-fix/scripts/audit_left.sh packages/dental-face
```

Код виходу 1 (так і має бути: 1), 0.0 с. Вивід:

```text
у packages/dental-face/docs окремого запису аудиту немає; заголовки файлів стану, де згадано аудит:
(жодного) - звіт аудиту лежить у Проєкті: claude/audit-<пакет>-<дата>.md
```

## поломка в копії пакета: лише тести знахідки - зловлено

```bash
PY=uv bash skills/dental-os-audit-fix/scripts/break_and_test.sh packages/dental-ceph src/dentalceph/filetime.py '    return float(FIXED_MTIME) if prev is None else max(float(prev) + 1.0, float(FIXED_MTIME))' '    return float(FIXED_MTIME)' tests/test_audit_17_11.py -o addopts= -k p3_07
```

Код виходу 0, 2.3 с. Вивід:

```text
before the breakage: 2 passed, 209 deselected in 0.88s
=========================== short test summary info ============================
FAILED tests/test_audit_17_11.py::test_p3_07_the_files_the_module_writes_carry_no_time_of_the_visit
1 failed, 1 passed, 209 deselected in 0.63s
CAUGHT: with '    return float(FIXED_MTIME) if prev is None else max(float(prev) + 1.0, float(FIXED_MTIME))' -> '    return float(FIXED_MTIME)' in src/dentalceph/filetime
```

## нешкідлива заміна (пробіл у кінці першого рядка файла), лише тести знахідки - не зловлено, код 1: на копії ці тести проходять

```bash
L=$(sed -n 1p packages/dental-ceph/src/dentalceph/filetime.py); PY=uv bash skills/dental-os-audit-fix/scripts/break_and_test.sh packages/dental-ceph src/dentalceph/filetime.py "$L" "$L " tests/test_audit_17_11.py -o addopts= -k p3_07
```

Код виходу 1 (так і має бути: 1), 2.2 с. Вивід:

```text
before the breakage: 2 passed, 209 deselected in 0.95s
..                                                                       [100%]
2 passed, 209 deselected in 0.50s
NOT CAUGHT: with '"""Час файлів, які модуль пише в знеособлені теки, — без дати (аудит 17.11, P3-07; огляд 25.11, № 3, № 12–14).' -> '"""Час файлів, які модуль пише в зне
```

## ПАСТКА: та сама нешкідлива заміна, але весь файл тестів - код 2, висновку немає (три тести читають корінь репозиторію, а копія лежить поза ним; до 10.12.2026 скрипт тут казав хибне CAUGHT з кодом 0)

```bash
L=$(sed -n 1p packages/dental-ceph/src/dentalceph/filetime.py); PY=uv bash skills/dental-os-audit-fix/scripts/break_and_test.sh packages/dental-ceph src/dentalceph/filetime.py "$L" "$L " tests/test_audit_17_11.py -o addopts=
```

Код виходу 2 (так і має бути: 2), 90.1 с. Вивід:

```text
FAILED tests/test_audit_17_11.py::test_p3_01_the_root_readme_names_the_current_version
FAILED tests/test_audit_17_11.py::test_p3_02_python_and_test_dependencies_as_in_the_repository
3 failed, 208 passed in 89.53s (0:01:29)
BEFORE the breakage these tests do not pass, or none of them ran (exit 1): nothing can be concluded
```

## кілька поломок списком у робочому дереві (спершу прогін без поломок; файли відновлюються)

```bash
python3 skills/dental-os-independent-review/scripts/mutate.py skills/dental-os-independent-review/scripts/mutations_example.json -- uv run pytest packages/dental-ceph/tests/test_audit_17_11.py -q -p no:cacheprovider -o addopts= --tb=no -x -k "p3_07 or review_b"
```

Код виходу 0, 3.3 с. Вивід:

```text
базовий прогін: 8 passed, 203 deselected in 0.92s
constant_time_again: CAUGHT 1 failed, 203 deselected in 0.44s
atime_not_aligned: CAUGHT 1 failed, 203 deselected in 0.76s
разом 2: зловлено 2, не зловлено 0, шаблон не знайдено 0, помилок запуску 0; файли відновлено: так
```

## версія dental-ceph в усіх місцях

```bash
python3 .claude/skills/ceph-module/scripts/version_check.py packages/dental-ceph
```

Код виходу 0, 0.0 с. Вивід:

```text
0.11.0.dev30       packages/dental-ceph/pyproject.toml
0.11.0.dev30       packages/dental-ceph/src/dentalceph/__init__.py
0.11.0.dev30       uv.lock
0.11.0.dev30       README.md (рядок пакета)
однакова: 0.11.0.dev30 у 4 місцях з 4
```

## повідомлення коміту

```bash
bash .claude/skills/ceph-module/scripts/commit_check.sh <порятунок>/msg/ceph_history.txt ceph
```

Код виходу 0, 0.0 с. Вивід:

```text
ok: ceph: docs/history - the development chat's archive (brief, decisions verbatim, prompts, scripts)
```
