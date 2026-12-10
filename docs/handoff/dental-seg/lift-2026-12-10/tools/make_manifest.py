"""Write docs/handoff/dental-seg/MANIFEST.md from the files themselves: every sha256 in it is computed here.
usage: make_manifest.py REPO REF   (REF - the ref the package was compared with, e.g. origin/main). Reads the package's
unpacked folder and the session's cache; writes only the manifest."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
ref = sys.argv[2]
S = Path("/tmp/claude-0/-home-claude/13717af0-7b8b-5e7c-909a-8043be3a768e/scratchpad")
PACK = S / "pack" / "dental-seg-paket"
ZIP = S / "pack" / "dental-seg-paket.zip"
HERE = "docs/handoff/dental-seg"
HIST = "packages/dental-seg/docs/history"


def git(*a, data=None):
    return subprocess.run(["git", "-C", str(repo), *a], input=data, capture_output=True, check=True).stdout


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


ref_short = git("rev-parse", "--short", ref).decode().strip()
tree = {}
for line in git("ls-tree", "-r", ref).decode().splitlines():
    meta, path = line.split("\t", 1)
    tree.setdefault(meta.split()[2], []).append(path)

# ---- table 1: the 30 files of the package
differs = {"05-materialy/STATUS.md": "packages/dental-seg/docs/STATUS.md",
           "05-materialy/decisions.md": "packages/dental-seg/docs/decisions.md"}
rows1, n = [], {"піднято": 0, "вже був": 0, "відрізняється": 0}
files = sorted(p for p in PACK.rglob("*") if p.is_file())
assert len(files) == 30, len(files)
for p in files:
    rel = p.relative_to(PACK).as_posix()
    data = p.read_bytes()
    h = hashlib.sha256(data).hexdigest()
    blob = git("hash-object", "--stdin", data=data).decode().strip()
    same = [q for q in tree.get(blob, []) if not q.startswith(HERE + "/")]
    if rel in differs:
        state, where = "відрізняється", differs[rel]
        old = git("show", f"81c5cfd:{where}")
        assert hashlib.sha256(old).hexdigest() == h, rel          # the copy is the file as it stood at 81c5cfd
        assert not same, rel
    elif same:
        assert len(same) == 1, (rel, same)
        state, where = "вже був", same[0]
    else:
        state, where = "піднято", f"{HERE}/{rel}"
        assert sha(repo / where) == h, rel                        # the lifted file is the package's file
    n[state] += 1
    rows1.append(f"| `{rel}` | `{h}` | {state} | `{where}` |")
assert n == {"піднято": 15, "вже був": 13, "відрізняється": 2}, n

# ---- table 2: lifted beside the package
what = {
    f"{HERE}/report-2026-12-10.md": "звіт про підняття: що не піднято й не перевірено, коміти, готові рядки для спільних файлів, команди з виводом",
    f"{HERE}/verify_manifest.py": "звіряє цей маніфест із комітом: кожен рядок обох таблиць",
    f"{HERE}/cache-files-2026-12-10.sha256.txt": "перелік файлів кешу сесії, що лишилися поза git: sha256, розмір, шлях (236 файлів)",
    f"{HERE}/extra/scan.py": "скрипт чату від 04.12: перелік записів журналу сесії (ним складали пакет)",
    f"{HERE}/extra/tscan.py": "скрипт чату від 09.12: перелік ходів журналу сесії",
    f"{HERE}/extra/inventory.py": "скрипт чату від 09.12: опис файлів кешу — розмір, sha256, вміст zip без розпакування",
    f"{HERE}/extra/zpeek.py": "скрипт чату від 09.12: перелік вмісту zip без розпакування",
    f"{HERE}/extra/hdigest.py": "скрипт чату від 09.12: стислий виклад збережених сторінок історії чату",
    f"{HERE}/extra/hlean.py": "скрипт чату від 09.12: сторінки історії без довгих входів інструментів",
    f"{HERE}/extra/hlean2.py": "скрипт чату від 09.12: те саме для кінця чату",
    f"{HERE}/extra/hgrep.py": "скрипт чату від 09.12: пошук рядка в збережених сторінках історії",
    f"{HERE}/extra/hfiles.py": "скрипт чату від 09.12: які файли чат створив поза репозиторієм, за історією",
    f"{HERE}/extra/hrecover.py": "скрипт чату від 09.12: відновлення скриптів з історії чату (ним повернуто `docs/phase2/analysis_scripts/`)",
    f"{HERE}/extra/build_index.py": "скрипт чату від 10.12: ним оновлено `claude/index.md` Проєкту; уже застосовано, вдруге не запускати",
    f"{HERE}/lift-2026-12-10/README.md": "опис робочих файлів підняття 10.12 і що показала проба перенесення скілів",
    f"{HERE}/lift-2026-12-10/tools/make_manifest.py": "програма, що записала цей маніфест",
    f"{HERE}/lift-2026-12-10/tools/pkg_compare.py": "порівняння 30 файлів пакета з деревом `origin/main` за вмістом",
    f"{HERE}/lift-2026-12-10/tools/make_cache_list.py": "програма, що записала перелік файлів кешу",
    f"{HERE}/lift-2026-12-10/tools/compare_claude_docs.py": "порівняння експортів Claude Docs із документами пакета; читає лише репозиторій",
    f"{HERE}/lift-2026-12-10/tools/skills_move_trial.sh": "проба перенесення двох скілів у `.claude/skills/` в окремому робочому дереві; нічого не комітить",
    f"{HERE}/lift-2026-12-10/tools/skills_move_test_edit.py": "правка `tests/test_seg_skills.py`, якої вимагає перенесення; застосована лише в пробі",
    f"{HERE}/lift-2026-12-10/logs/claude-docs-compare.txt": "вивід порівняння експортів Claude Docs 10.12",
    f"{HERE}/lift-2026-12-10/logs/skills-move-trial.txt": "вивід проби перенесення скілів на `main` @ `8766beb`",
    f"{HERE}/lift-2026-12-10/logs/package-checks.txt": "тести пакета без torch, `build_docs.py` і самоперевірка схеми перед комітом `seg:`",
    f"{HIST}/claude-docs/README.md": "опис трьох експортів і що знайшло порівняння з файлами пакета",
    f"{HIST}/claude-docs/plan-phase2-rev18-2026-12-10_uk.md": "Claude Docs «dental-seg — план фази 2», ревізія 18, експорт 10.12.2026",
    f"{HIST}/claude-docs/runpod-phase2-run1-rev6-2026-12-10_uk.md": "Claude Docs «dental-seg — запуск пода 2-1», ревізія 6, експорт 10.12.2026",
    f"{HIST}/claude-docs/runpod-phase1-gate-rev25-2026-12-10_uk.md": "Claude Docs «Гейт фази 1 на RunPod», ревізія 25, експорт 10.12.2026",
    f"{HIST}/runs-2026-12-10/README.md": "опис журналів прогонів 9–10.12.2026",
    f"{HIST}/runs-2026-12-10/pod-script-trial-2026-12-09.txt": "пробний прогін скрипта запуску 2-5 на синтетиці (12 кроків, код 0)",
}
for name in ("summary", "notorch", "torch", "root", "docs", "schema"):
    what[f"{HIST}/runs-2026-12-10/four-suites/{name}.txt"] = "чотири набори перевірок 10.12.2026: " + {
        "summary": "підсумок скрипта", "notorch": "тести пакета без torch (573 passed, 36 skipped)",
        "torch": "тести пакета з torch і трьома моделями (613 passed)", "root": "тести репозиторію (167 passed, 1 skipped)",
        "docs": "`build_docs.py` (all checks passed)", "schema": "самоперевірка схеми (5 valid, 45 invalid caught)"}[name]
for name in ("summary", "root", "docs", "schema"):
    what[f"{HIST}/runs-2026-12-10/repository-suite-at-8c36fd3/{name}.txt"] = "перевірки на `main` @ `8c36fd3` перед останнім пушем 10.12: " + {
        "summary": "підсумок скрипта", "root": "тести репозиторію (180 passed, 1 skipped)",
        "docs": "`build_docs.py`", "schema": "самоперевірка схеми"}[name]
for name, k in (("teeth3ds_v1", 25), ("teeth3ds_v1_tta", 27), ("cand_b", 31), ("cand_b_tta", 33)):
    what[f"{HIST}/runs-2026-12-10/analysis-rerun-2026-12-09/numbering_only_{name}.txt"] = (
        f"список сканів Teeth3DS+ лише з помилкою нумерації, який `run2-4/oracle.py` записав при повторному запуску 09.12 (рядків: {k})")
on_disk = sorted(str(p.relative_to(repo)) for d in (repo / HERE / "extra", repo / HERE / "lift-2026-12-10", repo / HIST / "claude-docs", repo / HIST / "runs-2026-12-10")
                 for p in d.rglob("*") if p.is_file())
on_disk += [f"{HERE}/verify_manifest.py", f"{HERE}/cache-files-2026-12-10.sha256.txt", f"{HERE}/report-2026-12-10.md"]
assert sorted(on_disk) == sorted(what), (sorted(set(on_disk) ^ set(what)))
order = [k for k in what]
rows2 = [f"| `{k}` | `{sha(repo / k)}` | {what[k]} |" for k in order]

# ---- outside git
zip_sha, zip_len = sha(ZIP), ZIP.stat().st_size
assert zip_len == 245721 and zip_sha.startswith("0802bd20"), (zip_len, zip_sha)
skills_out = Path("/mnt/user-data/outputs/skills-2026-12-10")
num = lambda k: f"{k:,}".replace(",", " ")
rows3 = [f"| `dental-seg-paket.zip` | {num(zip_len)} | `{zip_sha}` | файли чату «stl» (надіслано 04.12.2026); копія — у кеші сесії | архів: у git архіви не входять. Розгорнуто в цій теці |"]
for p in sorted(skills_out.glob("*.skill")):
    rows3.append(f"| `{p.name}` | {num(p.stat().st_size)} | `{sha(p)}` | файли чату «stl» (надіслано 10.12.2026) | архів скіла, зібраний з `main` @ `8c36fd3`; вихідник — `skills/{p.stem}/` |")
rows3.append("| `dental-seg-runpod-fd2188b.zip` | — | `bc0c3297af7370886cb13cd343a30597d8a465b0cc4408f5f6352ace8e13a107` | у користувача (надіслано в чаті 18.11.2026) | чинний архів коду для пода 2-5, у ньому ваги; запис — `packages/dental-seg/docs/STATUS.md` |")

request_sha = sha("/mnt/user-data/attachments/13717af0-7b8b-5e7c-909a-8043be3a768e/e323f01b-attachment.txt")
cache_list = (repo / HERE / "cache-files-2026-12-10.sha256.txt").read_text(encoding="utf-8")
cache_n = sum(1 for ln in cache_list.splitlines() if ln and not ln.startswith("#"))
assert cache_n == 236, cache_n

text = f"""# Пакет перенесення чату розробки dental-seg — маніфест

Ця тека — пакет перенесення чату розробки `packages/dental-seg` (чат «stl»), розгорнутий із zip у текстові файли. Zip із чату більше не потрібен: кожен його файл або лежить тут, або вже був у репозиторії з тим самим вмістом, або названий нижче з причиною. Коду, вимог і стану модуля тут немає: стан — у `packages/dental-seg/docs/STATUS.md`. Де маніфест каже «вже був» чи «відрізняється», чинний — файл репозиторію.

## Звідки

| | |
|---|---|
| Чат | «stl», чат розробки `packages/dental-seg` (01.11–10.12.2026); його сесія — `https://claude.ai/code/session_01FE4eWX8MSok5xqPjUmbvdK` |
| Пакет | `dental-seg-paket.zip`: {zip_len:,} байт, sha256 `{zip_sha}`, 30 файлів. Зібрано 04.12.2026 за запитом на вісім блоків (дослівно — `skills/dental-os-handover/references/request-2026-12-04.md`) |
| `main` на момент збирання | останній коміт пакета dental-seg — `81c5cfd` (25.11.2026): так записано в `01-pasport.md`. Вершини `main` пакет не записав; за датами комітів це `5eccc41` (02.12.2026) |
| Піднято | 10.12.2026 за запитом користувача від того ж дня. Текст запиту байт у байт лежить у `docs/handoff/dental-tmj-mri/request-2026-12-10.md` після рядка-коментаря (чати отримали той самий запит; sha256 вкладення цього чату — `{request_sha}`), тому тут його не повторено. Вміст порівняно з `main` @ `{ref_short}` |
| Звіт | `report-2026-12-10.md` у цій теці: що не піднято й не перевірено, коміти, готові рядки для спільних файлів |
| Як перевірити | `git fetch origin main && python3 docs/handoff/dental-seg/verify_manifest.py . origin/main` |

## Спершу прочитайте: що змінилося після 04.12

Блоки збережено як є, тому частина їхніх слів застаріла. Правду про стан кажуть файли пакета `packages/dental-seg`: `docs/STATUS.md`, `docs/decisions.md`, `KNOWN_ISSUES.md`.

1. **«Чого я не бачу» в `00-zmist.md` застаріло.** 04.12 чат бачив лише кінець розмови. 09.12 історію чату прочитано цілком, 107 ходів: `packages/dental-seg/docs/history/chat-inventory-2026-12-09_uk.md` — вкладення з sha256, відповіді користувача дослівно, що куди перенесено.
2. **Скіли.** `03-skily/` — сім скілів у вигляді від 04.12. Це запис, а не живі скіли: 09–10.12 їх зведено в три чинні, які тричі читав агент без контексту чату. Де що тепер — розділ «Скіли».
3. **Посилання `05-materialy/<файл>` у блоках.** Копій документів репозиторію сюди не піднято: кожна лежить у репозиторії за шляхом із таблиці «Файли пакета». Дві копії, `STATUS.md` і `decisions.md`, — це файли, якими вони були на коміті `81c5cfd`; чинні новіші.
4. **Стартове повідомлення.** `08-startove-povidomlennia.md` описує стан на 25.11. Чинний текст — у кінці цього файла.
5. **Документи Claude Docs.** 04.12 чат не бачив, що робилося в документах Claude Docs (`00-zmist.md`). 10.12 усі три відкрито й експортовано: `packages/dental-seg/docs/history/claude-docs/`. Знахідка — там само, в `README.md`: план фази 2 у Claude Docs зупинився на 6.11 і називає два рішення того дня G-36 і G-37, а в репозиторії з 8.11 це G-38 і G-39. За рішенням користувача (G-62) 10.12 у документ додано примітку про це вгорі, ревізія 19; експорт — ревізія 18, до примітки.
6. **Стан.** Хеші `main`, числа тестів і перелік відкритого в блоках — на 25.11–04.12. Після того додано збирач архіву коду для пода й скрипти розборів (D-92), теку `docs/history/` і скіли. Поведінка продукту не змінилась. Результатів пода 2-5 і тесту клініки на справжніх сканах чат не отримував.
7. **Ваги.** `00-zmist.md` каже, що ваг у сесії немає. Тепер їх розкладає `skills/dental-os-seg/scripts/restore_models.py` з архівів користувача, звіряючи sha256 з `models/registry.yaml`.

## Файли пакета

Стан:
- **піднято** — файл лежить у цій теці з тим самим sha256;
- **вже був** — у репозиторії вже лежав файл із тим самим вмістом (порівняно `git hash-object` із `git ls-tree -r`); копію не піднято;
- **відрізняється** — копія документа репозиторію, яка відрізняється від чинного файла (п. 3 вище); копію не піднято, чинний — файл репозиторію.

Разом 30: піднято {n['піднято']}, вже було {n['вже був']}, відрізняються {n['відрізняється']}.

| Файл пакета | sha256 | Стан | Де в репозиторії |
|---|---|---|---|
{chr(10).join(rows1)}

## Поза пакетом: що ще піднято 10.12.2026

Те, що чат зробив після 04.12 і чого ще не було в `main`. Документи й журнали пакета dental-seg пішли в його теку `docs/history/` комітом `seg:`; решта — у цю теку. sha256 — на день підняття.

| Файл | sha256 | Що це |
|---|---|---|
{chr(10).join(rows2)}

Тим самим комітом `seg:` доповнено три документи пакета: `packages/dental-seg/docs/history/README.md` (два рядки таблиці), `packages/dental-seg/docs/STATUS.md` і `packages/dental-seg/CHANGELOG.md` (запис про 10.12).

Незапушених комітів, гілок і stash у клоні сесії 10.12 не було.

## Скіли

У цій теці живих скілів немає. Чинні скіли чату — у `skills/` репозиторію; їхні правила тримає `tests/test_seg_skills.py`:

| Скіл | Де | Для чого |
|---|---|---|
| `dental-os-seg` | `skills/dental-os-seg/` | робота з модулем сегментації сканів і з роботою клініки |
| `dental-os-pod-run` | `skills/dental-os-pod-run/` | запуск пода й архів, що з нього повернувся |
| `dental-os-audit-fix` | `skills/dental-os-audit-fix/` | знахідки незалежного аудиту; спільний із чатом «ТРГ», який додав розділ про dental-ceph і свої файли |
| `dental-os-independent-review` | `skills/dental-os-independent-review/` | спільний скіл огляду окремими агентами (написав чат «мрт»); цей чат додав рядки про dental-seg і `scripts/review_packet.sh` |

**Місце скілів.** Запит від 10.12 велить покласти скіли в `.claude/skills/<префікс>-<назва>/`. Цей чат їх не переніс: `docs/architecture.md` (розділ Skills) і кореневий `README.md` кажуть, що скіли лежать у `skills/<назва>/`, а `tests/test_seg_skills.py` перевіряє саме ці шляхи й назви. Після самого перенесення падають 17 із 54 тестів скілів; ці три файли запит змінювати забороняє. Пробу з повним переліком потрібних змін записано в `lift-2026-12-10/` (`README.md`, `logs/skills-move-trial.txt`). 10.12 користувач вирішив лишити їх у `skills/` до зведеного кроку (G-63 у `packages/dental-seg/docs/decisions.md`). Чинне місце кожного скіла каже кореневий `README.md`, розділ «Скіли Claude».

Сім скілів пакета від 04.12 (`03-skily/`) і де їхній зміст тепер:

| Скіл пакета від 04.12 | Де це тепер |
|---|---|
| `dental-os-commit-push` | `skills/dental-os-seg/SKILL.md`, «Робочий цикл», кроки 4–7; `skills/dental-os-seg/scripts/seg_tests.sh` |
| `dental-os-project-note` | `skills/dental-os-seg/SKILL.md`, «Робочий цикл», крок 8, і «Як завершувати роботу» |
| `dental-seg-audit-fix` | `skills/dental-os-audit-fix/` |
| `dental-seg-clinic-test` | `skills/dental-os-seg/references/clinic.md` |
| `dental-seg-decision-record` | `skills/dental-os-seg/SKILL.md`, «Робочий цикл» (питання й записи); `skills/dental-os-seg/references/decisions.md` |
| `dental-seg-pod-results` | `skills/dental-os-pod-run/SKILL.md`, «Цикл Б. Архів повернувся з пода»; `skills/dental-os-pod-run/scripts/pod_results_check.py` |
| `dental-seg-pod-run` | `skills/dental-os-pod-run/SKILL.md`, «Цикл А. Новий запуск» |

## Що лишилося поза git

| Файл | Байт | sha256 | Де лежить | Чому не в git |
|---|---|---|---|---|
{chr(10).join(rows3)}

Ще поза git:

- **Вкладення й завантаження чату** (архіви результатів подів, архіви коду, ваги) — це файли користувача; розмір і sha256 кожного — `packages/dental-seg/docs/history/chat-inventory-2026-12-09_uk.md`, розділ 2. Ваги й архіви подів записано в `models/registry.yaml`.
- **Файли з ідентифікаторами пацієнтів** не копіювались нікуди: два вкладення чату (звіт аудиту від 08.11 і завдання на виправлення за ним), старий архів коду `aligner-seg-runpod.zip` (sha256 `1139f07675e9a48635d00d15e78df13cff41ed31d8ee529d528d8bcd932d4f03`) і архіви коду для подів, зібрані до 13.11. Сама історія чату містить ідентифікатори у двох ходах. Користувачу варто ці файли видалити (K-36).
- **Кеш сесії** — {cache_n} файлів, перелік із sha256 — `cache-files-2026-12-10.sha256.txt` у цій теці. Це ранні чернетки скілів і власний пакувальник (їх замінили чинні скіли й `skills/dental-os-handover/scripts/pack_skill.py`), копії нотаток Проєкту, сторінки історії чату (у двох є ідентифікатори), журнали проміжних прогонів (підсумки — `packages/dental-seg/docs/phase2/test_run.txt`), робочі нотатки. Кеш живе, доки живе сесія.
- **Клони й пробні дерева в кеші** (12 376 файлів, 579 МБ) — копії репозиторію й архіви на синтетиці для перевірки скриптів; нового в них немає.
- **Свіжий клон підняття 10.12 і тека поруч із ним** — у кеші сесії. Програми, порівняння й журнали з них лежать у `lift-2026-12-10/` цієї теки; у кеші лишились сирі експорти Claude Docs (ті самі байти — у файлах `packages/dental-seg/docs/history/claude-docs/` після коментаря), проміжні виводи й два пробні робочі дерева з перенесеними скілами (не закомічено).

## Чинне стартове повідомлення (10.12.2026)

```
Продовжуємо розробку dental-seg (сегментація й нумерація зубів на інтраоральних сканах), фаза 2.

1. Підключи репозиторій soloveeej/dental_os з правом запису. Прочитай CLAUDE.md, docs/architecture.md, packages/dental-seg/CLAUDE.md, packages/dental-seg/docs/STATUS.md і нотатку Проєкту claude/dental-seg.md. Якщо права запису немає — скажи одразу.
2. Далі працюй за скілом dental-os-seg (вихідник — skills/dental-os-seg/SKILL.md у репозиторії; якщо теки там немає, чинне місце каже кореневий README.md, «Скіли Claude»). Перша команда: bash skills/dental-os-seg/scripts/seg_state.sh. Для пода — скіл dental-os-pod-run, для знахідок аудиту — dental-os-audit-fix.
3. Правила: скани клініки — лише на Mac, на под і в жодні ваги не йдуть (G-06); кожен под — лише з мого погодження з оцінкою годин (G-01); порогів і норм не вигадувати; «не запускалось» — не «пройдено», показувати команду й вивід; жодних ідентифікаторів пацієнтів; коміти seg:, тести перед комітом; після роботи оновити STATUS, decisions, CHANGELOG і нотатку Проєкту.
4. Ваг у новій сесії немає. Скажи, які файли прикріпити: архів коду для пода (у ньому teeth3ds_v1.pt і main_v1.pt) і models_phase2_run3.zip (cand_b.pt). Їх розкладає skills/dental-os-seg/scripts/restore_models.py, звіряючи sha256 з models/registry.yaml.
5. Пакет перенесення попереднього чату — docs/handoff/dental-seg/ (спершу MANIFEST.md). Zip прикладати не треба.

Почни з короткого звіту: що в STATUS «Next step», що чекає мене, що чекає людей — і що пропонуєш зробити зараз.
```

Якщо надсилаєте результати пода 2-5, додайте рядок: «Ось results_phase2_run5.zip і SHA256SUMS_phase2_run5.txt — розбери запуск 2-5». Якщо результати тесту клініки — «Ось clinic_test_results.zip — розбери тест клініки».
"""
text = text.replace(f"{zip_len:,} байт", f"{zip_len:,} байт".replace(",", " "))
out = repo / HERE / "MANIFEST.md"
out.write_text(text, encoding="utf-8")
print("written", out, len(text.encode("utf-8")), "bytes; compared with", ref, ref_short, "| rows:", len(rows1), len(rows2), len(rows3))
