---
name: dental-os-commit-push
description: Перевіряє, комітить і пушить зміну пакета dental-seg (і будь-якого пакета dental_os) у main — тести з torch і без, тести кореня, документи вимог, сторож приватності, повідомлення коміту з префіксом. Застосовувати щоразу, коли робота в репозиторії завершена і я кажу «коміть», «пуш», «закривай пункт».
---

# Коміт і пуш у монорепо dental_os

## Кроки
1. **Підготовка середовища (раз на сесію).**
   - `cd /home/claude/dental_os && uv sync --all-packages`; для тестів з вагами — `uv pip install torch` і ваги
     `packages/dental-seg/models/teeth3ds_v1.pt`, `main_v1.pt`, `cand_b.pt` (у git їх немає; sha256 — у
     `models/registry.yaml`; беруться з архівів на Mac).
   - Клон може бути неглибоким (50 комітів): для перевірки, чи коміт у `main`, — `git fetch --deepen=300`.
2. **Тести** (довгі — у фоні з очікуванням на файл виводу; ліміт однієї команди — 10 хв):
   - з torch, з `packages/dental-seg`: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider -m "not slow" tests`;
   - без torch, з кореня: `uv run pytest packages/dental-seg/tests -m "not slow"`;
   - корінь: `uv run pytest tests` (у ньому контрактний тест платформи: зміна схеми dental-seg чи її прикладів його
     червонить — тоді `dental-case` іде за нею своїм комітом `case:`);
   - документи вимог: `python3 -I docs/phase0/tools/build_docs.py` → `all checks passed`;
   - змінені файли: `uv run ruff check --ignore I001 <файли>` (I001 — відома розбіжність конфігурації кореня,
     у пакеті ~89 таких; ISC004 у пакеті теж прийнятий стиль).
3. **Окремий коміт для окремої знахідки.** Якщо під час роботи знайшлася інша помилка — виправити її своїм комітом:
   відкласти незавершене (`git stash push -- <файли>`, нові файли — перенести в scratch), виправити, прогнати тести,
   закомітити, повернути відкладене й донести виправлення в нього.
4. **Коміт** лише потрібних файлів (`git add <файли>`, не `-A`). Хук pre-commit `guard-private-files` перевіряє вміст:
   номер картки з часом скану, ім'я чи ініціали з часом скану відхиляються — у синтетиці лише префікс-слово й роки
   2090–2099 (`demo_20900101000000_UpperJaw.stl`, `democase`).
5. **Повідомлення коміту** — шаблон нижче; без дат; кількості тестів — з виводу цього запуску.
6. **Пуш:** `git pull --rebase && git push origin main`. Відхилено (хтось запушив) — ще раз `git pull --rebase`,
   хеш коміту зміниться — у документи й нотатки писати хеш після ребейзу. Перевірити: `git status -sb` →
   `## main...origin/main`.
7. **Після пушу:** якщо пуш не вдався — сказати мені одразу. Оновити нотатку проєкту (скіл `dental-os-project-note`).

## Шаблон повідомлення коміту
```
seg: <що змінилося, коротко> (D-xx)

<Що знайдено / навіщо; що зроблено; що лишилося. Абзац англійською, як інші коміти пакета.>

Tests: <файли тестів> (<кількість>). From packages/dental-seg with torch (python3 -m pytest -q -m "not slow"
tests): <N> passed, <M> deselected. Without torch (uv run pytest packages/dental-seg/tests -m "not slow"): <N>
passed, <K> skipped, <M> deselected. Repository (uv run pytest tests): <N> passed. build_docs.py: all checks passed.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: <посилання на сесію>
```
Префікси: `seg:`, `ct:`, `ceph:`, `tmj:`, `photo:`, `case:`, `face:`, `viewer:`, `root:`.

## Критерії якості
- Усі три набори тестів і `build_docs` пройдено на тому самому дереві, що комітиться; числа в повідомленні — з цього
  запуску; що не запускалося — так і написано.
- Один пакет на коміт (корінь — окремим `root:`), крім зміни контракту, що зачіпає кілька.
- `git status -sb` після пушу без «ahead».

## Приклад
Вхід: «закоміть виправлення `--device`».
Результат: коміт `3dc75de seg: dentalseg predict wrote no document with its default --device auto (D-90)`;
тести: з torch 590 passed, 3 deselected; без torch 550 passed, 36 skipped, 1 deselected; корінь 68 passed;
`build_docs.py`: all checks passed; пуш пройшов після `git pull --rebase`.

## Що покласти поруч
- Кореневий `CLAUDE.md` (п. 8–9) і `packages/dental-seg/CLAUDE.md` (п. 12, команди).
