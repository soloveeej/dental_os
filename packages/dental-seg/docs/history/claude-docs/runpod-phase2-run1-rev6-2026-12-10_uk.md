<!-- Claude Docs document «dental-seg — запуск пода 2-1» (https://claude.ai/artifact/CvQMxqpqNkEM3rnJ315T77), revision 6, exported to Markdown on 10.12.2026 through
     the docs connector. Everything below this comment is the export as it came, byte for byte.
     The export keeps the date chip and the author chip as text; nothing else was left out.
     The package's own document on the same subject is docs/runpod_phase2_run1.md. A line comparison on 10.12.2026 found the
     same commands and the same table of steps in both; the package's file is wrapped differently and says at more length
     what the run does. The work followed the file of the package. This file is a record; do not edit it. -->

# dental-seg — запуск пода 2-1

Nov 5, 2026 · @Ivan

> **Виконано 5.11.2026.** RTX A6000, новий том, 1 год 42 хв. K-26 не виконано: чекпоінтів seed 43 і 44 на томі не було. Результати й висновки — `docs/phase2/run1_results_uk.md` (розбір 6.11.2026). Нижче — інструкція в тому вигляді, у якому її виконували.

**Погоджено 5.11.2026 (G-34), ≈ 3,5 год RTX A6000.** Запуск нічого не навчає й не торкається даних клініки: він збирає дані для CONV-04 (мітка щелепи), CONV-05 (рамка) і K-26 (межі T-20 на 600 сканах). Копія в репозиторії — `docs/runpod_phase2_run1.md`.

## Под

Найкраще — том гейту фази 1: на ньому вже є Teeth3DS+ (`/workspace/teeth3ds-data`), імпорт і індекс відбитків (`/workspace/phase1-gate-run`), тож кроки 3–6 займуть хвилини.

- Том запуску 5.11 має чекпоінт seed 44: `/workspace/phase1-gate-run/model_seed44.pt`.
- Чекпоінт seed 43 лишився на томі запуску 4.11 (`/workspace/phase1-gate-run/model_seed43.pt`). Якщо той под ще є, завантажте файл з нього (JupyterLab: права кнопка → Download) і покладіть у `/workspace` цього пода. Без нього K-26 покаже числа одного seed.
- Новий под: RTX A6000 (або A40), шаблон Runpod PyTorch, диск тому від 60 ГБ, On-Demand. Тоді скрипт сам завантажить Teeth3DS+ і зробить імпорт (≈ 20 хв більше), а K-26 пропустить, якщо чекпоінтів не покласти.

## Запуск

Покладіть новий архів коду `dental-seg-phase1.zip` у `/workspace` і виконайте в терміналі JupyterLab:

```bash
cd /workspace && python3 -m zipfile -e "$(ls -t /workspace/dental-seg-phase1*.zip | head -1)" /workspace && bash /workspace/dental-seg/scripts/runpod_phase2_run1.sh
```

З чекпоінтом seed 43, перенесеним з іншого пода, останню частину команди почніть так:

```bash
SEED_CKPTS="43=/workspace/model_seed43.pt" bash /workspace/dental-seg/scripts/runpod_phase2_run1.sh
```

- **Статус:** `bash /workspace/dental-seg/scripts/runpod_phase2_run1.sh status`; журнал: `tail -n 30 -f /workspace/phase2-run1/run.log`.
- **Зупинити:** `bash /workspace/dental-seg/scripts/runpod_phase2_run1.sh stop`.
- **Продовжити** (і після Stop/Start пода): `bash /workspace/dental-seg/scripts/runpod_phase2_run1.sh` — виконані кроки пропускаються. Повну команду з розпакуванням удруге не запускайте: вона перезаписує код, що саме виконується.
- **Почати заново:** `… restart` (тека попереднього запуску переноситься в `phase2-run1.prevN`).
- **OSF недоступний** на новому поді: покладіть `data_part_1.zip` … `data_part_7.zip` у `/workspace/teeth3ds-data/zips` і запустіть з `OSF=0`.

## Кроки й час

Разом ≈ 3,5 год з обома чекпоінтами і ≈ 2 год без K-26; найдовше тривають проходи моделей по 600 сканах.

| Крок | Що відбувається | Орієнтовно |
| --- | --- | --- |
| 1–2 | середовище; автотести | ≈ 15 хв |
| 3–6 | дані, імпорт, списки, перевірка витоку; на томі гейту — повторне використання | хвилини (новий том ≈ 20 хв) |
| 7 | ознаки щелепи з еталонної розмітки: 1165 навчальних і 600 тестових сканів (CPU) | ≈ 5 хв |
| 8 | `teeth3ds_v1` на всіх 600 тестових сканах; ознаки прогнозів | ≈ 50 хв |
| 9 | перевірка щелепи: навчання й оцінка (CPU) | хвилини |
| 10 | рамка й рендери 99 сканів (CPU) | ≈ 5 хв |
| 11 | K-26: seed 43 і 44 на 600 сканах, межі там | ≈ 50 хв на кожен наявний чекпоінт |
| 12 | архів `results_phase2_run1.zip` (без сканів і моделей; рендери — так) | хвилини |

## Результати

Наприкінці в `/workspace` буде `results_phase2_run1.zip`:

1. JupyterLab: права кнопка на файлі → Download;
2. надішліть його в чат;
3. зупиніть под.

Якщо скрипт зупинився з помилкою, він запакує `results_phase2_run1_FAILED.zip` — надішліть його. Том із даними не видаляйте, поки архів не завантажено: запуски 2-2 і 2-3 теж використають Teeth3DS+ з нього.
