# Команди скілів: що запущено 09–10.12.2026, а що ні

Кожна команда й кожен скрипт зі скілів `dental-os-photo`, `dental-os-photo-spec`, `dental-os-clinic-archive` і з
доданого до спільних `dental-os-independent-review` і `dental-os-handover` (`skills/` у корені репозиторію). Клон
сесії в хмарі, два ядра; пакет фото — власне середовище, Python 3.13.18. «Так» — запущено, результат поруч; «ні» —
не запускалось, причина поруч. Справжній вивід команд — у довідниках `references/commands.md` скілів.

## `dental-os-photo`

| Команда | Запущено | Результат |
| --- | --- | --- |
| `git push --dry-run origin HEAD:refs/heads/zz-access-check` | так | `* [new branch] HEAD -> zz-access-check`; нічого не запушено |
| `bash skills/dental-os-photo/scripts/state.sh` | так, востаннє після останньої правки скрипта | версії, останні коміти, розділ «Стан», перелік доказів, `152 entries, 3 combinations`; у неповному клоні попереджає `SHALLOW CLONE`; сам робить `git fetch` — так помічено нові коміти інших чатів |
| `git fetch --unshallow origin` | так | клон став повним (79 → 302 коміти) |
| `git diff --stat 799975a HEAD -- packages/dental-photo/src … pyproject.toml` | так | порожньо: код, тести, конфіги й контракт не мінялись |
| `git rev-parse 799975a:packages/dental-photo a2b0697:packages/dental-photo` | так | однакове дерево `615788fe…` (до коміту 09.12, який додав `tools/` і `docs/`) |
| `cd packages/dental-photo && uv venv --python 3.13 && uv pip install -e ".[dev,api]"`; `uv sync --all-packages` | так | обидва середовища створено; без `--python` команда не запускалась |
| `.venv/bin/python -m pytest`; `.venv/bin/photoanalysis check-config` (у пакеті) | так, востаннє 10.12 перед комітом | `609 passed`; `config ok` |
| `scripts/make_examples.py`, `scripts/make_consumer_schema.py`, `scripts/make_sbom.py LOCK SBOM` (у пакеті) | так | файли переписано без відмінностей від закомічених |
| `bash skills/dental-os-photo/scripts/breaks_clean_run.sh ТЕКА HEAD X30,Z01 2` | так | базовий прогін `455 passed`; 2 з 2 спіймано; чиста копія прибрана; журнал — `breaks-script-runs-2026-12-10/x30-z01/` |
| той самий скрипт з неіснуючим комітом, з непорожньою текою, з текою всередині репозиторію, без батьківської теки | так | відмова з поясненням, код 2, нічого не створено |
| `breaks_clean_run.sh ТЕКА HEAD combos 2` (лише комбінації; режим додано 10.12 після другого кола перевірки) | так | базовий `455 passed`; 3 з 3 спіймано; журнал — `breaks-script-runs-2026-12-10/combos/` |
| `breaks_clean_run.sh ТЕКА HEAD A5,X30 2` | так | 2 з 2 спіймано; останній рядок: `caught by an error, not by a test of its own name: A5`; журнал — `breaks-script-runs-2026-12-10/a5-x30/` |
| `breaks_clean_run.sh ТЕКА HEAD all` (увесь перелік однією командою) | **ні** | двогодинна межа фонового завдання; увесь перелік пройдено трьома частинами тим самим `run.py` — `breaks-2026-12-09/` |
| `.venv/bin/python tests/mutations/run.py --only … -j 2 --out …` (у пакеті) | так | частини A і B прогону 09.12 |
| `uv run --no-sync python skills/dental-os-photo/scripts/refresh_photo_fixtures.py` | так, востаннє після останньої правки скрипта | три варіанти дістали нові `run_id` і `duration_ms` (інших змін немає); файли повернуто `git checkout`; з незакоміченими змінами в теці фікстур скрипт відмовляється стартувати |
| `uv run --no-sync pytest tests` (корінь) | так | `168 passed` за 5 хв на `654daf3` з цими змінами; після ще одного коміту іншого чату (`6275ae8`: лише `skills/` і README) тести скілів і сторожа повторено — `93 passed` |
| `uv run --no-sync pytest -q packages/dental-case/tests -k "not every_combination"` | так | `1030 passed, 1 deselected` за 51 хв (два ядра, поруч ішли інші прогони) |
| `uv run --no-sync pytest -q packages/dental-case/tests/test_adapters.py tests/test_case_contracts.py` (швидка перевірка) | так | `131 passed` за 4,5 хв |
| `python3 scripts/guard_private_files.py <змінені файли>` | так | код виходу 0 на кожному коміті цієї роботи |
| `git fetch origin && git rebase origin/main`; `git push origin HEAD:main`; `git log --oneline -1 origin/main` | так | `main` за час роботи тричі пішов уперед (інші чати); свої правки щоразу накладено зверху, чужих не затерто |
| `.venv/bin/photoanalysis demo` і `demo --out ТЕКА_ПОЗА_КЛОНОМ` (у пакеті) | так | текст підсумку синтетичного кейсу, `result.json` і `overlays/`; без `--out` у пакеті з'являється тека `demo-output/` (її прибрано з клону) |
| `photoanalysis import`, `audit-verify`, `eval leak-check` | **ні** (лише `--help`) | потрібні дані клініки або сховище; їх тримають тести пакета |

## `dental-os-clinic-archive`

| Команда | Запущено | Результат |
| --- | --- | --- |
| `get_device_info` | так, 09 і 10.12 | комп'ютер клініки підключений: теки «5.2», «photos», «pacient» |
| `scripts/mac_probe.sh` на комп'ютері клініки | так, 10.12, обидві версії (остання — з точним переліком назв) | назвав лише відомі файли з розміром і sha256; хеші 12 скриптів збіглися з репозиторієм; тека сканів порожня; Python 3.10.12, Pillow 12.3.0, OpenCV 5.1.0 без каскадів |
| `scripts/mac_probe.sh` на синтетичному дереві в хмарі | так | три підкинуті файли з назвами, схожими на прізвища, пораховано як «інші» й не названо; тека `_Q4…` на третьому рівні знайдена; порожнє дерево — «нічого не пораховано» |
| `scripts/names_check.py` на комп'ютері клініки | так, 10.12, обидві версії | вісім підсумкових виходів — «лише числа», код 0; чотири файли зі списками — «схоже на назви», код 1 (вміст у чат не йшов, лише лічильники) |
| `scripts/names_check.py` на синтетичних файлах у хмарі | так | назви через «;», «,», «_» і пробіл — відмова; cp1251, UTF-16 і двійковий файл — «не текст», відмова; файл, якого немає, — відмова без трасування; без аргументів — код 2 |
| `device_commit_files` (покласти два скрипти в теку `скрипти/`) | так, 10.12, двічі | першого разу записано нові файли; другого — оновлено ці два власні файли, причому перша спроба привезла стару версію (видно з sha256), друга — нову |
| `device_stage_files` (забрати скрипти й підсумки) | так, 09.12 | 21 файл; файли з назвами не забирались |
| встановлення бібліотек у теку (`pip install --no-deps --target …`), завантаження моделі | **ні** (09–10.12) | виконувалось на Mac 31.10 і 05.11; команди взято з історії чату |
| скрипти перепису на архіві клініки | **ні** (09–10.12) | виконувались 31.10–05.11; їхні виходи — `archive-census-2026-11/` |
| `cd tools/archive_census && uv venv … && pytest tests -q` | так | `6 passed` у власному середовищі; у середовищі пакета — 1 пройшов, 5 пропущено (`archive-census-tools-tests-2026-12-09.txt`) |

## `dental-os-photo-spec`

| Команда | Запущено | Результат |
| --- | --- | --- |
| скіл `docs`, `guide(["topic.index","topic.editing"])` | так | вказівки інструментів документів завантажено |
| `read(ref = {"object":"project","id":"<посилання>"})` | так | документ знайдено: вкладка й тіло; редакція 147 |
| `read(… payload = {"kind":"view","sinceRev":147})` | так | нічого не змінилось від редакції 147 (232 блоки) |
| `read(… payload = {"kind":"search","text":"…"})` | так | знайшов копію схеми 1.0.0 у розділі 8; повернув увесь блок коду (це й записано в пастках скіла) |
| `read(… payload = {"projection":"outline"})` | **ні** (09–10.12) | великий результат; так читали документ 30.10–05.11 |
| `update(…)` — правки | **ні** | правок 09–10.12 не просили; так зроблено 147 редакцій 30.10–05.11 |
| `export(format = "markdown")` і розкодування | експорт — 04.12; розкодування збереженого результату — так, чинною командою скіла | редакція 147; sha256 розкодованого тексту збігся зі знімком (`78e6b471…`); результат без частини JSON — зрозуміла відмова, код 1 |
| `guide(["topic.suggestions"])` | так, 10.12 | тема є (в описі інструмента її немає в переліку) |
| `grep` по експорту | так, на знімку | екранування `\[`, `\_`, `\|`, `\*` підтверджено |
| `grep -rn "photo-spec-rev" packages/dental-photo skills --include=*.md` | так | показує всі вказівники на знімок |

## Додане до спільних скілів і до кореня

| Команда | Запущено | Результат |
| --- | --- | --- |
| `python3 -I skills/dental-os-handover/scripts/heredoc_files.py <тека>/turns list` і `save` | так, востаннє після останньої правки скрипта | 96 файлів у збережених ходах чату «фото» (81 — запис, 15 — дописування); три відновлені скрипти збіглися за sha256 з копіями з комп'ютера клініки; синтетичний хід: запис, дописування, розкритий текст і зрізані табуляції позначено, `cat >&2` пропущено |
| скрипти чату «мрт» як користувач скіла: `history_store.py`, `tool_calls.py count`, `cache_inventory.py`, `pack_skill.py`, `agent_reports.py` | так | працюють на сесії чату «фото»; `agent_reports.py` дістав завдання і звіт агента першого кола |
| `python3 skills/dental-os-handover/scripts/skill_lint.py skills/<назва> …` (скрипт чату «ТРГ») | так | три скіли модуля фото й обидва спільні — «ок» |
| `uv run --no-sync pytest tests/test_photo_skills.py` | так | `23 passed`: три скіли тримають правила, кожна з 18 навмисних поломок скіла ловиться |
| `python3 scripts/guard_private_files.py <файл>.skill` | так | `BLOCKED`, код 1 (до цієї роботи сторож такий файл пропускав) |
| перевірка скілів агентом без контексту | два кола: перше — власне завдання; друге — за `skills/dental-os-handover/references/checker-prompt.md`; третього не було | `skills-fresh-agent-check-2026-12-10.md` |
| шаблони `skills/dental-os-independent-review/references/other-reviews.md`, розд. 1 і 2 (документ, факти) | **ні** (10.12) | це кістяк завдань, які спрацювали 30.10 (`docs/history/agent-prompts/`) |

## Після перенесення скілів у `.claude/skills/` (10.12.2026, ранок)

Того ранку три скіли модуля перенесено: `skills/dental-os-photo` → `.claude/skills/photo-module`,
`skills/dental-os-photo-spec` → `.claude/skills/photo-spec`, `skills/dental-os-clinic-archive` →
`.claude/skills/photo-clinic-archive`. Таблиці вище називають команди так, як вони запускались до цього. З нового місця
запущено:

| Команда | Запущено | Результат |
| --- | --- | --- |
| `bash .claude/skills/photo-module/scripts/state.sh` | так | друкує стан, як і раніше |
| `bash .claude/skills/photo-module/scripts/breaks_clean_run.sh ТЕКА HEAD X30 2` | так | базовий `455 passed`; 1 з 1 спіймано; чиста копія прибрана; журнал — `breaks-script-runs-2026-12-10/x30-from-new-place/` |
| `uv run --no-sync python .claude/skills/photo-module/scripts/refresh_photo_fixtures.py` | так | `4 fixtures written, 3 changed`: лише `run_id`, `duration_ms` і рядки sha256; файли повернуто `git checkout` |
| `uv run --no-sync pytest tests/test_photo_skills.py` | так | `23 passed` на перенесених скілах |
| `python3 skills/dental-os-handover/scripts/skill_lint.py .claude/skills/photo-module .claude/skills/photo-spec .claude/skills/photo-clinic-archive` | так | три рядки «ок» |
| `mac_probe.sh` і `names_check.py` на комп'ютері клініки | **ні** | скрипти ті самі байт у байт, змінилось лише місце в репозиторії; копії на комп'ютері клініки не чіпались |

Моє виправлення `history_store.py` (читати й відповіді з назвою `toolu_*.txt`) у репозиторій не пішло: чат «мрт»
того ж вечора виправив те саме по-своєму, його версія чинна.
