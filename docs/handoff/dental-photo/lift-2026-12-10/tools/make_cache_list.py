#!/usr/bin/env python3
"""List what the chat's session cache holds that the repository does not: one line a file, with its sha256 and the reason.

    python3 make_cache_list.py REPO OUT.tsv

REPO - a clone with the files of the lift already staged (`git add`): a file of the cache counts as "in the repository"
when its content is a blob of the index or of any commit the clone has. Everything else is written to OUT.tsv:
place, path, bytes, sha256, group, why it is not in git. Folders of throwaway inputs and working copies of the
repository get one line each (the number of files and their bytes), not a line a file.

It reads the session of the photo chat (the paths below exist only there); it is kept as the record of how
`cache-outside-git-2026-12-10.tsv` was made, and changes nothing.
"""
import collections
import hashlib
import os
import pathlib
import subprocess
import sys

SESSION = "a0f59cb7-746b-5de9-8053-59a81ec65f34"
SCRATCH = pathlib.Path(f"/tmp/claude-0/-home-claude/{SESSION}/scratchpad")
PLACES = [                                  # (name in the list, folder)
    ("scratchpad", SCRATCH),
    ("notes-tmp", pathlib.Path("/home/claude/notes-tmp")),
    ("outputs", pathlib.Path("/mnt/user-data/outputs")),
    ("attachments", pathlib.Path(f"/mnt/user-data/attachments/{SESSION}")),
    ("uploads", pathlib.Path("/mnt/user-data/uploads")),
    ("tool-results", pathlib.Path(f"/root/.claude/projects/-home-claude/{SESSION}/tool-results")),
]
TRANSCRIPT = pathlib.Path(f"/root/.claude/projects/-home-claude/{SESSION}.jsonl")
SKIP_DIRS = {".git", ".venv", "census_venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache"}
# folders listed as one line: (place, path prefix, group, why)
WHOLE = [
    ("scratchpad", "mutrun", "робоча копія репозиторію", "git worktree на коміті з main; свого в ній немає"),
    ("scratchpad", "fresh-clone-check", "робоча копія репозиторію", "клон для перевірки; свого в ньому немає"),
    ("scratchpad", "lift", "робочі файли цього підняття",
     "порівняння, журнали, пробна копія репозиторію з перенесеними скілами; потрібне піднято в docs/handoff/dental-photo/lift-2026-12-10/"),
    ("scratchpad", "names-check-test", "вхідні файли для перевірки скриптів", "вигадані дрібні файли для names_check.py"),
    ("scratchpad", "probe-test-2", "вхідні файли для перевірки скриптів", "вигадане дерево тек для mac_probe.sh"),
    ("scratchpad", "heredoc-test", "вхідні файли для перевірки скриптів", "вигаданий хід чату для heredoc_files.py"),
]
# a line a file: (place, path prefix, group, why) - the first prefix that fits wins
RULES = [
    ("scratchpad", "pkg/dental-photo-handoff-2026-12-04.zip", "пакет перенесення 04.12", "архів; розгорнутий у docs/handoff/dental-photo/"),
    ("scratchpad", "pkg/", "пакет перенесення 04.12, розпакований", "старіша версія файла репозиторію або копія без штампа - MANIFEST.md, «Файли пакета»"),
    ("scratchpad", "ziptest2/", "пакет перенесення 04.12, розпакований", "друга розпакована копія того самого архіву"),
    ("scratchpad", "pkg_src/", "експорт специфікації", "той самий текст лежить у packages/dental-photo/docs/spec/ під штампом"),
    ("scratchpad", "spec-decode-check/", "експорт специфікації", "копія для перевірки команди розкодування"),
    ("scratchpad", "chat/", "історія чату", "похідне від чату; слова лікаря дослівно - packages/dental-photo/docs/history/"),
    ("scratchpad", "rescue/pages.json", "історія чату", "сторінки чату, зібрані для порятунку 09.12"),
    ("scratchpad", "rescue/artifacts.json", "історія чату", "файли, записані в чаті, зібрані для порятунку 09.12"),
    ("scratchpad", "rescue/turns_check", "історія чату", "тексти ходів чату для перевірки скрипта heredoc_files.py"),
    ("scratchpad", "rescue/build/before-merge", "запасні копії перед злиттями", "проміжний стан роботи, яку потім закомічено"),
    ("scratchpad", "rescue/my_skills", "чернетки скілів", "остаточні - .claude/skills/photo-* у main (до 10.12 - skills/dental-os-*)"),
    ("scratchpad", "agent-check-2/", "чернетки скілів", "копія скілів, яку читав другий агент; звіт і що зроблено - packages/dental-photo/docs/evidence/"),
    ("scratchpad", "rescue/pack_trial/", "пробні пакунки скілів", "архіви; збирає skills/dental-os-handover/scripts/pack_skill.py"),
    ("scratchpad", "pack-trial-2/", "пробні пакунки скілів", "архіви; збирає skills/dental-os-handover/scripts/pack_skill.py"),
    ("scratchpad", "rescue/census_tests/", "тести перепису до правок", "чинні - packages/dental-photo/tools/archive_census/tests/"),
    ("scratchpad", "rescue/demo-out", "вихід демо-прогону", "синтетика; генерується командою пакета"),
    ("scratchpad", "rescue/", "робочі файли порятунку 09-10.12", "результати - packages/dental-photo/docs/evidence/"),
    ("scratchpad", "breaks-check-2/", "журнали прогонів", "ті самі файли - packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/"),
    ("notes-tmp", "", "робочі копії нотаток Проєкту", "чинні нотатки - у Проєкті; скрипт, що вніс рядки в claude/index.md, - extra/make_index2.py"),
    ("outputs", "photo-analysis-mvp-v0.1.0.zip", "архів коду 0.1.0", "архів; усі його файли є в репозиторії"),
    ("outputs", "skills-2026-12-10/", "файли скілів для підключення", "архіви, зібрані до перенесення скілів; вихідники - .claude/skills/photo-* і skills/dental-os-* у main"),
    ("attachments", "", "вкладення користувача", "його власні файли; дослівні копії потрібних - packages/dental-photo/docs/history/"),
    ("uploads", "attachment.txt", "вкладення користувача", "бриф; дослівно - packages/dental-photo/docs/history/brief-2026-10-30.md"),
    ("uploads", "5.2/_Q4_перевірка_архіву/підсумки_прогонів/census.json", "файли, взяті з комп'ютера клініки 09.12",
     "у репозиторії лежить з місяцями, згорнутими до років: packages/dental-photo/docs/evidence/archive-census-2026-11/exif_census.out.json"),
    ("uploads", "", "файли, взяті з комп'ютера клініки 09.12", "модель YuNet - ваги, у git не входять"),
    ("tool-results", "", "історія чату", "збережені сторінки чату й експорт специфікації"),
    ("transcript", "", "історія чату", "журнал сесії"),
]


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def main() -> None:
    repo, out = sys.argv[1], pathlib.Path(sys.argv[2])
    run = lambda *a: subprocess.run(["git", "-C", repo, *a], capture_output=True, text=True, check=True).stdout
    known = {line.split()[1] for line in run("ls-files", "-s").splitlines()}
    known |= {line.split(" ", 1)[0] for line in run("rev-list", "--all", "--objects").splitlines()}
    rows, whole, in_repo = [], collections.OrderedDict(), 0
    files = [("transcript", TRANSCRIPT, TRANSCRIPT.name)] if TRANSCRIPT.is_file() else []
    for place, root in PLACES:
        for folder, dirs, names in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(names):
                p = pathlib.Path(folder) / name
                if p.is_file() and not p.is_symlink():
                    files.append((place, p, p.relative_to(root).as_posix()))
    for place, p, rel in files:
        data = p.read_bytes()
        hit = next((w for w in WHOLE if w[0] == place and (rel == w[1] or rel.startswith(w[1] + "/"))), None)
        if hit:
            n, size = whole.get(hit, (0, 0))
            whole[hit] = (n + 1, size + len(data))
            continue
        if blob_id(data) in known:
            in_repo += 1
            continue
        rule = next(r for r in RULES if r[0] == place and rel.startswith(r[1]))
        rows.append((place, rel, str(len(data)), hashlib.sha256(data).hexdigest(), rule[2], rule[3]))
    for (place, prefix, group, why), (n, size) in whole.items():
        rows.append((place, prefix + "/", str(size), f"{n} файлів, одним рядком", group, why))
    rows.sort()
    with out.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write("place\tpath\tbytes\tsha256\tgroup\twhy_not_in_git\n")
        for row in rows:
            fh.write("\t".join(row) + "\n")
    groups = collections.Counter(r[4] for r in rows)
    print(f"files read: {len(files)}; with content already in the repository: {in_repo}; lines written: {len(rows)}")
    for group, n in sorted(groups.items()):
        print(f"  {n:4d}  {group}")


if __name__ == "__main__":
    main()
