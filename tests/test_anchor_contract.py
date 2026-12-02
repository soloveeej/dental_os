"""R-ANON-07 (the user's decision of 08.11.2026; BT-87): one anchor date per patient in the shared ID table.

The packages exchange files only, so each keeps its own copy of the anchor rules (dentalct.anchor,
alignerseg.anonymize, dentalceph.deid, photoanalysis.deid, dentalface.deid).  This test holds the copies to the same
results, and anonymises a scan, a CBCT, a cephalogram and a photo of one synthetic patient and registers a face scan
of that patient, each separately, in different orders: the days in their outputs give the right intervals, one
anchor row is written, and a table with two different anchors stops every module.  The recheck of the anchor review added: an anchor another tool set meanwhile is adopted, a race
stops the whole run and leaves one anchor, a table saved by Excel (BOM) and a symbolic link to the table are read and
written alike, and the locks behave alike (a token of their run; nothing left behind when their content cannot be
written).  The photo module joined on 25.11.2026 (photo audit P2-01; the platform's request ЗК-10); it lives outside
the uv workspace, so its standalone ``deid.py`` is loaded by its path.  dental-face joined on 02.12.2026 (the
platform's brief 4.4; the review of platform phase 4, R4-06): its import registers a face scan under the patient's
ID and counts the day a person declares - a mesh holds no date - from the patient's anchor.  A face is never
de-identified: what its import writes stays in the clinic like the tables, and the folder is no share folder."""

import csv
import datetime as dt
import importlib.util
import io
import json
import pathlib
import struct

import numpy as np
import pytest

from alignerseg import anonymize as SEG
from dentalceph import deid as CEPH
from dentalface import deid as FACE
from dentalct import anchor as CT
from dentalct.anonymize import AnonymizeError as CTError
from dentalct.anonymize import anonymize_cbct
from dentalct.synthetic import PhantomConfig, make_phantom, write_dicom_series

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("ceph_dicom_synth", ROOT / "packages/dental-ceph/tests/dicom_synth.py")
SYNTH = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SYNTH)
_spec = importlib.util.spec_from_file_location("photo_deid", ROOT / "packages/dental-photo/src/photoanalysis/deid.py")
PHOTO = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(PHOTO)


def _anchor(anon, value):
    return {"anon_id": anon, "jaw": "anchor", "case": "", "source": "x", "sha256": "", "anonymized_at": "t",
            "anchor_date": value}


def _file(anon, jaw, case, value=""):
    return {"anon_id": anon, "jaw": jaw, "case": case, "source": "x", "sha256": anon.lower(), "anonymized_at": "t",
            "anchor_date": value}


GOOD = [[], [_file("GLKFXILD", "upper", "0001")],
        [_file("GLKFXILD", "upper", "0001"), _anchor("GLKFXILD", "2026-01-05")],
        [_anchor("GLKFXILD", "2026-01-05"), _anchor("GLKFXILD", "2026-01-05"), _file("QWERTY12", "cbct", "0042"),
         _anchor("QWERTY12", "2019-12-31")]]
BROKEN = [[_anchor("GLKFXILD", "2026-01-05"), _anchor("GLKFXILD", "2026-01-06")],
          [_anchor("GLKFXILD", "20260105")], [_anchor("GLKFXILD", "2026-02-30")], [_anchor("", "2026-01-05")],
          [_file("GLKFXILD", "cbct", "0001", "2026-01-05")]]


def test_the_copies_of_the_rules_agree():
    assert CT.MAPPING_FIELDS == SEG.MAPPING_FIELDS == CEPH.MAPPING_FIELDS == PHOTO.MAPPING_FIELDS \
        == FACE.MAPPING_FIELDS
    assert CT.ANCHOR_TAG == SEG.ANCHOR_TAG == CEPH.ANCHOR_TAG == PHOTO.ANCHOR_TAG == FACE.ANCHOR_TAG == "anchor"
    for rows in GOOD:
        assert CT.read_anchors(rows) == SEG.read_anchors(rows) == CEPH.read_anchors(rows) \
            == PHOTO.read_anchors(rows) == FACE.read_anchors(rows)
    for rows in BROKEN:
        for reader, error in ((CT.read_anchors, CT.AnchorError), (SEG.read_anchors, SEG.AnonymizeError),
                              (CEPH.read_anchors, CEPH.DeidError), (PHOTO.read_anchors, PHOTO.DeidError),
                              (FACE.read_anchors, FACE.DeidError)):
            with pytest.raises(error):
                reader(rows)
    for a, b in (("2026-01-05", "2026-03-10"), ("2026-03-10", "2025-12-01")):
        x, y = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
        assert CT.days_from(x, y) == PHOTO.days_from(x, y) == FACE.days_from(x, y) == (y - x).days


def _stl(name: bytes) -> bytes:
    buf = io.BytesIO()
    V = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], dtype=np.float32) * 6
    F = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]])
    buf.write(name.ljust(80, b" "))
    buf.write(struct.pack("<I", len(F)))
    for f in F:
        buf.write(struct.pack("<3f", 0, 0, 1))
        for v in V[f]:
            buf.write(struct.pack("<3f", *v))
        buf.write(b"\x00\x00")
    return buf.getvalue()


def _rows(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


DATES = {"scan": dt.date(2026, 1, 15), "cbct": dt.date(2026, 3, 10), "ceph": dt.date(2025, 12, 1),
         "photo": dt.date(2026, 2, 20), "face": dt.date(2026, 4, 5)}


def _mesh() -> bytes:
    """A small synthetic surface as an OBJ a face scanner's software could export: a comment and a name beside it."""
    lines = ["# exported for a test", "o synthetic-surface"]
    lines += [f"v {x} 0 {z}" for x in range(4) for z in range(4)]
    for i in range(3):
        for j in range(3):
            a, b, c, d = 1 + 4 * i + j, 1 + 4 * (i + 1) + j, 2 + 4 * i + j, 2 + 4 * (i + 1) + j
            lines += [f"f {a} {b} {d}", f"f {a} {d} {c}"]
    return ("\n".join(lines) + "\n").encode("ascii")


def _jpeg(day: dt.date) -> bytes:
    """A small JPEG as a camera writes it: the date in EXIF, a serial number and an owner beside it."""
    from PIL import Image

    img = Image.fromarray((np.arange(48 * 64 * 3) % 251).astype(np.uint8).reshape(48, 64, 3))
    exif = Image.Exif()
    exif[0x0132] = f"{day:%Y:%m:%d} 10:00:00"
    exif[0x013B] = "Owner"
    sub = exif.get_ifd(0x8769)
    sub[0x9003] = f"{day:%Y:%m:%d} 09:30:00"
    sub[0xA431] = "SN0001"
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90, exif=exif.tobytes())
    return buf.getvalue()


def _run(module, base, ids, raw):
    """Anonymise the patient's study of one module (case: card number 0001) into its own folder; its days."""
    d = DATES[module]
    src, dst = base / f"export_{module}", base / f"share_{module}"
    if module == "scan":
        src.mkdir()
        (src / f"0001_{d:%Y%m%d}093000_UpperJaw.stl").write_bytes(_stl(b"scan"))
        SEG.anonymize_folder(src, dst, ids)
        (row,) = _rows(dst / "manifest.csv")
    elif module == "cbct":
        write_dicom_series(raw, src / "0001", patient_id="0001", study_date=f"{d:%Y%m%d}")
        anonymize_cbct(src, dst, ids, log=lambda *a: None)
        (row,) = _rows(dst / "manifest_cbct.csv")
        side = json.loads((dst / row["file"].replace(".nii.gz", ".json")).read_text(encoding="utf-8"))
        assert side["days_from_anchor"] == int(row["days_from_anchor"])
    elif module == "ceph":
        (src / "0001").mkdir(parents=True)
        SYNTH.make_dicom(src / "0001" / "a.dcm", identifiers=False, extra={"StudyDate": f"{d:%Y%m%d}"})
        s = CEPH.import_images(src, dst, ids, log=lambda *a: None)
        assert s["imported"] == 1, s
        (row,) = _rows(dst / "manifest_ceph.csv")
    elif module == "face":
        (src / "0001").mkdir(parents=True)
        (src / "0001" / "rest.obj").write_bytes(_mesh())
        s = FACE.import_face(src / "0001" / "rest.obj", dst, ids, case="0001", day=d.isoformat(), state="rest",
                             source="face_scanner")
        assert s["imported"] == 1, s
        (row,) = _rows(dst / "manifest_face.csv")
        doc = json.loads((dst / row["folder"] / "face_scan.json").read_text(encoding="utf-8"))
        # the result itself carries the patient's ID and the days - never the case's name, the day or a file's name
        assert doc["case_id"] == row["anon_id"] and doc["days_from_anchor"] == int(row["days_from_anchor"])
        assert "0001" not in json.dumps(doc) and "rest.obj" not in json.dumps(doc)
    else:
        (src / "0001").mkdir(parents=True)
        (src / "0001" / "DSC_0001.JPG").write_bytes(_jpeg(d))
        s = PHOTO.import_photos(src, dst, ids, log=lambda *a: None)
        assert s["imported"] == 1, s
        (row,) = _rows(dst / "manifest_photo.csv")
        copy = (dst / row["file"]).read_bytes()
        assert f"{d:%Y:%m:%d}".encode() not in copy and b"SN0001" not in copy and b"Owner" not in copy
    return row["anon_id"], int(row["days_from_anchor"])


@pytest.fixture(scope="module")
def raw():
    return make_phantom(PhantomConfig(spacing=1.0)).raw()


@pytest.mark.parametrize("order", [("cbct", "scan", "photo", "ceph", "face"), ("photo", "face", "scan", "ceph", "cbct"),
                                   ("ceph", "cbct", "scan", "photo", "face"), ("face", "ceph", "photo", "cbct", "scan")])
def test_one_patient_anonymised_separately_gives_the_right_intervals(tmp_path, raw, order):
    """BT-87: whichever module meets the patient first sets the anchor (its study's date); the others count from
    it, earlier studies with negative days; every interval between two outputs is the true one."""
    ids = tmp_path / "clinic" / "ids.csv"
    ids.parent.mkdir()
    got = {m: _run(m, tmp_path, ids, raw) for m in order}
    assert len({a for a, _ in got.values()}) == 1                       # one patient, one ID
    days = {m: d for m, (_, d) in got.items()}
    for a in days:
        for b in days:
            assert days[a] - days[b] == (DATES[a] - DATES[b]).days, (a, b)
    anchors = [r for r in _rows(ids) if r["jaw"] == "anchor"]
    assert len(anchors) == 1 and anchors[0]["anchor_date"] == DATES[order[0]].isoformat()
    assert days[order[0]] == 0
    # no output carries the anchor date or a study date
    for p in list(tmp_path.glob("share_*/*")) + list(tmp_path.glob("share_face/*/*.json")):
        if p.suffix in (".csv", ".json"):
            text = p.read_text(encoding="utf-8")
            for d in DATES.values():
                assert d.isoformat() not in text and f"{d:%Y%m%d}" not in text, p.name


def test_two_anchors_stop_every_module_before_it_writes(tmp_path, raw):
    """BT-87, the deliberate break: two different anchor dates of the patient - no module writes a day."""
    ids = tmp_path / "clinic" / "ids.csv"
    ids.parent.mkdir()
    with open(ids, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CT.MAPPING_FIELDS)
        w.writeheader()
        w.writerows([_file("GLKFXILD", "upper", "0001"), _anchor("GLKFXILD", "2026-01-05"),
                     _anchor("GLKFXILD", "2025-01-05")])
    before = ids.read_bytes()
    for module, error in (("scan", SEG.AnonymizeError), ("cbct", CTError), ("ceph", CEPH.DeidError),
                          ("photo", PHOTO.DeidError), ("face", FACE.DeidError)):
        with pytest.raises(error):
            _run(module, tmp_path, ids, raw)
        assert ids.read_bytes() == before and not (tmp_path / f"share_{module}").exists()


# ------------------------------------------------------------------- the recheck of the anchor review (N2, N3, N6, BOM)
# (the module, its function that appends rows to a table, its function that reads the export after the run read the
# ID table - a face scan's import reads one file, the others list a folder -, its error)
MODULES = {"scan": (SEG, "_append_csv", "discover_scans", SEG.AnonymizeError),
           "cbct": (__import__("dentalct.anonymize", fromlist=["x"]), "_append_csv", "discover_cases", CTError),
           "ceph": (CEPH, "_append_csv", "discover_cases", CEPH.DeidError),
           "photo": (PHOTO, "_append_csv", "discover_cases", PHOTO.DeidError),
           "face": (FACE, "_append_csv", "read_export", FACE.DeidError)}
EVERY = ["scan", "cbct", "ceph", "photo", "face"]
COPY_SUFFIXES = (".ply", ".json", ".gz", ".png", ".dcm", ".jpg")


def _nothing_of(share, anon="GLKFXILD") -> bool:
    """No copy of the patient in a module's output folder: no file named by the ID, no folder of a face scan."""
    return not [p for p in share.glob(f"{anon}_*") if p.suffix in COPY_SUFFIXES or p.is_dir()]


def _ids(path, rows, encoding="utf-8", fields=CT.MAPPING_FIELDS):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding=encoding) as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


@pytest.mark.parametrize("module", EVERY)
def test_an_anchor_set_meanwhile_is_adopted_by_every_module(tmp_path, raw, module, monkeypatch):
    """Recheck N2: another tool sets the patient's anchor after this run read the table (while it lists the export) -
    every module takes that anchor instead of writing a second one."""
    mod, _, discover, _ = MODULES[module]
    ids = tmp_path / "clinic" / "ids.csv"
    _ids(ids, [_file("GLKFXILD", "upper", "0001")])
    real, done = getattr(mod, discover), []

    def listing(*a, **k):
        if not done:
            done.append(1)
            with open(ids, "a", newline="", encoding="utf-8") as fh:
                csv.DictWriter(fh, fieldnames=CT.MAPPING_FIELDS).writerow(_anchor("GLKFXILD", "2026-01-01"))
        return real(*a, **k)

    monkeypatch.setattr(mod, discover, listing)
    anon, days = _run(module, tmp_path, ids, raw)
    assert anon == "GLKFXILD" and days == (DATES[module] - dt.date(2026, 1, 1)).days
    assert [r["anchor_date"] for r in _rows(ids) if r["jaw"] == "anchor"] == ["2026-01-01"]


@pytest.mark.parametrize("module", EVERY)
def test_a_race_for_the_anchor_stops_every_module(tmp_path, raw, module, monkeypatch):
    """Recheck N2, R1-R6: an anchor that appears while a module appends its own (the lock bypassed) stops the whole
    run with the module's error; the table keeps one anchor - the other's - and nothing counts from the module's
    date."""
    mod, append, _, error = MODULES[module]
    ids = tmp_path / "clinic" / "ids.csv"
    _ids(ids, [_file("GLKFXILD", "upper", "0001")])
    real = getattr(mod, append)

    def racing(path, fields, rows, *a, **k):
        if rows and rows[0].get("jaw") == "anchor" and rows[0]["anon_id"] == "GLKFXILD":   # another writer first
            real(path, fields, [_anchor("GLKFXILD", "2020-02-02")], *a, **k)
        return real(path, fields, rows, *a, **k)

    monkeypatch.setattr(mod, append, racing)
    with pytest.raises(error, match="at the same time|одночасно"):
        _run(module, tmp_path, ids, raw)
    assert CT.read_anchors(_rows(ids)) == {"GLKFXILD": dt.date(2020, 2, 2)}
    share = tmp_path / f"share_{module}"
    for m in share.glob("manifest*.csv"):
        assert not [r for r in _rows(m) if r.get("anon_id") == "GLKFXILD" and r.get("days_from_anchor")], m.name
    assert _nothing_of(share)
    assert not ids.with_name("ids.csv.lock").exists()


@pytest.mark.parametrize("module", EVERY)
def test_a_table_saved_by_excel_is_read_alike(tmp_path, raw, module):
    """Recheck, pre-existing: Excel's "CSV UTF-8" starts the table with a BOM - every module still finds the patient
    (no second ID, no second anon_id column) and counts from the patient's anchor."""
    ids = tmp_path / "clinic" / "ids.csv"
    _ids(ids, [_file("GLKFXILD", "upper", "0001"), _anchor("GLKFXILD", "2026-01-05")], encoding="utf-8-sig")
    anon, days = _run(module, tmp_path, ids, raw)
    assert anon == "GLKFXILD" and days == (DATES[module] - dt.date(2026, 1, 5)).days
    header = next(csv.reader(io.StringIO(ids.read_text(encoding="utf-8-sig"))))
    assert header == CT.MAPPING_FIELDS
    assert len([r for r in _rows(ids) if r["jaw"] == "anchor"]) == 1


@pytest.mark.parametrize("module", EVERY)
def test_a_link_to_the_table_stays_a_link(tmp_path, raw, module):
    """Recheck N6: when ids.csv is a symbolic link to the table, a module that adds the anchor column rewrites the
    table it points to - the link stays, the shared table does not fork - and its lock sits next to that table."""
    vault = tmp_path / "vault" / "ids.csv"
    _ids(vault, [_file("GLKFXILD", "upper", "0001")], fields=CT.MAPPING_FIELDS[:6])      # a table of an earlier version
    ids = tmp_path / "clinic" / "ids.csv"
    ids.parent.mkdir()
    ids.symlink_to(vault)
    anon, days = _run(module, tmp_path, ids, raw)
    assert ids.is_symlink() and ids.resolve() == vault.resolve() and anon == "GLKFXILD" and days == 0
    table = _rows(vault)
    assert list(table[0]) == CT.MAPPING_FIELDS and CT.read_anchors(table) == {"GLKFXILD": DATES[module]}
    assert not list(tmp_path.glob("*/ids.csv.lock"))


@pytest.mark.parametrize("lock, error", [(CT.table_lock, CT.AnchorError), (SEG.table_lock, SEG.AnonymizeError),
                                         (CEPH.table_lock, CEPH.DeidError), (PHOTO.table_lock, PHOTO.DeidError),
                                         (FACE.table_lock, FACE.DeidError)])
def test_the_locks_behave_alike(tmp_path, lock, error, monkeypatch):
    """Recheck N3: a lock whose content cannot be written is not left behind (every later run would be refused); a run
    removes only its own lock (one deleted by hand and taken by another run stays); a held lock stops a second run."""
    import os

    ids = tmp_path / "clinic" / "ids.csv"
    held = ids.with_name("ids.csv.lock")

    def full(fd, data):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "write", full)
    with pytest.raises(OSError):
        with lock(ids, "tool"):
            pass
    monkeypatch.undo()
    assert not held.exists()
    with lock(ids, "tool"):
        assert "token" in held.read_text(encoding="utf-8")
        with pytest.raises(error, match="another run|інший запуск"):
            with lock(ids, "second"):
                pass
        held.unlink()                                       # deleted by hand while this run goes on ...
        held.write_text("another run pid 2 token 0123456789abcdef\n", encoding="utf-8")       # ... and taken
    assert held.read_text(encoding="utf-8").startswith("another run")
    held.unlink()
    with lock(ids, "tool"):
        pass
    assert not held.exists()


@pytest.mark.parametrize("module", EVERY)
def test_a_table_broken_during_the_run_stops_every_module(tmp_path, raw, module, monkeypatch):
    """Recheck N2: the table gets two anchors of the patient while a module runs (after it read the table) - the
    module stops the whole run and says the table changed during it (not "nothing was written")."""
    mod, _, discover, error = MODULES[module]
    ids = tmp_path / "clinic" / "ids.csv"
    _ids(ids, [_file("GLKFXILD", "upper", "0001")])
    real, done = getattr(mod, discover), []

    def listing(*a, **k):
        if not done:
            done.append(1)
            with open(ids, "a", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=CT.MAPPING_FIELDS)
                w.writerows([_anchor("GLKFXILD", "2026-01-01"), _anchor("GLKFXILD", "2026-02-01")])
        return real(*a, **k)

    monkeypatch.setattr(mod, discover, listing)
    with pytest.raises(error, match="changed during this run|змінилася під час запуску"):
        _run(module, tmp_path, ids, raw)
    assert _nothing_of(tmp_path / f"share_{module}")
