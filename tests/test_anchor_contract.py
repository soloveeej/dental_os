"""R-ANON-07 (the user's decision of 08.11.2026; BT-87): one anchor date per patient in the shared ID table.

The packages exchange files only, so each keeps its own copy of the anchor rules (dentalct.anchor,
alignerseg.anonymize, dentalceph.deid).  This test holds the copies to the same results, and anonymises a scan, a
CBCT and a cephalogram of one synthetic patient separately, in different orders: the days in their outputs give the
right intervals, one anchor row is written, and a table with two different anchors stops every module."""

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
from dentalct import anchor as CT
from dentalct.anonymize import AnonymizeError as CTError
from dentalct.anonymize import anonymize_cbct
from dentalct.synthetic import PhantomConfig, make_phantom, write_dicom_series

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("ceph_dicom_synth", ROOT / "packages/dental-ceph/tests/dicom_synth.py")
SYNTH = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SYNTH)


def _anchor(anon, value):
    return {"anon_id": anon, "jaw": "anchor", "case": "", "source": "x", "sha256": "", "anonymized_at": "t",
            "anchor_date": value}


def _file(anon, jaw, case, value=""):
    return {"anon_id": anon, "jaw": jaw, "case": case, "source": "x", "sha256": anon.lower(), "anonymized_at": "t",
            "anchor_date": value}


GOOD = [[], [_file("GLKFXILD", "upper", "demo")],
        [_file("GLKFXILD", "upper", "demo"), _anchor("GLKFXILD", "2026-01-05")],
        [_anchor("GLKFXILD", "2026-01-05"), _anchor("GLKFXILD", "2026-01-05"), _file("QWERTY12", "cbct", "0042"),
         _anchor("QWERTY12", "2019-12-31")]]
BROKEN = [[_anchor("GLKFXILD", "2026-01-05"), _anchor("GLKFXILD", "2026-01-06")],
          [_anchor("GLKFXILD", "20260105")], [_anchor("GLKFXILD", "2026-02-30")], [_anchor("", "2026-01-05")],
          [_file("GLKFXILD", "cbct", "demo", "2026-01-05")]]


def test_the_three_copies_of_the_rules_agree():
    assert CT.MAPPING_FIELDS == SEG.MAPPING_FIELDS == CEPH.MAPPING_FIELDS
    assert CT.ANCHOR_TAG == SEG.ANCHOR_TAG == CEPH.ANCHOR_TAG == "anchor"
    for rows in GOOD:
        assert CT.read_anchors(rows) == SEG.read_anchors(rows) == CEPH.read_anchors(rows)
    for rows in BROKEN:
        for reader, error in ((CT.read_anchors, CT.AnchorError), (SEG.read_anchors, SEG.AnonymizeError),
                              (CEPH.read_anchors, CEPH.DeidError)):
            with pytest.raises(error):
                reader(rows)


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


DATES = {"scan": dt.date(2026, 1, 15), "cbct": dt.date(2026, 3, 10), "ceph": dt.date(2025, 12, 1)}


def _run(module, base, ids, raw):
    """Anonymise the patient's study of one module (case: card number demo) into its own folder; its days."""
    d = DATES[module]
    src, dst = base / f"export_{module}", base / f"share_{module}"
    if module == "scan":
        src.mkdir()
        (src / f"demo_{d:%Y%m%d}093000_UpperJaw.stl").write_bytes(_stl(b"scan"))
        SEG.anonymize_folder(src, dst, ids)
        (row,) = _rows(dst / "manifest.csv")
    elif module == "cbct":
        write_dicom_series(raw, src / "demo", patient_id="demo", study_date=f"{d:%Y%m%d}")
        anonymize_cbct(src, dst, ids, log=lambda *a: None)
        (row,) = _rows(dst / "manifest_cbct.csv")
        side = json.loads((dst / row["file"].replace(".nii.gz", ".json")).read_text(encoding="utf-8"))
        assert side["days_from_anchor"] == int(row["days_from_anchor"])
    else:
        (src / "demo").mkdir(parents=True)
        SYNTH.make_dicom(src / "demo" / "a.dcm", identifiers=False, extra={"StudyDate": f"{d:%Y%m%d}"})
        s = CEPH.import_images(src, dst, ids, log=lambda *a: None)
        assert s["imported"] == 1, s
        (row,) = _rows(dst / "manifest_ceph.csv")
    return row["anon_id"], int(row["days_from_anchor"])


@pytest.fixture(scope="module")
def raw():
    return make_phantom(PhantomConfig(spacing=1.0)).raw()


@pytest.mark.parametrize("order", [("cbct", "scan", "ceph"), ("scan", "ceph", "cbct"), ("ceph", "cbct", "scan")])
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
    for p in tmp_path.glob("share_*/*"):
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
        w.writerows([_file("GLKFXILD", "upper", "demo"), _anchor("GLKFXILD", "2026-01-05"),
                     _anchor("GLKFXILD", "2025-01-05")])
    before = ids.read_bytes()
    for module, error in (("scan", SEG.AnonymizeError), ("cbct", CTError), ("ceph", CEPH.DeidError)):
        with pytest.raises(error):
            _run(module, tmp_path, ids, raw)
        assert ids.read_bytes() == before and not (tmp_path / f"share_{module}").exists()
