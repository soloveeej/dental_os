# Перевірка скілів «з нуля»: dental-os-ceph, -audit-close, -independent-review, -handover

**Головне:** почати роботу за цими скілами можна, але новачок спіткнеться на першій же команді (шляхи до скриптів), а позначка сторожа приватності в `run_tests.sh guard` завжди показує `exit=0`. Для dental-ceph скіл огляду посилається на теки, яких у пакеті немає.

**Умови перевірки.** Читав лише SKILL.md, далі references, scripts і названі ними файли репозиторію. У репозиторії нічого не змінював і не комітив. `uv run` запускав з `UV_NO_SYNC=1 UV_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1`, тож автосинхронізацію звичайного `uv run` не перевіряв. З пам'яті користувача нічого не брав.

**Стан клону, що вплинув на результат (зміни не мої):**
- На початку HEAD = origin/main = `a67450f`. Теки `/home/claude/dental_os/skills/dental-os-ceph/` і `/home/claude/dental_os/skills/dental-os-audit-close/` неслідковані, тобто в origin/main їх немає.
- У двох інших скілах неслідковані `mutate.py`, `mutations_example.json`, `glossary.md`, `trg-prompt-*.txt`, `skill_lint.py`, `extract_all.py`, `history-reading.md`. Щойно підключений клон цих файлів не мав би.
- Дозволений `git fetch` (його робить `first_check.sh`) пересунув origin/main на `3fe69c5` (photo, лише `packages/dental-photo`). Під час перевірки з'явився локальний коміт `8eb61ee` (ceph, три файли docs/history). Зараз `main...origin/main [ahead 1, behind 1]`.
- `.git/hooks/pre-commit` у клоні не встановлено.

---

## Сценарій A. «продовжуй ТРГ»

**1. Скіл.** `dental-os-ceph`: в описі є і «продовжуй», і «ТРГ», спрацює.

**2. Перші п'ять дій.**
1. `mcp__claude-code-remote__add_repo(owner="soloveeej", repo="dental_os", access="push")`, клон, `register_repo_root`. Не запускав (мережа; клон уже є). Скіл не називає інструмента й не каже, як перевірити право запису.
2. `bash scripts/first_check.sh`, як написано в SKILL.md: `bash: scripts/first_check.sh: No such file or directory`, код 127. У корені репозиторію є власна тека `scripts/`.
   - `bash skills/dental-os-ceph/scripts/first_check.sh` працює: код 0, 0,4 с.
   - `git status` обрізано до 7 рядків із 17 без попередження.
   - Рядок `634:## Що лишилося (25.11.2026)` надруковано без назви файла.
   - Після fetch: `позаду / попереду origin/main: 1 0`; що робити з відставанням і брудним деревом, скіл не каже.
3. Прочитав `CLAUDE.md`, `docs/architecture.md` і файли стану пакета (перелік у п. 3). Працює.
4. `project_read` для `claude/ceph-analysis.md` і `claude/index.md` виконати не зміг: інструмента Проєкту в цій сесії немає. Скіл його не називає й не каже, що робити без нього.
5. `git log origin/main --oneline -5 -- packages/dental-ceph` працює. Висновок із файлів: без рішень лікаря робити нічого; крок 6 етапу 2 відкладено рішенням 18.11.

Додатково запустив:
- `run_tests.sh config`: `exit=0`.
- `run_tests.sh quick packages/dental-ceph/tests/test_cli_docs.py`: `9 passed`, `exit=0`.
- `run_tests.sh guard`: `exit=0`, але цій позначці вірити не можна (виправлення 1).
- `version_check.py`: `однакова`.
- `commit_check.sh` на трьох пробних повідомленнях: поводиться правильно.

**3. Де стан** (усе існує):
- `/home/claude/dental_os/CLAUDE.md`
- `/home/claude/dental_os/docs/architecture.md`
- `/home/claude/dental_os/packages/dental-ceph/README.md`: «Стан» (рядки 8–358, 63 КБ суцільного тексту), «Відкриті питання» (1115), «Як продовжити в новому чаті» (1169)
- `/home/claude/dental_os/packages/dental-ceph/docs/audit_17_11.md`: «Що лишилося» (634)
- `/home/claude/dental_os/packages/dental-ceph/docs/stage2.md`: крок 6 (424), «Питання до лікаря» (434)
- `/home/claude/dental_os/packages/dental-ceph/configs/decisions.yaml`: `open:` (1023)
- `/home/claude/dental_os/packages/dental-ceph/docs/assumptions.md`, `docs/risks.md`, `docs/reviews/README.md`, `docs/history/README.md`
- Проєкт: `claude/ceph-analysis.md`, `claude/index.md` є в переліку документів, прочитати не можу.
- Посилання на план є в README пакета (рядок 1189), а скіл каже «у нотатці».

**4. Чого бракує.**
- Три різні основи відносних шляхів в одному SKILL.md: `scripts/…` від скіла, `docs/stage2.md` від пакета, `docs/architecture.md` від кореня.
- `project_read` / `project_write`, `ifHash` / `ifRev` без пояснення.
- «Правила для нотаток» ніде в репозиторії не відтворено.
- «Стан» має 350 рядків без підказки, що найсвіжіше в рядку 12 і в останньому абзаці.
- Не сказано, коли піднімати версію.
- Назви файлів серій транслітеровано (Ж → zh, И → y, І → i), правила немає.
- «Захід» у `docs/risks.md` не пояснено.

---

## Сценарій B. «що лишилося з аудиту dental-ceph? закрий, що можна без мене»

**1. Скіл.** `dental-os-audit-close`: «що лишилося з аудиту» є в описі дослівно. Його перший крок відсилає до перших дій `dental-os-ceph`.

**2. Перші п'ять дій.**
1. Перші дії скіла пакета, як A.1–A.2.
2. `bash scripts/audit_left.sh`, як написано: код 127. `bash skills/dental-os-audit-close/scripts/audit_left.sh` працює, код 0.
   - Друкує: «Знахідок, які можна закрити без лікаря, не лишилось» і таблицю з 10 рядків.
   - `cut -c1-110` ріже UTF-8 посеред літери: `…(0.11.0.dev17, сх�`.
3. `project_read` для `claude/audit-dental-ceph-2026-11-17-part3.md` і `-part4.md` виконати не зміг.
4. Рішень у повідомленні немає, виписувати нічого.
5. Відповідь: закривати нічого; таблиця «знахідка — що потрібно — чиє рішення». `version_check.py packages/dental-ceph`: `однакова`.

**3. Де стан** (існує):
- `/home/claude/dental_os/packages/dental-ceph/docs/audit_17_11.md`
- `/home/claude/dental_os/packages/dental-ceph/tests/test_audit_17_11.py`
- `/home/claude/dental_os/packages/dental-ceph/configs/decisions.yaml`
- `/home/claude/dental_os/packages/dental-ceph/docs/assumptions.md`
- `/home/claude/dental_os/packages/dental-ceph/docs/reviews/`
- `/home/claude/dental_os/packages/dental-ceph/docs/history/user-decisions/`; рішення РЛ-1…3 лежать у `docs/history/user-messages.md`.
- Звіт аудиту: чотири частини в Проєкті, недоступні.

**4. Чого бракує.**
- Варіанти (а)(б)(в) для РЛ-4…РЛ-8 є лише в Проєкті; у реєстрі тільки питання й «що діє зараз». Без інструмента Проєкту питання у потрібному форматі не скласти.
- Поза скілами: реєстр пише `where_uk: аудит 17.11, розділ 9 (docs/audit_17_11.md)`, а розділу 9 в цьому файлі немає.
- «Без мене» скіл тлумачить однозначно: години обчислень, CI і велика переробка потребують згоди. Тут усе гаразд.

---

## Сценарій C. «зроби незалежний огляд останнього коміту dental-ceph»

**1. Скіл.** `dental-os-independent-review`: «зроби незалежний огляд» є в описі дослівно. Але метод скіла (сценарії, поломки рядків) не описує коміт без коду.

**2. Перші п'ять дій.**
1. Клон і `first_check.sh`. Скіл цього не вимагає, це моє припущення.
2. Коміт останнього огляду. Скіл каже шукати в `packages/<пакет>/docs/gates/review-*.md`; теки `/home/claude/dental_os/packages/dental-ceph/docs/gates/` немає. Узяв `/home/claude/dental_os/packages/dental-ceph/docs/reviews/README.md`: останній огляд 25.11, виправлення `f66ef73`. «Коміт огляду» там не записано, це припущення.
3. `git log --oneline --stat f66ef73..HEAD -- packages/dental-ceph | head -60` працює: `fdd9b98` і `68c23ca`.
   - `68c23ca`: 348 файлів, +18 670 рядків, 346 з них у `docs/history`; коду, тестів і конфігурацій немає.
   - Пізніше з'явився локальний `8eb61ee`, теж лише документи.
4. `git status --short` працює. Для «дерево зелене й середовище готове» команди в скілі немає. Запустив `.venv/bin/python -c 'import dentalceph'`: 0.11.0.dev30. Увесь набір не запускав (заборонено).
5. `prepare_review.sh <тека> A B` не запускав (заборонено). Запустити агентів не можу: такого інструмента в мене немає, а скіл не каже, яким інструментом і з якими параметрами це робити.

**3. Де стан.**
- Існує: `/home/claude/dental_os/packages/dental-ceph/docs/reviews/README.md` і два звіти; `/home/claude/dental_os/packages/dental-ceph/docs/history/review-prompts/`.
- Не існує, хоч названо шаблоном `packages/<пакет>/…`: `/home/claude/dental_os/packages/dental-ceph/docs/gates/`, `/home/claude/dental_os/packages/dental-ceph/docs/evidence/`, `tests/mutation/` і `tests/mutations/` у пакеті.
- `.claude/worktrees/` немає; вона з'являється лише після запуску агента.

**4. Чого бракує.**
- Що вважати «останнім комітом»: на origin/main чи локальний; останній із кодом (`f66ef73`, повторного раунду в покажчику немає) чи останній узагалі.
- Що перевіряти в коміті з самих документів.
- Три різні способи ізоляції рецензента й суперечність про продовження після ліміту (виправлення 4).
- Куди класти бриф і промпти нового огляду ТРГ.
- Мова й рівні знахідок: для МРТ англійською (blocker / major / minor / note), для ТРГ українською (серйозна / середня / дрібна). Це сказано лише в словнику.
- «ADR», «gate-запис», «форк розмови» не пояснено.

---

## Сценарій D. «врятуй цей чат і збери з нього скіли»

**1. Скіл.** `dental-os-handover`. Опис складається з трьох довгих дослівних цитат. Коротка фраза збігається лише окремими словами («врятуй», «чат», «збери»; у описі «скіллсет», а не «скіли»). За змістом я б увімкнув, але гарантії немає.

**2. Перші п'ять дій.**
1. Завдання цілком: у повідомленні його немає, чинне — `/home/claude/dental_os/skills/dental-os-handover/references/request-2026-12-09.md`. Прочитав.
2. Чи є кеш: запустив лише `pwd` і `df -h . | tail -1`. `ls ~ /mnt/user-data…` і `find /` не запускав: вони читають поза репозиторієм.
3. `git status --short --ignored | head -30; git stash list; git branch -vv; git log --oneline origin/main..HEAD` працює. `git ls-remote` і `git push --dry-run` не запускав (мережа).
4. `CLAUDE.md`, `docs/architecture.md` прочитав. «Правила для нотаток» недоступні.
5. Файл робочих нотаток у робочій теці сесії не створював, потреби не було.

Далі мав би бути `mcp__claude_ai__read_conversation(conversation_id="current")`. Не запускав: він дав би мені контекст чату. Скіл інструмента не називає, я впізнав його за параметрами.

Скрипти, що лише читають:
- `cache_inventory.py`: працює; на теку, якої немає, мовчить і повертає код 0.
- `prose_digest.py` на порожньому сховищі: `TURN n: missing`.
- `tool_calls.py` на порожньому сховищі: порожній вивід, код 0.
- `compare_copies.py`: працює. Копії запитів у `packages/dental-ceph/docs/history/user-decisions/` дають `DIFFERENT … first at line 1`, бо починаються заголовком Markdown, а не HTML-коментарем; тіла однакові.
- `skill_lint.py skills/dental-os-*`: усі «ок».

**3. Де стан** (існує):
- `/home/claude/dental_os/packages/dental-ceph/docs/history/inventory-2026-12-09.md` і `README.md` поруч
- `/home/claude/dental_os/packages/dental-tmj-mri/docs/evidence/session-2026-12-09/inventory.uk.md`
- `/home/claude/dental_os/skills/`, таблиця скілів у `/home/claude/dental_os/README.md`
- `claude/index.md`, «Що лежить поза репозиторієм і проєктом»: у Проєкті, недоступний.
- Кеш сесії (`/mnt/user-data/*`, `~/.claude/projects/*`) не перевіряв.

**4. Чого бракує.**
- Перше повідомлення нового чату: «цей чат» порожній. Скіл не каже, що робити і як рятувати інший чат за посиланням.
- «Надішли її користувачу до будь-яких змін»: чекати відповіді чи ні, неясно. Запит каже «дозволу на кожен крок не питай».
- Не названо інструменти: надіслати файл, показати «картку скіла», запланувати повідомлення, побачити перелік скілів користувача.

---

## Перевірки чотирьох скілів

| Перевірка | ceph | audit-close | independent-review | handover |
| --- | --- | --- | --- | --- |
| Названі `scripts/` і `references/` існують | так | так; `references/commands.md` у SKILL.md не названо | так | так |
| Штамп довідників (дата й коміт) | 6 із 6, рядок 3 | усі; `a67450f` | усі; два з `93e0ab0` | 2 із 2; `request-*` звільнені |
| Рядків у SKILL.md | 116 | 94 | 114 | 143 |
| Frontmatter: лише `name` і `description`, одне речення українською | так | так | так; слово «ADR» з МРТ | так; лише довгі цитати |
| Хеші, кількість тестів, версії | немає | немає | немає | немає |
| Те, що старітиме м'якше | «серій А…Р, РЛ»; перелік інших пакетів | «`-part3` … `-part4`, розділ 9»; «у чотирьох місцях» | «У пакеті без мутаційного набору (dental-ceph)» | «(`dental-os-tmj-mri`, розд. 3)» |
| Переказ `CLAUDE.md` / `architecture.md` | найгірше: 5 із 7 пунктів «Правил і заборон» | дрібно | прийнятно, з посиланням | крок 3 п. 2 повторює `architecture.md`, «Skills» |

- Штампи правдиві: коміти `a67450f` і `93e0ab0` існують; `file-map.md` і `decisions.md` (69 / 5 / 48) збігаються з репозиторієм.
- Три скрипти, що лежать у двох скілах (`commit_check.sh`, `version_check.py`, `mutate.py`), побайтово однакові.
- Сторож приватності напряму на 36 змінених і нових файлах і на файлах скілів: код 0.

---

## Що виправити в скілах (від найважливішого)

1. **`/home/claude/dental_os/skills/dental-os-ceph/scripts/run_tests.sh`, гілка `guard`.** Текст: `xargs -0 uv run python scripts/guard_private_files.py 2>&1 | tail -20; echo "exit=${PIPESTATUS[1]}"`.
   - Індекс 1 — це `tr`, тож позначка завжди `exit=0`, навіть коли сторож відмовив. Той самий конвеєр з `false` друкує `exit=0` за статусу xargs 123.
   - Потрібно `${PIPESTATUS[2]}`.
   - Останній рядок `tail -6 "$log"; echo "журнал: $log"` робить код самого скрипта завжди 0 (перевірено: `exit=4`, код 0). Потрібно повертати код тестів або сказати про це в SKILL.md.

2. **`/home/claude/dental_os/skills/dental-os-ceph/SKILL.md` і `/home/claude/dental_os/skills/dental-os-audit-close/SKILL.md`.** Тексти: «У клоні: `bash scripts/first_check.sh` (зі скіла)», «`bash scripts/run_tests.sh config`», «`python3 scripts/version_check.py`», «`bash scripts/commit_check.sh msg.txt`», «`bash scripts/audit_left.sh [тека пакета]`», «`python3 scripts/mutate.py muts.json`».
   - З кореня клону всі дають «No such file».
   - Потрібні повні шляхи `skills/<скіл>/scripts/…` і речення, як у двох інших скілах: «усі команди — з кореня клону; якщо теки в клоні немає, візьми з теки самого скіла». Зараз цих двох скілів в origin/main немає.

3. **`/home/claude/dental_os/skills/dental-os-ceph/SKILL.md`**, текст «`docs/decisions.md` генерує `uv run dentalceph docs`»; **`/home/claude/dental_os/skills/dental-os-ceph/references/coverage.md`**, текст «`uv run dentalceph coverage --from-json merged.json --bias-from cov_BIAS.json --out docs/coverage.md`».
   - Обидва шляхи рахуються від поточної теки (`--out` за замовчуванням `docs`). З кореня файли ляжуть у кореневу `docs/` поруч з `architecture.md`.
   - Потрібно `(cd packages/dental-ceph && …)` і одне речення про те, від чого рахуються шляхи.

4. **`/home/claude/dental_os/skills/dental-os-independent-review/SKILL.md`: для dental-ceph основна процедура веде в нікуди.** Тексти: «Коміт останнього огляду — в останньому записі `packages/<пакет>/docs/gates/review-*.md`», «Збережи бриф, промпти й звіти в `packages/<пакет>/docs/evidence/`».
   - Три способи ізоляції: клони від `prepare_review.sh`; «Один рецензент у власній копії (worktree)» без команди створення; у `references/trg-prompt-batch-review.txt` рецензент працює в дереві розробника (`cd /home/claude/dental_os && uv run pytest`).
   - Суперечність про ліміт: «запусти того самого рецензента знову на іншій моделі з промптом «resume»» проти `/home/claude/dental_os/skills/dental-os-ceph/references/pitfalls.md`: «продовжити тим самим агентом через `SendMessage`».
   - «без … мережі» проти `references/trg-prompt-findings-review-uk.txt`: «Джерела — звір через PubMed».
   - Потрібна таблиця «МРТ / ТРГ»: де запис, де бриф і промпти, як ізолювати, мова, рівні, де взяти коміт останнього огляду.

5. **Той самий файл**, текст «Агенти — нові, не форки розмови … Запускай паралельно».
   - Не сказано, яким інструментом і з якими параметрами. В архіві промптів видно `subagent_type: general-purpose`, `run_in_background: True`, `isolation: worktree`.
   - Не сказано, як вибрати іншу модель і що робити, коли інструмента немає.
   - Потрібен приклад виклику.

6. **Проєкт і план** (ceph, audit-close, handover). Тексти: «`project_read` → правка → `project_write` для `claude/ceph-analysis.md`», «абзац у плані (Claude Docs) — з `ifHash` / `ifRev` свіжого читання», «План розробки — документ Claude Docs; посилання — у нотатці», «Прочитай з Проєкту … «Правила для нотаток»».
   - Потрібні: назва інструмента й приклад виклику; пояснення `ifHash` / `ifRev`; посилання на README пакета, «Як продовжити», п. 2; що робити, коли інструмента Проєкту немає; де в репозиторії запасна копія стану.

7. **`/home/claude/dental_os/skills/dental-os-ceph/SKILL.md`, «Перші дії».** Немає `uv run pre-commit install` і `uv sync --all-packages` (`CLAUDE.md`, п. 9).
   - У клоні хука немає, а пастка «Коміт не пройшов, файл змінився | `pre-commit` дописав кінець файлу» припускає, що він є.
   - Потрібні: рядок у `first_check.sh` про наявність хука; що робити, коли дерево не чисте чужими змінами або клон позаду.

8. **`/home/claude/dental_os/skills/dental-os-independent-review/SKILL.md`**, тексти «будує сценарії, запускає їх і ламає рядки» і «Перевір, що дерево зелене й середовище готове».
   - Потрібні: що перевіряє рецензент у коміті з самих документів (приватність, дослівність копій, покажчики, чи pytest не збирає архів); команда для «зеленого»; що означає «останній коміт».

9. **`/home/claude/dental_os/skills/dental-os-handover/SKILL.md`.**
   - «Якщо робочої теки, клону й вкладень немає — скажи це першим рядком і працюй з тексту чату»: додати випадок нового порожнього чату й читання іншого чату за посиланням.
   - «Як саме для модуля — його скіл (`dental-os-tmj-mri`, розд. 3)»: додати `dental-os-ceph`.
   - «`> cache-files.tsv`», «`compare_copies.py pairs.tsv`», а в `tool_calls.py` «saved to ./written/»: з кореня клону ці файли ляжуть у репозиторій, а `cache-files.tsv` містить назви вкладень. Потрібно `<робоча тека>/…`.
   - «Надішли її користувачу до будь-яких змін»: сказати, чи чекати.
   - «покажи карткою скіла», «надішли файлом», «Читай інструментом історії»: назвати інструменти.
   - В описі додати короткі форми: «врятуй чат», «збери скіли».

10. **`/home/claude/dental_os/skills/dental-os-audit-close/`: названо загальним, а працює лише для ТРГ.** Тексти: опис «…аудиту пакета dental_os»; «`-part3` — знахідки з критеріями приймання; `-part4`, розділ 9»; «Версія в чотирьох місцях».
    - `audit_left.sh packages/dental-tmj-mri` каже «немає запису аудиту», а він є в `docs/gates/audit-2026-11-18.md`. У dental-ct записи лежать у `docs/reviews/`.
    - `version_check.py` для tmj-mri, ct, seg, case, photo дає «РОЗХОДЯТЬСЯ або не знайдено» за справного стану.
    - Потрібно або звузити до ТРГ, або дати таблицю за пакетами.
    - `references/commands.md` не названо в SKILL.md; у ньому «той самий формат, що в dental-os-review», а скіл зветься `dental-os-independent-review`.

11. **`/home/claude/dental_os/skills/dental-os-ceph/SKILL.md`, «Правила й заборони».** Після «Для цього пакета:» п'ять пунктів повторюють `CLAUDE.md`, п. 2, 4, 6, 7, 8. Приклад: «GPU-под — лише з мого дозволу з оцінкою годин; на под — лише відкриті набори». Лишити тільки правила саме пакета.

12. **`mutate.py`** (обидві копії), текст `failed, out = r.returncode != 0, r.stdout`. За читанням коду, не запускав.
    - Будь-який ненульовий код рахується як CAUGHT: «no tests ran» (код 5, коли `-k` нічого не вибрав), помилка збирання, тести, червоні ще до поломки.
    - Потрібні базовий прогін без поломки й вимога, щоб у підсумку було `failed`.

13. **Дрібне у скриптах.**
    - `first_check.sh`: `git status -sb | head -8` ріже без лічильника; `grep -n '^## Що лишилося' $P/docs/audit_*.md` не друкує назви файла (потрібно `-H`).
    - `audit_left.sh`: `cut -c1-110` псує UTF-8; `ls -t … | head -1` вибирає за часом файла, у свіжому клоні він однаковий.
    - `skill_lint.py`: `n = text.count("\n") + 1` дає на рядок більше, ніж `pack_skill.py` (95 проти 94); не ловить зайвих ключів frontmatter і повних шляхів у блоках коду.
    - `cache_inventory.py` мовчить про відсутню теку.
    - `extract_all.py` без аргументів падає без підказки й створює теки до перевірки.

14. **Дрібне в текстах.**
    - `/home/claude/dental_os/skills/dental-os-ceph/SKILL.md`: «`until grep -q '^exit=' журнал`» — цикл неповний, і не сказано, яким інструментом чекати.
    - Там само: «`tests/test_decisions_<серія>.py`» без таблиці транслітерації.
    - Там само: «(ASCII, префікс `ceph:`)» — у `CLAUDE.md` правила ASCII немає, інші чати пишуть «Д-256…» у темі коміту.
    - Там само: не сказано, де тримати `msg.txt` і `muts.json` (поза репозиторієм).
    - `/home/claude/dental_os/skills/dental-os-audit-close/references/sample-commit-messages.txt`: «Co-Authored-By: Claude Opus 5.5» — додати, що рядки атрибуції беруть із сесії.
    - `/home/claude/dental_os/skills/dental-os-ceph/references/commands.md`: `<порятунок>/msg/ceph_history.txt` — позначку не пояснено.

---

**Побіжно, поза завданням.** `version_check.py packages/dental-face` показує справжню розбіжність: 0.1.0.dev1 у pyproject і `uv.lock`, 0.1.0.dev0 у рядку кореневого README.

**Не запускав:** `add_repo`, `git push --dry-run`, `git ls-remote`, `project_*`, читання історії чату, `ls` і `find` поза репозиторієм, `run_tests.sh package` і `root`, `mutate.py`, `coverage_chunk.sh`, `prepare_review.sh`, `pack_skill.py`, `history_store.py`, `extract_all.py`, `dentalceph docs`, запуск агентів.

Мої тимчасові файли (журнали, пробні повідомлення комітів) лежать у `<робоча тека сесії>/skilltest_sub_7c1`; у репозиторії нічого не створено.
