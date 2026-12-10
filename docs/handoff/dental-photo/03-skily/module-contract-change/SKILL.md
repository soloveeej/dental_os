---
name: module-contract-change
description: Змінити контракт модуля фото (схема результату, OpenAPI, формат днів чи сканів) так, щоб платформа dental-case і тести кореня репозиторію пройшли, з окремими комітами photo:, root: і case:. Застосовувати, коли змінюється схема чи приклад або платформа надсилає запит на зміну контракту (ЗК-…).
---

# Зміна контракту модуля → корінь і платформа

## Кроки

1. **Модуль (`photo:`):**
   - підняти версію схеми: семвер, `$id`, `SCHEMA_VERSION` у `pipeline/run.py`; для `api/openapi.yaml` — `x.y.z-draft`;
   - старі поля відхиляти з явною помилкою (як `days_from_first_scan` після 1.2.0), а не приймати мовчки;
   - перегенерувати приклади (`scripts/make_examples.py`) і споживацьку схему (`scripts/make_consumer_schema.py`);
   - ADR з причиною;
   - тести пакета й `check-config`.
2. **Корінь (`root:`):**
   - `docs/architecture.md` (контракти);
   - тести контрактів між модулями: `tests/test_anchor_contract.py` (якір дат), `tests/test_seg_photo_contract.py` (скан dental-seg → фото);
   - `uv run --no-sync pytest tests`.
3. **Платформа (`case:`)**, якщо змінився формат результату:
   - `packages/dental-case/src/dentalcase/adapters.py` — нова версія; стара відхиляється, невідома — `unknown_format`;
   - байт-у-байт копія схеми в `module_schemas/dental-photo/`;
   - фікстури.
4. **Фікстури платформи** треба оновити навіть тоді, коли в прикладі змінився лише `config_sha256`: тест `test_the_fixtures_copied_from_module_examples_are_still_the_examples` вимагає побайтової копії. Скрипт `refresh_photo_fixtures.py` (поруч) оновлює лише фікстури dental-photo функціями самої платформи (`record`, `photo_variants`) і переписує їхні sha256 у `fixtures.json`:
   ```bash
   uv run --no-sync python refresh_photo_fixtures.py <тимчасова-тека>
   uv run --no-sync pytest -q packages/dental-case/tests
   ```
5. **Коміти окремо:** `photo:`, далі `root:`, далі `case:`; перед кожним — тести відповідного пакета.
6. **Пуш.** `git fetch` і за потреби `rebase` на `origin/main`, знову тести кореня, потім пуш.
7. **Повідомити чат платформи:** які поля нові. Приклад: чи бере платформа `days_from_anchor` фото — вирішує вона.

## Критерії якості

- Тест кореня `tests/test_case_contracts.py` зелений, `dental-case` — усі тести.
- У диффі фікстур змінилися лише очікувані поля (`config_sha256`, `run_id`, `duration_ms`).
- Нічого з даних пацієнтів у прикладах: лише синтетичний кейс.

## Приклад

- **Вхід:** запит платформи ЗК-10 «фото рахує дні від якоря, як інші модулі».
- **Результат (25.11):**
  - `photo:` `40b7506` — схема 1.2.0, `days_from_anchor`, `photoanalysis import`;
  - `root:` `a57ae28` — фото в тесті якоря;
  - `case:` `927687a` — адаптер 1.2.0;
  - пізніше `case:` `28989d1` — оновлені фікстури після зміни конфігу.

## Файли поруч

- `refresh_photo_fixtures.py`;
- у репозиторії: `packages/dental-case/scripts/make_module_fixtures.py`, `tests/test_case_contracts.py`, `docs/architecture.md`.
