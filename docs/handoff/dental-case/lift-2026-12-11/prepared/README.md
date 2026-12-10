# Перенесення трьох скілів платформи в `.claude/skills/` — підготовлено, не застосовано

Знімок на 11.12.2026, `main` @ `91f24b9`; правду кажуть файли.

Крок 4 запиту від 11.12.2026 (той самий текст, що `docs/handoff/dental-tmj-mri/request-2026-12-10.md`) велить
перенести скіли чату зі `skills/` у `.claude/skills/<префікс>-<назва>/`. Для платформи «Цифровий пацієнт» це:

| Було | Має стати |
|---|---|
| `skills/dental-os-case` | `.claude/skills/case-module` |
| `skills/dental-os-case-lens` | `.claude/skills/case-lens` |
| `skills/dental-os-case-breakages` | `.claude/skills/case-breakages` |

## Чому не застосовано

1. Місце й назви трьох скілів тримає `tests/test_case_skills.py`. Той самий запит забороняє змінювати `tests/` і
   кореневий `README.md` (пп. 4 і 6). Без зміни тесту після перенесення падають 15 із 17 його тестів
   (`trial-pytest-extract.txt`), тобто `uv run pytest tests` із кроку 5 не проходить.
2. `docs/architecture.md` (розділ Skills) старший за запит і каже: скіли лежать у `skills/<назва>/` і звуться
   `dental-os-*`.
3. Правку `tests/test_case_skills.py` у клоні перевірка дозволів сесії не пропустила: запит забороняє змінювати
   тести. Чат її не обходив.

Чат назвав суперечність користувачу 11.12.2026 і чекає його слова: «переноси» або «лиши до зведеного кроку».
Чати «кт» і «фото» в такій самій ситуації 10.12 спитали, отримали «так» і змінили кожен свій тест і свої рядки
`README.md` (`docs/handoff/dental-ct/lift-2026-12-10/prepared/README.md`, коміти `2c5c925` і `918b82f`); чат
сегментації отримав «лишити до зведеного кроку» (`docs/handoff/dental-seg/report-2026-12-10.md`).

## Що тут лежить

| Файл | Що це |
|---|---|
| `../tools/rename_skills.py.txt` | заміна назв і шляхів трьох скілів у текстах, як її запущено в пробі |
| `trial-log.txt` | проба скілів з нового місця: lint, розбір скриптів, три скрипти скілів |
| `trial-pytest-extract.txt` | тести репозиторію на дереві з перенесенням без зміни тесту й `README.md` |

Самих скілів тут немає: вони лежать у `skills/`, а копій скілів у цій теці запит не хоче.

## З чого складається перенесення

1. Три `git mv` за таблицею вгорі.
2. `python3 -I rename_skills.py <усі файли трьох скілів> skills/dental-os-independent-review/SKILL.md`: назви
   `dental-os-case-breakages`, `dental-os-case-lens`, `dental-os-case` стають `case-breakages`, `case-lens`,
   `case-module`, а шляхи `skills/dental-os-case…` — `.claude/skills/case-…`. У пробі це 96 рядків у 16 файлах:
   три `SKILL.md` (рядок `name:` теж), десять довідників, `run_tests.sh` і `state.sh` (по одному коментарю) та один
   рядок таблиці в `skills/dental-os-independent-review/SKILL.md`. Скрипти скілів шукають клон командою
   `git rev-parse --show-toplevel`, а сусідні модулі — поруч із собою, тож глибина теки на них не впливає.
3. Чотири місця тексту руками (нижче): звідки сесія читає скіл і де лежать спільні скіли.
4. `tests/test_case_skills.py` і три рядки `README.md` — готові рядки нижче. **Не застосовано й не запускалось.**

Штампи довідників («Знімок на 10.12.2026, `main` @ …») лишаються, як були: так зробили й інші чати. Новий розділ
довідника датовано в ньому самому.

### Місця тексту, змінені руками

`case-module/SKILL.md`, перший пункт «Домовленостей» — замість порівняння з «копією, яку дали цьому чатові»:

```
- Команди — з кореня клону `dental_os`. Скіл лежить у репозиторії, `.claude/skills/case-module/`: сесія читає його
  з клону, чинна та копія, що в `main`. Перше злиття змінило `.claude/skills/` або сесія назвала іншу теку скіла
  (в акаунті підключено старий файл) — `references/new-chat.md`, розд. 8. `case-lens` і `case-breakages` лежать
  поруч; спільні скіли `dental-os-*`, названі тут, — у `skills/<назва>/`: не підключено — читай `SKILL.md` у
  клоні.
```

`case-lens/SKILL.md`, перший пункт «Домовленостей», кінець:

```
  нотатка. Тут — лише те, що стосується лінзи. Скіли платформи лежать у `.claude/skills/` клону, спільні
  `dental-os-*` — у `skills/<назва>/`; не підключено — читай `SKILL.md` у клоні.
```

`case-breakages/SKILL.md`, перший пункт «Домовленостей», другий рядок:

```
  що в `main` (звідки сесія читає скіл: `case-module`, «Домовленості»). Самі вони йдуть системним `python3`,
```

`case-module/references/new-chat.md` — новий розділ наприкінці:

````
## 8. Звідки сесія читає скіл

Дописано 11.12.2026, коли три скіли платформи перенесено з `skills/dental-os-case*` у `.claude/skills/case-*`.

Скіл лежить у репозиторії, і сесія з підключеним репозиторієм читає його з клону: теку називає рядок на зразок
«Base directory for this skill: …» перед текстом скіла. Клон міг відстати від `origin/main`. Що принесе злиття,
видно до нього:

```bash
git fetch -q origin && git diff --stat HEAD origin/main -- .claude/skills
```

Вивід не порожній — після злиття перечитай `SKILL.md` і довідники, якими користуєшся: прочитаний текст застарів.

Сесія назвала іншу теку — в акаунті підключено файл скіла, зібраний раніше (до 11.12.2026 скіли звалися
`dental-os-case`, `dental-os-case-lens`, `dental-os-case-breakages`):

```bash
diff -rq -x __pycache__ <тека, яку назвала сесія> .claude/skills/case-module && echo "однакові"
```

Різняться — працюй за `main` і скажи користувачу, що підключений файл варто відключити: скіл із репозиторію
сесія бере сама. Теки `.claude/skills/case-module/` у клоні немає (старіший коміт) — скрипти й довідники бери з
теки, яку назвала сесія, і скажи це користувачу. Чату без репозиторію скіл потрібен файлом; його збирає
`python3 skills/dental-os-handover/scripts/pack_skill.py .claude/skills/case-module <тека поза клоном>`.
````

Дата в цьому розділі — день перенесення: якщо воно буде пізніше, її треба виправити. Команду `pack_skill.py` з
нового місця в пробі не запускали.

### Готові рядки для `tests/test_case_skills.py` (не застосовано, не запускалось)

Те саме, що 10.12 зробили у своїх тестах чати «кт» (`tests/test_ct_skills.py`) і «фото»:

1. Рядок документації: три шляхи `skills/dental-os-case…` стають `.claude/skills/case-…`; додати, що правило назви
   тут `case-<topic>`, а не `dental-os-<topic>`, і що шлях під `.claude/`, названий у `SKILL.md`, перевіряє цей файл.
2. Додати `import re`; замість `NAMES = ("dental-os-case", "dental-os-case-lens", "dental-os-case-breakages")`:
   ```python
   SKILLS = ROOT / ".claude" / "skills"
   NAMES = ("case-module", "case-lens", "case-breakages")
   ```
3. Перед `problems()` — правила, що стосуються лише платформи, а `problems()` бере позичені правила без правила назви:
   ```python
   def case_problems(skill: pathlib.Path) -> list[str]:
       """What holds for the three skills of the platform alone: the name, and a path under `.claude/` that is there."""
       bad = []
       text = (skill / "SKILL.md").read_text(encoding="utf-8")
       front = re.match(r"---\nname: (.+)\n", text)
       if not front or not re.fullmatch(r"case-[a-z0-9]+(-[a-z0-9]+)*", front.group(1).strip()):
           bad.append("the name must be case-<topic> in kebab-case")
       for token in sorted(set(re.findall(r"`(\.claude/[A-Za-z0-9_.\-/]+)`", text))):
           if not (ROOT / token).exists():
               bad.append(f"SKILL.md names {token}, which is not in the repository")
       return bad


   def problems(skill: pathlib.Path) -> list[str]:
       """What the shared rules and the added ones find, as text; an empty list means the skill keeps them."""
       borrowed = [line for line in _rules("test_seg_skills").problems(skill) if "must be dental-os-<topic>" not in line]
       return borrowed + _rules("test_ct_skills").own_problems(skill) + case_problems(skill)
   ```
4. `ROOT / "skills" / name` стає `SKILLS / name` (два місця: тест правил і `_copy`); у `_copy` назва за
   замовчуванням — `"case-module"`; у тесті `README.md` шукати `` f"`.claude/skills/{n}`" ``.
5. У `BREAKAGES` — дві поломки для двох нових правил:
   ```python
   "a name outside case-": (lambda s: _edit(s / "SKILL.md", "name: case-module", "name: module-case"),
                            "must be case-<topic>"),
   "a path under .claude that is not there": (lambda s: _append(s / "SKILL.md",
                                                                "\nДив. `.claude/skills/case-module/NO_SUCH_FILE.md`.\n"),
                                              "which is not in the repository"),
   ```

Чому друге правило потрібне: позичене правило читає лише шляхи, що починаються з теки зі списку в
`tests/test_seg_skills.py`, а `.claude` там немає; без нього перенесення тихо зняло б перевірку з усіх шляхів,
які досі починалися зі `skills/`.

### Готові рядки для кореневого `README.md` (не застосовано)

Три рядки таблиці скілів:

```
| `.claude/skills/case-module` | робота з платформою «Цифровий пацієнт» (`packages/dental-case`, `packages/dental-face`, `apps/patient-viewer`): стан, середовище, прогони тестів, зміна, коміти |
| `.claude/skills/case-lens` | лінза платформи через її цикл: специфікація, код, тести, поломки, кола огляду, прогони, запис |
| `.claude/skills/case-breakages` | навмисні поломки платформи: запис, проба в копії робочого дерева, прогін у свіжій копії коміту |
```

Рядок «Для трьох скілів платформи — `tests/test_case_skills.py`, тими самими правилами.» лишається.

## Проба 11.12.2026

Дерево: свіжий клон, `main` @ `91f24b9`, кроки 1–3; `tests/` і `README.md` не змінено.

| Що | Результат |
|---|---|
| `skill_lint.py` на три скіли з нового місця | «ок» на кожен: 199, 148 і 180 рядків (`trial-log.txt`) |
| `bash -n` і `ast.parse` на вісім скриптів | розбираються всі |
| `state.sh`, `lens_list.py`, `bk_stale.py breakages_phase5.py` з нового місця | код 0 у кожного; «every lens is whole», «0 of 830 stale» |
| `uv run --no-sync pytest tests` | 15 failed, 185 passed, пропущених немає; усі 15 — `tests/test_case_skills.py`, який шукає скіли в `skills/` (`trial-pytest-extract.txt`) |

Не запускалось: тести з готовими рядками для `tests/test_case_skills.py`; `run_tests.sh` і скрипти проб поломок
(`bk_try.py`, `bk_fresh_run.py`, `bk_changed.py`) з нового місця; `pack_skill.py` на новий шлях. Після проби дерево
клону повернуто до `main`: три скіли лежать у `skills/`, як лежали.

## Після слова «переноси»

Чат робить у чистому клоні кроки 1–4, запускає `skill_lint.py`, тести скілів і сторожа, `uv run pytest tests`,
скрипти скілів з нового місця, і пушить один коміт `root:`. У нотатці `claude/patient-avatar.md` виправляє назви й
шляхи скілів. `docs/architecture.md` і `CLAUDE.md` не чіпає: рядки для них — у `../../report-2026-12-11.md`, розд. 5.
