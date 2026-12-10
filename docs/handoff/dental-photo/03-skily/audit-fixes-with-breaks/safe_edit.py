import pathlib

ROOT = pathlib.Path("/home/claude/dental_os/packages/dental-photo")


def edit(path, pairs):
    p = ROOT / path
    s = p.read_text()
    for old, new in pairs:
        assert s.count(old) == 1, (path, old[:90], s.count(old))
        s = s.replace(old, new)
    p.write_text(s)
