# Зміна контракту модуля фото: модуль → корінь → платформа

> Знімок на 10.12.2026, `main` @ `d76f6c0`; правду кажуть файли. Контракти між пакетами описує
> `docs/architecture.md`, розділ «Contracts between packages»; напрям залежностей — там само. Приклад — 0.3.0 (25.11).

Контракт — це схема результату (`schemas/photo-analysis-result.schema.json`), приклади (`schemas/examples/`), схема
споживача, `api/openapi.yaml`. Їх читає платформа `dental-case` і тести в корені.

## Кроки

1. **Модуль, коміт `photo:`**
   - версія схеми: семвер у `$id` схеми й `SCHEMA_VERSION` у `src/photoanalysis/pipeline/run.py`; в `api/openapi.yaml` —
     та сама з `-draft`;
   - старе поле не приймати мовчки: відхиляти з явною помилкою (так відхиляються `days_from_first_scan` після 1.2.0);
   - `scripts/make_examples.py`, `scripts/make_consumer_schema.py`;
   - ADR з причиною (`docs/adr/00NN-….md`);
   - тести пакета, `check-config`, поломки для нових правил.
2. **Корінь, коміт `root:`**
   - `docs/architecture.md` — абзац про контракт фото;
   - тести контрактів: `tests/test_anchor_contract.py` (якір дат), `tests/test_seg_photo_contract.py` (скан dental-seg →
     фото), `tests/test_case_contracts.py`;
   - `uv run --no-sync pytest tests`.
3. **Платформа, коміт `case:`** — лише якщо змінився формат результату
   - адаптер `packages/dental-case/src/dentalcase/adapters.py`: нова версія читається, стара відхиляється, невідома —
     `unknown_format`;
   - побайтова копія схеми в `packages/dental-case/src/dentalcase/module_schemas/dental-photo/`;
   - фікстури: `uv run --no-sync python .claude/skills/photo-module/scripts/refresh_photo_fixtures.py`, прочитати
     `git diff packages/dental-case/tests/data/modules`, далі швидка перевірка
     `uv run --no-sync pytest -q packages/dental-case/tests/test_adapters.py tests/test_case_contracts.py` і повний
     прогін `uv run --no-sync pytest -q packages/dental-case/tests -k "not every_combination"` у фоні (10.12 —
     51 хвилина на двох ядрах; найповільніший тест лишається на кінець: `CLAUDE.md`, правило 9).
4. **Фікстури оновлювати й тоді, коли формат не мінявся**, а змінився лише приклад (наприклад, `config_sha256` після
   правки конфігу): тест платформи вимагає побайтової копії прикладу. Такий коміт — теж `case:` (файли лежать у
   пакеті платформи), одразу після коміту `photo:` з новим прикладом, одним пушем.
5. **Спершу все в робочому дереві, потім три коміти.** Усі три зміни готуються в дереві, і на ньому проходять тести
   пакета, кореня й платформи; далі коміти по порядку (`photo:`, `root:`, `case:`) без пушу між ними: поки немає
   коміту з фікстурами, `tests/test_case_contracts.py` на проміжному коміті червоний. Потім `git fetch`, `rebase` на
   `origin/main`, тести кореня ще раз, один пуш. Правило 8 `CLAUDE.md` дозволяє зміну контракту, що зачіпає кілька
   пакетів, і одним комітом — так робити, коли проміжний червоний стан заважає (наприклад, іншому чатові).
6. **Повідомити чат платформи.** Чати між собою не розмовляють: написати, які поля нові, у `claude/index.md`
   («Що змінилося») і в нотатці модуля та сказати мені — я передам або чат платформи прочитає це на початку своєї
   роботи (його нотатки — `claude/patient-avatar*.md`). Що робити з новими полями, вирішує він. Пакет платформи — не
   цього чату: правити в ньому лише адаптер фото, копію схеми фото й фікстури фото.

## Перевірка наприкінці

- `tests/test_case_contracts.py` і всі тести `dental-case` зелені;
- у диффі фікстур — лише очікувані поля;
- у прикладах — лише синтетичний кейс;
- `docs/architecture.md` і README пакета називають ту саму версію схеми, що й `SCHEMA_VERSION`.
