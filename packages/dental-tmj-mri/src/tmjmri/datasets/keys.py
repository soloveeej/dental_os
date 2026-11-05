"""Key store for the secret salt of the refs (decision 2026-11-01, item 2).

The salt turns patient keys and source paths into refs (`pt_…`, `it_…`). It is kept apart from
the data: a data-use agreement may require deleting the data after training, and the salt must
survive that so a re-import of the same source gives the same refs, file checksums and split.
It never sits next to the shareable output.

One file per dataset: ``<key_dir>/<dataset_id>.salt``. The key folder is ``$TMJMRI_KEY_DIR`` if
set, else ``$XDG_DATA_HOME/tmjmri/keys`` (default ``~/.local/share/tmjmri/keys``). Refused: a
key folder inside the source, the output or the code repository, or one holding the data; a
key folder or salt file that others can read or write; a salt file that is a link. Keep the
folder on a volume that is not deleted with the data and back it up: without it, earlier refs
cannot be reproduced.

Imports made before 2026-11-01 kept the salt in ``<out>/<id>.private/salt.txt`` (only synthetic
data were imported then); to keep such refs, copy that file to ``<key_dir>/<id>.salt`` with mode
0600.
"""

from __future__ import annotations

import os
import re
import secrets
import stat
import subprocess
from pathlib import Path

ENV_KEY_DIR = "TMJMRI_KEY_DIR"
_SALT_RE = re.compile(r"[0-9a-f]{32,128}")
_ID_RE = re.compile(r"[a-z0-9][a-z0-9_.-]{0,63}")


class KeyStoreError(RuntimeError):
    """The key store cannot be used as it is."""


def default_key_dir() -> Path:
    env = os.environ.get(ENV_KEY_DIR)
    if env:
        return Path(env).expanduser()
    base = os.environ.get("XDG_DATA_HOME")
    return (Path(base).expanduser() if base else Path.home() / ".local" / "share") / "tmjmri" / "keys"


def _existing(p: Path) -> Path | None:
    """The path itself or its nearest existing ancestor (resolved)."""
    p = p.expanduser().resolve()
    for q in (p, *p.parents):
        if q.exists():
            return q
    return None


def _inside(child: Path, parent: Path) -> bool:
    """child == parent or child below parent: by path, and by device and inode of the existing
    ancestors (catches bind mounts and case-insensitive volumes)."""
    try:
        child.expanduser().resolve().relative_to(parent.expanduser().resolve())
        return True
    except ValueError:
        pass
    if not parent.exists():
        return False
    pst = parent.resolve().stat()
    anchor = _existing(child)
    while anchor is not None:
        st = anchor.stat()
        if (st.st_dev, st.st_ino) == (pst.st_dev, pst.st_ino):
            return True
        if anchor.parent == anchor:
            return False
        anchor = anchor.parent
    return False


def _code_repository() -> Path | None:
    pkg = Path(__file__).resolve().parent.parent
    try:
        res = subprocess.run(["git", "-C", str(pkg), "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    top = res.stdout.strip()
    return Path(top) if res.returncode == 0 and top else None


def check_apart(key_dir: Path, *data_dirs: Path) -> None:
    """Refuse a key folder inside a data folder or the code repository, or one holding data."""
    for d in data_dirs:
        if _inside(key_dir, d) or _inside(d, key_dir):
            raise KeyStoreError("the key store must be outside the source and output folders "
                                "(decision 2026-11-01): pass --key-dir or set TMJMRI_KEY_DIR")
    repo = _code_repository()
    if repo is not None and _inside(key_dir, repo):
        raise KeyStoreError("the key store must be outside the code repository")


def _private_mode(mode: int) -> bool:
    return os.name == "nt" or not (mode & 0o077)


def salt_for(dataset_id: str, key_dir: Path) -> tuple[str, bool]:
    """The salt of this dataset, created on first use. Returns (salt, created)."""
    if not _ID_RE.fullmatch(dataset_id):
        raise KeyStoreError("dataset id is not usable as a key name")
    created_dir = not key_dir.exists()
    key_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if created_dir:
        key_dir.chmod(0o700)
    if key_dir.is_symlink() or not _private_mode(key_dir.stat().st_mode):
        raise KeyStoreError("the key folder must be a private folder of its owner (chmod 700), not a link")
    path = key_dir / f"{dataset_id}.salt"
    if path.is_symlink():
        raise KeyStoreError("a salt file must not be a link")
    if path.exists():
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            st = os.fstat(fh.fileno())
            if not stat.S_ISREG(st.st_mode) or not _private_mode(st.st_mode):
                raise KeyStoreError(f"the salt file of '{dataset_id}' must be a private file (chmod 600)")
            salt = fh.read().strip()
        if not _SALT_RE.fullmatch(salt):
            raise KeyStoreError(f"the key file of '{dataset_id}' is not a valid salt")
        return salt, False
    salt = secrets.token_hex(16)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(salt + "\n")
    return salt, True
