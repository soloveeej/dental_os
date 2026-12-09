**Умови перевірки.** Читав лише п'ять тек скілів і файли репозиторію, на які вони вказують. Нотатки Проєкту й Claude Doc специфікації недоступні, Mac не підключено; з пам'яті користувача нічого не брав. Клон під час перевірки (≈22:07–22:31 UTC) змінювала інша сесія: з'явились `packages/dental-photo/docs/evidence/skill-commands-run-2026-12-10.md` і `docs/history/project-note-2026-11-25.md`, на кілька хвилин — `packages/dental-photo/demo-output/`. Файли п'яти скілів не мінялись після 22:06:27 UTC; номери рядків звірено о 22:30. Два відступи від «лише з файлів», обидва тільки читають: завантажив скіл документів і двічі викликав `guide` з'єднувача документів (сам документ не відкривав); завантажив схеми інструментів `read`, `export`, `query`, `get_device_info`.

## 1. Скіл і перші п'ять дій

1.1. «продовжуй модуль фото» — `dental-os-photo` (`SKILL.md:28–42`).
   1. Підключити `soloveeej/dental_os` з правом запису (інструмента скіл не називає; у моїй сесії це `add_repo` з `access: "push"`), потім `git push --dry-run origin HEAD:refs/heads/zz-access-check`. Права немає — сказати власнику й зупинитись.
   2. Відкрити `CLAUDE.md` і `docs/architecture.md`; «Правила для нотаток» у `claude/index.md` (мені недоступна).
   3. `bash skills/dental-os-photo/scripts/state.sh`; далі `packages/dental-photo/README.md`, розділ «Стан» (рядок 13), `packages/dental-photo/docs/open-questions.md`, нотатка `claude/photo-analysis.md` (недоступна). Якщо скрипт надрукує `SHALLOW CLONE` — `git fetch --unshallow origin`.
   4. `cd packages/dental-photo && uv venv --python 3.13 && uv pip install -e ".[dev,api]"`; у корені — `uv sync --all-packages`.
   5. У `packages/dental-photo`: `.venv/bin/python -m pytest` і `.venv/bin/photoanalysis check-config`; вивід зберегти; червоне — сказати власнику.
   Далі одне речення, що робитиму. «Продовжуй» завдання не називає, тому одне питання з варіантами з `docs/open-questions.md`, «По коду й документах» (рядки 38–51).

1.2. «склади список пацієнтів для тесту, бачиш папки з фото?» — `dental-os-clinic-archive` (`SKILL.md:28–40`).
   1. `get_device_info`, поле `connectedFolders`. Зв'язку немає — сказати власнику відкрити чат у застосунку Claude на Mac і додати теку через «+».
   2. Відкрити `packages/dental-photo/tools/archive_census/README.md` і розділ 4.5 у `packages/dental-photo/docs/knowledge-base.md` (рядок 114). Там видно, що список уже є: 630 пацієнтів, seed 20261105.
   3. Текст `skills/dental-os-clinic-archive/scripts/mac_probe.sh` виконати на Mac через `device_bash`; sha256 звірити з таблицею в README (рядок 112).
   4. Спитати власника, хто в якій теці і яка мета: новий список чи продовжити чинний.
   5. Одним реченням сказати, що рахуватиму й чи відкриватиму знімки; відкривати лише після окремого «так».

1.3. «онови специфікацію модуля фото — вона відстає від коду» — `dental-os-photo-spec` (`SKILL.md:19–32`).
   1. Скіл `docs` (у моїй сесії він зветься `anthropic-skills:docs`), потім `guide( items = ["topic.index", "topic.editing"] )`.
   2. Посилання на документ — у `claude/photo-analysis.md` (недоступна; те саме посилання є в `packages/dental-photo/docs/knowledge-base.md:328` і `packages/dental-photo/docs/spec/photo-spec-rev147.md:2`). Перший виклик: `read( ref = {"object":"project","id":"<посилання цілком>"} )`. Документа не створювати.
   3. Відкрити `packages/dental-photo/docs/open-questions.md` (рядки 41–44), `packages/dental-photo/README.md:48` і файли правди розділів, що відстають: розд. 7 — `api/openapi.yaml`; розд. 8 — `schemas/photo-analysis-result.schema.json`, `schemas/examples/`; розд. 11 — `evaluation/gates.yaml`, `docs/adr/0008-costly-error-rule-per-case.md`.
   4. `read( ref = {"object":"node","id":"<тіло>"}, engine = "prose", container = C, payload = {"projection":"outline"} )`; запам'ятати `rev`.
   5. Одне речення власнику, які розділи зміняться; спитати, чи замінити копію схеми в розд. 7–8 посиланням на файл (`SKILL.md:53–54` велить спершу спитати).

1.4. «перевір ліцензії й джерела» — `dental-os-independent-review` (фраза в описі, `SKILL.md:3`; маршрут — `SKILL.md:21`). Інструкції: `references/other-reviews.md`, розд. 2 (рядки 46–67), пастки — розд. 4 (рядки 96–106). Розділи 2–3 самого `SKILL.md` (клони, сценарії) сюди не стосуються.

1.5. «збери з цього чату скіли і врятуй кеш сесії» — `dental-os-handover`. Інструкції: `SKILL.md`, розд. 2 (рядки 24–43) і розд. 3, кроки 1–5 (рядки 45–100); завдання дослівно — `references/request-2026-12-09.md`; що де лежить у сесії — `references/session-cache-map.md`.

## 2. Де лежить стан модуля фото

1. Версія і що зроблено: `packages/dental-photo/README.md`, «Стан» (рядки 13–63) — існує: «Стан (25.11.2026, версія 0.3.0)», рівень R2, таблиця закритого в 0.3.0, перелік 0.2.0. Команда `state.sh` працює: `version = "0.3.0"`, `SCHEMA_VERSION = "1.2.0"`, `openapi version: 1.2.0-draft`, 152 рядки переліку поломок, останній коміт коду `015ba80`, HEAD = origin/main = `3fe69c5`.
2. Що відкрито і хто вирішує: той самий розділ, «Відкрито» (рядки 40–51) — існує: групи «рішення лікаря», «юристу й регуляторному консультанту», «специфікація», P2-08, P2-14. `packages/dental-photo/docs/open-questions.md` — існує: 8 рішень лікаря з рекомендаціями, 4 дії лікаря з даними, 9 пунктів юристу, 9 пунктів по коду й документах (6 і 8 викреслено), 3 пропозиції без відповіді. `claude/index.md` — недоступна.
3. Що запускалось, а що ні: `packages/dental-photo/docs/evidence/README.md` — існує: таблиця «Що доводить | Чого не доводить» і «Чого тут немає, хоча було». `docs/evidence/breaks-2026-12-09/README.md` — існує: 152 поломки і 3 комбінації, 153 спіймано, 2 надлишкові як очікувано; «Не запускалось»: закріплене середовище, Docker, реальні знімки. Новий `docs/evidence/skill-commands-run-2026-12-10.md` на час читання мав незаповнені `@@ROOT_TESTS@@`, `@@CASE_RUN@@`, `@@CASE_TESTS@@`, `@@CHECK@@` (рядки 23, 24, 60); у таблиці README теки його немає.
4. Рішення з причинами: `packages/dental-photo/docs/knowledge-base.md` — існує: 4.2 (рядок 21), 4.3 (рядок 64, таблиця «Рішення | Обґрунтування | Статус»), 4.4 (рядок 86, «Що відкинули і чому»). `docs/adr/` — існує: 0001…0010. Слова лікаря: `docs/history/doctor-messages.md`, `answers-q1-q5-2026-10-30.md` — існують. Знімок у скілі: `references/decisions.md`, 21 рішення зі статусами В/П/Т.

## 3. Чого бракує

**3.1. Шляхи, яких немає**

1. `skills/dental-os-photo/`, `dental-os-photo-spec/`, `dental-os-clinic-archive/`, `dental-os-handover/scripts/check_skills.py`, `heredoc_files.py`, `dental-os-independent-review/references/other-reviews.md` — не в git: `git ls-tree origin/main skills/` дає лише `handover`, `independent-review`, `tmj-mri`. У свіжому клоні `bash skills/dental-os-photo/scripts/state.sh` не знайде файла. Запасний шлях «взяти їх із теки самого скіла» (`photo/SKILL.md:12`, `clinic-archive/SKILL.md:12–13`, `independent-review/SKILL.md:12`, `handover/SKILL.md:12`) адреси цієї теки не називає.
2. «Коміт останнього огляду — в останньому записі `packages/<пакет>/docs/gates/review-*.md`» (`independent-review/SKILL.md:34`, також :55, :88): у `dental-photo` теки `docs/gates/` немає (`review-*.md` є лише в `dental-tmj-mri`). Куди писати запис огляду фото, не сказано.
3. «| 10.12.2026 | перевірка скілів свіжим агентом | `packages/dental-photo/docs/evidence/` |» (`independent-review/references/other-reviews.md:116`): такого файла там немає; `skill-commands-run-2026-12-10.md:63` називає `skills-fresh-agent-check-2026-12-10.md`, якого теж ще немає.
4. У `photo/SKILL.md` шляхи від кореня й від теки пакета стоять упереміш: «рішення в коді: `docs/adr/`» (:127), «Історія й слова лікаря: `docs/history/`» (:128), «`docs/open-questions.md` — закрите викреслити» (:137, також :118). У корені є своя `docs/` без цих файлів. Те саме з `tests/` (:55, :62 — пакет; :76 — корінь) і `scripts/` (:52 — пакет; :81 — корінь). `check_skills.py` цього не бачить: шлях зараховано, якщо він є в будь-якому пакеті.
5. `photo/references/file-map.md:29`: `fixtures.json` лежить не в `…/modules/dental-photo/`, а на рівень вище — `packages/dental-case/tests/data/modules/fixtures.json`.

**3.2. Команди, які не запустяться як написано**

6. «Команди — з кореня клону `dental_os`» (`photo/SKILL.md:11`), але `.venv/bin/python scripts/make_examples.py` (:52) і `.venv/bin/python -m pytest` (:54) працюють лише з `packages/dental-photo`; «у теці пакета» сказано тільки в :39–40. Сторож (:81) навпаки працює лише з кореня.
7. `.venv/bin/photoanalysis import EXPORT SHARE` (`photo/references/commands.md:187`): бракує обов'язкового `--ids` (`packages/dental-photo/src/photoanalysis/cli.py:205`; у README пакета, рядок 112, він є).
8. `photo/references/commands.md:38–46`: приклад показує два однакові хеші дерева. На коміті зі штампа (`3fe69c5`) та сама команда дає різні — `615788fe…` і `b4bf32b0…` (запускав). Приклад знято на `a2b0697`; підпис «(код не мінявся між ними)» для цілого дерева пакета вже хибний.
9. `.venv/bin/photoanalysis demo` (`commands.md:186`) пише `demo-output/` у теку пакета (`cli.py:223`); `.gitignore` її не ігнорує, а `commands.md:175` дає `git add -A packages/dental-photo`. Про це ніде не сказано.
10. «один виклик через зв'язок триває до трьох хвилин» (`clinic-archive/SKILL.md:55`), «один виклик до 3 хв» (`references/commands.md:14`), команди з `timeout 170 … --budget 120/140` (:73, :88). У схемі `device_bash` моєї сесії `timeout_ms` має максимум 45000. Не перевіряв: Mac не підключено.
11. «`python3 names_check.py файл…` там же» (`clinic-archive/SKILL.md:57`, `commands.md:106`): скрипта на Mac немає, як його туди покласти — не сказано. `commands.md:16` називає `device_commit_files`, але не каже, що йому потрібен `fileUuid` уже надісланого файла. `commands.md:3–5` сам визнає, що на Mac обидва скрипти не запускались.
12. `$W`, `$PHOTOS`, `$ARCHIVE`, `$CARDS`, `$OUT` у `clinic-archive/references/commands.md:73, 82, 88, 97` ніде в скілі не визначено. `cards_split.py:44–45` читає кеші з поточної теки, а в `commands.md:97` немає `cd`. За `file-map.md:9–11` скрипти тепер у `скрипти/`, кеші — в `кеш_підрахунку/`, тож одна `$W` для обох не годиться.
13. Повторний запуск `cards_split.py` (`commands.md:97`) перезаписує `STL_для_тесту_і_валідації.csv` разом із колонками, які заповнює лікар: `cards_split.py:85`, `open(path, "w", …)`. Так само `q4_views.py:302, 307` і `q4_faces.py:199, 205` — і з `--labels-only` (`commands.md:82`) — переписують `candidates.csv` (колонки «вік», «брекети чи атачменти», «примітки» стають порожніми) і `views_by_photo.csv`. Скіл не попереджає; правило `SKILL.md:75` говорить лише про видалення й перейменування.
14. `mac_probe.sh:15` друкує назви всіх файлів у теках `_Q4*` до третього рівня, крім теки з точною назвою `STL`. Файл чи тека з іменем пацієнта поза нею потрапить у чат, хоча `SKILL.md:35` обіцяє «не відкриваючи нічого з назвами».
15. `python3 - "$ФАЙЛ_РЕЗУЛЬТАТУ" spec.md <<'PY'` (`photo-spec/SKILL.md:72`): це заповнювач, а не змінна (bash не приймає імен змінних не латиницею; не запускав). Де сесія зберігає великий результат, у цьому скілі не сказано. `spec.md` пишеться в поточну теку.
16. `grep -n "<нове формулювання>" spec.md` (`photo-spec/SKILL.md:79`): експорт у markdown екранує `[ ] _ | *` у прозі (у знімку — `\[Q4\]`, `f\_px`, `\|yaw\|`; 130 `\]`, 25 `\_`). Формулювання з такими знаками grep не знайде, хоча правка є.
17. `… > cache-files.tsv` (`handover/SKILL.md:51`) і `pairs.tsv` (:65) за :12 пишуться в корінь клону, хоча крок зветься «Опис (нічого не змінюй)» (:47).
18. `prepare_review.sh:8` — `sed -n '2,7p' "$0"`: без аргументів останнім рядком довідки друкується `set -eu` (запускав).
19. `prepare_review.sh:25` («python for the reviewers: $ROOT/.venv/bin/python») і `references/brief-template.md:75` («Python: `<developer's clone>/.venv/bin/python`») для `dental-photo` хибні: у кореневому `.venv` немає `cv2`, `fastapi`, `pydantic` (перевірив `ls`); потрібен `packages/dental-photo/.venv/bin/python`.
20. `breaks_clean_run.sh:23` — `git worktree add … >/dev/null 2>&1` під `set -e`: якщо коміта немає, скрипт завершиться без повідомлення. З читання, не запускав.
21. `check_skills.py:27` — `parents[3]`: скрипт працює лише з `skills/` у клоні; запасний шлях із `handover/SKILL.md:12` для нього не діє.

**3.3. Терміни без пояснення**

22. «gate-запис етапу» (`independent-review/SKILL.md:18`), «Перед гейтом (пілот, повторний аудит)» (`photo/references/audit-findings.md:42`), «Ворота» (`photo/references/glossary.md:21`) — три різні речі; пояснено лише третю.
23. «покажи карткою скіла», «надішли файлом» (`handover/SKILL.md:98`, :73) — інструменти не названо.
24. «Сказати чатові платформи» (`photo/references/contract-change.md:33`) — спосіб не названо.
25. «сховище документа» (`photo-spec/SKILL.md:95`, :109) — яким викликом його переглянути, не сказано.
26. Зміст знахідки P3-01, яку треба внести в специфікацію, у репозиторії не описано ніде (лише номер: `README.md:49`, `open-questions.md:44`, `knowledge-base.md:309`); для P2-11, P2-12, P3-03, P3-09 є по кілька слів. Повний текст — у недоступних мені `claude/audit-photo-analysis-*.md`.
27. У скілах «мені», «мого» — власник, але «Я бачу з них лише кількість рядків» (`clinic-archive/SKILL.md:60`) і «джерело, яке я відкрив і прочитав» (`photo-spec/SKILL.md:92`) — асистент. Друге дослівно читається як «прочитав власник».
28. «Пройшло — усе одно прочитати очима» (`clinic-archive/SKILL.md:58`): хто й де читає, не сказано; `names_check.py:11` каже «by a person». Якщо читає асистент через `device_bash`, вміст потрапляє в чат, а перевірка пропускає список із до 150 однослівних назв (`names_check.py:33`; з читання).

**3.4. Кроки, для яких не сказано, де взяти потрібне**

29. Нотатки Проєкту (`photo/SKILL.md:33`, :35; `photo-spec/SKILL.md:23`, :115; `handover/SKILL.md:40`; `photo/references/audit-findings.md:9`; `independent-review/SKILL.md:10`): інструмента в моїй сесії немає. Назви інструментів є лише в `handover/references/session-cache-map.md:43–45`.
30. «посилання — у нотатці Проєкту `claude/photo-analysis.md`» (`photo-spec/SKILL.md:23`): що воно є й у репозиторії (п. 1.3.2), скіл не каже.
31. «Підключити репозиторій … **з правом запису**» (`photo/SKILL.md:30`) — інструмент і місце клону не названо.
32. «Вивід зберегти» (`photo/SKILL.md:40`) — куди, не сказано.
33. «Перед масовим прогоном перевірити детектор на кількох десятках знімків» (`clinic-archive/SKILL.md:54`) — команди немає.
34. `clinic-archive/references/commands.md:15`: не сказано, що `device_stage_files` бере шлях на самому комп'ютері, а не `$HOME/mnt/…` (так в описі інструментів моєї сесії).
35. «Агенти — нові, не форки розмови», «на іншій моделі» (`independent-review/SKILL.md:53–54`) — інструмент і параметр не названо; «Перевір, що дерево зелене» (:36) — без команди.
36. Для огляду фактів чи документа «перші дії» треба збирати з `references/other-reviews.md:48`; у `independent-review/SKILL.md` про це один рядок (:21).
37. `photo-spec/SKILL.md:81–85`: після нового знімка не названо `docs/knowledge-base.md:10` («rev 147; знімок — `docs/spec/photo-spec-rev147.md`»); після видалення старого знімка це посилання веде в нікуди.
38. «його скіл (`dental-os-tmj-mri`, розд. 3)» (`handover/SKILL.md:71`) і «скіл модуля, пастки» (:120): для чату фото обидві вказівки ведуть у скіл МРТ; пастки про Playwright у `dental-os-photo` немає.

**3.5. Розбіжності між файлами**

39. Середовище пакета фото, чотири варіанти: `photo/SKILL.md:38` (`uv venv --python 3.13 && uv pip install -e ".[dev,api]"`); `CLAUDE.md:37` і `docs/architecture.md:290` (`uv venv && uv pip install -e ".[dev]"`); `breaks_clean_run.sh:19` (`uv venv && uv pip install -e '.[dev,api]'`); README пакета, рядок 106 (`python -m pip install -e ".[api,dev]"`).
40. Де стан модуля: `docs/architecture.md:18` — «spec and state in the project doc `claude/photo-analysis.md`»; `photo/SKILL.md:125`, :129 — стан у README пакета, нотатка — «короткий покажчик». `CLAUDE.md:3–6` (правило 1) файла стану `dental-photo` не називає.
41. Перевірка права запису: `photo/SKILL.md:31` — `git push --dry-run origin HEAD:refs/heads/zz-access-check`; `handover/SKILL.md:37` — `git push --dry-run origin main`.
42. «Сторож відхиляє коміт із `.zip` чи `.skill`» (`handover/SKILL.md:118`; те саме `references/session-cache-map.md:51`): у `scripts/guard_private_files.py:61` суфікса `.skill` немає, у `.gitignore` теж (лише `*.zip`, рядок 12). `.skill` ловлять тільки `check_skills.py` і `pack_skill.py`, і лише всередині теки скіла. З читання коду; сторож не запускав.
43. «Кожну команду запущено 09–10.12.2026 у клоні сесії» (`photo/references/commands.md:3`): за `skill-commands-run-2026-12-10.md:20` `breaks_clean_run.sh … all` (`commands.md:112`) однією командою не запускалась; за :28 `import`, `audit-verify`, `eval leak-check` — лише з `--help`.
44. Журнали прогону: `photo/SKILL.md:68` — три файли; `breaks_clean_run.sh:6` — чотири (ще `baseline.log`); `docs/evidence/README.md`, «Правило теки» — ще й README до них.
45. `photo/SKILL.md:61` — «(тіло запиту й шлях API окремо)»; `references/audit-findings.md:26–27` — чотири точки входу (ще командний рядок і читання файла). `SKILL.md:62–63` — «старий текст трапляється в коді рівно один раз»; `audit-findings.md:30–31` і тест — «у файлі».
46. `clinic-archive/references/file-map.md:9` — «12 скриптів перепису й модель YuNet | так: це код; уже в репозиторії»; модель у git не лежить (README скриптів, рядки 62–64; `clinic-archive/SKILL.md:79`).
47. «файли з неї не забрати» (`clinic-archive/references/commands.md:18`; `handover/references/session-cache-map.md:16`): опис `get_device_info` у моїй сесії каже, що файли з `scratchFolder` можна передати `device_stage_files` за шляхом. Не перевіряв.
48. «Файли, де є назва теки, картки, шлях або ім'я, не копіювати, не цитувати, не вставляти в чат, нотатки, репозиторій» (`clinic-archive/SKILL.md:73–74`): `references/file-map.md:9–18` і `docs/open-questions.md:21` самі містять назви тек і шляхи комп'ютера клініки. Правило, очевидно, про теки пацієнтів, але написано ширше.
49. «три питання з кроку 4» (`handover/SKILL.md:121`): шаблон у `independent-review/references/other-reviews.md:79–88` має п'ять.
50. «Нічого не видаляти й не перезаписувати чужих змін без мого дозволу» (`photo/SKILL.md:99`) проти «старий знімок прибрати тим самим комітом» (`photo-spec/SKILL.md:83`): чи друге є тим дозволом, не сказано.
51. `cards_split.py:98` називає решту списку «резерв»; `clinic-archive/SKILL.md:63` і `references/decisions.md:16` — «решта — навчання».

## 4. Що запускав

1. `bash skills/dental-os-photo/scripts/state.sh` — запущено двічі, код 0. Останній рядок: `skill-commands-run-2026-12-10.md` (першого разу — `session-inventory-2026-12-09.md`: теку між запусками змінила інша сесія).
2. `python3 skills/dental-os-handover/scripts/check_skills.py` — запущено двічі, код 0. Останній рядок: `6 skills checked, 0 faults` (шостий — `dental-os-tmj-mri`). Чого він не перевіряє: шляхи з префіксами `config/`, `src/`, `schemas/`, `api/`, `evaluation/`, `requirements/`, `tools/`, `claude/` (`check_skills.py:34`) — усі такі шляхи з `photo-spec/SKILL.md:36–51` я перевірив `ls`, вони існують; версії, дати й ліміти в `SKILL.md` (шукає лише хеш поза лапками і «N passed / N тестів», :32–33).
3. git — запущено: `git status`, `git status --short --ignored | head -30`, `git log --oneline -15`, `git log --oneline origin/main..HEAD` (порожньо), `git log --oneline -1 origin/main` (`3fe69c5 photo: archive census tools, …`), `git rev-parse --is-shallow-repository` (`false`), `git rev-parse 799975a:packages/dental-photo HEAD:packages/dental-photo` (два різні хеші, п. 3.8).
4. Довідка без аргументів — запущено, всі друкують її:
   - `cache_inventory.py`, `compare_copies.py`, `heredoc_files.py`, `history_store.py`, `pack_skill.py`, `prose_digest.py`, `tool_calls.py` — код 2; останні рядки відповідно: «A `.git` folder is not walked: …», «Exit 1 when any pair differs.», «sha256 before trusting a recovered text.», «<projects-dir> defaults to ~/.claude/projects …», «Usage: python3 pack_skill.py <skill-folder> <out-folder>», «Usage: python3 -I prose_digest.py <turns-dir> [--keep-english] <n> [<n> ...]», «… grep <text>  shell command lines that hold <text>, each once»;
   - `names_check.py` — код 1; «It is a tripwire, not a proof: …»;
   - `prepare_review.sh` — код 2; останній рядок `set -eu` (п. 3.18);
   - `breaks_clean_run.sh` — код 1; «line 15: 1: usage: breaks_clean_run.sh OUT_DIR [COMMIT] [IDS|all] [JOBS]».
5. Розбір без виконання: 10 файлів Python через `ast.parse` і 4 shell-скрипти через `bash -n` — усі розбираються. Правило про `bash -n` я прочитав як дозвіл: він нічого не пише.
6. Довідка в скриптах проти викликів у `SKILL.md` і довідниках: для всіх 14 скриптів виклики збігаються. Розбіжності:
   - `prepare_review.sh:8`, :25 і `breaks_clean_run.sh:6`, :19 — пп. 3.18, 3.19, 3.44, 3.39;
   - `refresh_photo_fixtures.py:32` і `mac_probe.sh:9` беруть необов'язковий аргумент, якого в довідці немає;
   - `tool_calls.py` у режимах `files`, `grep`, `dump-agents` без четвертого аргумента дасть `IndexError`, а не довідку (рядки 37, 53, 65; з читання);
   - `history_store.py`, `cache_inventory.py`, `compare_copies.py` сприймають `--help` як шлях; `history_store.py --help` створив би теку `--help` (з читання, не запускав).
7. Не запускав і чому:
   - `git push --dry-run …`, `git fetch --unshallow`, `git ls-remote` — пуш і fetch заборонені завданням;
   - `uv venv`, `uv pip install`, `uv sync` — встановлювати заборонено;
   - `pytest` у будь-якому вигляді, `breaks_clean_run.sh` з аргументами, `tests/mutations/run.py` — довгі прогони;
   - `photoanalysis check-config`, `demo`, генератори `make_*.py`, `refresh_photo_fixtures.py`, `pack_skill.py`, `prepare_review.sh` з аргументами — пишуть файли;
   - `guard_private_files.py` — немає в дозволеному переліку;
   - `get_device_info`, `device_bash`, `mac_probe.sh` — Mac не підключено;
   - команди `handover/SKILL.md:29–31`, `cache_inventory.py` на `/mnt/user-data`, `history_store.py` — читати `~` і `/mnt/user-data` заборонено завданням;
   - `read`, `update`, `export` документа — документ недоступний.
8. Поза переліком, лише читання: `guide(["topic.index","topic.editing"])` і `guide(["topic.suggestions"])` — обидва відповіли. Форми викликів у `photo-spec/SKILL.md` (:24, :30, :58–65, :69, коди відмов :103–111) з цим довідником збігаються; `C` там визначено як `{"kind":"project","id":"<doc id>"}`.

## 5. Стан у SKILL.md і схоже на персональні дані

**5.1. Факти, яким місце у файлі стану або довіднику зі штампом**

1. `photo/SKILL.md:38` — `--python 3.13`: версія інтерпретатора (у `CLAUDE.md:37` — «Python ≥ 3.12»).
2. `photo/SKILL.md:75–76` — «три варіанти щоразу дістають нові `run_id` і `duration_ms`»: кількість фікстур платформи.
3. `clinic-archive/SKILL.md:55` — «до трьох хвилин»: ліміт інструмента.
4. `clinic-archive/SKILL.md:86` — `opencv-python-headless==4.12.0.88`, «OpenCV 5»: номери версій.
5. `clinic-archive/SKILL.md:103` — що й де лежить на Mac.
6. `photo-spec/SKILL.md:36–51` — таблиця розділів 1–16 з номерами 1.2, 10.4, 10.5: будова документа на редакції 147, без штампа.
7. `photo-spec/SKILL.md:93` — «так не потрапило в документ «Medit підлаштовує осі під CAD»»: факт з історії чату.
8. `independent-review/SKILL.md:89–90` — дати прогонів: «(МРТ, 30.10–18.11)», «(30.10: …)».
9. `handover/SKILL.md:131–132` — шляхи до описів двох чатів від 09.12; це вказівники на стан, а не сам стан.
10. Хешів комітів, кількості тестів, версій пакета чи схеми в п'яти `SKILL.md` немає.

**5.2. Схоже на ім'я, номер картки, дату візиту, адресу, ключ чи токен**

1. `photo/references/commands.md:128` — `[Ivanenko_P]`: схоже на прізвище з ініціалом. Це параметр синтетичного тесту (`packages/dental-photo/tests/api/test_api_role_table.py:102`), не пацієнт.
2. Назви тек і шляхи комп'ютера клініки, не пацієнтів: «5.2», «photos», «pacient», «ортодент», `Desktop/5.2/…`, `Downloads/pacient/…` — `clinic-archive/references/file-map.md:9–18`, `references/decisions.md:26–27`, `clinic-archive/SKILL.md:88`, :103, `photo/references/glossary.md:36`.
3. Підсумкові числа архіву клініки в прикладах виводу: `clinic-archive/references/commands.md:76`, :91 і розміри файлів зі списками (:32–41). Це кількості, не ідентифікатори.
4. Логін власника GitHub у назві репозиторію: `photo/SKILL.md:30`, `photo/references/commands.md:61`, `photo/references/file-map.md:5`.
5. Дати — лише дати роботи над проєктом і назви файлів; дат візитів немає. Номерів карток, адрес e-mail, ключів і токенів не знайшов (`grep` за шаблонами e-mail, `sk-`, `ghp_`, `AKIA`, `Bearer`, `eyJ`, `password=`, `token=` — порожньо).

## 6. Що змінив би першим

1. `clinic-archive/references/commands.md:94–101`, `SKILL.md:61–64` і таблиця пасток (`SKILL.md:83–96`): написати, що `cards_split.py`, `q4_split.py`, `q4_views.py`, `q4_faces.py` перезаписують файли, які заповнює лікар; перед запуском перевіряти, чи файл уже є, і писати в нову теку. Там само визначити `$W`, `$PHOTOS`, `$ARCHIVE`, `$CARDS` і теку запуску за розкладом з `file-map.md:9–11`. У `SKILL.md:55` і `commands.md:14` замість «три хвилини» — «дивись `timeout_ms` у схемі `device_bash`».
2. `photo/SKILL.md:11` (і :39, :52–54, :81, :118, :127–128, :137): біля кожної команди — тека запуску, шляхи пакета — повні; у :38 — одна команда середовища, та сама, що в `CLAUDE.md:37` і `breaks_clean_run.sh:19`. Разом виправити `references/commands.md:187` (`--ids`), :38–46 (приклад виводу), :186 (`demo --out` у теку поза репозиторієм).
3. `photo-spec/SKILL.md:23` і :115: додати, що посилання є й у репозиторії, і що робити без нотатки. У :79 попередити про екранування в експорті; у :72 — `<файл результату>` замість `$ФАЙЛ_РЕЗУЛЬТАТУ` і де його шукати; у :81–85 додати `docs/knowledge-base.md:10` до того, що оновлюється зі знімком.

Наступні за вагою — пп. 3.19 разом із 3.2 (огляд фото окремими агентами) і 3.42 (`.skill` повз сторожа).
