"""Compare the part of the answers document before «Уточнення 4» (revision 56) with the copy of
2026-11-03 kept in the package: sentences present in one and absent from the other, after
removing markdown marks, table pipes and whitespace differences."""
import re, sys, difflib

def norm(text: str) -> str:
    t = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)          # links -> their text
    t = t.replace("\\_", "_").replace("\\~", "~").replace("\\*", "*").replace("\\[", "[").replace("\\]", "]")
    t = re.sub(r"[*`#>|•]", " ", t)
    t = re.sub(r"^\s*[-–]\s+", " ", t, flags=re.M)
    t = re.sub(r"-{3,}", " ", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()

def sentences(t: str) -> list[str]:
    parts = re.split(r"(?<=[.;:!?])\s+", t)
    return [p.strip() for p in parts if len(p.strip()) > 3]

doc = open(sys.argv[1], encoding="utf-8").read().split("\n")
old = open(sys.argv[2], encoding="utf-8").read()
start = next(i for i, l in enumerate(doc) if l.startswith("## Вихідні умови"))
end = next(i for i, l in enumerate(doc) if l.startswith("## Уточнення 4"))
new_part = norm("\n".join(doc[start:end]))
old_part = norm(old[old.index("Вихідні умови"):])
a, b = sentences(old_part), sentences(new_part)
key = lambda s: re.sub(r"[\s ]+", "", s).lower()
ka, kb = [key(s) for s in a], [key(s) for s in b]
sm = difflib.SequenceMatcher(None, ka, kb, autojunk=False)
n_same = sum(j2 - j1 for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag == "equal")
print(f"sentences: old {len(a)}, new {len(b)}, same in order {n_same}")
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    print(f"--- {tag} old[{i1}:{i2}] new[{j1}:{j2}]")
    for s in a[i1:i2]:
        print("  OLD:", s[:420])
    for s in b[j1:j2]:
        print("  NEW:", s[:420])
