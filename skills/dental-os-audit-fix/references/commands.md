# Команди роботи за аудитом з прикладом виводу

> Знімок на 10.12.2026, main @ 3b40db2; правду кажуть файли. Команди запущено 09.12.2026 з кореня
> репозиторію.

## Що змінилося після коміту, який бачив аудит

```console
$ grep -n "eaad433" docs/history-rewrite-map.txt        # якщо коміт аудиту «не знаходиться»: старий хеш → новий
100:eaad4335697de39907291492d547dd7db7b06a91 d8ef76d3f8a7d7f8d609c8cf5f3d1cd65ce1c0f7
$ git log --oneline d8ef76d..origin/main -- packages/dental-seg | wc -l
66
```

Аудит dental-seg від 08.11.2026 бачив `eaad433`; після переписування історії це `d8ef76d`. 66 — стільки комітів
пакета з'явилося після нього на 09.12.2026: частину знахідок вони вже закривали.

## Чи вкладення можна цитувати

```console
$ python3 scripts/guard_private_files.py <звіт аудиту> <завдання>
BLOCKED  <файл>: a card number with a scan time (line 147) - names of real exports never enter git; …
2 file(s) refused. Keep data under $DENTAL_OS_DATA (see docs/architecture.md).
```

Рядок `BLOCKED … (line N)` з кодом 1 означає: у вмісті файла є назва справжнього експорту. Такий файл не
копіюють і не цитують рядками, де вона стоїть. Архів чи сітку хук відхиляє за типом файла, не читаючи: архів
спершу розпаковують у нову теку й перевіряють текстові файли. Код 0 — не доказ чистоти: окремого прізвища чи
номера картки без часу скану хук не шукає (його власний опис, розділ «Not caught»).

## Навмисна поломка: чи тест тримає виправлення

```console
$ bash skills/dental-os-audit-fix/scripts/break_and_test.sh packages/dental-seg src/dentalseg/v1map.py \
      '103: V1_IGNORE' '103: 0' tests/dentalseg/test_ds_v1map.py
before the breakage: 4 passed in 0.11s
FAILED tests/dentalseg/test_ds_v1map.py::test_the_training_role_of_every_code_is_what_training_does[upper]
FAILED tests/dentalseg/test_ds_v1map.py::test_the_training_role_of_every_code_is_what_training_does[lower]
4 failed in 0.07s
CAUGHT: with '103: V1_IGNORE' -> '103: 0' in src/dentalseg/v1map.py, pytest fails
$ echo $?
0
```

Та сама поломка проти тестів, які її не стосуються:

```console
$ bash skills/dental-os-audit-fix/scripts/break_and_test.sh packages/dental-seg src/dentalseg/v1map.py \
      '103: V1_IGNORE' '103: 0' tests/dentalseg/test_ds_device.py
before the breakage: 10 passed in 3.37s
..........                                                               [100%]
10 passed in 3.45s
NOT CAUGHT: with '103: V1_IGNORE' -> '103: 0' in src/dentalseg/v1map.py, pytest still passes - no test holds this
$ echo $?
1
```

Скрипт працює в тимчасовій копії пакета; робоче дерево не змінюється. Спершу він проганяє ті самі тести на
незламаній копії. Код 2 означає «висновку немає»:
- «було» трапляється у файлі не рівно один раз;
- тести не проходять ще до поломки, або жоден не запустився — наприклад, усі пропущено без torch чи ваг:
  `BEFORE the breakage these tests do not pass, or none of them ran`;
- на зламаній копії pytest зламався сам, без жодного `failed`.

Файл і тести задають шляхами від теки пакета. Середовище без torch: `PY=uv bash …` — це
`<клон>/.venv/bin/python`; `PY="uv run python"` не працює, бо в тимчасовій копії uv збирає нове порожнє
середовище. Копіюється лише пакет: тест, якому потрібні файли кореня (реєстр моделей), у копії пропускається.

## Перевірка самої знахідки приватності

```console
$ git grep -nIE "[0-9]{3,}_[0-9]{14}"          # шаблон аудиту P0-01 по всьому дереву
$ echo $?
1
$ uv run pytest tests/test_guard_private_files.py
52 passed in 2.54s
```

Код 1 у `git grep` — збігів немає.
