"""Look through folders for things that must not be copied anywhere: keys and tokens, passwords, e-mail addresses,
phone numbers, names of real scan exports (a card number with a scan time).

It reads the content of every file AND its name (a real export's name is itself the finding) and looks inside zip
archives (.zip, .skill, .docx, .xlsx ...) and tar archives, one level deep.  For each kind it prints how many
distinct values were found in how many files, and the files.  The matched text is never printed: a token shows its
prefix, a password the name of its field, an e-mail address its domain, a number only its length - in the printed
paths too, so the output can be kept in a log.

It finds layouts, not meaning: a clean result does not prove there is no patient data.  Read what you save.
The repository's own guard (scripts/guard_private_files.py) stays the judge of what may enter git.

usage: python3 -I secret_scan.py <folder or file> [...]
Inside a named folder the folders .git, .venv, venv, node_modules and __pycache__ are not read; each one left out is
named at the end.  A file or folder named on the command line is always read.  A file over 50 MB is not read and is
named.  Other binary files are read as text: a name in an uncompressed header is found, a compressed stream is not.
Exit status: 0 nothing found in what was read; 1 something was found; 2 no argument, or a named folder or file is
not there (then nothing is said about it - a missing folder is not a clean one).
"""
import os
import re
import sys
import tarfile
import zipfile
from pathlib import Path

RULES = dict([
    ("github token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b")),
    ("api key (sk-...)", re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{24,}\b")),
    ("runpod key", re.compile(r"\brpa_[A-Za-z0-9]{20,}\b")),
    ("hugging face token", re.compile(r"\bhf_[A-Za-z0-9]{30,}\b")),
    ("aws key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("authorization header",
     re.compile(r"(?i)authorization[\"']?[ \t]*[:=][ \t]*[\"']?(?:bearer|token)[ \t]+[A-Za-z0-9._-]{16,}")),
    # the field may be quoted or carry a prefix (DB_PASSWORD), the value may be quoted; one line only
    ("password", re.compile(r"(?i)(?:password|passwd|пароль)[\"']?[ \t]*[:=][ \t]*[\"']?[^\s\"'<>{}$,;()]{6,}")),
    ("e-mail", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("phone", re.compile(r"(?<![\d.])(?:\+?38)?0\d{2}[ -]?\d{3}[ -]?\d{2}[ -]?\d{2}(?![\d.])")),
    ("card number with a scan time", re.compile(r"(?<!\d)[0-9]{3,}_(?:19|20)\d{12}(?!\d)")),
])
PUBLIC_MAIL = re.compile(r"noreply@anthropic\.com|@example\.(?:com|org)|git@github\.com|@users\.noreply\.github\.com")
SKIP = {".venv", "venv", "node_modules", "__pycache__", ".git"}
HEX = set("0123456789abcdefABCDEF")
LIMIT = 50_000_000


def mask(kind: str, s: str) -> str:
    """What is printed instead of the match."""
    if kind == "e-mail":
        return "…@" + s.rsplit("@", 1)[1]
    if kind == "phone":
        return f"<{sum(c.isdigit() for c in s)} digits>"
    if kind.startswith("card number"):
        return f"<{len(s.split('_')[0])} digits>_<14 digits>"
    if kind.startswith("pass"):
        return re.split(r"[\"']?[ \t]*[:=]", s, maxsplit=1)[0] + " = …"
    if kind in ("authorization header", "private key block"):
        return kind
    return s[:4] + "…"                       # the prefix of a token names its kind and nothing else


def safe(path: str) -> str:
    """A path as it is printed: whatever a rule finds in it is replaced by its mask."""
    for kind, rx in RULES.items():
        path = rx.sub(lambda m, kind=kind: m.group(0) if kind == "e-mail" and PUBLIC_MAIL.search(m.group(0))
                      else mask(kind, m.group(0)), path)
    return path


class Scan:
    def __init__(self) -> None:
        self.hits = {}                       # kind -> {mask: {"values": set, "files": set}}
        self.read = 0
        self.not_read = []

    def text(self, text: str, where: str, in_name: bool = False) -> None:
        for kind, rx in RULES.items():
            for m in rx.finditer(text):
                s = m.group(0)
                if kind == "e-mail" and PUBLIC_MAIL.search(s):
                    continue
                if kind == "phone" and (s == "0123456789" or text[max(m.start() - 1, 0):m.start()] in HEX
                                        or text[m.end():m.end() + 1] in HEX):
                    continue                 # the digits of an alphabet or of a hash, not a number
                label = kind + (" - in a file NAME" if in_name else "")
                entry = self.hits.setdefault(label, {}).setdefault(mask(kind, s), {"values": set(), "files": set()})
                entry["values"].add(s)
                entry["files"].add(where)

    def data(self, data: bytes, where: str) -> None:
        self.read += 1
        self.text(data.decode("utf-8", errors="replace"), where)

    def file(self, p: Path, name: str) -> None:
        """One file of the disk: its name, its content and, for an archive, the names and contents inside it."""
        self.text(name, str(p), in_name=True)
        if p.stat().st_size > LIMIT:
            self.not_read.append(f"{p} (over 50 MB)")
            return
        self.data(p.read_bytes(), str(p))
        try:
            if zipfile.is_zipfile(p):
                with zipfile.ZipFile(p) as z:
                    for info in z.infolist():
                        if not info.is_dir():
                            self.member(f"{p}!{info.filename}", info.filename, info.file_size, lambda: z.read(info))
            elif tarfile.is_tarfile(p):
                with tarfile.open(p) as t:
                    for info in t:
                        if info.isfile():
                            self.member(f"{p}!{info.name}", info.name, info.size, lambda: t.extractfile(info).read())
        except (OSError, zipfile.BadZipFile, tarfile.TarError, RuntimeError, EOFError) as error:
            self.not_read.append(f"{p} (the inside of the archive: {type(error).__name__})")

    def member(self, where: str, name: str, size: int, read) -> None:
        self.text(name, where, in_name=True)
        if size > LIMIT:
            self.not_read.append(f"{where} (over 50 MB)")
        else:
            self.data(read(), where)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    missing = [arg for arg in sys.argv[1:] if not Path(arg).exists()]
    if missing:
        print("not there, so not scanned:", ", ".join(missing))
        return 2
    scan, left_out = Scan(), []
    for arg in sys.argv[1:]:
        root = Path(arg)
        if root.is_file():
            scan.file(root, root.name)
            continue
        for folder, subfolders, names in os.walk(root):
            for sub in sorted(subfolders):
                if sub in SKIP:
                    left_out.append(str(Path(folder) / sub))
            subfolders[:] = sorted(s for s in subfolders if s not in SKIP)
            for name in sorted(names):
                p = Path(folder) / name
                if p.is_file():
                    scan.file(p, str(p.relative_to(root.parent if root.name else root)))
    for kind, found in scan.hits.items():
        values = set().union(*(e["values"] for e in found.values()))
        files = set().union(*(e["files"] for e in found.values()))
        print(f"== {kind}: {len(values)} distinct, in {len(files)} files")
        for shown, entry in list(found.items())[:15]:
            names = sorted(safe(name) for name in entry["files"])
            more = f" and {len(names) - 5} more" if len(names) > 5 else ""
            print(f"   {shown}  | {len(entry['values'])} distinct in {len(names)} files: {'; '.join(names[:5])}{more}")
        if len(found) > 15:
            print(f"   ... and {len(found) - 15} more lines of this kind")
    for name in scan.not_read:
        print("not read:", safe(name))
    for name in left_out:
        print("left out (a folder this scan does not enter; name it on the command line to read it):", safe(name))
    if not scan.hits:
        print(f"nothing found in {scan.read} files and archive members")
    return 1 if scan.hits else 0


if __name__ == "__main__":
    sys.exit(main())
