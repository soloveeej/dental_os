#!/usr/bin/env python3
"""Write docs/handoff/dental-photo/MANIFEST.md from the unpacked handoff package and the clone.

    python3 make_manifest.py PACKAGE_DIR REPO MAIN

PACKAGE_DIR - the folder of the package of 04.12 as unpacked from its zip (60 files, Cyrillic names);
REPO        - a clone with the lifted files in place and staged (`git add`);
MAIN        - the short id of the commit of main the content was compared with (it goes into the text).

Every file of the package gets a row: its sha256 and one of five states. "Lifted" is checked against the file in
the clone; "already there" is found by content - the blob of the file among the blobs of the index. The text around
the tables is `manifest_template.md` beside this script; the files that stay outside git are `outside.tsv`.
The script stops on a file of the package it cannot place. It changes MANIFEST.md only.
"""
import hashlib
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
DEST = "docs/handoff/dental-photo"
BLOCKS = {                                             # a block of the package -> its Latin name in DEST
    "00-ЗМІСТ.md": "00-zmist.md",
    "01-ПАСПОРТ.md": "01-pasport.md",
    "02-ІНСТРУКЦІЇ-ПРОЄКТУ.md": "02-instruktsii-proiektu.md",
    "04-БАЗА-ЗНАНЬ.md": "04-baza-znan.md",
    "05-ГОТОВІ-МАТЕРІАЛИ/README.md": "05-gotovi-materialy/README.md",
    "06-УРОКИ.md": "06-uroky.md",
    "07-ВІДКРИТІ-ПИТАННЯ.md": "07-vidkryti-pytannia.md",
    "08-СТАРТОВЕ-ПОВІДОМЛЕННЯ.md": "08-startove-povidomlennia.md",
}
SKILLS_FROM, SKILLS_TO = "03-СКІЛИ/", "03-skily/"
READY = "05-ГОТОВІ-МАТЕРІАЛИ/"
CENSUS = "packages/dental-photo/tools/archive_census/"
SPECIAL = {                                            # not lifted and not found by content: state, place, note
    READY + "специфікація-модуля-фото-rev147.md":
        ("під штампом", "packages/dental-photo/docs/spec/photo-spec-rev147.md", ""),
    READY + "документи-пакета-з-репозиторію/README-пакета.md":
        ("в історії", "packages/dental-photo/README.md", " на коміті `799975a`"),
    READY + "скрипти-перепису-архіву/q4_faces.py": ("відрізняється", CENSUS + "q4_faces.py", " — чинний файл"),
    READY + "скрипти-перепису-архіву/q4_views.py": ("відрізняється", CENSUS + "q4_views.py", " — чинний файл"),
    READY + "скрипти-перепису-архіву/test_q4_faces.py":
        ("відрізняється", CENSUS + "tests/test_q4_faces.py", " — чинний файл"),
    READY + "скрипти-перепису-архіву/test_q4_views.py":
        ("відрізняється", CENSUS + "tests/test_q4_views.py", " — чинний файл"),
}
EXTRA = [                                              # lifted on 10.12 beyond the package: path, what it is
    (f"{DEST}/03-skily/README.md",
     "написано 10.12: чому десять скілів пакета лежать тут записом і де чинні"),
    (f"{DEST}/extra/report-skillset-2026-12-10.md",
     "звіт чату від 10.12 (близько 02:00 за Києвом) на запит про скілсет і порятунок кешу сесії, дослівно під рядком-заголовком; "
     "до цього був лише в чаті"),
    (f"{DEST}/extra/rescue-log-2026-12-09.md",
     "робочий журнал порятунку кешу 09–10.12, дослівно (англійською, писався для себе): що знайдено в кеші, що прочитано, "
     "у якому порядку зроблено. Стану не описує"),
    (f"{DEST}/extra/make_index2.py",
     "одноразовий скрипт чату: 10.12 вніс рядки чату «фото» в нотатку `claude/index.md`. Уже застосований; повторно не запускати"),
    (f"{DEST}/cache-outside-git-2026-12-10.tsv",
     "перелік файлів кешу сесії, вмісту яких немає в репозиторії: місце, шлях, байти, sha256, причина"),
    (f"{DEST}/verify_manifest.py", "перевірка цього маніфесту проти коміту; написана 10.12 для звірки після пушу"),
    (f"{DEST}/report-2026-12-10.md",
     "звіт про це підняття в порядку, який задає запит, з готовими рядками для спільних файлів (додано другим комітом `root:`)"),
    (f"{DEST}/lift-2026-12-10/README.md", "робочі файли цього підняття: що є що"),
    (f"{DEST}/lift-2026-12-10/logs/checks.txt", "команди перевірок цього підняття і їхній вивід (додано другим комітом `root:`)"),
    (f"{DEST}/lift-2026-12-10/tools/make_manifest.py", "програма, що склала цей файл"),
    (f"{DEST}/lift-2026-12-10/tools/manifest_template.md", "текст цього файла без таблиць"),
    (f"{DEST}/lift-2026-12-10/tools/outside.tsv", "рядки таблиці «Що лишилося поза git»"),
    (f"{DEST}/lift-2026-12-10/tools/make_cache_list.py", "програма, що склала `cache-outside-git-2026-12-10.tsv`"),
    (f"{DEST}/lift-2026-12-10/tools/move_photo_skills.sh",
     "перенесення трьох скілів модуля в `.claude/skills/photo-*`: перевірене на пробних копіях і застосоване 10.12 (коміт `918b82f`)"),
]
FIRST_RUN = ("packages/dental-photo/docs/evidence/archive-census-2026-11/q4_views.first-run.out.txt",
             "вихід першого прогону `q4_views.py` на теках фото (31.10), до порога `face_red_max`: лише кількості й гістограми; "
             "до цього — на комп'ютері клініки й у кеші сесії (той самий коміт `photo:`)")
RUNS = "packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10"
RUNS_NOTE = ("журнали чотирьох прогонів скрипта `breaks_clean_run.sh` 09–10.12 і їхній опис; три перші до цього лежали лише в кеші "
             "сесії, четвертий зроблено після перенесення скілів")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    package, repo, main_id = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout
    index = {}                                         # blob -> paths in the index
    for line in git("ls-files", "-s").splitlines():
        meta, path = line.split("\t", 1)
        index.setdefault(meta.split()[1], []).append(path)
    rows, counts = [], {}
    for f in sorted(p for p in package.rglob("*") if p.is_file()):
        rel = f.relative_to(package).as_posix()
        data = f.read_bytes()
        digest = sha256(data)
        target = BLOCKS.get(rel) or (SKILLS_TO + rel[len(SKILLS_FROM):] if rel.startswith(SKILLS_FROM) else None)
        if target:
            lifted = repo / DEST / target
            assert lifted.is_file() and sha256(lifted.read_bytes()) == digest, f"not lifted as it was: {rel}"
            state, place, note = "піднято", f"{DEST}/{target}", ""
        elif rel in SPECIAL:
            state, place, note = SPECIAL[rel]
            there = repo / place
            assert there.is_file() and sha256(there.read_bytes()) != digest, f"no longer differs: {rel}"
        else:
            blob = subprocess.run(["git", "hash-object", str(f)], capture_output=True, text=True, check=True).stdout.strip()
            paths = sorted(p for p in index.get(blob, []) if not p.startswith(DEST + "/"))
            assert paths, f"a file of the package that is neither lifted nor in the repository: {rel}"
            state, place, note = "вже був", paths[0], ""
        counts[state] = counts.get(state, 0) + 1
        rows.append(f"| `{rel}` | `{digest}` | {state} | `{place}`{note} |")
    order = ["піднято", "вже був", "під штампом", "в історії", "відрізняється"]
    words = {"піднято": "піднято", "вже був": "уже було", "під штампом": "під штампом", "в історії": "в історії",
             "відрізняється": "відрізняються"}
    totals = f"Разом {len(rows)}: " + ", ".join(f"{words[s]} {counts[s]}" for s in order if s in counts) + "."

    extra = []
    for path, what in EXTRA + [FIRST_RUN]:
        extra.append(f"| `{path}` | `{sha256((repo / path).read_bytes())}` | {what} |")
    for n, f in enumerate(sorted(p for p in (repo / RUNS).rglob("*") if p.is_file())):
        path = f.relative_to(repo).as_posix()
        extra.append(f"| `{path}` | `{sha256(f.read_bytes())}` | {RUNS_NOTE if n == 0 else 'те саме'} |")

    outside = []
    for line in (HERE / "outside.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        name, size, digest, where, why = line.split("\t")
        digest = f"`{digest}`" if len(digest) == 64 else digest
        outside.append(f"| `{name}` | {size} | {digest} | {where} | {why} |")
    cache = (repo / DEST / "cache-outside-git-2026-12-10.tsv").read_text(encoding="utf-8").splitlines()

    text = (HERE / "manifest_template.md").read_text(encoding="utf-8")
    for key, value in (("@@MAIN@@", main_id), ("@@PACKAGE_TABLE@@", "\n".join(rows)), ("@@TOTALS@@", totals),
                       ("@@EXTRA_TABLE@@", "\n".join(extra)), ("@@OUTSIDE_TABLE@@", "\n".join(outside)),
                       ("@@CACHE_ROWS@@", f"{len(cache) - 1} рядків")):
        assert text.count(key) == 1, key
        text = text.replace(key, value)
    assert "@@" not in text
    (repo / DEST / "MANIFEST.md").write_text(text, encoding="utf-8", newline="\n")
    print(totals, f"| beyond the package: {len(extra)} files | outside git: {len(outside)} rows | cache list: {len(cache) - 1} lines")


if __name__ == "__main__":
    main()
