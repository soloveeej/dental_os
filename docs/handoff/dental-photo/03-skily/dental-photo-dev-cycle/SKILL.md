---
name: dental-photo-dev-cycle
description: Повний цикл роботи з кодом модуля фото (packages/dental-photo у soloveeej/dental_os): підключити репозиторій, середовище, тести, check-config, сторож приватності, коміт із префіксом photo:, пуш у main і оновлення стану. Застосовувати, коли я кажу «продовжуй», «виправ у модулі фото», «додай у код» або «що потрібно від мене, щоб рухатись далі?».
---

# Цикл роботи з кодом модуля фото

## Кроки

1. **Підключити репозиторій** `soloveeej/dental_os` з правом запису (`push`). Якщо сесія дає лише читання — одразу сказати мені, патчів в архіви не складати.
2. **Прочитати правила і стан:**
   - `CLAUDE.md`, `docs/architecture.md`;
   - розділ «Стан» у `packages/dental-photo/README.md`;
   - нотатку Проєкту `claude/photo-analysis.md`.

   Продовжувати з файлів, а не з пам'яті.
3. **Після перерви звірити, що вже зроблено:** `git fetch`, `git log --oneline -10`, `git status`. Нічого не повторювати.
4. **Середовище.** Пакет фото — поза робочим простором uv (Python ≥ 3.12):
   ```bash
   cd packages/dental-photo && uv venv && uv pip install -e ".[dev,api]"
   ```
   Корінь репозиторію: `uv sync --all-packages`.
5. **Зміна.** Мінімальна, з тестом, який падає без неї. Нових клінічних чисел не вводити. Невідоме позначати й питати.
6. **Перевірки:**
   ```bash
   .venv/bin/python -m pytest -q -p no:cacheprovider -o addopts=""
   .venv/bin/photoanalysis check-config
   .venv/bin/python tests/mutations/run.py --only <ID,...> -j 2 --out <file.json>   # лише нові/зачеплені поломки
   ```
   - У корені — `uv run --no-sync pytest tests`.
   - Якщо змінився контракт чи приклад — ще `uv run --no-sync pytest packages/dental-case/tests` (4–6 хв), див. скіл `module-contract-change`.
7. **Сторож приватності на змінених файлах:**
   ```bash
   python3 scripts/guard_private_files.py $(git status --short | awk '{print $2}')
   ```
8. **Коміт:**
   - префікс `photo:` (`root:` — корінь, `case:` — платформа);
   - один пакет на коміт;
   - повідомлення англійською: що і навіщо, номери знахідок аудиту, рядок «Tests: N passed»;
   - рядки авторства — як вимагає сесія.
9. **Пуш:**
   ```bash
   git fetch -q origin && git log --oneline HEAD..origin/main   # чи хтось запушив
   git rebase origin/main   # якщо так; потім знову тести кореня
   git push -q origin HEAD:main && git log --oneline -1 origin/main
   ```
10. **Оновити стан:**
    - таблицю в README пакета («Знахідка | Що зроблено»), розділ «Відкрито», версію;
    - нотатки Проєкту — скіл `project-notes-update`.
11. **Відповідь мені:**
    - що зроблено, коміти, числа тестів;
    - що не запускалось;
    - що відкрито і хто вирішує;
    - один наступний крок.

## Критерії якості

- Кожне число тестів має команду, за якою воно отримане. Неперевірене — «не запускалось».
- Жодних імен, номерів карток, дат пацієнтів у коді, тестах і комітах. Тестові назви — синтетичні: префікс-слово, роки 2090–2099; «Ivanenko» — умовне синтетичне прізвище репозиторію.
- Нове правило безпеки має рядок у `tests/mutations/catalog.py`, і цей рядок ловиться названим тестом.
- Імена імпорту й CLI (`photoanalysis`) не перейменовуються.

## Приклад

- **Вхід:** «продовжуй».
- **Результат:** «Перша частина в `main` (`927687a`): фото тепер рахує дні від якоря пацієнта, читає вихід dental-seg 2.0 і бачить скан, віддзеркалений до сегментації. Тести пакета фото (586), репозиторію (79) і платформи (173) проходять. Продовжую з журналом доступу…»

## Файли поруч

- `packages/dental-photo/README.md` (розділ «Стан»);
- `tests/mutations/catalog.py` і `run.py`;
- `scripts/guard_private_files.py`;
- скіли `audit-fixes-with-breaks`, `module-contract-change`, `project-notes-update`.
