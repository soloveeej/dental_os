#!/usr/bin/env python3
"""Put together the files of the last step of the lift (the report, the cache pass, the prepared move, the notes) and
write the facts the build needs for them.  usage: assemble_more.py <lift folder> <more folder (new)> <stage name> [report]
"""
import json, pathlib, shutil, sys

L, more, stage = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
report = pathlib.Path(sys.argv[4]) if len(sys.argv) > 4 else None
assert not more.exists(), "the more folder exists"
cp = L / "cachepass3"
files = {}


def put(src: pathlib.Path, rel: str, what: str) -> None:
    dst = more / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    files[rel] = what


if report:
    put(report, "report-2026-12-10.md", "звіт про це підняття в порядку запиту, з готовими рядками для спільних файлів")
put(cp / "cache-files-2026-12-10.sha256.txt", "cache-files-2026-12-10.sha256.txt",
    "перелік файлів кешу сесії, яких немає в git: sha256, розмір, шлях; клони й пробні дерева названо групами")
put(cp / "cache-lifted.tsv", "lift-2026-12-10/cache-lifted.tsv",
    "короткий перелік файлів кешу поза архівом порятунку і що з кожним: піднято, вже в git, повідомлення коміту, інша версія")
for p in sorted(q for q in (cp / "cache").rglob("*") if q.is_file()):
    rel = str(p.relative_to(cp / "cache"))
    put(p, f"lift-2026-12-10/cache/{rel}", f"файл кешу сесії поза архівом порятунку (`<scratch>/{rel}`)")
for name, what in (
    ("README.md", "підготовлений і не застосований перенос двох скілів модуля в `.claude/skills/`: що він робить і що лишається зробити руками"),
    ("prepared-skill-move.sh", "скрипт підготовленого переносу: два `git mv`, заміна назв і шляхів, зміна тесту; нічого не комітить"),
    ("tests-test_ct_skills.py.diff", "зміна `tests/test_ct_skills.py`, яку застосовує скрипт переносу"),
    ("trial-log.txt", "проба скрипта переносу на окремому дереві `main` @ `60091c1`: тести скілів, перевірка назв, ті самі тести без зміни тесту"),
):
    put(L / "prepared2" / name, f"lift-2026-12-10/prepared/{name}", what)
put(L.parent / "rescue" / "PROGRESS.md", "lift-2026-12-10/PROGRESS.md",
    "робочі нотатки чату за 09-10.12 цілком, разом із цим підняттям; `rescue-2026-12-10/working-notes/PROGRESS.md` - їхній стан на час архіву")

facts_path = L / "build/facts.json"
F = json.loads(facts_path.read_text(encoding="utf-8"))
F["stage"] = str(L / stage)
F["ref"] = "5c0210b"
F["more_root"] = str(more)
F["more_files"] = files
F["lift_logs"] = str(L / "logs")
F["lift_log_files"] = {
    "plan.tsv": "план `triage.py`: рядок на кожен файл пакета й архіву - джерело обох таблиць",
    "checks-commits-1-2.txt": "перевірки без запису перед першими двома комітами: сторож, гуки, `.gitignore`, два сканери",
    "ct-static-rules.txt": "чотири файли тестів пакета, що читають документи, на дереві з обома комітами (підсумкового рядка pytest у журналі немає: 358 passed, 2 skipped - за рядками поступу)",
    "root-tests-with-handoff.txt": "тести репозиторію, перший прогін: `main` @ `8766beb` і тека (374 файли)",
    "root-tests-final.txt": "тести репозиторію на дереві перших двох комітів: `main` @ `5c0210b`, тека (378 файлів) і три документи пакета",
    "push-and-verify-1.txt": "ребейз, пуш перших двох комітів і звірка таблиць з `origin/main`",
    "checks-commit-3.txt": "перевірки без запису перед третім комітом (43 файли): сторож, гуки, `.gitignore`, два сканери",
    "root-tests-report-commit.txt": "тести репозиторію на дереві третього коміту: `main` @ `60091c1` і 43 файли",
    "push-and-verify-3.txt": "звірка таблиць із третім комітом, ребейз на `887ad3b`, пуш і звірка з `origin/main` @ `62eecb6`",
    "root-tests-after-push.txt": "тести репозиторію на запушеному дереві `62eecb6`",
}
n_lifted = sum(1 for k in files if k.startswith("lift-2026-12-10/cache/"))
listed = sum(1 for line in (cp / "cache-files-2026-12-10.sha256.txt").read_text(encoding="utf-8").splitlines() if not line.startswith("#"))
groups = [line for line in (cp / "cache-files-2026-12-10.sha256.txt").read_text(encoding="utf-8").splitlines() if line.startswith("#   ")]
group_files = sum(int(line.split("/  ")[1].split(" files")[0]) for line in groups)
F["cache_bullet"] = (
    f"- **Кеш сесії.** Із файлів кешу, яких не взяв архів порятунку, піднято {n_lifted} (`lift-2026-12-10/cache/`; що з кожним "
    f"файлом короткого переліку - `lift-2026-12-10/cache-lifted.tsv`). Решту, чого немає в git, - {listed} файлів - названо з sha256 у "
    f"`cache-files-2026-12-10.sha256.txt`: ранні чернетки скілів, копії нотаток Проєкту, чотири сирі читання історії, оригінал "
    f"скрипта з назвою міста, попередній стан робочих нотаток. Клони репозиторію, пробні дерева, згенеровані виходи фантома й "
    f"розгорнуті архіви ({len(groups)} тек, {group_files} файлів) названо там групами: нового в них немає. Кеш зникає разом із сесією.")
F["consolidated"] = ("Готові рядки для спільних файлів - `claude/index.md`, кореневі `CLAUDE.md` і `README.md`, `docs/architecture.md`, "
                     "`tests/test_ct_skills.py` - у `report-2026-12-10.md` цієї теки, розділ 5. Підготовлений і випробуваний перенос двох "
                     "скілів модуля в `.claude/skills/` - `lift-2026-12-10/prepared/` (спершу його `README.md`).")
facts_path.write_text(json.dumps(F, ensure_ascii=False, indent=1), encoding="utf-8")
print("more files:", len(files), "| cache lifted:", n_lifted, "| cache listed:", listed, "| groups:", len(groups), group_files)
