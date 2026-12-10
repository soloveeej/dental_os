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
    ("README.md", "перенос двох скілів модуля в `.claude/skills/`, підготовлений і застосований 10.12 на слово користувача: що "
                  "зробив скрипт, що зроблено руками, що лишилось зведеному кроку"),
    ("prepared-skill-move.sh", "скрипт переносу, як його запущено: два `git mv`, заміна назв і шляхів, зміна тесту; нічого не "
                               "комітить"),
    ("tests-test_ct_skills.py.diff", "зміна `tests/test_ct_skills.py`, яку застосував скрипт переносу"),
    ("trial-log.txt", "проба скрипта переносу на окремому дереві `main` @ `60091c1`: тести скілів, перевірка назв, ті самі тести "
                      "без зміни тесту"),
    ("trial-log-main-cbb7b66.txt", "проба скрипта переносу ще раз, на окремому дереві `main` @ `cbb7b66`, після переносу скілів "
                                   "чату «фото»"),
):
    put(L / "prepared3" / name, f"lift-2026-12-10/prepared/{name}", what)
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
    "checks-commit-4.txt": "перевірки без запису перед четвертим комітом (11 файлів): сторож, гуки, `.gitignore`, два сканери",
    "root-tests-commit-4.txt": "тести репозиторію на дереві четвертого коміту: `main` @ `62eecb6` і 11 файлів",
    "push-and-verify-4.txt": "звірка таблиць із четвертим комітом, ребейз на `3148418`, пуш і звірка з `origin/main` @ `d577b9a`",
    "root-tests-after-push-4.txt": "тести репозиторію на запушеному дереві `d577b9a`",
    "skills-move-checks.txt": "перенос скілів: лінт двох скілів, розбір їхніх скриптів, тести скілів і сторожа на дереві з "
                              "переносом (`main` @ `a54757c` і 28 файлів)",
    "skills-move-tests.txt": "перенос скілів: `state.sh`, тести документів пакета й тести репозиторію скриптами гейту з нового "
                             "місця, на тому самому дереві",
    "skills-move-static-1.log": "журнал `files.sh` того прогону: чотири файли тестів пакета, що читають документи",
    "skills-move-root-1.log": "журнал `root_tests.sh` того прогону: тести репозиторію",
    "checks-commit-skills.txt": "перевірки без запису на файлах двох комітів переносу (`2c5c925`, `8be2def`) після ребейзу на "
                                "`a2b7dea`: сторож, гуки, `.gitignore`, старі назви в живих файлах, тести скілів, лінт",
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
F["skills_moved"] = True
for o in F["outside"]:
    if o["name"] == "dental-os-ct-module.skill":
        o["what"] = ("файл скіла під старою назвою, зібраний 10.12 з `main` @ `bc268aa` скриптом "
                     "`skills/dental-os-handover/scripts/pack_skill.py`; після переносу скілів застарів")
    elif o["name"] == "dental-os-stage-gate.skill":
        o["what"] = "те саме: стара назва, після переносу скілів застарів"
    elif o["name"] == "dental-os-independent-review.skill":
        o["what"] = ("спільний скіл, зібраний 10.12 з `main` @ `bc268aa` тим самим скриптом; рядки про dental-ct у ньому називають "
                     "два скіли модуля за старими назвами")
    elif o["name"] == "dental-os-handover.skill":
        o["what"] = "спільний скіл, зібраний 10.12 з `main` @ `bc268aa` тим самим скриптом"
F["consolidated"] = ("Готові рядки для спільних файлів - `claude/index.md`, кореневий `CLAUDE.md`, `docs/architecture.md`, речення для "
                     "кореневого `README.md` - у `report-2026-12-10.md` цієї теки, розділ 5. Два скіли модуля перенесено в "
                     "`.claude/skills/` 10.12 на слово користувача, разом зі зміною `tests/test_ct_skills.py` і двох рядків кореневого "
                     "`README.md`; запис переносу й те, що після нього лишилось зведеному кроку, - `lift-2026-12-10/prepared/` "
                     "(спершу його `README.md`).")
facts_path.write_text(json.dumps(F, ensure_ascii=False, indent=1), encoding="utf-8")
print("more files:", len(files), "| cache lifted:", n_lifted, "| cache listed:", listed, "| groups:", len(groups), group_files)
