"""Save every page of the chat history that read_conversation returned in this session to <out>/turns-AAA-BBB.txt.

The pages are taken from the session's transcript (results shown inline) and from its tool-results folder (results
too large to be shown: the transcript then holds only the path of the saved file).  Idempotent: a page already
saved is not written again.  Prints the turns covered and the turns still missing.

Run it after EVERY batch of read_conversation calls: when the conversation is compacted the transcript starts
anew, and pages that were not saved by then can only be read again (the hourly budget of calls is small).

usage: python3 -I extract_pages.py [--out history/raw] [--transcript <session>.jsonl]
       (default transcript: the most recently changed *.jsonl under ~/.claude/projects/)
"""
import argparse
import json
import re
from pathlib import Path

TOOL = "mcp__claude_ai__read_conversation"


def newest_transcript() -> Path:
    found = sorted(Path.home().glob(".claude/projects/*/*.jsonl"), key=lambda p: p.stat().st_mtime)
    if not found:
        raise SystemExit("no transcript under ~/.claude/projects/ - pass --transcript")
    return found[-1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="history/raw")
    ap.add_argument("--transcript")
    a = ap.parse_args()
    transcript = Path(a.transcript) if a.transcript else newest_transcript()
    raw = Path(a.out)
    raw.mkdir(parents=True, exist_ok=True)

    ids, results = {}, {}
    for line in transcript.open(encoding="utf-8"):
        try:
            d = json.loads(line)
        except Exception:
            continue
        content = (d.get("message") or {}).get("content")
        if not isinstance(content, list):
            continue
        for c in content:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "tool_use" and c.get("name") == TOOL:
                ids[c["id"]] = c.get("input", {})
            elif c.get("type") == "tool_result" and c.get("tool_use_id") in ids:
                body = c.get("content")
                if isinstance(body, list):
                    body = "".join(x.get("text", "") for x in body if isinstance(x, dict))
                results[c["tool_use_id"]] = body or ""

    new, budget, total = 0, 0, 0
    for tid, body in results.items():
        if "call budget reached" in body[:300]:
            budget += 1
            continue
        m = None
        if body.startswith("<persisted-output>"):
            m = re.search(r"Full output saved to: (\S+)", body)
        elif body.startswith("Error: result") and "Output has been saved to" in body[:400]:
            m = re.search(r"Output has been saved to (\S+?\.txt)", body)
        if m:
            p = Path(m.group(1))
            if not p.exists():
                print("MISSING saved result", p)
                continue
            body = p.read_text(encoding="utf-8")
        m = re.search(r'total_turns="(\d+)" turns="(\d+)-(\d+)"', body)
        if not m:
            print("no turns header in the result of", tid, "::", body[:120].replace("\n", " "))
            continue
        total = max(total, int(m.group(1)))
        first, last = int(m.group(2)), int(m.group(3))
        out = raw / f"turns-{first:03d}-{last:03d}.txt"
        if not out.exists() or out.stat().st_size < len(body.encode("utf-8")):
            out.write_text(body, encoding="utf-8")
            new += 1

    have, size = set(), 0
    for p in sorted(raw.glob("turns-*.txt")):
        first, last = map(int, re.match(r"turns-(\d+)-(\d+)", p.name).groups())
        have.update(range(first, last + 1))
        size += p.stat().st_size
        m = re.search(r'total_turns="(\d+)"', p.read_text(encoding="utf-8")[:600])
        if m:
            total = max(total, int(m.group(1)))
    runs = []
    for n in (n for n in range(total) if n not in have):
        if runs and runs[-1][1] == n - 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    print(f"transcript: {transcript}")
    print(f"new files: {new}; pages: {len(list(raw.glob('turns-*.txt')))}; turns saved: {len(have)}/{total}; "
          f"bytes: {size}" + (f"; calls refused by the hourly budget: {budget}" if budget else ""))
    print("missing:", ", ".join(f"{x}-{y}" if x != y else str(x) for x, y in runs) or "none")


if __name__ == "__main__":
    main()
