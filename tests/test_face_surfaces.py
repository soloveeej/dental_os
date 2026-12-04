"""Every face surface in the repository is the synthetic head's (dental-case brief, section 10; PLT-SEC-03, PLT-H10).

A face is a biometric identifier that is never de-identified: no person's face scan enters git. The fixtures of the
face scan are surfaces of dental-face's synthetic head - a parametric surface, made by `dentalface phantom`. These
tests hold that together:
  * every file of the repository that is in dental-face's own surface format - tracked or not yet, whatever its
    name - is listed in dental-case's fixtures index with its sha256, and written in the guard itself by its path
    and that sha256 (the guard reads no list a commit could change together with a surface);
  * each listed surface is the head `dentalface phantom` makes now, with the options the index records: the same
    bytes, or (another platform's arithmetic) the same triangles and the same points within a micrometre;
  * the header the guard, the platform and the viewer take as dental-face's surface is dental-face's own.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "packages" / "dental-case" / "tests" / "data" / "modules" / "fixtures.json"

spec = importlib.util.spec_from_file_location("guard_for_faces", ROOT / "scripts" / "guard_private_files.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def _listed() -> list[dict]:
    return [e for e in json.loads(INDEX.read_text(encoding="utf-8"))["files"]
            if e["module"] == "dental-face" and e["file"].endswith(".ply")]


SKIPPED_DIRS = {".git", ".venv", "node_modules", "__pycache__"}


def _files_of_the_repository() -> list[Path]:
    """Tracked files and files not yet tracked that git does not ignore; in a copy without git (an archive of the
    repository), every file but the environments' own."""
    r = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                       capture_output=True)
    inside = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode == 0 and inside.returncode == 0 and Path(inside.stdout.strip()).resolve() == ROOT:
        return [ROOT / name for name in r.stdout.decode("utf-8").split("\0") if name and (ROOT / name).is_file()]
    return [p for p in ROOT.rglob("*") if p.is_file() and not SKIPPED_DIRS & set(p.relative_to(ROOT).parts)]


def _parse(raw: bytes) -> tuple[list[tuple], list[tuple]]:
    m = re.match(rb"ply\nformat binary_little_endian 1\.0\nelement vertex ([0-9]+)\n(?:property double [xyz]\n){3}"
                 rb"element face ([0-9]+)\nproperty list uchar int vertex_indices\nend_header\n", raw)
    n, k = int(m.group(1)), int(m.group(2))
    assert len(raw) == m.end() + 24 * n + 13 * k
    vertices = [struct.unpack_from("<3d", raw, m.end() + 24 * i) for i in range(n)]
    triangles = [struct.unpack_from("<B3i", raw, m.end() + 24 * n + 13 * j) for j in range(k)]
    return vertices, triangles


def test_every_face_surface_of_the_repository_is_a_listed_fixture():
    listed = {e["sha256"]: e["file"] for e in _listed()}
    found = {}
    for path in _files_of_the_repository():
        # the guard's own reading: the header as written or touched by hand, of a gzipped file too (RC4-09)
        if guard.is_face_head(guard.file_head(str(path))):
            found[hashlib.sha256(path.read_bytes()).hexdigest()] = path.relative_to(ROOT).as_posix()
    assert found, "the fixtures of the face scan are part of the repository"
    assert set(found) == set(listed), sorted(set(found.values()) - {f"{INDEX.parent.relative_to(ROOT).as_posix()}/{v}"
                                                                    for v in listed.values()})
    for digest, name in found.items():
        assert name == f"{INDEX.parent.relative_to(ROOT).as_posix()}/{listed[digest]}"
        assert guard.check(str(ROOT / name)) is None
    assert guard.SYNTHETIC_FACE_SURFACES == {name: digest for digest, name in found.items()}


@pytest.fixture(scope="module")
def head(tmp_path_factory) -> Path:
    """The synthetic head made now, by the command the index records for its fixtures."""
    how = {e["how"] for e in _listed()}
    assert len(how) == 1
    m = re.match(r"dentalface phantom --step ([0-9.]+) \(", how.pop())
    assert m, "the index says how the head was made"
    record = json.loads(INDEX.read_text(encoding="utf-8"))
    scripts = ROOT / record["made_by"]
    patient = re.search(r'^PATIENT = "([A-Z0-9]{8})"', scripts.read_text(encoding="utf-8"), re.M).group(1)
    out = tmp_path_factory.mktemp("head")
    subprocess.run([str(Path(sys.executable).parent / "dentalface"), "phantom", str(out / "made"), "--step",
                    m.group(1), "--case-id", patient], check=True, capture_output=True)
    return out / "made"


def test_each_listed_surface_is_the_synthetic_head_made_now(head):
    listed = _listed()
    assert sorted(e["file"] for e in listed) == [f"dental-face/{s}/face.ply" for s in ("rest", "retractor", "smile")]
    for e in listed:
        state = e["file"].split("/")[1]
        kept, made = (INDEX.parent / e["file"]).read_bytes(), (head / state / "face.ply").read_bytes()
        assert hashlib.sha256(kept).hexdigest() == e["sha256"], e["file"]
        if kept == made:
            continue
        (kv, kt), (mv, mt) = _parse(kept), _parse(made)             # another platform's arithmetic
        assert kt == mt and len(kv) == len(mv), e["file"]
        assert max(abs(a - b) for p, q in zip(kv, mv) for a, b in zip(p, q)) < 1e-3, e["file"]
    # the result beside each surface is marked synthetic and names that very surface
    for e in listed:
        doc = json.loads((INDEX.parent / e["file"]).with_name("face_scan.json").read_text(encoding="utf-8"))
        assert doc["synthetic"] is True
        assert doc["surface"]["sha256"] == e["sha256"], e["file"]


def test_the_header_of_a_face_surface_is_dental_faces_own_everywhere():
    """One header, four places: dental-face writes it, the guard refuses by it, the platform takes a surface by it,
    the viewer reads by it."""
    from dentalcase import views
    from dentalface import meshio

    own = meshio.OWN_HEADER.pattern
    assert views.FACE_HEADER.pattern == own
    # the guard's pattern is the same text without the two groups that count
    assert guard.FACE_SURFACE_HEADER.pattern == own.replace(b"([1-9][0-9]{0,9})", b"[1-9][0-9]{0,9}")
    js = (ROOT / "apps" / "patient-viewer" / "web" / "viewer.js").read_text(encoding="utf-8")
    m = re.search(r'const FACE_HEADER = new RegExp\(((?:\s*\+?\s*"[^"\n]*")+)\);', js)
    assert m and "".join(re.findall(r'"([^"\n]*)"', m.group(1))).replace("\\\\", "\\") == "^" + own.decode("ascii")
