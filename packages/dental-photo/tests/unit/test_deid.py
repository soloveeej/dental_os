"""`photoanalysis import` (photoanalysis.deid; photo audit P2-01 and P2-04, the platform's request ЗК-10): de-identified
copies made in the clinic - the JPEG data kept bit for bit, every metadata segment replaced by the orientation and the
technical tags; other formats as an upright PNG - the shared ID table, the patient's anchor and days_from_anchor in the
manifest that the case file reads. The anchor's rules against the other modules: tests/test_anchor_contract.py."""
import csv
import datetime as dt
import io
import struct

import numpy as np
import pytest
import yaml
from PIL import Image, ImageCms

from photoanalysis import deid as D
from photoanalysis.cli import main
from photoanalysis.pipeline.case_file import load_case

DAY = dt.date(2096, 5, 3)          # synthetic dates (repository rule: years 2090-2099)
OWNER, SERIAL, COMMENT = "Owner Surname", "SN7711", b"card 0042 Surname"
XMP = b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta><dc:creator>Surname</dc:creator></x:xmpmeta>"
IPTC = b"Photoshop 3.0\x008BIM\x04\x04\x00\x00\x00\x00\x00\x0c\x1c\x02\x50\x00\x07Surname"


def _segment(marker: int, payload: bytes) -> bytes:
    return bytes([0xFF, marker]) + struct.pack(">H", len(payload) + 2) + payload


def camera_jpeg(day=DAY, orientation=6, size=(80, 60), seed=1, extra=True) -> bytes:
    """A JPEG as a camera and a photo manager leave it: EXIF with dates, GPS, serial and owner, an ICC profile, a
    comment, XMP and IPTC."""
    rng = np.random.default_rng(seed)
    img = Image.fromarray(rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8))
    exif = Image.Exif()
    exif[0x010F], exif[0x0110], exif[0x0112] = "NIKON CORPORATION", "NIKON D750", orientation
    if day is not None:
        exif[0x0132] = f"{day:%Y:%m:%d} 10:00:00"
    exif[0x013B] = OWNER
    sub = exif.get_ifd(0x8769)
    if day is not None:
        sub[0x9003] = f"{day:%Y:%m:%d} 09:30:00"
    sub[0x920A], sub[0xA405], sub[0xA431], sub[0xA430] = 105.0, 105, SERIAL, OWNER
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2] = "N", (50.0, 55.0, 0.0)
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90, exif=exif.tobytes(), icc_profile=icc, comment=COMMENT)
    raw = buf.getvalue()
    if extra:
        raw = raw[:2] + _segment(0xE1, XMP) + _segment(0xED, IPTC) + raw[2:]
    return raw


def _scan_data(raw: bytes) -> bytes:
    """The compressed image data: from the first SOS to the first EOI."""
    return raw[raw.index(b"\xff\xda"):raw.index(b"\xff\xd9") + 2]


def _rows(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def test_a_jpeg_keeps_its_image_data_and_loses_its_metadata():
    raw = camera_jpeg()
    c = D.de_identified_copy(raw)
    assert c.fmt == "jpg" and c.orientation == 6 and c.taken == dt.datetime(2096, 5, 3, 9, 30)
    assert (c.make, c.model, c.focal_mm, c.focal_35mm, c.serial) == ("NIKON CORPORATION", "NIKON D750", 105.0, 105.0,
                                                                      SERIAL)
    for leak in (b"2096", SERIAL.encode(), b"Surname", b"Owner", COMMENT, b"xap/1.0", b"8BIM", b"Photoshop"):
        assert leak not in c.data, leak
    assert _scan_data(c.data) == _scan_data(raw)                        # the image data bit for bit
    out = Image.open(io.BytesIO(c.data))
    assert np.array_equal(np.asarray(out), np.asarray(Image.open(io.BytesIO(raw))))
    exif = out.getexif()
    assert exif.get(0x0112) == 6 and exif.get(0x0110) == "NIKON D750" and float(exif.get(0x920A)) == 105.0
    assert not set(exif) & {0x0132, 0x013B, 0x8825, 0x8769} and out.info.get("icc_profile")
    assert "comment" not in out.info


def test_an_mpo_keeps_only_its_first_image():
    """A second image after the first EOI (MPO: a camera's preview or the other eye) and its MPF index go."""
    raw = camera_jpeg(extra=False)
    mpf = _segment(0xE2, b"MPF\x00" + b"\x00" * 16)
    second = camera_jpeg(seed=9, extra=False)
    c = D.de_identified_copy(raw[:2] + mpf + raw[2:] + second)
    assert c.data.endswith(b"\xff\xd9") and c.data.count(b"\xff\xd8") == 1 and b"MPF\x00" not in c.data


@pytest.mark.parametrize("fmt", ["PNG", "TIFF"])
def test_other_formats_become_an_upright_png(fmt):
    rng = np.random.default_rng(3)
    img = Image.fromarray(rng.integers(0, 255, (30, 50, 3), dtype=np.uint8))
    exif = Image.Exif()
    exif[0x0112], exif[0x0132], exif[0x0110] = 6, f"{DAY:%Y:%m:%d} 10:00:00", "NIKON D750"
    buf = io.BytesIO()
    img.save(buf, fmt, exif=exif.tobytes())
    c = D.de_identified_copy(buf.getvalue())
    out = Image.open(io.BytesIO(c.data))
    assert c.fmt == "png" and out.format == "PNG" and (c.width, c.height) == (30, 50) and c.orientation == 1
    from PIL import ImageOps
    assert np.array_equal(np.asarray(out), np.asarray(ImageOps.exif_transpose(Image.open(io.BytesIO(buf.getvalue())))))
    assert b"2096" not in c.data and out.getexif().get(0x0112) is None and out.getexif().get(0x0110) == "NIKON D750"


def test_what_is_not_an_image_is_refused():
    with pytest.raises(D.DeidError) as e:
        D.de_identified_copy(b"not an image at all")
    assert e.value.code == "not_an_image"
    with pytest.raises(D.DeidError):
        D.strip_jpeg(camera_jpeg()[:400], None)                         # cut off before its image data ends


def _export(tmp_path, cases: dict) -> tuple:
    src = tmp_path / "export"
    for case, photos in cases.items():
        (src / case).mkdir(parents=True)
        for name, data in photos.items():
            (src / case / name).parent.mkdir(parents=True, exist_ok=True)
            (src / case / name).write_bytes(data)
    return src, tmp_path / "share", tmp_path / "clinic" / "ids.csv"


def _ids(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=D.MAPPING_FIELDS)
        w.writeheader()
        w.writerows(rows)


def test_days_count_from_the_patients_anchor_and_the_id_follows_the_case(tmp_path):
    src, dst, ids = _export(tmp_path, {
        "0001": {"DSC_1.JPG": camera_jpeg(dt.date(2096, 5, 15)), "sub/DSC_2.JPG": camera_jpeg(None, seed=2)},
        "Case 0002": {"a.jpg": camera_jpeg(dt.date(2096, 6, 10), seed=3), "b.jpg": camera_jpeg(dt.date(2096, 6, 3), seed=4),
                      "notes.txt": b"text", ".hidden.jpg": camera_jpeg(seed=5)}})
    # the scan module met patient 0001 first: its ID and its anchor
    _ids(ids, [{"anon_id": "GLKFXILD", "jaw": "upper", "case": "0001", "source": "x", "sha256": "ab",
                "anonymized_at": "t", "anchor_date": ""},
               {"anon_id": "GLKFXILD", "jaw": "anchor", "case": "", "source": "x", "sha256": "", "anonymized_at": "t",
                "anchor_date": "2096-05-05"}])
    lines = []
    s = D.import_photos(src, dst, ids, log=lines.append)
    assert s == {"imported": 4, "already": 0, "skipped": 0, "errors": 0, "cases": 2}
    man = {r["file"]: r for r in _rows(dst / "manifest_photo.csv")}
    rows = _rows(ids)
    other = next(r["anon_id"] for r in rows if r["case"] == "Case 0002")
    assert {f: m["days_from_anchor"] for f, m in man.items()} == {
        "GLKFXILD_photo.jpg": "10", "GLKFXILD_photo2.jpg": "", f"{other}_photo.jpg": "7", f"{other}_photo2.jpg": "0"}
    anchors = D.read_anchors(rows)
    assert anchors == {"GLKFXILD": dt.date(2096, 5, 5), other: dt.date(2096, 6, 3)}
    assert [r["jaw"] for r in rows if r["anon_id"] == other] == ["anchor", "photo", "photo2"]   # the anchor first
    assert not (dst / "manifest_photo.csv").read_text().count("2096")
    private = _rows(ids.with_name("photos_private.csv"))
    assert {r["capture_time"][:10] for r in private} == {"2096-05-15", "", "2096-06-10", "2096-06-03"}
    assert {r["camera_serial"] for r in private} == {SERIAL}
    for line in lines:                                           # positions, never a folder or file name
        assert "0001" not in line and "Case" not in line and "DSC" not in line
    again = D.import_photos(src, dst, ids, log=lines.append)
    assert again["imported"] == 0 and again["already"] == 4 and len(_rows(ids)) == len(rows)
    # a new photo of patient 0001 continues its tags
    (src / "0001" / "DSC_3.JPG").write_bytes(camera_jpeg(dt.date(2096, 5, 25), seed=6))
    assert D.import_photos(src, dst, ids, log=lines.append)["imported"] == 1
    man = {r["file"]: r for r in _rows(dst / "manifest_photo.csv")}
    assert man["GLKFXILD_photo3.jpg"]["days_from_anchor"] == "20" and len(man) == 5


def test_a_case_with_two_ids_is_not_imported(tmp_path):
    src, dst, ids = _export(tmp_path, {"0001": {"a.jpg": camera_jpeg()}})
    _ids(ids, [{"anon_id": a, "jaw": "upper", "case": "0001", "source": "x", "sha256": a, "anonymized_at": "t",
                "anchor_date": ""} for a in ("AAAAAAA1", "BBBBBBB2")])
    lines = []
    assert D.import_photos(src, dst, ids, log=lines.append)["errors"] == 1
    assert not dst.exists() and "2 different IDs" in lines[0]


@pytest.mark.parametrize("where", ["ids_in_share", "share_in_export", "export_in_share"])
def test_the_clinics_tables_and_the_originals_stay_out_of_the_share_folder(tmp_path, where):
    src, dst, ids = _export(tmp_path, {"0001": {"a.jpg": camera_jpeg()}})
    if where == "ids_in_share":
        ids = dst / "ids.csv"
    elif where == "share_in_export":
        dst = src / "share"
    else:
        dst = tmp_path
    with pytest.raises(D.DeidError) as e:
        D.import_photos(src, dst, ids, log=lambda *a: None)
    assert e.value.code in ("private_inside_dst", "dst_inside_src", "src_inside_dst")
    assert not ids.exists() and not ids.with_name("ids.csv.lock").exists()


def test_the_manifest_gives_the_case_file_its_days(tmp_path):
    src, dst, ids = _export(tmp_path, {"0001": {"a.jpg": camera_jpeg(dt.date(2096, 5, 3)),
                                                "b.jpg": camera_jpeg(dt.date(2096, 5, 9), seed=2)}})
    assert main(["import", str(src), str(dst), "--ids", str(ids)]) == 0
    files = sorted(p.name for p in dst.glob("*.jpg"))
    (dst / "case.yaml").write_text(yaml.safe_dump({
        "case_id": files[0].split("_")[0], "photos_manifest": "manifest_photo.csv",
        "images": [{"file": files[0], "view": "eo_frontal_smile"}, {"file": files[1], "view": "eo_frontal_rest", "day": 30}]}))
    case = load_case(dst)
    assert [i.capture_day for i in case.images] == [0, 30]


def test_the_command_stops_on_a_table_it_cannot_trust_and_names_no_file(tmp_path, capsys):
    src, dst, ids = _export(tmp_path, {"0001": {"a.jpg": camera_jpeg()}})
    _ids(ids, [{"anon_id": "GLKFXILD", "jaw": "anchor", "case": "", "source": "x", "sha256": "", "anonymized_at": "t",
                "anchor_date": d} for d in ("2096-01-01", "2096-02-02")])
    assert main(["import", str(src), str(dst), "--ids", str(ids)]) == 2
    err = capsys.readouterr().err
    assert "anchor_table" in err and str(tmp_path) not in err and not dst.exists()


def test_a_copy_that_does_not_read_back_as_the_original_is_refused(monkeypatch):
    raw = camera_jpeg()
    other = camera_jpeg(seed=7, extra=False)
    monkeypatch.setattr(D, "strip_jpeg", lambda data, exif: other)
    with pytest.raises(D.DeidError) as e:
        D.de_identified_copy(raw)
    assert e.value.code == "readback_differs"


def test_an_anchor_set_meanwhile_is_adopted_and_a_race_stops_the_run(tmp_path, monkeypatch):
    """The package's own check of two anchor rules (all of them, against the other modules: the repository's
    tests/test_anchor_contract.py)."""
    src, dst, ids = _export(tmp_path, {"0001": {"a.jpg": camera_jpeg(dt.date(2096, 5, 3))}})
    row = {"anon_id": "GLKFXILD", "jaw": "upper", "case": "0001", "source": "x", "sha256": "ab", "anonymized_at": "t",
           "anchor_date": ""}
    _ids(ids, [row])
    real = D.discover_cases

    def listing(path):                                    # another tool sets the anchor while this run lists
        with open(ids, "a", newline="", encoding="utf-8") as fh:
            csv.DictWriter(fh, fieldnames=D.MAPPING_FIELDS).writerow(D.anchor_row("GLKFXILD", dt.date(2096, 5, 1),
                                                                                   "other", "t"))
        return real(path)

    monkeypatch.setattr(D, "discover_cases", listing)
    D.import_photos(src, dst, ids, log=lambda *a: None)
    assert D.read_anchors(_rows(ids)) == {"GLKFXILD": dt.date(2096, 5, 1)}
    assert _rows(dst / "manifest_photo.csv")[0]["days_from_anchor"] == "2"
    monkeypatch.undo()
    src2, dst2, ids2 = _export(tmp_path / "second", {"0001": {"a.jpg": camera_jpeg(dt.date(2096, 5, 3))}})
    _ids(ids2, [row])
    real_append = D._append_csv

    def racing(path, fields, rows, *a, **k):              # another run writes its anchor first
        if rows and rows[0].get("jaw") == "anchor":
            real_append(path, fields, [D.anchor_row("GLKFXILD", dt.date(2090, 2, 2), "other", "t")], *a, **k)
        return real_append(path, fields, rows, *a, **k)

    monkeypatch.setattr(D, "_append_csv", racing)
    with pytest.raises(D.DeidError, match="at the same time"):
        D.import_photos(src2, dst2, ids2, log=lambda *a: None)
    assert not dst2.exists() and D.read_anchors(_rows(ids2)) == {"GLKFXILD": dt.date(2090, 2, 2)}
    assert not ids2.with_name("ids.csv.lock").exists()


def test_one_run_at_a_time(tmp_path):
    ids = tmp_path / "ids.csv"
    with D.table_lock(ids, "first"):
        with pytest.raises(D.DeidError, match="another run"):
            with D.table_lock(ids, "second"):
                pass
    assert not ids.with_name("ids.csv.lock").exists()
