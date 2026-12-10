"""Build docs/handoff/dental-tmj-mri/MANIFEST.md: every sha256 is computed here, none is typed by hand.
usage: python3 -I make_manifest.py PACKAGE_DIR PACKAGE_ZIP REPO_ROOT BASE_COMMIT OUTSIDE_TSV"""
import hashlib, pathlib, subprocess, sys

pkg, zip_path, repo, base, outside_tsv = sys.argv[1:6]
pkg, repo = pathlib.Path(pkg), pathlib.Path(repo)
H = "docs/handoff/dental-tmj-mri"
INPUTS = "packages/dental-tmj-mri/docs/inputs"
EVID = "packages/dental-tmj-mri/docs/evidence"


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def blob(p):
    return subprocess.run(["git", "hash-object", str(p)], capture_output=True, text=True, check=True).stdout.strip()


tree = {}
for line in subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", base], capture_output=True, text=True,
                           check=True).stdout.splitlines():
    meta, path = line.split("\t", 1)
    tree.setdefault(meta.split()[2], []).append(path)
path_blob = {p: b for b, ps in tree.items() for p in ps}

COPY_OF = {"dodatky/answers-2026-11-03.md": f"{INPUTS}/answers-2026-11-03.md",
           "dodatky/claude-tmj-mri-2026-11-25.md": f"{EVID}/project-note-2026-11-25.uk.md",
           "dodatky/prompt-v1.md": f"{INPUTS}/prompt-v1.md"}
rows, counts = [], {"піднято": 0, "вже був": 0, "відрізняється": 0}
for f in sorted(p for p in pkg.rglob("*") if p.is_file()):
    rel = f.relative_to(pkg).as_posix()
    target = COPY_OF.get(rel) or (f"{INPUTS}/{f.name}" if rel.startswith("dodatky/istoriia-rishen/decisions-") else None)
    if target is None:
        lifted = repo / H / rel
        assert lifted.is_file() and sha(lifted) == sha(f), rel
        assert blob(f) not in tree, (rel, tree.get(blob(f)))          # not a duplicate of a file already on main
        state, where = "піднято", f"`{H}/{rel}`"
    elif path_blob.get(target) == blob(f):
        state, where = "вже був", f"`{target}`"
    else:
        assert target in path_blob, target
        state, where = "відрізняється", f"`{target}` — чинний файл; копію з пакета не піднято"
    counts[state] += 1
    rows.append(f"| `{rel}` | `{sha(f)}` | {state} | {where} |")
assert counts == {"піднято": 22, "вже був": 13, "відрізняється": 2}, counts

extra = [(f"{H}/extra/notes_fix.py", "одноразовий скрипт чату: точкове виправлення трьох нотаток Проєкту після кроків аудиту 18.11. Уже застосований; повторно не запускати"),
         (f"{H}/extra/q13.py", "одноразовий скрипт чату: уставив у нотатку `claude/tmj-mri.md` 13 питань огляду 18.11 українською. Уже застосований; повторно не запускати"),
         (f"{H}/request-2026-12-10.md", "запит користувача від 10.12.2026 дослівно, під рядком-заголовком: правила, за якими складено цю теку"),
         (f"{H}/verify_manifest.py", "перевірка цього маніфесту проти коміту; написана 10.12.2026 для звірки після пушу"),
         (f"{H}/report-2026-12-10.md", "звіт про підняття в порядку, який задає запит, і готові рядки для спільних файлів — для зведеного кроку"),
         (f"{INPUTS}/answers-claude-docs-rev56-2026-12-10.md", "Claude Docs «Відповіді на 7 питань — модуль МРТ СНЩС», ревізія 56, експорт у Markdown 10.12.2026, під заголовком-коментарем"),
         (f"{INPUTS}/plan-claude-docs-rev12-2026-12-10.md", "Claude Docs «МРТ СНЩС — план розробки системи аналізу (DC/TMD)», ревізія 12, експорт 10.12.2026. План від 29.10, застарів 31.10; чинний — `docs/plan.md` пакета"),
         (f"{EVID}/session-2026-12-09/mutation-run-2026-12-09.txt", "вивід повного мутаційного набору 09.12.2026: зловлено 610 із 611, відкрита одна — P12")]
LIFT = f"{H}/lift-2026-12-10"
LIFT_WHAT = {
    "README.md": "опис теки робочих файлів підняття",
    "tools/make_manifest.py": "програма, що склала цей маніфест",
    "tools/manifest_template.md": "шаблон цього маніфесту",
    "tools/outside.tsv": "перелік архівів поза git із шляхами в кеші сесії — вхід програми",
    "tools/last_export.py": "дістає експорт Claude Docs із запису сесії, не передруковуючи base64",
    "tools/make_inputs.py": "записує експорти Claude Docs під заголовком у `docs/inputs/` пакета",
    "tools/note_pairs.py": "складає пари замін для нотатки `claude/tmj-mri.md`",
    "note/note-pairs.json": "пари замін у нотатці: ніч, перший запис",
    "note/note-pairs-2.json": "пара заміни в нотатці: ніч, знахідка про запас коробки",
    "note/note-pairs-3.json": "пари замін у нотатці: ранок",
    "logs/env.txt": "збирання середовища свіжого клону",
    "logs/checks-main-08a6ec4.txt": "перший прогін: тести пакета й gate; кореневі тести зупинено (exit 143), бо дерево ще мінялося",
    "logs/root-tests-main-08a6ec4-tree-in-flux.txt": "кореневі тести, під час яких дерево мінялося; на це число ніщо не спирається",
    "logs/checks-main-31125f8.txt": "прогін, на який спираються три нічні коміти: тести пакета, gate, кореневі тести",
    "logs/root-tests-main-bc268aa.txt": "кореневі тести вранці, перед комітом звіту",
}
lift_files = sorted(p.relative_to(repo / LIFT).as_posix() for p in (repo / LIFT).rglob("*") if p.is_file())
assert lift_files == sorted(LIFT_WHAT), sorted(set(lift_files) ^ set(LIFT_WHAT))
extra += [(f"{LIFT}/{rel}", LIFT_WHAT[rel]) for rel in lift_files]
extra_rows = [f"| `{p}` | `{sha(repo / p)}` | {what} |" for p, what in extra]

# what the third run of the request lifted on 2026-12-11: the evidence of the comparison of 2026-12-10 in the package,
# the report of that run, and the folder lift-2026-12-11/ (its files and their descriptions are in its files.tsv)
EV2 = f"{EVID}/session-2026-12-10"
extra2 = [(f"{H}/report-2026-12-11.md", "звіт про третє виконання запиту (11.12.2026) і чинні готові рядки для спільних файлів — для зведеного кроку"),
          (f"{EV2}/compare-notes.md", "робочі нотатки звірки документа «Відповіді на 7 питань» з модулем, 10.12.2026"),
          (f"{EV2}/count_rows.py", "програма, що рахує рядки запису звірки за вердиктами"),
          (f"{EV2}/count-rows-output.txt", "її вивід: 135 рядків — 90, 10, 30 і 5"),
          (f"{EV2}/early_diff.py", "програма, що порівнює реченнями частину документа до «Уточнення 4» з копією від 03.11"),
          (f"{EV2}/early-diff-output.txt", "її вивід: із 549 речень 526 ті самі"),
          (f"{EV2}/checks-main-a54757c.txt", "журнал перевірок 10.12 перед комітом звірки (`5b66892`)")]
LIFT2 = f"{H}/lift-2026-12-11"
what2 = dict(line.split("\t", 1) for line in (repo / LIFT2 / "files.tsv").read_text(encoding="utf-8").splitlines() if line.strip())
lift2_files = sorted(p.relative_to(repo / LIFT2).as_posix() for p in (repo / LIFT2).rglob("*") if p.is_file())
assert lift2_files == sorted(what2), sorted(set(lift2_files) ^ set(what2))
extra2 += [(f"{LIFT2}/{rel}", what2[rel]) for rel in lift2_files]
extra2_rows = [f"| `{p}` | `{sha(repo / p)}` | {what} |" for p, what in extra2]

outside_rows = []
for line in pathlib.Path(outside_tsv).read_text(encoding="utf-8").splitlines():
    name, where, why = line.split("\t")
    src = pathlib.Path(where.split(" ; ")[0])
    size = f"{src.stat().st_size:,}".replace(",", " ")
    shown = " ; ".join(where.split(" ; ")[1:])
    outside_rows.append(f"| `{name}` | {size} | `{sha(src)}` | {shown} | {why} |")

zip_sha, zip_size = sha(zip_path), f"{pathlib.Path(zip_path).stat().st_size:,}".replace(",", " ")
text = (pathlib.Path(__file__).with_name("manifest_template.md").read_text(encoding="utf-8")
        .replace("{{ZIP_SHA}}", zip_sha).replace("{{ZIP_SIZE}}", zip_size).replace("{{BASE}}", base)
        .replace("{{ROWS}}", "\n".join(rows)).replace("{{EXTRA_ROWS}}", "\n".join(extra_rows))
        .replace("{{EXTRA2_ROWS}}", "\n".join(extra2_rows))
        .replace("{{OUTSIDE_ROWS}}", "\n".join(outside_rows)))
assert "{{" not in text, text[text.index("{{"):][:60]
out = repo / H / "MANIFEST.md"
out.write_text(text, encoding="utf-8")
print(f"{out}: {len(text.encode())} bytes; rows {len(rows)} {counts}; extra {len(extra_rows)} + {len(extra2_rows)}; outside {len(outside_rows)}")
