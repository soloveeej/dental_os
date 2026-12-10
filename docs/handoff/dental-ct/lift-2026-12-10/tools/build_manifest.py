#!/usr/bin/env python3
"""Build docs/handoff/dental-ct/ in a staging folder from the plan of triage.py.

It copies every file the plan lifts (the end of each file as the commit hook leaves it), adds the two Claude Docs
exports under a stamp, the report of 10.12.2026 and the tools, and writes the two tables: MANIFEST.md (the package,
file by file) and manifest-rescue-archive.tsv (the rescue archive, file by file).  The clone is only read.

usage: build_manifest.py <facts.json>
facts.json names the clone, the plan, the package and archive folders, the folder with the exports, the folder with
the tools, the staging root (new or empty) and the facts this script cannot compute (sizes and sha256 of the two zip
files, commits, the python that can import the package test).
"""
from __future__ import annotations

import collections
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys

F = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
clone = F["clone"]
package, archive = pathlib.Path(F["package"]), pathlib.Path(F["archive"])
exports, tools = pathlib.Path(F["exports"]), pathlib.Path(F["tools"])
stage = pathlib.Path(F["stage"])
assert not stage.exists() or not any(stage.iterdir()), "the staging root is not empty"
DEST = "docs/handoff/dental-ct"
out = stage / DEST


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", clone, *args], capture_output=True, check=True).stdout


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def eol_fix(data: bytes) -> bytes:
    body = data.rstrip(b"\r\n")
    if not body:
        return b""
    rest = data[len(body):]
    for seq in (b"\n", b"\r\n", b"\r"):
        if rest.startswith(seq):
            return body + seq
    return body + b"\n"


def plural(n: int, one: str, few: str, many: str) -> str:
    """12 файлів, 21 файл, 124 файли."""
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {one}"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} {few}"
    return f"{n} {many}"


def files(n: int) -> str:
    return plural(n, "файл", "файли", "файлів")


def in_files(n: int) -> str:
    return plural(n, "файлі", "файлах", "файлах")


def phrasings(n: int) -> str:
    return plural(n, "формулювання", "формулювання", "формулювань")


def put(rel: str, data: bytes) -> str:
    """Write a file of the staging tree; return its sha256 as it will lie in the repository."""
    data = eol_fix(data)
    dst = stage / rel
    assert not dst.exists(), rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    return sha256(data)


REF = F.get("ref") or "origin/main"                  # the commit the content was compared with (triage.py, TRIAGE_REF)
base = git("rev-parse", "--short", REF).decode().strip()
tree = {}
for rec in git("ls-tree", "-r", "-z", REF).split(b"\0"):
    if rec:
        meta, path = rec.split(b"\t", 1)
        tree[path.decode()] = meta.split()[2].decode()
_main_sha: dict[str, str] = {}


def main_sha(path: str) -> str:
    if path not in _main_sha:
        _main_sha[path] = sha256(git("cat-file", "blob", tree[path]))
    return _main_sha[path]


rows = [line.split("\t") for line in pathlib.Path(F["plan"]).read_text(encoding="utf-8").splitlines()[1:]]
staged_sha: dict[str, str] = {}
changed_while_lifting: list[str] = []

# --- 1. the lifted files -------------------------------------------------------------------------------
CITY = re.compile(r"clinic in (?!\[)[A-Z][\w-]+ with")          # a place name in one rescue script: masked, never named here
for source, rel, size, sha, state, where, note in rows:
    if state != "lift":
        continue
    data = ((package if source == "package" else archive) / rel).read_bytes()
    assert sha256(data) == sha, rel
    if rel == "working-notes/build-scripts/assemble_history.py":
        text, n = CITY.subn("clinic in [ПРИХОВАНО] with", data.decode("utf-8"))
        assert n == 2, n
        data = text.encode("utf-8")
        changed_while_lifting.append(f"`{where}` — назву міста клініки замінено на `[ПРИХОВАНО]` у двох рядках; решта дослівно")
    staged_sha[where] = put(where, data)

# --- 2. the Claude Docs exports, the report, the tools -------------------------------------------------
extra: list[tuple[str, str, str]] = []          # path, sha256, what it is

PLAN_STAMP = (
    "<!-- OBSOLETE - NOT THE SPECIFICATION OF dental-ct. Markdown export of the Claude Docs document «Сегментація й аналіз КПКТ — "
    "план розробки» (https://claude.ai/artifact/DRiUXaNEXMUtCEEVpZ6XPi), revision 67, exported on 2026-12-10 with the connector's own "
    "export (its notes: one date chip and one mention chip kept as text; two embedded diagrams dropped, a text placeholder stands for "
    "each). It is the plan of 28.10.2026; its section «Стан реалізації коду» describes the code as of the end of October 2026 (the "
    "last date it names is 30.10). The specification of the module is `packages/dental-ct/docs/ct-analysis/` (phases 0-4), its state is "
    "the section «Стан» of `packages/dental-ct/README.md`. The section «Протокол даних клініки» is NOT the rule on clinic data: "
    "decisions Q5 a and OQ10 a replaced it - a clinic volume stays in the clinic, RunPod receives open datasets only (root `CLAUDE.md`, "
    "items 4 and 7; `packages/dental-ct/docs/data-protocol.md`). Nothing below is a requirement, a threshold or a rule of the module. -->\n\n")
DPIA_STAMP = (
    "<!-- A DRAFT, NOT SIGNED. Markdown export of the Claude Docs document «DPIA: знімки КПКТ клініки для розробки dental-ct (DOC-26)» "
    "(https://claude.ai/artifact/FAVueh9YrZURiUHqWGUKHM), revision 65, exported on 2026-12-10 with the connector's own export (its notes: "
    "one date chip and one mention chip kept as text; one embedded diagram - the data flows - dropped, a text placeholder stands for it). "
    "Draft v0.3 of 05.11.2026 of the data protection impact assessment (DOC-26 in `packages/dental-ct/docs/ct-analysis/"
    "phase3-risk-regulatory.md`): it waits for a lawyer's check and the controller's signature; until then, its section 1 says, the "
    "clinic's volumes are neither labelled nor taken for development. The rule on clinic data in force is the root `CLAUDE.md`, "
    "items 4 and 7, and `packages/dental-ct/docs/data-protocol.md`. -->\n\n")
REPORT_STAMP = (
    "<!-- Звіт чату «кт» користувачу від 10.12.2026 (04:58 UTC) за запитом від 09.12.2026 "
    "(`packages/dental-ct/docs/history/user-answers/request-2026-12-09.md`): порятунок кешу сесії і скіли. Дослівно, з журналу сесії. "
    "Його п. 1 розділу 1 (14 файлів поза репозиторієм) і п. 2 (де жити скілам) змінив підйом того самого дня - `MANIFEST.md` цієї теки. -->\n\n")

for name, target, stamp, what in (
    ("plan.raw.md", f"{DEST}/claude-docs/plan-claude-docs-rev67-2026-12-10.md", PLAN_STAMP,
     "Claude Docs «Сегментація й аналіз КПКТ — план розробки», ревізія 67, експорт у Markdown 10.12.2026 під рядком-штампом. План від "
     "28.10.2026, застарів: специфікація модуля — `packages/dental-ct/docs/ct-analysis/`"),
    ("dpia.raw.md", f"{DEST}/claude-docs/dpia-claude-docs-rev65-2026-12-10.md", DPIA_STAMP,
     "Claude Docs «DPIA: знімки КПКТ клініки для розробки dental-ct (DOC-26)», ревізія 65, експорт 10.12.2026 під рядком-штампом. "
     "Чернетка v0.3 від 05.11.2026, не підписана; називає контролера так, як його названо в документі, - повним іменем з по "
     "батькові (до підняття `main` називав власника без по батькові)"),
    ("final-report-2026-12-10.raw.md", f"{DEST}/reports/final-report-2026-12-10.md", REPORT_STAMP,
     "звіт чату від 10.12.2026 за запитом від 09.12 (порятунок кешу, скіли), дослівно, під рядком-заголовком"),
):
    raw = (exports / name).read_bytes()
    extra.append((target, put(target, stamp.encode("utf-8") + raw),
                  what + f"; sha256 тексту без штампа `{sha256(raw)}`"))

TOOLS = (
    ("inventory.py", "перше порівняння теки з `origin/main` за вмістом (`git hash-object` проти `git ls-tree -r`)"),
    ("triage.py", "вирішує долю кожного файла пакета й архіву: порівняння з `origin/main` за вмістом, правила «версія файла "
                  "репозиторію», стани обох таблиць; пише `plan.tsv`"),
    ("stage.py", "перша проба: копіює файли плану в окреме дерево, щоб перевірити назви, розміри й сторожа"),
    ("build_manifest.py", "складає цю теку й обидві таблиці з плану `triage.py`"),
    ("package_rule_reading.py", "читає файли правилом формулювань із тесту текстів пакета, не запускаючи й не змінюючи тест; з нього — "
                                "розділ «Формулювання про дані»"),
    ("personal_scan.py", "рахує рядки з власними назвами, адресами й номерами за зразками з окремого файла; сам файл зразків не "
                         "піднято - він і є переліком того, що шукали"),
    ("decode_exports.py", "розкодовує два експорти Claude Docs із відповіді конектора"),
    ("artifact_vs_repo.py", "порівнює опубліковану сторінку «Знеособлювач КПКТ» з `packages/dental-ct/tools/dicom-anonymizer.html`"),
    ("ct_pointer_edits.py", "точні заміни в трьох документах `packages/dental-ct`, що вказують на цю теку (коміт `ct:`)"),
    ("note_update.py", "точні заміни в нотатці Проєкту `claude/ct-segmentation.md`"),
    ("run_checks.sh", "перевірки без запису: сторож, гуки коміту, правила `.gitignore`, два сканери"),
    ("cache_pass.py", "кеш сесії поза архівом: що з нього піднято і перелік того, що лишилось тільки в кеші"),
    ("assemble_more.py", "збирає файли останніх кроків (звіт, файли кешу, підготовлений перенос, нотатки) і пише факти для "
                         "`build_manifest.py`"),
    ("facts.json", "факти, з якими `build_manifest.py` склав теку востаннє: шляхи кешу сесії, архіви з sha256, описи файлів"),
    ("skill_text_edits.py", "перенос скілів, правки руками після скрипта переносу: точні заміни у двох скілах і в README "
                            "архіву чату"),
)
LIFT = f"{DEST}/lift-2026-12-10"
lift_rows = []
for name, what in TOOLS:
    target = f"{LIFT}/tools/{name}"
    extra.append((target, put(target, (tools / name).read_bytes()), "робочий файл підняття: " + what))
    lift_rows.append(f"| `tools/{name}` | {what} |")
logs = pathlib.Path(F["lift_logs"]) if F.get("lift_logs") else None
for name, what in (F.get("lift_log_files") or {}).items():
    target = f"{LIFT}/logs/{name}"
    extra.append((target, put(target, (logs / name).read_bytes()), "робочий файл підняття: " + what))
    lift_rows.append(f"| `logs/{name}` | {what} |")
more = F.get("more_files") or {}
for rel_path, what in more.items():
    if rel_path.startswith("lift-2026-12-10/") and not rel_path.startswith("lift-2026-12-10/cache/"):
        lift_rows.append(f"| `{rel_path.split('/', 1)[1]}` | {what} |")
n_cache = sum(1 for rel_path in more if rel_path.startswith("lift-2026-12-10/cache/"))
if n_cache:
    lift_rows.append(f"| `cache/` | {files(n_cache)} кешу сесії, яких не було ні в `main`, ні в архіві порятунку: під тими самими шляхами, що в "
                     "кеші; рядок на кожен - `cache-lifted.tsv` |")
lift_readme = f"""# Робочі файли підняття 10.12.2026

Знімок на 10.12.2026, `main` @ `{base}`; правду кажуть файли. Тут те, чим чат «кт» складав `docs/handoff/dental-ct/`:
програми, план, журнали перевірок, перенос скілів (підготовлений і застосований 10.12) і файли кешу сесії, яких не
взяв архів порятунку. Це
запис, а не інструменти для повторного запуску: програми читають теку пакета, теку архіву порятунку й журнал сесії, а
їх у репозиторії немає. Перевірку таблиць проти коміту робить `../verify_manifest.py` - вона читає лише git.

| Файл | Що це |
|---|---|
{chr(10).join(lift_rows)}
"""
target = f"{LIFT}/README.md"
extra.append((target, put(target, lift_readme.encode("utf-8")), "опис теки з робочими файлами підняття"))
target = f"{DEST}/verify_manifest.py"
extra.append((target, put(target, (tools / "verify_manifest.py").read_bytes()),
              "перевірка обох таблиць проти коміту; написана для звірки після пушу"))
for rel_path, what in (F.get("more_files") or {}).items():          # files of a later step: the report, the prepared move
    target = f"{DEST}/{rel_path}"
    extra.append((target, put(target, (pathlib.Path(F["more_root"]) / rel_path).read_bytes()), what))

# --- 3. the table of the rescue archive ----------------------------------------------------------------
pkg = {r[1]: r for r in rows if r[0] == "package"}


def resolved(state: str, where: str, note: str) -> tuple[str, str, str, str]:
    """state, where, sha256 in the repository, note - for one row of the plan."""
    if state == "lift":
        return "lift", where, staged_sha[where], note
    if state in ("main", "main-eol"):
        return state, where, main_sha(where), note
    if state == "dup":
        return "dup", where, staged_sha[where], note
    return state, where, "", note


MOVED = (("skills/dental-os-ct-module/", ".claude/skills/ct-module/"),
         ("skills/dental-os-stage-gate/", ".claude/skills/ct-stage-gate/"))


def after_the_move(state: str, where: str, repo: str, note: str) -> tuple[str, str]:
    """The plan compares with the base commit, where the two skills of the module lay in skills/.  A row that points at
    one of their files as at another version, or as at the file whose earlier content it is, gets the place the file
    has after the move of 10.12.2026; the note keeps the place of the plan."""
    if not F.get("skills_moved"):
        return where, note
    for old, new in MOVED:
        if where.startswith(old):
            assert not repo, ("a row with a sha256 in the repository points into a moved folder", where)
            sep = "; " if note else ""
            return new + where[len(old):], f"{note}{sep}the place after the move of the skills on 10.12.2026 (was {where})"
    return where, note


tsv = ["relpath\tbytes\tsha256\tstate\twhere\trepo_sha256\tnote"]
arc_count: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
arc_bytes: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
for source, rel, size, sha, state, where, note in rows:
    if source != "archive":
        continue
    if state == "package":
        p = pkg[where]
        tail = "; differs only in the end of the file" if "differs only" in note else ""
        st, wh, rs, _ = resolved(p[4], p[5], "")
        if st == "lift":
            st = "dup"
        note = f"the package's {where}{tail}"
        state, where, repo = st, wh, rs
    else:
        state, where, repo, note = resolved(state, where, note)
    where, note = after_the_move(state, where, repo, note)
    top = rel.split("/", 1)[0] if "/" in rel else "(два файли в корені)"
    arc_count[top][state] += 1
    arc_bytes[top][state] += int(size)
    tsv.append("\t".join([rel, size, sha, state, where, repo, note]))
target = f"{DEST}/manifest-rescue-archive.tsv"
extra.append((target, put(target, ("\n".join(tsv) + "\n").encode("utf-8")),
              "таблиця архіву порятунку, файл за файлом (розділ «Архів порятунку»)"))

# --- 4. the wording rule of the package test, read over what is lifted ------------------------------------
def read_rule() -> list[list[str]]:
    done = subprocess.run([F["venv_python"], str(tools / "package_rule_reading.py"), clone, str(out)],
                          capture_output=True, text=True, check=True)
    return [line.split("\t") for line in done.stdout.splitlines() if "\t" in line]


flagged = read_rule()

# --- 5. MANIFEST.md -----------------------------------------------------------------------------------------
STATE_UK = {"lift": "піднято", "main": "вже був", "main-eol": "вже був, інший кінець файла",
            "commit-message": "повідомлення коміту", "version": "копія документа репозиторію, не піднято"}
pkg_lines, pkg_count = [], collections.Counter()
for source, rel, size, sha, state, where, note in rows:
    if source != "package":
        continue
    pkg_count[state] += 1
    if state == "lift":
        cell = f"`{where}`"
        if staged_sha[where] != sha:
            cell += f"; кінець файла вирівняно, як це робить гук; sha256 у репозиторії `{staged_sha[where]}`"
        m = re.search(r"was once (\S+) in the history", note)
        if m:
            cell += f"; той самий вміст колись лежав у `{m.group(1)}` (історія git)"
    elif state == "main":
        cell = f"`{where}`"
    elif state == "main-eol":
        cell = f"`{where}`; sha256 у репозиторії `{main_sha(where)}`"
    elif state == "commit-message":
        cell = f"`git log -1 --format=%B {where}`"
    elif state == "version":
        cell = ("`packages/dental-ct/README.md` — розділ «Стан» станом на 26.11: слово в слово лежить у комітах `c2643df` і `8cd8ea9`; "
                "у `main` той самий, крім рядка заголовка")
    else:
        raise SystemExit(f"package row in a state the table does not know: {rel} {state}")
    pkg_lines.append(f"| `{rel}` | `{sha}` | {STATE_UK[state]} | {cell} |")

ARC_ORDER = ["handover-package-2026-12-04", "held-back-from-repository", "plan-tables-build-with-every-input", "chat-table-notes",
             "rebuilt-files", "recovered-on-2026-12-04", "working-notes", "history-digest", "history-turns", "history-pages",
             "(два файли в корені)"]
ARC_WHAT = {
    "handover-package-2026-12-04": "пакет від 04.12 цілком — ті самі 251 файл, що в таблиці «Файли пакета»",
    "held-back-from-repository": "12 дослівних текстів і 2 файли збірки таблиць, яких до 10.12 не було в репозиторії, і пояснення до них",
    "plan-tables-build-with-every-input": "дерево збірки таблиць фаз 1–4 з усіма входами",
    "chat-table-notes": "таблиця всього, що було в чаті, по ходах — докладніша за `chat-table.md`",
    "rebuilt-files": "файли робочих тек чату, зібрані з історії: скрипти етапів, списки мутантів, завдання рецензентам, чернетки",
    "recovered-on-2026-12-04": "те, що 04.12 відновлено з журналу сесії 26.11: команди посадки, записані файли",
    "working-notes": "робочі нотатки, скрипти й журнали порятунку 09–10.12",
    "history-digest": "витяги з історії: відповіді асистента, завдання агентам, записані файли, команди",
    "history-turns": "кожен хід чату окремим файлом",
    "history-pages": "ті самі ходи сторінками інструмента історії",
    "(два файли в корені)": "`README.md` і `EXCLUDED.txt` архіву",
}
GROUPS = [("піднято звідси", ("lift",)), ("лежить у репозиторії", ("main", "main-eol", "dup")),
          ("є в git інакше", ("commit-message", "git-history")), ("інша версія, не піднято", ("version", "draft")),
          ("сира історія, не піднято", ("history",)), ("не бере `.gitignore`", ("ignored",)), ("порожні", ("empty",))]
arc_lines, arc_total = [], collections.Counter()
for top in ARC_ORDER:
    c = arc_count.pop(top)
    cells = []
    for title, states in GROUPS:
        n = sum(c[s] for s in states)
        arc_total[title] += n
        cells.append(str(n) if n else "—")
    arc_total["файлів"] += sum(c.values())
    arc_lines.append(f"| `{top}/` | {ARC_WHAT[top]} | {sum(c.values())} | " + " | ".join(cells) + " |"
                     if not top.startswith("(") else
                     f"| {top} | {ARC_WHAT[top]} | {sum(c.values())} | " + " | ".join(cells) + " |")
assert not arc_count, arc_count
arc_lines.append(f"| **Разом** | | **{arc_total['файлів']}** | " + " | ".join(f"**{arc_total[t]}**" for t, _ in GROUPS) + " |")
hist_bytes = sum(arc_bytes[t]["history"] for t in arc_bytes)
n_lift_arc = arc_total["піднято звідси"]
n_lift_pkg = pkg_count["lift"]

pkg_total = sum(pkg_count.values())
ignored_rows = [r for r in rows if r[4] == "ignored"]
assert all(r[0] == "archive" for r in ignored_rows)
ignored_text = ", ".join(f"`{r[1]}`" for r in ignored_rows)
extra_lines = [f"| `{p}` | `{s}` | {w} |" for p, s, w in extra]
def flag_table() -> tuple[int, int, str]:
    return len(flagged), sum(int(n) for n, _ in flagged), "\n".join(f"| `{DEST}/{p}` | {n} |" for n, p in flagged)
changed = "\n".join(f"- {c}" for c in changed_while_lifting)

cache_bullet = (F["cache_bullet"] + "\n") if F.get("cache_bullet") else (
    "- **Робочі теки кешу сесії** - проміжні відновлення й пробні клони. Усе потрібне з них лежить тут або в "
    "`packages/dental-ct/docs/history/`.\n")
consolidated = f"## Зведеному кроку\n\n{F['consolidated']}\n\n" if F.get("consolidated") else ""
skills_moved = bool(F.get("skills_moved"))
if skills_moved:
    SKILLS_NOW = ("Чинні скіли модуля — `.claude/skills/ct-module` і `.claude/skills/ct-stage-gate` (перенесено 10.12 зі `skills/dental-os-ct-module` "
                  "і `skills/dental-os-stage-gate`); спільні — `skills/dental-os-independent-review` і `skills/dental-os-handover`.")
    START_SKILLS = "скіли ct-module і ct-stage-gate (`.claude/skills/` у репозиторії: сесія з підключеним репозиторієм бачить їх сама)"
else:
    SKILLS_NOW = ("Чинні скіли модуля — `skills/dental-os-ct-module` і `skills/dental-os-stage-gate`; спільні — "
                  "`skills/dental-os-independent-review` і `skills/dental-os-handover`. У `.claude/skills/ct-module` і "
                  "`.claude/skills/ct-stage-gate` їх 10.12 не перенесено: перенос ламає `tests/test_ct_skills.py`, а `tests/` у цьому "
                  "кроці не змінюються. Підготовлений і випробуваний перенос - `lift-2026-12-10/prepared/`.")
    START_SKILLS = "скіли dental-os-ct-module і dental-os-stage-gate (`skills/` у репозиторії)"

outside_lines = [f"| `{o['name']}` | {o['bytes']} | `{o['sha256']}` | {o['what']} |" for o in F["outside"]]


def manifest_text() -> str:
    flag_files, flag_total, flag_rows = flag_table()
    return f"""# Пакет перенесення чату розробки КПКТ — маніфест

Тут лежить те, що чат розробки модуля `packages/dental-ct` (чат «кт») зробив і чого не було в `main`: пакет перенесення від 04.12.2026, розгорнутий із zip у текстові файли; файли архіву порятунку від 10.12.2026, яких репозиторій не мав; два документи Claude Docs; звіт від 10.12.2026. Кожен файл обох zip має рядок в одній із двох таблиць: куди його піднято, де він уже лежав або чому його не піднято.

## Звідки

| | |
|---|---|
| Чат | «кт», чат розробки модуля КПКТ; сесія `{F["session"]}` |
| Пакет | `{F["package_zip"]["name"]}`: {F["package_zip"]["bytes"]} байтів, sha256 `{F["package_zip"]["sha256"]}`, {files(pkg_total)}. Зібрано 04.12.2026 за запитом на вісім блоків (дослівно — `packages/dental-ct/docs/history/user-answers/request-2026-12-04.md`). `main` тоді — `{F["main_at_package"]}`, останній коміт модуля — `c2643df` |
| Архів порятунку | `{F["rescue_zip"]["name"]}`: {F["rescue_zip"]["bytes"]} байтів, sha256 `{F["rescue_zip"]["sha256"]}`, {files(arc_total["файлів"])}. Зібрано 10.12.2026 за запитом від 09.12 (`packages/dental-ct/docs/history/user-answers/request-2026-12-09.md`); `main` тоді — `{F["main_at_rescue"]}` |
| Піднято | 10.12.2026 за запитом, текст якого лежить у `docs/handoff/dental-tmj-mri/request-2026-12-10.md` (той самий запит отримав кожен чат). Вміст порівняно з `main` @ `{base}` |

## Спершу прочитайте

Блоки пакета збережено як є, тому частина їхніх слів застаріла. Стан модуля каже розділ «Стан» у `packages/dental-ct/README.md`, хронологію чату — `packages/dental-ct/docs/history/README.md`.

1. **Блоки лежать у двох місцях.** Блоки 02, 05, 07, 08, скрипти й завдання пакета з 09.12 лежать у `packages/dental-ct/docs/history/handover-2026-12-04/`. Тут — блоки 00, 01, 04, 06, вісім скілів і решта матеріалів. Де який файл — таблиця «Файли пакета».
2. **Правило даних клініки — не в цій теці.** Чинне правило: кореневий `CLAUDE.md`, пп. 4 і 7, і `packages/dental-ct/docs/data-protocol.md` — том клініки лишається в клініці, под отримує лише відкриті набори. У {in_files(flag_files)} цієї теки є {phrasings(flag_total)}, яких тест текстів пакета (`packages/dental-ct/tests/test_data_transfer_texts.py`) не пропустив би всередині `packages/dental-ct`. Це описи знахідок аудиту й того, що прибрано, цитати плану від 28.10, відповіді й завдання дослівно, а також тестові дані самого правила — списки мутантів і журнал порушень. Жоден із цих файлів не є інструкцією. Тест читає лише теку пакета, і його не змінено; саме через нього блоків 00, 01, 04, 06 і ще десяти файлів до 10.12 не було в репозиторії. Справді застарів щодо даних один документ — план від 28.10 (`claude-docs/plan-claude-docs-rev67-2026-12-10.md`): його розділ «Протокол даних клініки» замінили рішення Q5 а й OQ10 а, попередження стоїть у першому рядку файла. Перелік файлів — розділ «Формулювання про дані».
3. **Помилка пакета.** Блоки 00 і 01 кажуть, що чат почався 17.11 і що раніша історія недоступна. Насправді чат почався 30.10, і історія читається цілком: 09–10.12 її зведено в `packages/dental-ct/docs/history/chat-table.md`.
4. **Скіли.** `03-skily/` — вісім скілів у вигляді від 04.12: це запис, а не живі скіли. 09–10.12 їх зведено у два скіли модуля й у доповнення до двох спільних; ті тричі читав агент без контексту чату (`packages/dental-ct/docs/history/session-2026-12-09/skill-check-2026-12-10.md`). {SKILLS_NOW} Скрипти в `03-skily/*/scripts/` — попередники скриптів цих скілів: їх не запускають.
5. **Стартове повідомлення.** `08-startove-povidomlennia.md` велить прикласти zip і називає вісім старих скілів. Чинний текст — у кінці цього файла.
6. **Стан.** Хеші, числа тестів і стан нотаток у блоках — на 04.12. Код модуля з того часу не змінювався: додано документи, докази, скрипти збірки таблиць фаз 1–4 і скіли.

## Файли пакета

Стан:
- **піднято** — файл лежить у цій теці; sha256 той самий, якщо рядок не каже іншого;
- **вже був** — у `main` уже лежав файл із тим самим вмістом (порівняно `git hash-object` із `git ls-tree -r origin/main`); копію не піднято;
- **вже був, інший кінець файла** — те саме, але файл репозиторію закінчується одним переводом рядка: його додав гук `end-of-file-fixer`, коли файл клали 09.12;
- **повідомлення коміту** — текст дорівнює повідомленню названого коміту `main`; файлом його не піднято;
- **копія документа репозиторію, не піднято** — правило 7 запиту: документи живуть у пакеті репозиторію.

| Файл пакета | sha256 у пакеті | Стан | Де в репозиторії |
|---|---|---|---|
{chr(10).join(pkg_lines)}

Разом {files(pkg_total)}: піднято {pkg_count["lift"]}, вже було {pkg_count["main"]}, вже було з іншим кінцем файла {pkg_count["main-eol"]}, повідомлень комітів {pkg_count["commit-message"]}, копій документів репозиторію {pkg_count["version"]}.

Перевірити обидві таблиці проти коміту — з кореня клону:

```bash
git fetch origin main && python3 {DEST}/verify_manifest.py . origin/main
```

## Архів порятунку

Архів від 10.12 тримав те, що було в історії чату й у кеші його сесії. Головне з нього 09–10.12 лягло в `packages/dental-ct/docs/history/` і `packages/dental-ct/docs/ct-analysis/build/`. Решту розібрано тепер: {files(n_lift_arc)} піднято в `rescue-2026-12-10/` під тими самими шляхами, що в архіві. Рядок на кожен файл архіву — `manifest-rescue-archive.tsv`: шлях в архіві, розмір, sha256, стан, де в репозиторії, sha256 там, примітка.

| Тека архіву | Що це | Файлів | Піднято звідси | Лежить у репозиторії | Є в git інакше | Інша версія, не піднято | Сира історія, не піднято | Не бере `.gitignore` | Порожні |
|---|---|---|---|---|---|---|---|---|---|
{chr(10).join(arc_lines)}

Стани в `manifest-rescue-archive.tsv`:
- `lift` — піднято в `rescue-2026-12-10/`;
- `main`, `main-eol` — той самий вміст уже лежав у `main` (другий — з іншим кінцем файла чи пробілами в кінцях рядків);
- `dup` — той самий вміст, що у файлі, піднятому цим кроком під іншим шляхом (з пакета чи з іншої теки архіву);
- `commit-message` — текст є повідомленням названого коміту `main`;
- `git-history` — той самий вміст лежить в історії `main`, але не в нинішньому дереві (примітка називає blob);
- `version` — інша версія файла, який тримає репозиторій: проміжний стан коду, тесту, скрипта чи документа. Знайдено за шляхом, куди його писав чат, за єдиною такою назвою серед скриптів і схем цього чату або за спільними рядками (частка — у примітці; поріг 0,6). Не піднято за правилом 7 запиту: код і документи живуть у пакеті, проміжні версії — в історії чату;
- `draft` — чернетка файла, піднятого цим кроком (та сама назва, понад 0,6 спільних рядків);
- `history` — сира історія чату (нижче, «Що лишилось поза git»);
- `ignored` — не піднято: шлях, під яким файл мав би лягти, не бере `.gitignore` репозиторію (примітка називає правило); правила не обходили;
- `empty` — порожній файл (хід без тексту).

## Поза пакетом і архівом

Цього не було ні в пакеті, ні в архіві; зроблено тим самим чатом і піднято 10.12.2026.

| Файл | sha256 | Що це |
|---|---|---|
{chr(10).join(extra_lines)}

Опублікований артефакт «Знеособлювач КПКТ» (`https://claude.ai/artifact/19bXfGy9mLZ4kyE6CSZEWx`) — це код: він живе в `packages/dental-ct/tools/dicom-anonymizer.html`, і копії тут немає. 10.12.2026 сторінка артефакта збігалася з файлом `main` знак у знак (28 984 знаки).

## Формулювання про дані

Файли цієї теки з формулюваннями, яких правило формулювань пакета не пропустило б у `packages/dental-ct` (п. 2 розділу «Спершу прочитайте»). Число — скільки таких формулювань у файлі; рахував `lift-2026-12-10/tools/package_rule_reading.py`.

| Файл | Формулювань |
|---|---|
{flag_rows}

## Що лишилось поза git

- **Сира історія чату.** {files(arc_total["сира історія, не піднято"])} архіву, {hist_bytes // 1024 // 1024} МБ: ходи чату у трьох виглядах (`history-turns/`, `history-pages/`, більша частина `history-digest/`). Не піднято: це сам чат із кожним викликом інструмента й кожним виводом, а не його результат; сканер бачить у такому тексті лише вигляд рядків, не зміст (кореневий `CLAUDE.md`, п. 4); два файли більші за 1 МБ. Зміст зведено в `packages/dental-ct/docs/history/chat-table.md` і `user-messages.md`, відповіді асистента користувачу за всі ходи — `rescue-2026-12-10/history-digest/replies.md`. Лежить у самому чаті й в архіві `{F["rescue_zip"]["name"]}` (вкладення чату). sha256 кожного файла — у `manifest-rescue-archive.tsv`.
- **13 файлів, яких немає і в архіві.** Ходи 60, 67, 69 і 74 у трьох виглядах і відновлений із них давній `tests/test_anonymize.py`: у них є рядки, схожі на номер картки з часом скану, а в ході 60 — на номер телефону. Перелік — `rescue-2026-12-10/EXCLUDED.txt`. Лишаються тільки в самому чаті.
- **Інші версії файлів репозиторію** — {files(arc_total["інша версія, не піднято"])} архіву і один файл пакета (стани `version` і `draft`). Лежать в архіві; чинні версії — у репозиторії за шляхом із таблиці.
- **Не бере `.gitignore`** — {files(len(ignored_rows))} архіву: {ignored_text}. Правило `runs/` тримає поза git прогони тренувань; теку з такою назвою мав і робочий каталог аудиту. Правила не змінено й не обійдено, тож ці файли лежать лише в архіві.
- **Архіви** — сім файлів, вкладення чату; git архівів не бере (`docs/architecture.md`, Data and weights):

| Файл | Байтів | sha256 | Що це |
|---|---|---|---|
{chr(10).join(outside_lines)}

{cache_bullet}- **Журнал сесії.** У ньому можуть бути особисті дані; лежить у кеші сесії.

Змінено під час підйому:
{changed}
- у {in_files(n_eol)} з піднятих кінець файла вирівняно до одного переводу рядка — так само, як це зробив би гук `end-of-file-fixer` під час коміту. Для файлів пакета sha256 після цього названо в їхньому рядку, для файлів архіву — у стовпці `repo_sha256`.

## Розбіжності з `main`

- Знімок розділу «Стан» із пакета (`05-materialy/records/README-dental-ct-section-Stan-2026-11-26.md`) слово в слово лежить у README комітів `c2643df` і `8cd8ea9`; у `main` розділ той самий, крім рядка заголовка. Розбіжності немає.
- Копій коду пакета репозиторію в пакеті перенесення немає. Усі {files(pkg_count["main"] + pkg_count["main-eol"])} пакета, що вже лежали в репозиторії (докази, записи гейтів, скрипти, чотири блоки), збігаються з `main` за вмістом.
- Документ Claude Docs «Сегментація й аналіз КПКТ — план розробки» досі тримає розділ «Протокол даних клініки» в редакції від 28.10. У репозиторії цей протокол замінено (`packages/dental-ct/docs/data-protocol.md`); сам документ цей чат не змінював.

{consolidated}## Чинне стартове повідомлення

```text
Продовжуємо модуль dental-ct (КПКТ).

Що зроблено:
- Аудит від 17.11.2026 закрито: етапи 1–6 на main — 460fc74 (етап 1), c2643df / 4d76870 / 8cd8ea9 (етапи 2–6).
- Записи гейтів і докази — packages/dental-ct/docs/reviews/.
- 09–10.12.2026: архів чату розробки, скрипти збірки таблиць фаз 1–4, скіли й пакет перенесення — у репозиторії
  (packages/dental-ct/docs/history/README.md, docs/handoff/dental-ct/MANIFEST.md).
- Модель не навчена, под не запускали, знімків клініки не торкались.

Що відкрито:
- Мої рішення Л-1…Л-8 (нотатка Проєкту claude/audit-dental-ct-2026-11-17-part3.md, розділ 9). Л-2 зроблено за (а),
  Л-6 — обережно (канали не показуються), Л-3 відкрите.
- Питання з розділів «Відкрите після етапу» записів гейтів.
- P1-09: S-INT і фаза 4 — продуктовий под не запускати. P2-02: передбачення шарами на nnU-Net.
- Запис про дозвіл ToothFairy3 у docs/licences.md. Сім службових гілок аудиту.
- План ризиків: валідатор фази 3 дає три помилки (H35, R-REV-04, BT-78).

Як працюємо: за інструкціями Проєкту й кореневим CLAUDE.md; процедури — {START_SKILLS};
незалежний огляд — скіл dental-os-independent-review.

Перший крок:
- Підключи soloveeej/dental_os і роби перші дії за скілом модуля.
- Коротко скажи, що бачиш, і дай мені Л-1…Л-8 з варіантами й рекомендацією, щоб я відповів.
- До моєї відповіді коду не змінюй.
```
"""
n_eol = 0
for source, rel, size, sha, state, where, note in rows:
    if state == "lift" and "end of the file fixed" in note:
        n_eol += 1
target = stage / DEST / "MANIFEST.md"
target.write_bytes(eol_fix(manifest_text().encode("utf-8")))
for _ in range(3):                                   # MANIFEST.md is itself a text of the folder: read until nothing changes
    again = read_rule()
    if again == flagged:
        break
    flagged = again
    target.write_bytes(eol_fix(manifest_text().encode("utf-8")))
else:
    raise SystemExit("the reading of the wording rule does not settle")
flag_files, flag_total, _ = flag_table()

n = sum(1 for p in out.rglob("*") if p.is_file())
print(f"base {base}; staged {n} files under {DEST}: package {n_lift_pkg}, archive {n_lift_arc}, others {len(extra) + 1}")
print(f"wording rule of the package test: {flag_files} files, {flag_total} phrasings")
print("package:", dict(pkg_count))
print("archive:", {t: arc_total[t] for t, _ in GROUPS})
