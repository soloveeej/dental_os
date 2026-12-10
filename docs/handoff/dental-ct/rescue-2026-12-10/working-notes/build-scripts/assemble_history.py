"""Assemble packages/dental-ct/docs/history from the rescue folder (texts only; nothing private is copied).
usage: python3 -I assemble_history.py <rescue dir> <repo clone>"""
import csv
import hashlib
import re
import shutil
import sys
from pathlib import Path

R, REPO = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
SCR = R.parent
ATT = Path("/mnt/user-data/attachments/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01")
H = REPO / "packages/dental-ct/docs/history"
sys.path.insert(0, str(SCR / "skills/dental-os-chat-rescue/scripts"))
import condense  # noqa: E402

# Files the package's text test (tests/test_data_transfer_texts.py, the rule on clinic data of P0-01) rejects for
# their wording: they stay out of the repository until the user decides on an exception; they go to the user by file.
HOLD = {
    "development-prompt-2026-10-30.md",
    "user-answers/turn-077-unverified-age-brief.md",
    "user-answers/turn-088-units-row-device-rows.md",
    "review-prompts/t078-093__Independent-review-of-age-rules.md",
    "review-prompts/t091-055__Independent-review-of-audit-stage-1.md",
    "review-prompts/t091-154__Recheck-of-audit-stage-1-fixes.md",
    "handover-2026-12-04/00-zmist.md",
    "handover-2026-12-04/01-pasport.md",
    "handover-2026-12-04/04-baza-znan.md",
    "handover-2026-12-04/06-uroky.md",
    "handover-2026-12-04/reports/final-report-2026-11-26.md",
}
HELD = R / "held-back" / "docs-history"
if HELD.exists():
    shutil.rmtree(HELD)
if H.exists():
    shutil.rmtree(H)
for d in ("user-answers", "review-prompts", "chat-scripts", "handover-2026-12-04", "session-2026-12-09"):
    (H / d).mkdir(parents=True)


def put(src: Path, dst: Path, head: str = "") -> None:
    data = src.read_bytes()
    text = data.decode("utf-8").replace("\r\n", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n")).rstrip("\n") + "\n"
    rel = str(dst.relative_to(H))
    if rel in HOLD:
        dst = HELD / rel
    elif "/one-off/" in rel and rel.endswith(".py"):
        dst = dst.with_name(dst.name + ".txt")           # records of one-off patches, not code to lint or run
    if rel == "review-prompts/t026-028__Research-ethics-validation-rules-phantoms.md":
        assert text.count("clinic in [ПРИХОВАНО] with") == 1
        text = text.replace("clinic in [ПРИХОВАНО] with", "clinic in [city removed] with")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(head + text, encoding="utf-8")


# 1. what the user wrote
put(ATT / "f460ce03-attachment.txt", H / "development-prompt-2026-10-30.md")
for name, dst in (("905441dd", "turn-077-unverified-age-brief.md"), ("7bbd03e0", "turn-083-age-units-replace-age.md"),
                  ("b7b5189e", "turn-085-record-migrate-export-check.md"), ("52596e12", "turn-088-units-row-device-rows.md"),
                  ("51105f70", "request-2026-12-04.md"), ("ba408913", "request-2026-12-09.md")):
    put(ATT / f"{name}-attachment.txt", H / "user-answers" / dst)
um = (R / "history/user-turns.md").read_text(encoding="utf-8")
start, end = um.index("## turn 90\n"), um.index("## turn 96\n")
assert "=== ЗВЕДЕНИЙ БЛОК ===" in um[start:end]
um = um[:start] + ("## turn 90\n\n[Зведений блок аудиту dental-ct від 17.11.2026 і вкладений файл аудиту. Дослівно — нотатка Проєкту\n"
                   "`claude/audit-dental-ct-2026-11-17.md`; тут не повторено: тест текстів пакета не пропускає одне з його "
                   "формулювань.]\n\n\n") + um[end:]
(H / "user-messages.md").write_text(um, encoding="utf-8")
(HELD / "user-messages-verbatim.md").parent.mkdir(parents=True, exist_ok=True)
put(R / "history/user-turns.md", H / "user-messages-verbatim.md")
shutil.move(str(H / "user-messages-verbatim.md"), str(HELD / "user-messages-verbatim.md"))
shutil.copyfile(R / "build/history_README.md", H / "README.md")

# 2. the step-1 table
parts = sorted((R / "table").glob("notes-*.md"))
table = ["# Таблиця чату «кт»: рішення, відповіді, числа, команди, помилки, відкриті питання, файли\n",
         "\nЗнімок на 10.12.2026; правду кажуть файли репозиторію. Рядки — робочі записи кроку 1 порятунку чату "
         "(англійською), по ходах історії. Види: D — рішення, A — відповідь або повідомлення користувача, N — числа, "
         "C — команда, що спрацювала, E — помилка і як її обійшли, Q — відкрите питання, F — файл. Остання колонка каже, "
         "де це лежить зараз. Хеші комітів до 13.11.2026 — старі (`docs/history-rewrite-map.txt`).\n"]
for p in parts:
    table.append("\n" + p.read_text(encoding="utf-8").rstrip("\n") + "\n")
(H / "chat-table.md").write_text("".join(table), encoding="utf-8")

# 3. prompts given to reviewers and researchers: Agent calls, SendMessage rechecks, prompt files written
for p in sorted((R / "history/agents").glob("*.md")):
    put(p, H / "review-prompts" / p.name)
turns = condense.read_turns(R / "history/raw")
n_msg = 0
for n in sorted(turns):
    who, body = turns[n]
    if who != "Assistant":
        continue
    k = 0
    for part in condense.parse_turn(body)[0]:
        if part[0] == "tool" and part[1] == "SendMessage":
            k += 1
            msg = part[2].get("message") or part[2].get("content") or ""
            if len(msg) < 400:
                continue
            title = condense.safe(part[2].get("summary") or "message", 50)
            (H / "review-prompts" / f"t{n:03d}-msg{k:02d}__{title}.md").write_text(msg.rstrip("\n") + "\n", encoding="utf-8")
            n_msg += 1
replay = {r["path"]: r for r in csv.DictReader(open(R / "replay/index.tsv", encoding="utf-8"), delimiter="\t")}


def replayed(tail: str) -> Path | None:
    for path, row in replay.items():
        if path.endswith(tail):
            cand = R / "replay/files" / path.lstrip("/")
            if cand.is_file():
                return cand
            for c in (R / "replay/files").rglob(Path(tail).name):
                if str(c).endswith(tail):
                    return c
    return None


written = ["audit/review5_prompt.md", "audit/review6_prompt.md"] + [
    f"audit/recheck_prompts/{x}.md" for x in ("stages2-3", "stages2-3_2", "stages2-3_3", "stages2-3_4", "stage4",
                                                 "stage4_2", "stage5", "stage5_3", "stage6", "stage6_3")]
missing = []
for tail in written:
    src = replayed(tail)
    if src is None:
        missing.append(tail)
        continue
    put(src, H / "review-prompts" / ("written__" + tail.split("audit/")[1].replace("/", "__")))

# 4. scripts of the chat that are not in the repository (rebuilt from the history) and the 04.12 package's copies
tools = ["audit/runs/per_file.sh", "audit/runs/smoke.sh", "audit/sum_runs.py", "audit/evidence.py",
         "audit/land_rebuild.sh", "audit/cascade.sh", "audit/make_rechecks.py", "audit/casefix/compare.py",
         "audit/s6/ast_numbers.py", "audit/s6fix/scan_ints.py", "audit/land_notes.txt", "audit/stage6_fix_plan.md",
         "audit/root_arch2.py"]
for tail in tools:
    src = replayed(tail)
    if src is None:
        missing.append(tail)
        continue
    put(src, H / "chat-scripts" / tail.split("audit/")[1].replace("/", "__"))
put(SCR / "skills/dental-os-chat-rescue/scripts/sandbox_replay.py", H / "chat-scripts" / "sandbox_replay.py")
put(R / "assisted_replay.sh", H / "chat-scripts" / "assisted_replay.sh")
put(R / "port_hazards.py", H / "chat-scripts" / "port_hazards.py")
P = SCR / "package/dental-ct-audit-17-11-package"
for p in sorted(P.glob("0*.md")):
    put(p, H / "handover-2026-12-04" / p.name)
for sub in ("scripts", "prompts", "reports"):
    for p in sorted((P / "05-materialy" / sub).rglob("*")):
        if p.is_file():
            put(p, H / "handover-2026-12-04" / sub / p.relative_to(P / "05-materialy" / sub))

# 5. this session: run logs and inventories
S = H / "session-2026-12-09"
for src, dst in (("run/ct-main-a2b0697.log", "tests-dental-ct-main-a2b0697.log"),
                 ("run/root-main-a2b0697.log", "tests-root-main-a2b0697.log"),
                 ("run/ct-tree-with-history.log", "tests-dental-ct-tree-with-archive.log"),
                 ("run/root-tree-with-history.log", "tests-root-tree-with-archive.log"),
                 ("inventory/cache_vs_repo.tsv", "cache-vs-repo.tsv"), ("inventory/attachments.tsv", "attachments.tsv"),
                 ("replay/index.tsv", "files-rebuilt-from-history.tsv"), ("history/commits.tsv", "commits-in-history.tsv"),
                 ("history/questions.md", "question-cards.md")):
    if (R / src).is_file():
        put(R / src, S / dst)
    else:
        missing.append(src)

(H / "ruff.toml").write_text(
    "# An archive of the development chat: scripts here are records of what was run, not code of the package.\n"
    "[lint]\nignore = [\"F401\", \"F541\", \"F811\", \"F821\", \"F841\"]\n", encoding="utf-8")
files = [p for p in H.rglob("*") if p.is_file()]
print("held back:", sorted(str(p.relative_to(HELD)) for p in HELD.rglob("*") if p.is_file()))
print("files:", len(files), "bytes:", sum(p.stat().st_size for p in files), "SendMessage prompts:", n_msg)
print("missing:", missing)
print("largest:", sorted(((p.stat().st_size, str(p.relative_to(H))) for p in files), reverse=True)[:6])
