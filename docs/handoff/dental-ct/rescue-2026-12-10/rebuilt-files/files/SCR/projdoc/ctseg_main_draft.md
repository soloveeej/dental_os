# Сегментація й аналіз КПКТ: стан (18.11.2026)

Блок 2 Treatment planning OS для КПКТ. Код — пакет `dental-ct`, команда `dentalct`, **`packages/dental-ct` у
монорепозиторії `github.com/soloveeej/dental_os`**, гілка `main`. Стан, рішення й відкриті питання живуть у
репозиторії: розділ «Стан» `packages/dental-ct/README.md`, специфікація фаз 0–4 `packages/dental-ct/docs/ct-analysis/`,
протокол даних `docs/data-protocol.md`, ліцензії `docs/licences.md`, записи гейтів аудиту `docs/reviews/`. Ця нотатка —
вказівник і короткий підсумок; історія 28.10–13.11 — `claude/ct-segmentation-archive-2026-10.md`. Хеші комітів до
13.11 — старі (історію `main` переписано 13.11): нові — `docs/history-rewrite-map.txt`.

## Правило даних
- Том клініки — оригінал, знеособлений NIfTI чи архів браузерної сторінки — **лишається в клініці**. У чат — лише після
  defacing, валідації V-07 і згоди пацієнта (R-ANON-02, OQ10 а); на RunPod — ніколи (Q5 а, R-ANON-06, R-SEC-06,
  корінь `CLAUDE.md` п. 7). У чат — лише агреговані виводи без даних пацієнта.
- Браузерний «Знеособлювач КПКТ» (артефакт https://claude.ai/artifact/19bXfGy9mLZ4kyE6CSZEWx = `tools/dicom-anonymizer.html`)
  знеособлює **частково**: обличчя й 490 з 598 атрибутів PS3.15 E.1-1 лишаються (аудит 17.11.2026, P0-01). Порада про
  чат прибрана, файли позначено Patient Identity Removed = NO; до рішення Л-1 знімків клініки ним не обробляти.

## Стан коротко
<!-- STATE -->

## Аудит 17.11.2026
<!-- AUDIT -->

## Як продовжити в новому чаті
- Підключити репозиторій `soloveeej/dental_os`, прочитати кореневий `CLAUDE.md` (зокрема п. 10 — історію переписано),
  `docs/architecture.md`, розділ «Стан» README пакета.
- Середовище: `uv sync --all-packages` (без torch; тести з torch тоді пропускаються). Тести:
  `uv run pytest packages/dental-ct/tests -m "not slow"` (≈ 15–25 хв на двох ядрах), тест репозиторію
  `uv run pytest tests`; `uv run dentalct check-config` — пороги проти коду. Тест ядра браузерної сторінки:
  `DENTALCT_DCMJS=<node_modules з dcmjs 0.29.13>`.
- Коміти з префіксом `ct:`, пуш у `main`; гейт етапу — тести, незалежний огляд окремим агентом, виправлення, повторна
  перевірка, запис у `docs/reviews/`.
- Под: не запускати, доки фаза 4 не затверджена й скрипт не відкладає S-INT, не перевіряє дублікатів і не хешує
  результати (аудит P1-09). Архів для пода: `git archive --format=zip --prefix=dental-ct/ HEAD:packages/dental-ct -o
  dental-ct-runpod.zip`.
