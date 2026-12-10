"""Count the rows of the comparison record by verdict: the numbers its summary gives.

usage (from the package directory):
    python3 -I docs/evidence/session-2026-12-10/count_rows.py docs/answers-vs-module-2026-12-10.uk.md

A row is a table line that starts with a number like `4.17`. Its last cell is the verdict; a verdict
that sends the row to a question holds `→ А-N`. Written on 2026-12-11 from the program the session ran
inline on 2026-12-10 before the record was committed."""
import collections
import re
import sys

text = open(sys.argv[1], encoding="utf-8").read()
rows = [line for line in text.split("\n") if re.match(r"\| \d+\.\d+ \|", line)]
groups = collections.Counter()
heads = collections.Counter()
per_question = collections.defaultdict(list)
chat = collections.Counter()
for row in rows:
    cells = [c.strip() for c in row.strip().strip("|").split("|")]
    assert len(cells) == 5, (len(cells), row[:80])
    number, _statement, in_chat, _module, verdict = cells
    chat[re.split(r"[:,(]", in_chat)[0].strip()] += 1
    heads[verdict.split("→")[0].strip().rstrip(";").strip()] += 1
    question = re.search(r"→ (А-\d+)(?: \((\d+)\))?", verdict)
    if question:
        same = verdict.startswith("те саме")
        groups["question, the module does the same (status or wording)" if same else "question, the module differs or lacks the rule"] += 1
        per_question[question.group(1)].append(number + (f"({question.group(2)})" if question.group(2) else ""))
    elif verdict.startswith("поза пакетом"):
        groups["outside the package"] += 1
    elif verdict.startswith("на майбутнє"):
        groups["for the future"] += 1
    else:
        groups["the same, no question"] += 1

print("rows:", len(rows))
for name, n in sorted(groups.items(), key=lambda kv: -kv[1]):
    print(f"  {n:3d}  {name}")
print("in the chat message:", dict(chat))
print("verdicts:")
for name, n in sorted(heads.items(), key=lambda kv: -kv[1]):
    print(f"  {n:3d}  {name}")
print("rows of each question:")
for q in sorted(per_question, key=lambda s: int(s.split("-")[1])):
    print(f"  {q}: {', '.join(per_question[q])}")
