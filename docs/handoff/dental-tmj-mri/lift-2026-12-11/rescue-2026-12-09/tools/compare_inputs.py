"""Compare the user's original attachments with the verbatim copies in docs/inputs. Read-only."""
import difflib, re, sys, unicodedata
from pathlib import Path
A = Path('/mnt/user-data/attachments/b6ec9c8d-1b6d-562c-9d57-a2c65995a0bf')
R = Path('/home/claude/dental_os/packages/dental-tmj-mri/docs/inputs')
pairs = [('e048cf25-attachment.txt', 'prompt-v1.md'), ('43d6c224-attachment.txt', 'answers-2026-10-29.md'),
         ('0b99cd68-attachment.txt', 'decisions-2026-10-31.md'), ('1d279aa3-attachment.txt', 'answers-2026-11-03.md')]
def body(t):
    # the repository copy starts with an HTML comment naming the source
    t = re.sub(r'\A(\s*<!--.*?-->\s*)+', '', t, flags=re.S)
    return t.strip('\n')
for a, r in pairs:
    ta = A.joinpath(a).read_text(encoding='utf-8').strip('\n'); tr = body(R.joinpath(r).read_text(encoding='utf-8'))
    same = ta == tr
    la, lr = ta.splitlines(), tr.splitlines()
    sm = difflib.SequenceMatcher(None, la, lr, autojunk=False)
    diffs = [op for op in sm.get_opcodes() if op[0] != 'equal']
    print(f"{a} vs {r}: identical={same}; lines {len(la)} vs {len(lr)}; differing blocks={len(diffs)}")
    for tag, i1, i2, j1, j2 in diffs[:4]:
        print('   ', tag, 'attachment:', [x[:110] for x in la[i1:i2]][:2], '| repo:', [x[:110] for x in lr[j1:j2]][:2])
    if not same and not diffs:
        print('    only whitespace at the ends differs')
