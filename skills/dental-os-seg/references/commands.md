# Команди dental-seg з прикладом виводу

> Знімок на 10.12.2026, main @ d76f6c0; правду кажуть файли. Кожну команду запущено 09–10.12.2026 в
> хмарному контейнері сесії (Linux, Python 3.13, 2 CPU, uv 0.11, torch на CPU). Числа у виводі — того дня:
> вони змінюються з кожним комітом, чинні умови лічильників — на початку
> `packages/dental-seg/docs/STATUS.md`. Команди — з кореня репозиторію, якщо не сказано інше.

## Стан

```console
$ bash skills/dental-os-seg/scripts/seg_state.sh
== repository ==
HEAD d76f6c0 | origin/main d76f6c0 | ahead 0 | behind 0
== last dental-seg commits on origin/main ==
3e4ff85 2026-12-10 seg: test record - the second reading of the package's skills and what was fixed after it
98fa986 2026-12-10 seg: docs/history - what lived only in the development chat; the new builder's archive tried end to end
9f96fc4 2026-12-09 seg: the pod archive builder and the chat's analysis scripts in the repository (D-92)
…
== last ids (after the fetch above; origin/main) ==
decisions: G-61 (the user's), D-92 (mine) | known issues: K-39 | schema 2.0.0-draft.5
== Next step (docs/STATUS.md on origin/main, first line of each item; read the section itself) ==
0. The audit fixes (section above): steps 1–9 of the user's order are done (13.11.2026: P0-01, P1-01, P1-04, P1-03,
1. Stage 4 on CPU (G-50):
…
== environment ==
uv: uv 0.11.32 (x86_64-unknown-linux-gnu) | python: Python 3.13.18 | torch: 2.15.0+cu132
packages/dental-seg/models/teeth3ds_v1.pt: present, sha256 as registered for teeth3ds_v1.pt
packages/dental-seg/models/main_v1.pt: present, sha256 as registered for main_v1.pt
packages/dental-seg/models/cand_b.pt: present, sha256 as registered for cand_b.pt
```

Якщо клон неглибокий, скрипт пише рядок `SHALLOW clone: …`; якщо є незакомічене чи stash — перелічує. У
свіжому клоні замість трьох останніх рядків стоїть `…/models/<назва>: missing (…)`; файл з іншим вмістом під
назвою моделі — `sha256 is NOT the one registered for <назва> - do not use it`. Файлів робочого дерева
скрипт не змінює, але робить `git fetch`.

## Середовище й ваги

```console
$ uv sync --all-packages                      # ≈ 1,5 хв; torch у це середовище не входить
$ uv run pre-commit install                   # раз на клон
$ python3 -m pip install --break-system-packages -e "packages/dental-seg[train,dev]"    # torch, pytest і залежності
$ python3 -I skills/dental-os-seg/scripts/restore_models.py . <архів коду для пода>.zip models_phase2_run3.zip
cand_b.pt                2394a93a6496ae4b  restored from models_phase2_run3.zip:models_phase2_run3/cand_b/cand_b.pt
main_v1.pt               86b78e2ec2a4fa33  restored from <архів>:…/models/main_v1.pt
teeth3ds_v1.pt           001fe09d8d313554  restored from <архів>:…/models/teeth3ds_v1.pt
```

`restore_models.py` бере з архіву лише файли `*.pt`, чий sha256 записано в `models/registry.yaml`, і кладе
їх у `packages/dental-seg/models/` (у git ця тека не потрапляє). Модель, якої бракує, він називає `MISSING`
і повертає код 1. Дослідницькі ваги — пілоти запуску 2-2 і записи реєстру з позначкою `restore: on_request`
(повтор гейту фази 1 із seed 43, «учень» самонавчання) — лише з `--all`. Джерелом може бути й тека з файлами `.pt`.

## Перевірки перед комітом

```console
$ bash skills/dental-os-seg/scripts/seg_tests.sh <тека журналів поза репозиторієм> > <файл консолі> 2>&1     # у фоні; ≈ 20 хв на 2 CPU
$ until grep -q SEG_TESTS_DONE <файл консолі>; do sleep 20; done; cat <файл консолі>
notorch  exit 0  573 passed, 36 skipped, 1 deselected in 398.22s (0:06:38)
torch    exit 0  613 passed, 3 deselected, 31 warnings in 518.46s (0:08:38)  [models: 3 file(s)]
root     exit 0  167 passed, 1 skipped, 128 warnings in 237.49s (0:03:57)
docs     exit 0  all checks passed
schema   exit 0  5 valid examples passed, 45 invalid examples caught on their own rule
SEG_TESTS_DONE d76f6c0 + uncommitted changes - every suite run here passed: notorch torch root docs
$ echo $?
0
```

Останній рядок називає коміт, каже, чи було в робочому дереві щось незакомічене, і підсумок. Якщо перевірка
не пройшла, він такий: `SEG_TESTS_DONE … - NOT PASSED: root`, а код виходу — 1. Якщо скрипт не запустив
нічого (немає теки журналів, вона всередині репозиторію, це не клон) — `SEG_TESTS_DONE - NOT RUN: <чому>` і
код 2: тому чекати треба рядок у файлі консолі, він з'являється за будь-якого кінця. Ті самі рядки лежать у
`<тека журналів>/summary.txt`, повні журнали — поруч (`notorch.log`, `torch.log`, `root.log`, `docs.log`,
`schema.log`). Одну перевірку запускає її назва: `… seg_tests.sh <тека> docs` (самоперевірка схеми йде разом
із `docs`, окремої назви не має). Без torch рядок `torch` каже `NOT RUN`, і підсумок теж не «пройшло»; без
ваг тести мереж пропускаються, і в рядку видно `[models: 0 file(s)]`. Якщо в середовищі uv опинився torch,
рядок `notorch` це каже, і підсумок — `NOT PASSED`: прогону «без torch» не було. `docs` запускає генератор
(`build_docs.py`), який заново пише таблиці вимог і ризиків: після нього `git status --short` не має
показувати файлів, яких ти не міняв.

Ті самі перевірки окремо:

```console
$ uv run pytest packages/dental-seg/tests -m "not slow"                       # без torch: тести мереж пропускаються
$ (cd packages/dental-seg && python3 -m pytest -q -p no:cacheprovider -m "not slow" tests)   # з torch і вагами
$ uv run pytest tests                                                          # контракти між пакетами, хук приватності
$ (cd packages/dental-seg && python3 -I docs/phase0/tools/build_docs.py)       # має закінчитись «all checks passed»
$ (cd packages/dental-seg && uv run python -m dentalseg.validate --self-test tests/data/schema)
```

Один файл тестів — секунди:

```console
$ (cd packages/dental-seg && python3 -m pytest -q -p no:cacheprovider tests/dentalseg/test_ds_pod_archive.py)
8 passed in 0.91s
```

## Хук приватності

```console
$ uv run pre-commit install                  # раз на клон
$ python3 scripts/guard_private_files.py <файл> [<файл> …]      # код 0 — шаблонів не знайдено (не доказ чистоти)
BLOCKED  <файл>: a card number with a scan time (line 28) - names of real exports never enter git; …
1 file(s) refused. Keep data under $DENTAL_OS_DATA (see docs/architecture.md).
$ uv run pre-commit run --files $(git diff --cached --name-only)
check for added large files.......................................................Passed
check for merge conflicts.........................................................Passed
fix end of files..................................................................Passed
block patient data, datasets, weights and identifier tables.......................Passed
```

Хук називає файл, вид знахідки й рядок, але не сам текст. `fix end of files` може сам виправити кінець
файла й показати `Failed`: тоді `git add` і повторити.

## Коміт і пуш

```console
$ git add <файли> && git commit -F <файл повідомлення>
$ git fetch origin && git rebase origin/main      # приніс чужі коміти до пакета, tests/, skills/ чи правил - повтори перевірки:
$ bash skills/dental-os-seg/scripts/seg_tests.sh <тека журналів> root docs
$ git push origin HEAD:main
$ git status -sb | head -1
## main...origin/main
$ git log origin/main -1 --oneline
d76f6c0 root: skills - the dental-ceph notes on the breakage script follow its run before the breakage; a path the shared linter read as a missing script
```

Повідомлення коміту: перший рядок `seg: що зроблено (D-xx)`, далі — що і чому, які тести пройшли; без дат;
наприкінці — рядки атрибуції, які називає сесія.

## Продукт (довідник — `packages/dental-seg/docs/cli.md`)

Проба механіки на двох синтетичних сканах. Якість мереж синтетика не показує (K-37): прапорців на ній
багато, і це нічого не каже про справжні скани.

```console
$ alignerseg synth --out <тека>/synth --patients 1 --seed 7
wrote 2 synthetic scans to <тека>/synth
$ cd packages/dental-seg
$ dentalseg predict <тека>/synth --checkpoint models/teeth3ds_v1.pt --out <тека>/out1          # типовий виклик
note: dentition stage not declared (--dentition / --dentition-list): every scan is numbered as a permanent dentition; declare children's scans as mixed or primary (G-55)
ok       8WY6U14I_lower: 12 teeth, 3 flags
ok       8WY6U14I_upper: 14 teeth, 2 flags
$ ls <тека>/out1
8WY6U14I_lower.json  8WY6U14I_lower.v1.json  8WY6U14I_upper.json  8WY6U14I_upper.v1.json
```

Два скани — 11 с на 2 CPU. Другий маршрут (типово вимкнено) і заявлена стадія прикусу:

```console
$ dentalseg predict <тека>/synth --checkpoint models/teeth3ds_v1.pt --second-route models/cand_b.pt --out <тека>/out2
ok       8WY6U14I_lower: 12 teeth, 4 flags
ok       8WY6U14I_upper: 14 teeth, 3 flags
$ cat <тека>/dentition.csv
name,dentition
8WY6U14I_lower,mixed
$ dentalseg predict <тека>/synth --checkpoint models/teeth3ds_v1.pt --dentition-list <тека>/dentition.csv --out <тека>/out3
dentition list: 1 of 2 scans listed (mixed 1)
REFUSED  8WY6U14I_lower: 0 teeth, 2 flags (primary_permanent_ambiguous)
ok       8WY6U14I_upper: 14 teeth, 2 flags
refused: 1 of 2 (logged in <тека>/out3/refusals.csv)
```

Перевірка приватності з таблицею заборонених значень (тут — синтетична таблиця з одним вигаданим рядком):

```console
$ dentalseg privacy-scan <тека>/out1 --deny-table <тека>/ids.csv
0 errors, 0 warnings; deny list: yes (4 entries).
$ echo $?
0
$ dentalseg privacy-scan <тека з файлом, де названо значення з таблиці> --deny-table <тека>/ids.csv
| error | private_identifier | <тека>/planted/note.txt:1 | note: scan of <private id #4> |
$ echo $?
2
```

`dentalseg clinic-test` 09–10.12.2026 не запускався: йому потрібен вихід `collect` з розміткою лікаря, а це
є лише на Mac клініки. Команда — в `packages/dental-seg/docs/phase2/clinic_test_uk.md`; механіку тримає
`tests/dentalseg/test_ds_clinic.py` (він іде в прогоні тестів вище).

## Скіли: перевірка й пакування

```console
$ uv run pytest tests/test_seg_skills.py
18 passed in 0.33s
$ python3 skills/dental-os-handover/scripts/pack_skill.py skills/dental-os-pod-run <тека поза репозиторієм>
<тека>/dental-os-pod-run.skill (N bytes): 6 files, SKILL.md N lines
  dental-os-pod-run/SKILL.md
  dental-os-pod-run/references/commands.md
  …
```

Тест тримає правила трьох скілів dental-seg; якщо правило порушено, він називає скіл і правило. Пакувальник
(його веде скіл `dental-os-handover`) перевіряє назву, опис і 200 рядків, відмовляє писати в теку всередині
клону й поверх наявного файла (`--replace` дозволяє). Ті самі файли дають ті самі байти.
