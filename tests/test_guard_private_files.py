"""Repository guard: the pre-commit hook refuses data, weights and identifier tables."""
import importlib.util
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("guard", ROOT / "scripts" / "guard_private_files.py")
guard = importlib.util.module_from_spec(spec)
sys.modules["guard"] = guard
spec.loader.exec_module(guard)


def test_blocks_meshes_volumes_weights_and_archives():
    for p in (
        "packages/dental-seg/data/scan.stl",
        "anon/GLKFXILD_cbct.nii.gz",
        "export/IM0001.dcm",
        "packages/dental-seg/models/teeth3ds_v1.pt",
        "results_main_20261028.zip",
        "cache.npz",
    ):
        assert guard.check(p, read_header=False), p


def test_allows_small_fixtures_under_tests_data():
    assert guard.check("packages/dental-seg/tests/data/weld/chunk_ascii.stl", read_header=False) is None
    assert guard.check("packages/dental-ct/tests/data/phantom.nii.gz", read_header=False) is None


def test_blocks_identifier_tables_everywhere():
    for p in (
        "ids.csv",
        "clinic_private/ids.csv",
        "packages/dental-seg/tests/data/ids.csv",
        "scans_private.csv",
        "cbct_private.csv",
        "anonymize_mapping.csv",
        "test_patients.txt",
    ):
        assert guard.check(p, read_header=False), p


def test_blocks_raster_images_outside_fixtures_and_figures():
    for p in (
        "export/Ceph_0001.png",
        "packages/dental-ceph/scan.JPG",
        "shared/AB12CD34_ceph.png",
        "packages/dental-ceph/docs/ceph.tiff",
        "photo.jpeg",
        "film.bmp",
        "x.tif",
        "packages/dental-photo/IMG_0001.HEIC",
        "smile.heif",
        "packages/dental-photo/docs/face.webp",
    ):
        assert guard.check(p, read_header=False), p
    assert guard.check("packages/dental-ceph/tests/data/synthetic.png", read_header=False) is None
    assert guard.check("packages/dental-seg/docs/img/synthetic_prediction.png", read_header=False) is None


def test_blocks_the_pending_copies_and_pair_tables():
    for p in (
        "clinic/ceph_pending/AB12CD34_ceph_landmarks.json",
        "clinic/ceph_pending/AB12CD34_ceph.png",
        "clinic/ceph_unzip/dentalceph_zip_4242_x1/disc/IMG0001.dcm",       # ceph audit P3-06: originals of a zip
        "clinic/ceph_unzip/dentalceph_zip_4242_x1/report.pdf",
        "pairs.csv",
        "clinic/ceph_pairs.csv",
        "ceph_pairs_private.csv",
    ):
        assert guard.check(p, read_header=False), p
    assert guard.check("packages/dental-ceph/src/dentalceph/schema/redaction.schema.json", read_header=False) is None


def test_allows_code_and_docs():
    for p in ("packages/dental-ct/src/dentalct/fusion.py", "docs/architecture.md", "configs/model.yaml"):
        assert guard.check(p, read_header=False) is None, p


def test_csv_header_naming_a_person_is_blocked(tmp_path):
    bad = tmp_path / "patients.csv"
    bad.write_text("anon_id,patient_name,birth_date\nA1,X,2000-01-01\n", encoding="utf-8")
    assert guard.check(str(bad))
    good = tmp_path / "metrics.csv"
    good.write_text("scan,miou,teeth_correct\nA1,0.91,14\n", encoding="utf-8")
    assert guard.check(str(good)) is None


def test_main_exit_codes(tmp_path, capsys):
    ok = tmp_path / "notes.md"
    ok.write_text("x", encoding="utf-8")
    assert guard.main([str(ok)]) == 0
    assert guard.main([str(ok), "weights.pt"]) == 1
    assert "BLOCKED" in capsys.readouterr().err


# ---------------------------------------- contents: names of real scan exports (dental-seg audit P0-01, NFR-07)
# The raw names are assembled at run time, so this file holds none.
RAW = [
    "see " + "9" * 4 + "_" + "2025" + "0811092448" + "_UpperJaw.stl",       # card number + scan time
    "card " + "9" * 3 + "_" + "2090" + "0811092448",                        # a synthetic year does not save a card
    "Ivanenko" + "_" + "2025" + "0811092448" + "_LowerJaw.stl",              # name + scan time
    "А.Б." + "_" + "2024" + "0922104438" + "_UpperJaw.stl",                  # initials + scan time
    "exports/" + "9" * 4 + "/" + "2025-10-01" + "/LowerJaw.ply",             # card folder + date folder
]


@pytest.mark.parametrize("text", RAW)
def test_a_planted_raw_name_is_refused_without_echoing_it(tmp_path, capsys, text):
    f = tmp_path / "notes.md"
    f.write_text("intro\n" + text + "\n", encoding="utf-8")
    reason = guard.check(str(f))
    assert reason and "(line 2)" in reason
    assert guard.main([str(f)]) == 1
    err = capsys.readouterr().err
    assert "BLOCKED" in err
    assert not any(part in err for part in re.findall(r"\d{8,}|\d{4}-\d\d-\d\d|Ivanenko|А\.Б\.", text))


@pytest.mark.parametrize("text", [
    "demo_20900101000000_UpperJaw.stl",
    "Іваненко_20920922113706_UpperJaw.stl",
    "А.Б._20950922092548_UpperJaw.stl",
    "exports/<card>_<YYYYMMDDhhmmss>_UpperJaw.stl  exports/<card>/<YYYY-MM-DD>/LowerJaw.ply",
    "exports/0000/2090-10-01/LowerJaw.ply",
    "https://eur-lex.europa.eu/eli/reg_impl/2021/2226/2025-07-16/eng/pdf",
    "run 2-4, 600 scans, teeth3ds_v1, sha256 001fe09d8d3135549b66c378ab6398c63d77cac1a116886760c93d0fcaba6436",
])
def test_synthetic_names_and_ordinary_text_pass(tmp_path, text):
    f = tmp_path / "notes.md"
    f.write_text(text + "\n", encoding="utf-8")
    assert guard.check(str(f)) is None


def test_binary_files_are_left_to_the_name_rules(tmp_path):
    f = tmp_path / "blob.bin"
    f.write_bytes(b"\0\1" + RAW[0].encode())
    assert guard.check_contents(str(f)) is None


def test_no_tracked_file_holds_the_name_of_a_real_export():
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    bad = [r for r in (guard.check_contents(str(ROOT / p)) for p in out.decode().split("\0") if p) if r]
    assert not bad, bad


def test_only_the_generated_tmj_example_images_pass_outside_fixtures_and_figures():
    """The recorded exception (17.11.2026): key images of the synthetic dental-tmj-mri examples,
    named by the sha256 of their pixels. Nothing else in that folder, no other folder."""
    name = "ab" * 32 + ".png"
    assert guard.check(f"packages/dental-tmj-mri/examples/images/{name}", read_header=False) is None
    for path in (
        "packages/dental-tmj-mri/examples/images/patient.png",
        f"packages/dental-tmj-mri/examples/images/{name[:-4]}.jpg",
        f"packages/dental-tmj-mri/examples/images/sub/{name}",
        f"packages/dental-tmj-mri/examples/{name}",
        f"packages/dental-ceph/examples/images/{name}",
        f"clinic/packages/dental-tmj-mri/examples/images/{name}",
    ):
        assert guard.check(path, read_header=False) is not None, path


# ---------------------------------------- a face scan's surface (dental-case brief, section 10; PLT-SEC-03, PLT-H10)
def _face_surface(vertices=((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)), triangles=((0, 1, 2),)) -> bytes:
    """A file in dental-face's own surface format, written here by hand (the guard reads no module)."""
    import struct
    head = (f"ply\nformat binary_little_endian 1.0\nelement vertex {len(vertices)}\nproperty double x\n"
            f"property double y\nproperty double z\nelement face {len(triangles)}\n"
            f"property list uchar int vertex_indices\nend_header\n").encode("ascii")
    body = b"".join(struct.pack("<3d", *v) for v in vertices) + b"".join(struct.pack("<B3i", 3, *t) for t in triangles)
    return head + body


def test_a_face_surface_is_refused_wherever_it_lies_and_whatever_its_name(tmp_path, capsys):
    """A face is a biometric identifier that is never de-identified: no file in dental-face's surface format enters
    git - not as a fixture under tests/data/, not under another name - but the synthetic head's listed ones."""
    raw = _face_surface()
    for name in ("face.ply", "packages/dental-face/tests/data/face.ply", "tests/data/anything.bin", "notes.md",
                 "docs/img/figure.png"):
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(raw)
        reason = guard.check(str(f))
        assert reason and "a face scan's surface" in reason, name
    assert guard.main([str(tmp_path / "tests/data/anything.bin")]) == 1
    assert "BLOCKED" in capsys.readouterr().err
    # another PLY (a tooth scan's fixture, an ASCII file) is a mesh like any other: the name rules decide
    other = tmp_path / "tests" / "data" / "scan.ply"
    other.write_bytes(b"ply\nformat ascii 1.0\nelement vertex 0\nend_header\n")
    assert guard.check(str(other)) is None


@pytest.mark.parametrize("touch", ["comment_line", "leading_byte", "crlf", "spaces", "obj_info", "gzipped"])
@pytest.mark.parametrize("name", ["face_comment.dat", "tests/data/face.ply", "notes.md", "tests/data/vol.nii.gz"])
def test_a_face_surface_touched_by_hand_is_refused_all_the_same(tmp_path, touch, name):
    """The re-check of platform phase 4, RC4-09: one comment line in the header, one byte before it, other line
    ends or spaces - or the whole file gzipped - and a face surface passed under a name that is no mesh's, or as a
    fixture. The guard reads the header as a reader of PLY would, and a gzipped file's content."""
    import gzip

    raw = _face_surface()
    head, body = raw.split(b"end_header\n", 1)
    head += b"end_header\n"
    touched = {"comment_line": head.replace(b"ply\n", b"ply\ncomment made by hand\n", 1) + body,
               "leading_byte": b" " + raw,
               "crlf": head.replace(b"\n", b"\r\n") + body,
               "spaces": head.replace(b"element vertex", b"element   vertex").replace(b"property double x",
                                                                                     b"property\tdouble x") + body,
               "obj_info": head.replace(b"end_header", b"obj_info scanner\nend_header") + body,
               "gzipped": gzip.compress(raw)}[touch]
    f = tmp_path / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(touched)
    reason = guard.check(str(f))
    assert reason and "a face scan's surface" in reason, (touch, name)
    assert guard.is_face_head(guard.file_head(str(f)))


def test_archives_are_refused_wherever_they_lie(tmp_path):
    """What an archive holds is not checked: no archive enters git, not as a fixture either. A gzipped NIfTI
    volume is a volume (refused outside tests/data/ by its name, read for a face surface everywhere)."""
    import gzip

    for name in ("face.ply.gz", "faces.tar", "tests/data/faces.tar", "tests/data/x.zip", "tests/data/x.7z",
                 "packages/a/tests/data/scan.tgz", "notes.tar.bz2", "y.rar", "z.zst", "w.xz", "v.lz4",
                 "skills/dental-os-demo.skill", "dental-os-demo.skill"):   # the zip a skill is installed from
        f = tmp_path / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(gzip.compress(b"anything") if name.endswith((".gz", ".tgz")) else b"anything")
        reason = guard.check(str(f))
        assert reason and ("archive" in reason or "a face scan's surface" in reason), name
    volume = tmp_path / "packages" / "dental-ct" / "tests" / "data" / "phantom.nii.gz"
    volume.parent.mkdir(parents=True)
    volume.write_bytes(gzip.compress(b"\x5c\x01" + bytes(400)))
    assert guard.check(str(volume)) is None


def test_a_mesh_under_a_name_that_is_no_meshs_is_refused_outside_fixtures(tmp_path):
    """A PLY or an ASCII STL is known by its content, whatever its name: outside tests/data/ it is refused like
    a mesh named as one; inside, a mesh fixture (not a face) passes."""
    ply = b"ply\nformat ascii 1.0\nelement vertex 0\nend_header\n"
    stl = b"solid tooth\n facet normal 0 0 1\n  outer loop\n"
    for raw in (ply, b"  " + ply, stl):
        outside = tmp_path / "notes.dat"
        outside.write_bytes(raw)
        reason = guard.check(str(outside))
        assert reason and "a mesh" in reason, raw[:12]
        inside = tmp_path / "tests" / "data" / "scan.dat"
        inside.parent.mkdir(parents=True, exist_ok=True)
        inside.write_bytes(raw)
        assert guard.check(str(inside)) is None
    # ordinary text that names the formats is no mesh
    text = tmp_path / "README.md"
    text.write_text("A PLY file starts with 'ply'; an STL with 'solid'.\n", encoding="utf-8")
    assert guard.check(str(text)) is None


def test_the_synthetic_heads_surfaces_are_the_only_face_surfaces_let_through(tmp_path):
    """Each of the three by its own path and its own sha256, written in the guard itself; the fixtures index lists
    the same three."""
    import json
    import shutil

    index = guard.ROOT / guard.FACE_FIXTURE_INDEX
    listed = [e for e in json.loads(index.read_text(encoding="utf-8"))["files"]
              if e["module"] == "dental-face" and e["file"].endswith(".ply")]
    base = index.parent.relative_to(guard.ROOT).as_posix()
    assert len(listed) == 3
    assert {f"{base}/{e['file']}": e["sha256"] for e in listed} == guard.SYNTHETIC_FACE_SURFACES
    for e in listed:
        f = index.parent / e["file"]
        assert guard.check(str(f)) is None, e["file"]
        # one byte changed: no longer the listed file
        raw = bytearray(f.read_bytes())
        raw[-1] ^= 1
        changed = tmp_path / "tests" / "data" / "face.ply"
        changed.parent.mkdir(parents=True, exist_ok=True)
        changed.write_bytes(bytes(raw))
        assert guard.check(str(changed))
        # the same bytes at another path of the repository: a copy of a fixture is no fixture
        assert guard.check_face_surface(str(f), root=guard.ROOT) is None
        copy = tmp_path / "copy.ply"
        shutil.copyfile(f, copy)
        assert guard.check(str(copy)) and guard.check_face_surface(str(copy), root=tmp_path)
    # the same file under another root is not at its own path
    assert guard.check_face_surface(str(index.parent / listed[0]["file"]), root=tmp_path)


def test_a_new_face_surface_does_not_pass_by_listing_itself(tmp_path):
    """The review of phase 4, R4-15: a surface added to the fixtures index in the same commit is still refused -
    the guard reads no list a commit can change; it holds the three surfaces itself."""
    import json
    import shutil

    index = guard.ROOT / guard.FACE_FIXTURE_INDEX
    root = tmp_path / "repo"
    data = root / index.parent.relative_to(guard.ROOT)
    shutil.copytree(index.parent / "dental-face", data / "dental-face")
    record = json.loads(index.read_text(encoding="utf-8"))
    kept = data / "dental-face" / "rest" / "face.ply"
    assert guard.check_face_surface(str(kept), root=root) is None
    new = data / "dental-face" / "a_person" / "face.ply"
    new.parent.mkdir()
    raw = bytearray(kept.read_bytes())
    raw[-9] ^= 1                                   # another surface
    new.write_bytes(bytes(raw))
    record["files"].append({"module": "dental-face", "file": "dental-face/a_person/face.ply",
                            "sha256": __import__("hashlib").sha256(bytes(raw)).hexdigest(), "how": "x",
                            "variant": "x"})
    (data / "fixtures.json").write_text(json.dumps(record), encoding="utf-8")
    assert guard.check_face_surface(str(new), root=root)
    # nor by taking a fixture's place: the path is the fixture's, the bytes are not
    kept.write_bytes(bytes(raw))
    assert guard.check_face_surface(str(kept), root=root)
