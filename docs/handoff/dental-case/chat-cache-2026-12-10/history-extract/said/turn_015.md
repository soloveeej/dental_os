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

[SendUserMessage]
Проміжний стан фази 2 (01.12): виправлення за незалежним оглядом зроблено, закомічено й запушено в `main` (`59d9b37`). Тести пакета — 402 passed (разом із тестом усіх поєднань), тести репозиторію — 82 passed. Навмисні поломки фази 2 — 124 з 124 зловлено. Одну з них спершу не зловило: тест довелося зробити суворішим, після цього її прогнали окремо, і тест її зловив. Поломки фази 1а — 12 з 12.

Зараз працюють дві речі: повторна перевірка виправлень окремим агентом (на копії коміту) і прогін 51 поломки фази 1б. Ворота закрию, коли буде результат обох і виправлено знахідки повторної перевірки.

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

[SendUserMessage]
Проміжний стан фази 2. Повторна перевірка коміту `f3df94e` знайшла 4 major і 8 minor нових проблем. Ще одну я знайшов сам: заклав у синтетику варіанти з розділу 11 брифу, яких бракувало, — мале поле зору КПКТ і зуб, що змістився між дослідженнями.

Усе виправлено й запушено в `main` (`e5482b3`), рішення записано як Д-21…Д-30. Головне:
- без заявленого стану зубного ряду й віку на візиті скану його номери ніхто не порівнює й не показує;
- коли модуль утримує всі номери щелепи, «розбіжностей не знайдено» більше не пишеться;
- файли невдалого запуску лишаються в кейсі видимими, але відхиленими;
- два злиття однієї пари досліджень тепер вважаються однією парою;
- що dental-ct не оцінює (поле зору), не стає «суперечністю».

Зсунуті зуби dental-ct виміряв точно: закладено 0,8 і 2,0 мм, виміряно 0,80 і 2,03 мм.

Перевірки: швидкий набір тестів пакета — 418 passed; тести репозиторію — 82 passed; нових і пересунутих навмисних поломок — 44 з 44 зловлено (усього їх тепер 157).

Зараз окремий агент робить другу повторну перевірку цих виправлень. Паралельно я проганяю повний набір тестів і всі поломки фаз 1а, 1б і 2 на копії коміту. Ворота закрию після обох результатів.

-----

Third check returned: no critical or major findings, 7 minor and 4 nits. I'll fix each one now, with a test and a breakage for each.

-----

[SendUserMessage]
**Фаза 2 «одна система координат» закрита** (01.12). Запис воріт: `packages/dental-case/docs/gates/phase-2.md`. Усе запушено в `main` @ `b076246`.

**Що вміє платформа тепер**
- Скан зливається з КПКТ лише через dental-ct: раз на кожен візит, одна PLY-сітка й документ dental-seg на щелепу.
- Для кожної щелепи — 9 перевірок, бік, ідентичність і рівень зв'язку.
- Також є карта зубів між модальностями, суперечності між дослідженнями, шари на дату і сторінка з усім цим.

**Найважливіше для клініки.** З параметрами, що поставляються, жоден скан не зливається з КПКТ. Межі посадки коронок не задані, тож ідентичність пари не оцінюється (рішення Д-31). Так задумано: хибне злиття гірше за зайву відмову. Злиття з'явиться в одному з двох випадків:
- лікар підтвердить пару (черга підтверджень — фаза 3);
- ви задасте межі з джерелом.

**Перевірки**
- Незалежний огляд окремим агентом знайшов 4 критичні, 8 major і 12 minor проблем.
- Після нього було 5 раундів повторних перевірок. В останніх двох не знайшлося нічого критичного чи major.
- Усього 45 рішень (Д-1…Д-45). Кожна знахідка тепер має свій тест і навмисну поломку.
- Підсумкові прогони на кінцевому коді `54501b7`, у свіжих копіях дерева:
  - тести пакета: 442 passed;
  - тести репозиторію: 82 passed;
  - навмисні поломки: фаза 2 — 190 із 190, 1а — 12 із 12, 1б — 51 із 51.
- Перший підсумковий прогін зловив лише 189 із 190. Одну поломку жоден тест уже не тримав, бо її наслідок приховало виправлення Д-32. Я додав тест і прогнав усе заново.

**Виміряно на фантомі dental-ct**
- Арифметика платформи відтворює числа dental-ct у межах їхнього округлення: найгірше 0,0008 мм.
- Власна похибка dental-ct проти відомого перетворення — до 0,46 мм у центрах коронок.
- Зуби, зсунуті між дослідженнями на 0,8 і 2,0 мм, dental-ct вимірює як 0,80 і 2,03 мм.

**Ще зроблено**
- Глосарій 0.4.0 (276 термінів) затверджено за вашою вказівкою від 30.11. Будь-яке слово можна змінити.
- Мимохідь виправлено тест прийому файлів: він падав через годинник у заголовках архівів.
- Нотатки Проєкту `claude/patient-avatar.md` і `claude/index.md` оновлено.

**Що можете зробити лише ви**
- Задати числа [PARAM] з джерелом, насамперед межі посадки коронок.
- Відповісти на Р-4, Р-7, Р-10 і Р-13.
- Схвалити WebFetch для читання першоджерел.
- Надіслати запити ЗК-01…ЗК-20 у чати модулів.
- Дати зареєстровані ваги dental-seg: без них його реальний запуск неможливий.
- Видалити `index.md` у корені Проєкту.

**Далі — фаза 3** «Аватар і перегляд лікарем»: 3D-перегляд, черга підтверджень, журнал перегляду. Її ворота вимагають формативної перевірки з вами за робочим місцем. Цей пункт за вас закрити не можу.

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

[SendUserMessage]
Продовжую фазу 3. Що зроблено за цей відрізок:

- **Закомічено й запушено в main** (`7182127`, `acc4d81`, `c954f39`, `d549054`, `7ca7b13`): код фази 3 у `dental-case` (документ кейсу, черга підтверджень, шар рішень лікаря з хеш-ланцюгом, сцена, локальний сервер), переглядач `apps/patient-viewer`, правила кореня.
- **Знайшов і виправив власну помилку у фактах фази**: таблиця «що модулі дають для показу» пропустила частину застережень модулів їхніми словами — дисклеймер і повідомлення `dental-ceph`, «Research use only» `dental-ct`, призначення `dental-tmj-mri`, попередження фото, причини прапорців скану. Тепер вони йдуть із кожним результатом і стоять на екрані. Також на екрані тепер видно, як модуль перевіряв якість входу: «якість не перевірялась» (КПКТ, ТРГ), «лише за заголовками» (МРТ). Рішення Д-63…Д-66.
- **Тести**: пакет — 568 passed, переглядач — 10 passed (разом із тестами в headless Chrome), репозиторій — 82 passed.

Зараз паралельно працюють дві речі: навмисні поломки фази 3 (133 штуки) на копії дерева і незалежний рецензент — окремий агент. Після цього виправлю те, що вони знайдуть, і зроблю фінальні прогони.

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
