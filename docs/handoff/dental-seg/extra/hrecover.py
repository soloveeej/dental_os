"""Recover the analysis and check scripts this chat kept only in its scratch folder, from the saved history pages.

Takes the last version of each wanted file (a Write call or a here-document), writes it under <out>/, and prints a
table: file, turn, bytes, lines, compiles, reads argv, mentions of the scratch folder. The text is written as it was
in the chat; nothing is printed from it.
"""
import html, re, sys, py_compile
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
WANT = re.compile(r"(scale_probe|crop_timing|verify_d44|an23|edge_offline|build_pod_zip|notorch_pytest)\.py$|"
                  r"an24/[a-z_0-9]+\.py$|p101/make_scans\.py$|p210/ast_compare\.py$|p211/probe\.py$|verify_final\.sh$")
TURN = re.compile(r'<turn n="(\d+)">(Human|Assistant): (.*?)</turn>', re.S)
TOOL = re.compile(r'<tool name="([^"]+)">(.*?)</tool>', re.S)
PARAM = re.compile(r'<parameter name="([^"]+)">(.*?)</parameter>', re.S)
HERE = re.compile(r"cat > (\S+) <<-?'?EOF'?\n(.*?)\nEOF", re.S)
SCR = "/tmp/claude-0/-home-claude/13717af0-7b8b-5e7c-909a-8043be3a768e/scratchpad"
found = {}
for f in sorted(src.glob("*.txt")):
    raw = f.read_text(encoding="utf-8", errors="replace")
    if "<chat url=" not in raw[:400]:
        continue
    for m in TURN.finditer(raw):
        n, body = int(m.group(1)), html.unescape(m.group(3))
        for t in TOOL.finditer(body):
            params = dict(PARAM.findall(t.group(2)))
            items = []
            if t.group(1) == "Write":
                items.append((params.get("file_path", ""), params.get("content", ""), ""))
            elif t.group(1) == "Bash":
                for h in HERE.finditer(params.get("command", "")):
                    items.append((h.group(1).strip('"'), h.group(2), params.get("description", "")))
            for path, text, desc in items:
                key = path.replace("$S", SCR).replace(SCR + "/", "")
                if WANT.search(key):
                    key = key if "/" in key and not key.startswith("/") else Path(key).name
                    found[key] = (n, text, desc)
out.mkdir(parents=True, exist_ok=True)
print("file\tturn\tbytes\tlines\tcompiles\targv\tscratch_refs\tdescription")
for key, (n, text, desc) in sorted(found.items(), key=lambda kv: (kv[1][0], kv[0])):
    p = out / key
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text.rstrip("\n") + "\n", encoding="utf-8")
    ok = "-"
    if p.suffix == ".py":
        try:
            py_compile.compile(str(p), doraise=True, cfile=str(out / ".tmp.pyc")); ok = "yes"
        except Exception as e:
            ok = "NO"
    print(f"{key}\t{n}\t{len(text.encode())}\t{text.count(chr(10)) + 1}\t{ok}\t{'yes' if 'sys.argv' in text else 'no'}\t{text.count(SCR) + text.count('$S')}\t{desc[:70]}")
(out / ".tmp.pyc").unlink(missing_ok=True)
