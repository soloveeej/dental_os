Продовжую фазу 2 й доводжу її до кінця сам. На питання до вас відповідаю за найкращим варіантом і записую кожну відповідь у журнал рішень. Спершу перевірю, що змінилося в репозиторії за п'ять днів.

-----

Design updated for the landed dental-ct. Now the geometry core: `frames.py`, `conventions.py`, and the parameter file.

-----

Now the photo adapter's own dates and the date contradictions.

-----

Docs are not read by the tests; I'll update them while the contract tests run.

-----

Now the core module. I'll write `registration.py` with the observation and derivation logic.

-----

Now the manifest/state changes for the fusion step (partner and the files given to each run).

-----

Now the phase 2 tests, with real modules in a session fixture.

-----

Now the page (step 5): frames, registrations with their checks, links, the tooth map and the layers on a chosen day.

-----

Now I'll work through the review's findings. First the adapters (numbering withheld, limited teeth, one-jaw fusions, warnings, units, format).

-----

Now I'll write the reworked registration module.

-----

Now the schema edits, made as exact text replacements so the file keeps its layout.

-----

Now the new tests for the review's findings, appended to the registration tests.

-----

Now the breakage script, rewritten for the reviewed code with a breakage for every finding.

-----

Now the requirement and hazard tables for phase 2.

-----

Now the eight phase 1b breakage texts, moved to the orchestrator's current lines with the same meaning.

-----

Now the identity rule in `registration.py`.

-----

Now the adapter test for the new observation.

-----

Now the patient frame (finding 6).

-----

Now the links (two fusions of one pair; a CBCT withheld by a contradiction).

-----

Now the builder's order (contradictions first, then everything derived) and the failed run's files.

-----

Now the tests of each re-check finding.

-----

Third check returned: no critical or major findings, 7 minor and 4 nits. I'll fix each one now, with a test and a breakage for each.

-----

Now the schema edits.

-----

Now the registration changes: derive with decisions, the worst-of orders, and the parser's check of decision states.

-----

Now the parser rules for views and the review, and the review module's check of a case entry.

-----

Now the glossary terms for phase 3's values (proposed, glossary 0.5.0 draft).

-----

Now the status, README, requirement and hazard rows.

-----

Now the adapter changes: the module's words (Д-63) and how its quality was checked (Д-64).

-----

Now the version bump to 0.6.0 with the earlier 0.5 kept as it is, and a test for Д-59 that was missing.

-----

Serve the verified bytes, not a second read of the file (a file changed between the check and the read must never be served):

-----

Now the scene test rewritten to re-derive the links after the edit, and to hold the defensive branch:

-----

Extend the changed-view test so the orchestrator's keep rule itself is held, and add a test of the surfaces the orchestrator collects:

-----

Let me check the review's findings against the code before fixing anything, starting with its claims about the modules.

-----

Now the queue's fixes: every inconsistent pair asked its cause wherever its link is, the photo and dental-seg tools as the modules document them, and `labeled` asked:

-----

Now the tests for the queue's corrected tools and the inconsistent pair whose jaw dental-ct could not register:

-----

Now the report's banners, disclaimers and warnings carried as its words, and the active-content check made as strict as its docstring says:

-----

Now the viewer's changes, written carefully as one set:

-----

Now the test additions and the breakage updates together:

-----

Now the breakage list: the nine moved texts and the new controls.

-----

**Фаза 3 «Аватар і перегляд лікарем» зроблена й перевірена. Відкрите лише одне: формативна перевірка з вами за робочим місцем.** Ваша вказівка від 30.11 замінює ваше підтвердження воріт, але не перевірку, яку можна зробити тільки з вами. Усе в `main` (`19903a0`).

### Що не пройшло або не запускалось
- Не впало нічого.
- Не запускались:
  - формативна перевірка — потрібні ви;
  - `dentalseg predict` — ваг у репозиторії немає;
  - тести інших пакетів — у фазі 3 вони не змінювались;
  - браузери, крім Chrome без вікна;
  - дані клініки — не читав нічого (правило 9).
- Тести запускав через `.venv/bin/python -m pytest` у тому самому середовищі, що й `uv run`.

### Підсумкові прогони (у свіжих копіях комітів)
| Що | Результат |
|---|---|
| Пакет `dental-case` з тестом усіх поєднань | 625 passed |
| Переглядач | 16 passed, з них 8 у Chrome без вікна; жоден не пропущено |
| Тести репозиторію | у копії 81 passed і 2 skipped (вона не є git-клоном, і середовища фото там немає); у робочому дереві 83 passed |
| Навмисні поломки фази 3 | 206 із 206 |
| Поломки фаз 2, 1а, 1б | 190 із 190, 12 із 12, 51 із 51 |

Після прогонів кожну копію звірив зі свіжим архівом її коміту: жодна поломка в ній не лишилась.

**Що знайшла перевірка перед воротами.** Бриф вимагає тест із виходом dental-ct у режимі `clinical`. У самого переглядача такого тесту не було. Додав його разом із поломкою, яку він ловить. Тест перевіряє, що екран показує «режим у файлі модуля — clinical; сам нічого не дозволяє» поруч із «не валідовано — не для клінічних рішень», а схема без 3D не позначає правого й лівого боку.

### Головні рішення фази (Д-46…Д-86, з причинами — у журналі рішень)
- У 3D малюються лише поверхні КПКТ, що задає систему координат пацієнта; усе інше йде списком «Не намальовано в 3D» з причиною.
- Ваше підтвердження пари не робить зв'язок геометричним. Поки межі не задано, скан зливається лише на рівні «наближено» і в 3D не малюється.
- Ваша зупинка («це інший пацієнт») не знімається сама, коли дані змінились: черга питає знову. Хибне злиття гірше за зайву відмову.
- Журнали рішень і доступу без дати й часу. Примітка не приймає дат і номерів телефонів чи карток.
- Незалежний огляд дав 19 знахідок, повторна перевірка — 1 major, 12 minor і 5 дрібниць. Усе виправлено, кожну знахідку тримає тест і навмисна поломка.

### Формативна перевірка
На Mac, після `uv sync --all-packages`:
```
uv run python packages/dental-case/scripts/make_demo_case.py /tmp/demo
uv run dentalcase serve /tmp/demo/case --viewer apps/patient-viewer/web --actor clinician:dr-demo
```
Відкрийте надруковане посилання в Chrome на тому самому комп'ютері й пройдіть уголос сім завдань із `packages/dental-case/docs/gates/phase-3.md` (розділ «The formative check»). Записуйте, де завагались, що зрозуміли не так і чого бракувало для рішення. Кожна знахідка стане рішенням і виправленням. Після цього я закрию ворота й затверджу глосарій 0.5.0 (167 нових термінів).

### Що можете зробити тільки ви
1. Формативну перевірку (вище).
2. Дати факти Р-7 для фази 4 «Скан обличчя»: модель телефона, чи прийнятний скан із ретракторами, у яких форматах клініка експортує MetiSmile. Порядок фаз 4–6 можете змінити.
3. Задати числа меж реєстрації фази 2 — лише з джерелом.
4. Відповісти на Р-4, Р-10, Р-13 і сказати, де клініка зберігатиме секретний ключ для журналів.
5. Р-12: перші реальні кейси можливі лише після воріт фази 3 і вашого окремого рішення.
6. Надіслати запити ЗК-01…ЗК-21 у чати модулів і покласти ваги dental-seg.
7. Схвалити `WebFetch`, щоб я міг читати першоджерела.
8. Вручну видалити `index.md` у корені Проєкту.

Нотатки Проєкту `claude/patient-avatar.md` і `claude/index.md` оновлено. Свої тимчасові файли видалив.
