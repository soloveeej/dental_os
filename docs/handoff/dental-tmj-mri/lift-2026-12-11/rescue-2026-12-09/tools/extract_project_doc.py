"""Save the text of a project note that this session read with project_read (taken from the session transcript)."""
import glob, json, os, sys
path, out = sys.argv[1], sys.argv[2]
found = []
def walk(o):
    if isinstance(o, dict):
        for v in o.values(): yield from walk(v)
    elif isinstance(o, list):
        for v in o: yield from walk(v)
    elif isinstance(o, str):
        yield o
for name in sorted(glob.glob(os.path.expanduser('~/.claude/projects/*/*.jsonl'))):
    for line in open(name, encoding='utf-8'):
        if f'\\"path\\":\\"{path}\\"' not in line and f'"path":"{path}"' not in line: continue
        try: rec = json.loads(line)
        except ValueError: continue
        for s in walk(rec):
            if s.startswith('{"method":"project_read"') and f'"path":"{path}"' in s:
                try: found.append(json.loads(s)["content"])
                except (ValueError, KeyError): pass
if not found: sys.exit(f"no project_read result of {path} in the transcript")
open(out, 'w', encoding='utf-8').write(found[-1])
print(f"{path}: {len(found)} read(s) in the transcript; the last one saved to {out} ({len(found[-1])} characters)")
