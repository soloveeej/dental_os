"""Look through folders for things that must not be copied anywhere: keys and tokens, passwords, e-mail addresses,
phone numbers, names of real scan exports (a card number with a scan time).  Prints the kind, how many files and
one example path - never the matched text in full (an e-mail address is shown, so it can be told from a public one).

It finds layouts, not meaning: a clean result does not prove there is no patient data.  Read what you save.
The repository's own guard (scripts/guard_private_files.py) stays the judge of what may enter git.

usage: python3 -I secret_scan.py <folder or file> [...]        exit status 1 when something was found
"""
import re
import sys
from pathlib import Path

RULES = {
    "github token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b"),
    "api key (sk-...)": re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{24,}\b"),
    "runpod key": re.compile(r"\brpa_[A-Za-z0-9]{20,}\b"),
    "hugging face token": re.compile(r"\bhf_[A-Za-z0-9]{30,}\b"),
    "aws key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private key block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "authorization header": re.compile(r"(?i)authorization:\s*(?:bearer|token)\s+[A-Za-z0-9._-]{16,}"),
    "password": re.compile(r"(?i)\b(?:password|passwd|пароль)\s*[:=]\s*[^\s\"'<>{}$]{6,}"),
    "e-mail": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "phone": re.compile(r"(?<![\d.])(?:\+?38)?0\d{2}[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?![\d.])"),
    "card number with a scan time": re.compile(r"(?<!\d)[0-9]{3,}_(?:19|20)\d{12}(?!\d)"),
}
PUBLIC_MAIL = re.compile(r"noreply@anthropic\.com|@example\.(?:com|org)|git@github\.com|@users\.noreply\.github\.com")
SKIP = {".venv", "venv", "node_modules", "__pycache__", ".git"}


def main() -> int:
    hits = {}
    for arg in sys.argv[1:]:
        root = Path(arg)
        paths = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
        for p in paths:
            if set(p.parts) & SKIP or p.stat().st_size > 50_000_000:
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            for kind, rx in RULES.items():
                for m in rx.finditer(text):
                    s = m.group(0)
                    if kind == "e-mail" and PUBLIC_MAIL.search(s):
                        continue
                    if kind == "phone" and s == "0123456789":          # the digits of an alphabet, not a number
                        continue
                    shown = s if kind == "e-mail" else s[:4] + "…"
                    hits.setdefault(kind, {}).setdefault(shown, set()).add(str(p))
    for kind, found in hits.items():
        print(f"== {kind}: {len(found)} distinct, {sum(len(v) for v in found.values())} file hits")
        for shown, files in list(found.items())[:15]:
            print(f"   {shown}  | {len(files)} files, e.g. {sorted(files)[0]}")
    if not hits:
        print("nothing found")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
