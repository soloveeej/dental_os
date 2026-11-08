import csv

import pytest
import struct

import numpy as np

from alignerseg.anonymize import anonymize_folder
from alignerseg.io import load_mesh


def _write_named_stl(path, name: bytes):
    V = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], dtype=np.float32) * 5
    F = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]])
    with open(path, "wb") as fh:
        fh.write(name.ljust(80, b" "))
        fh.write(struct.pack("<I", len(F)))
        for f in F:
            fh.write(struct.pack("<3f", 0, 0, 1))
            for v in V[f]:
                fh.write(struct.pack("<3f", *v))
            fh.write(b"\x00\x00")


def test_anonymize_strips_names_and_keeps_mapping_outside(tmp_path):
    src = tmp_path / "exports"
    case = src / "Shevchenko Taras 1814-03-09"
    case.mkdir(parents=True)
    _write_named_stl(case / "Shevchenko_UpperJaw.stl", b"Patient: Shevchenko Taras DOB 1814-03-09")
    _write_named_stl(case / "Shevchenko_LowerJaw.stl", b"Patient: Shevchenko Taras DOB 1814-03-09 (lower)")
    _write_named_stl(case / "Shevchenko_Bite.stl", b"Patient: Shevchenko")
    dst, mapping = tmp_path / "share", tmp_path / "private" / "mapping.csv"
    rows = anonymize_folder(src, dst, mapping)
    files = sorted(p.name for p in dst.glob("*.ply"))
    assert len(files) == 2 and {f.split("_")[1] for f in files} == {"upper.ply", "lower.ply"}
    assert len({f.split("_")[0] for f in files}) == 1          # same anonymous ID for both jaws
    for p in dst.iterdir():
        blob = p.read_bytes()
        assert b"Shevchenko" not in blob and b"1814" not in blob and b"comment" not in blob
    with open(mapping, encoding="utf-8") as fh:
        m = list(csv.DictReader(fh))
    assert len(m) == 2 and "Shevchenko" in m[0]["source"]
    mesh = load_mesh(dst / files[0])
    assert len(mesh.faces) == 4
    # a second run keeps the same ID for the same case
    anonymize_folder(src, tmp_path / "share2", mapping)
    assert sorted(p.name for p in (tmp_path / "share2").glob("*.ply")) == files
    assert any("bite" in r["warnings"] for r in rows)


# ---------------------------------------------------------------- Primescan exports, visits, IDs
import datetime as dt
from pathlib import Path
import io
import zipfile

from alignerseg.anonymize import find_date, parse_scan_name


def _stl_bytes(name: bytes = b"solid") -> bytes:
    buf = io.BytesIO()
    V = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], dtype=np.float32) * 6
    F = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]])
    buf.write(name.ljust(80, b" "))
    buf.write(struct.pack("<I", len(F)))
    for f in F:
        buf.write(struct.pack("<3f", 0, 0, 1))
        for v in V[f] + np.random.default_rng(len(name)).normal(0, 0.01, 3):
            buf.write(struct.pack("<3f", *v))
        buf.write(b"\x00\x00")
    return buf.getvalue()


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _files(mapping):
    """The ID table's file rows (anchor rows aside, R-ANON-07)."""
    return [r for r in _read(mapping) if r["jaw"] != "anchor"]


def _anchors(mapping):
    return {r["anon_id"]: r["anchor_date"] for r in _read(mapping) if r["jaw"] == "anchor"}


def test_find_date_and_patient_parsing():
    assert find_date("demo_20930811092448_UpperJaw")[:2] == (dt.date(2025, 8, 11), "092448")
    assert find_date("Ivanenko_2026-10-01")[0] == dt.date(2026, 10, 1)
    assert find_date("Ivanenko 01.10.2026")[0] == dt.date(2026, 10, 1)
    assert find_date("card demo") is None and find_date("born 1814-03-09") is None
    p = parse_scan_name([], "demo_20930811092448_UpperJaw")
    assert p["patient"] == "demo" and p["date"] == dt.date(2025, 8, 11)
    p = parse_scan_name(["Ivanenko_2026-10-01"], "UpperJaw")
    assert p["patient"] == "Ivanenko" and p["date"] == dt.date(2026, 10, 1)
    p = parse_scan_name(["demo", "2026-10-01"], "LowerJaw")          # patient folder / visit folder
    assert p["patient"] == "demo" and p["date"] == dt.date(2026, 10, 1)
    p = parse_scan_name(["october"], "demob_20940529121627_LowerJaw")  # Primescan name wins
    assert p["patient"] == "demob"
    p = parse_scan_name([], "20250811092448_UpperJaw")                # no patient words at all
    assert p["patient"] == parse_scan_name([], "20250811092448_LowerJaw")["patient"]
    p = parse_scan_name(["x"], "P-0042_upper", patient_regex=r"P-(?P<patient>\d+)")
    assert p["patient"] == "0042"


def test_primescan_visits_share_one_id_and_only_days_leave(tmp_path):
    src = tmp_path / "exports"
    src.mkdir()
    for ts in ("20250811092448", "20260115103000"):
        for jaw in ("UpperJaw", "LowerJaw"):
            (src / f"demo_{ts}_{jaw}.stl").write_bytes(_stl_bytes(f"demo {ts} {jaw}".encode()))
    (src / "demo_20930811092448_Buccal.stl").write_bytes(_stl_bytes(b"bite"))
    (src / "demob_20940529121627_LowerJaw.stl").write_bytes(_stl_bytes(b"demob"))
    dst, mapping = tmp_path / "share", tmp_path / "clinic" / "ids.csv"
    rows = anonymize_folder(src, dst, mapping)
    man = {r["file"]: r for r in _read(dst / "manifest.csv")}
    ids = {f.split("_")[0] for f in man if f.endswith(("upper.ply", "lower.ply", "upper2.ply", "lower2.ply"))}
    assert len(ids) == 2
    pid = next(r["anon_id"] for r in _read(mapping) if r["case"] == "demo")
    assert {f"{pid}_{t}.ply" for t in ("upper", "lower", "upper2", "lower2")} <= set(man)
    assert man[f"{pid}_upper2.ply"]["visit"] == "2" and man[f"{pid}_upper2.ply"]["days_from_anchor"] == "157"
    assert man[f"{pid}_lower.ply"]["days_from_anchor"] == "0"
    assert _anchors(mapping)[pid] == "2025-08-11"                  # the first registered dated scan
    assert any("bite" in r.get("warnings", "") for r in rows)
    for p in dst.iterdir():                    # nothing identifying leaves the clinic
        blob = p.read_bytes()
        assert b"20250811" not in blob and b"2026-01-15" not in blob and b"Buccal" not in blob
    priv = _read(mapping.with_name("scans_private.csv"))
    assert {r["scan_date"] for r in priv if r["anon_id"] == pid} == {"2025-08-11", "2026-01-15"}
    # a second run adds nothing; a later visit gets the next number
    anonymize_folder(src, dst, mapping)
    assert len(_files(mapping)) == 5 and len(_read(mapping.with_name("scans_private.csv"))) == 5
    assert len(_anchors(mapping)) == 2
    (src / "demo_20940601090000_UpperJaw.stl").write_bytes(_stl_bytes(b"demo third"))
    anonymize_folder(src, dst, mapping)
    man = {r["file"]: r for r in _read(dst / "manifest.csv")}
    assert man[f"{pid}_upper3.ply"]["visit"] == "3" and len(_files(mapping)) == 6
    assert (dst / f"{pid}_upper3.ply").exists() and len(list(dst.glob("*.ply"))) == 6


def test_same_id_as_cbct_and_as_the_first_tool_version(tmp_path):
    src = tmp_path / "exports"
    src.mkdir()
    (src / "demo_20930811092448_UpperJaw.stl").write_bytes(_stl_bytes(b"a"))
    (src / "democ_20930901100000_LowerJaw.stl").write_bytes(_stl_bytes(b"b"))
    mapping = tmp_path / "clinic" / "ids.csv"
    mapping.parent.mkdir()
    with open(mapping, "w", newline="") as fh:   # written by dentalct and by the first version
        w = csv.DictWriter(fh, fieldnames=["anon_id", "jaw", "case", "source", "sha256", "anonymized_at"])
        w.writeheader()
        w.writerow(dict(anon_id="GLKFXILD", jaw="cbct", case="demo", source="x", sha256="1", anonymized_at="t"))
        w.writerow(dict(anon_id="OLDID042", jaw="upper", case="0042 20250901100000", source="y",
                        sha256="2", anonymized_at="t"))
    anonymize_folder(src, tmp_path / "share", mapping)
    files = sorted(p.name for p in (tmp_path / "share").glob("*.ply"))
    assert files == ["GLKFXILD_upper.ply", "OLDID042_lower.ply"]
    assert list(csv.reader(open(mapping)))[0] == ["anon_id", "jaw", "case", "source", "sha256", "anonymized_at",
                                                  "anchor_date"]                 # the column added once (G-36)
    assert _read(mapping)[0]["anchor_date"] == "" and _read(mapping)[0]["case"] == "demo"


def test_zip_exports_and_mapping_must_stay_private(tmp_path):
    src = tmp_path / "exports"
    src.mkdir()
    with zipfile.ZipFile(src / "dscore_download.zip", "w") as z:
        z.writestr("Petrenko_2026-03-01/UpperJaw.stl", _stl_bytes(b"Petrenko"))
        z.writestr("Petrenko_2026-03-01/LowerJaw.stl", _stl_bytes(b"Petrenko2"))
        z.writestr("Sydorenko 2026-04-02/Maxilla.stl", _stl_bytes(b"Sydorenko"))
        z.writestr("__MACOSX/Petrenko_2026-03-01/._UpperJaw.stl", b"junk")
        z.writestr("Petrenko_2026-03-01/report.pdf", b"%PDF")
    dst = tmp_path / "share"
    anonymize_folder(src, dst, tmp_path / "clinic" / "ids.csv")
    files = sorted(p.name for p in dst.glob("*.ply"))
    assert len(files) == 3 and len({f.split("_")[0] for f in files}) == 2
    for p in dst.iterdir():
        assert b"Petrenko" not in p.read_bytes() and b"Sydorenko" not in p.read_bytes()
    with pytest.raises(ValueError):
        anonymize_folder(src, dst, dst / "ids.csv")


def test_same_scan_in_two_formats_is_kept_once(tmp_path):
    from alignerseg.io import save_ply

    src = tmp_path / "exports"
    src.mkdir()
    (src / "demo_20930811092448_UpperJaw.stl").write_bytes(_stl_bytes(b"u"))
    V = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], dtype=float) * 6
    save_ply(src / "demo_20930811092448_UpperJaw.ply", V, np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]]))
    rows = anonymize_folder(src, tmp_path / "share", tmp_path / "clinic" / "ids.csv")
    assert len(list((tmp_path / "share").glob("*.ply"))) == 1
    assert any("also exported as .ply" in r.get("warnings", "") for r in rows)


def test_several_sources_are_one_archive(tmp_path):
    from alignerseg.anonymize import summarize

    drive, nas = tmp_path / "drive", tmp_path / "nas" / "2026"
    drive.mkdir()
    nas.mkdir(parents=True)
    (drive / "demo_20930811092448_UpperJaw.stl").write_bytes(_stl_bytes(b"d1"))
    (drive / "demo_20930811092448_LowerJaw.stl").write_bytes(_stl_bytes(b"d2"))
    (nas / "demo_20940115103000_UpperJaw.stl").write_bytes(_stl_bytes(b"n1"))
    (nas / "demob_20940529121627_UpperJaw.stl").write_bytes(_stl_bytes(b"n2"))
    (nas / "copy_of_demo_20930811092448_UpperJaw.stl").write_bytes(_stl_bytes(b"d1"))  # same file again
    rows = anonymize_folder([drive, tmp_path / "nas"], tmp_path / "share", tmp_path / "clinic" / "ids.csv")
    s = summarize(rows)
    assert s["patients"] == 2 and s["patients_with_2plus_visits"] == 1 and s["pairs_90_days_plus"] == 1
    assert s["median_span_days"] == 157 and s["upper"] == 3
    assert len(list((tmp_path / "share").glob("*.ply"))) == 4
    dry = anonymize_folder([drive], tmp_path / "share2", tmp_path / "clinic2" / "ids.csv", dry_run=True)
    assert summarize(dry)["scans"] == 2 and not (tmp_path / "share2").exists()


def test_fingerprint_is_the_same_from_disk_and_from_bytes(tmp_path):
    from alignerseg.anonymize import ScanFile, quick_from_bytes

    big = bytes(range(256)) * 2000                         # > 128 KB: head + tail
    (tmp_path / "a.stl").write_bytes(big)
    f = ScanFile(str(tmp_path / "a.stl"), [], "a", ".stl")
    assert f.quick_key() == quick_from_bytes(big, zipped=False)
    with zipfile.ZipFile(tmp_path / "x.zip", "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("case/a.stl", big)
    m = ScanFile(f"{tmp_path / 'x.zip'}::case/a.stl", ["x", "case"], "a", ".stl",
                 zip_path=tmp_path / "x.zip", member="case/a.stl")
    assert m.quick_key() == quick_from_bytes(big, zipped=True)


def test_real_export_quirks(tmp_path):
    """Names as they come from the clinic's Google Drive / NAS exports."""
    from alignerseg.anonymize import summarize

    src = tmp_path / "exports"
    src.mkdir()
    files = {
        "Ivanenko_20900922113706_LowerJaw.stl": b"d1",            # one session, two spellings
        "Іваненко_20900922113706_UpperJaw.stl": b"d2",
        "demoimplant_20940515150546_GingivaMaskUpper.stl": b"g",          # implant gingiva mask: skipped
        "demoimplant_20940515150546_UpperJaw.stl": b"u",
        "democopy_20930717124257_LowerJaw.stl": b"l",
        "democopy_20930717124257_LowerJaw(1).stl": b"l",               # browser copy, same content
        "А.Б._20930922092548_UpperJaw.stl": b"t1",                 # 09:25 upper alone (a rescan)
        "А.Б._20930922104438_LowerJaw.stl": b"t2",                 # 10:44 both jaws: one session
        "А.Б._20930922104438_UpperJaw.stl": b"t3",
        "В.Г._20931105093442_LowerJaw.stl": b"r1",                 # lower in the morning,
        "В.Г._20931105150717_UpperJaw.stl": b"r2",                 # upper after lunch: one visit
    }
    for name, tag in files.items():
        (src / name).write_bytes(_stl_bytes(tag))
    rows = anonymize_folder(src, tmp_path / "share", tmp_path / "clinic" / "ids.csv")
    priv = _read(tmp_path / "clinic" / "scans_private.csv")
    by_src = {Path(r["source"]).name: r for r in priv}
    assert by_src["Ivanenko_20900922113706_LowerJaw.stl"]["anon_id"] == \
        by_src["Іваненко_20900922113706_UpperJaw.stl"]["anon_id"]
    assert "demoimplant_20940515150546_GingivaMaskUpper.stl" not in by_src
    assert "democopy_20930717124257_LowerJaw(1).stl" not in by_src
    tm = {n: r for n, r in by_src.items() if n.startswith("А.Б.")}
    assert tm["А.Б._20930922092548_UpperJaw.stl"]["tag"] == "upper"
    assert {tm["А.Б._20930922104438_LowerJaw.stl"]["tag"], tm["А.Б._20930922104438_UpperJaw.stl"]["tag"]} \
        == {"lower2", "upper2"}
    rm = {n: r for n, r in by_src.items() if n.startswith("В.Г.")}
    assert {r["tag"] for r in rm.values()} == {"upper", "lower"}
    s = summarize(rows)
    assert s["scans"] == 9 and s["initials_only"] == 2


def test_same_name_in_two_folders_is_compared_by_content(tmp_path):
    a, b = tmp_path / "drive", tmp_path / "nas"
    a.mkdir()
    b.mkdir()
    (a / "demof_20931201090546_LowerJaw.stl").write_bytes(_stl_bytes(b"x"))
    (b / "demof_20931201090546_LowerJaw.stl").write_bytes(_stl_bytes(b"x"))       # the same file
    (a / "demof_20931201090546_UpperJaw.stl").write_bytes(_stl_bytes(b"u1"))
    (b / "demof_20931201090546_UpperJaw.stl").write_bytes(_stl_bytes(b"u2"))      # re-exported, differs
    rows = anonymize_folder([a, b], tmp_path / "share", tmp_path / "clinic" / "ids.csv")
    assert sorted(p.name.split("_")[1] for p in (tmp_path / "share").glob("*.ply")) == \
        ["lower.ply", "upper.ply", "upper2.ply"]
    assert not any("exported as" in r.get("warnings", "") for r in rows)


def test_a_stopped_run_continues_without_losing_anything(tmp_path):
    src = tmp_path / "exports"
    src.mkdir()
    for k in range(6):
        for jaw in ("UpperJaw", "LowerJaw"):
            (src / f"{1000 + k}_2025081{k}092448_{jaw}.stl").write_bytes(_stl_bytes(f"{k}{jaw}".encode()))
    dst, mapping = tmp_path / "share", tmp_path / "clinic" / "ids.csv"
    rows = anonymize_folder(src, dst, mapping, max_minutes=0)       # stops at the first session
    assert any(r.get("_stopped") for r in rows)
    n_first = len(list(dst.glob("*.ply")))
    assert n_first < 12
    # a run killed between a PLY and its table row: the orphan PLY is simply rewritten
    rows = anonymize_folder(src, dst, mapping)
    assert not any(r.get("_stopped") for r in rows)
    assert len(list(dst.glob("*.ply"))) == 12 and len(_files(mapping)) == 12
    man = _read(dst / "manifest.csv")
    assert len(man) == 12 and all(r["n_faces"] for r in man)
    assert not list(dst.glob(".tmp_*"))


# ---------------------------------------------------------------- the shared anchor date (R-ANON-07, G-36)
def _table(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["anon_id", "jaw", "case", "source", "sha256", "anonymized_at",
                                           "anchor_date"])
        w.writeheader()
        w.writerows(rows)


def test_days_count_from_the_anchor_and_an_older_scan_never_moves_them(tmp_path):
    """G-36: the anchor is the first registered dated scan; an older scan found in a later run gets negative
    days, the days already written stay, and the anchor row is written once."""
    src1, src2 = tmp_path / "drive", tmp_path / "nas"
    src1.mkdir()
    src2.mkdir()
    (src1 / "demo_20940115103000_UpperJaw.stl").write_bytes(_stl_bytes(b"late"))
    dst, mapping = tmp_path / "share", tmp_path / "clinic" / "ids.csv"
    anonymize_folder(src1, dst, mapping)
    pid = _files(mapping)[0]["anon_id"]
    assert _anchors(mapping) == {pid: "2026-01-15"}
    (src2 / "demo_20930811092448_LowerJaw.stl").write_bytes(_stl_bytes(b"early"))
    anonymize_folder([src1, src2], dst, mapping)
    man = {r["file"]: r for r in _read(dst / "manifest.csv")}
    assert {f: r["days_from_anchor"] for f, r in man.items()} == {f"{pid}_upper.ply": "0", f"{pid}_lower2.ply": "-157"}
    assert _anchors(mapping) == {pid: "2026-01-15"} and len(_read(mapping)) == 3
    for p in dst.iterdir():
        assert b"2026-01-15" not in p.read_bytes() and b"20260115" not in p.read_bytes()


def test_an_anchor_set_by_another_module_is_used(tmp_path):
    """The CBCT came first: dentalct wrote the patient's row and anchor; the scans count from that date."""
    src = tmp_path / "exports"
    src.mkdir()
    (src / "demo_20940310092448_UpperJaw.stl").write_bytes(_stl_bytes(b"a"))
    mapping = tmp_path / "clinic" / "ids.csv"
    _table(mapping, [dict(anon_id="GLKFXILD", jaw="cbct", case="demo", source="x", sha256="1", anonymized_at="t",
                          anchor_date=""),
                     dict(anon_id="GLKFXILD", jaw="anchor", case="", source="dentalct", sha256="", anonymized_at="t",
                          anchor_date="2026-03-01")])
    anonymize_folder(src, tmp_path / "share", mapping)
    man = _read(tmp_path / "share" / "manifest.csv")
    assert [(r["file"], r["days_from_anchor"]) for r in man] == [("GLKFXILD_upper.ply", "9")]
    assert _anchors(mapping) == {"GLKFXILD": "2026-03-01"}


@pytest.mark.parametrize("bad", [
    [dict(anon_id="GLKFXILD", jaw="anchor", anchor_date="2026-03-01"),
     dict(anon_id="GLKFXILD", jaw="anchor", anchor_date="2026-03-02")],
    [dict(anon_id="GLKFXILD", jaw="anchor", anchor_date="01.03.2026")],
    [dict(anon_id="GLKFXILD", jaw="cbct", case="demo", anchor_date="2026-03-01")]])
def test_a_table_whose_anchors_cannot_be_trusted_stops_everything(tmp_path, bad):
    from alignerseg.anonymize import AnonymizeError

    src = tmp_path / "exports"
    src.mkdir()
    (src / "demo_20940310092448_UpperJaw.stl").write_bytes(_stl_bytes(b"a"))
    mapping = tmp_path / "clinic" / "ids.csv"
    _table(mapping, [{"case": "", "source": "", "sha256": "", "anonymized_at": "t", **r} for r in bad])
    before = mapping.read_bytes()
    with pytest.raises(AnonymizeError, match="fix the table by hand"):
        anonymize_folder(src, tmp_path / "share", mapping)
    assert mapping.read_bytes() == before and not (tmp_path / "share").exists()


def test_an_earlier_manifest_is_rewritten_with_days_from_the_anchor(tmp_path):
    """G-36: a manifest of an earlier version (days_from_first_scan) is rewritten whole on the next run - no row
    keeps a day counted from another date; the earlier table gets its column and the patient's anchor."""
    src = tmp_path / "exports"
    src.mkdir()
    for ts in ("20250811092448", "20260115103000"):
        (src / f"demo_{ts}_UpperJaw.stl").write_bytes(_stl_bytes(ts.encode()))
    dst, mapping = tmp_path / "share", tmp_path / "clinic" / "ids.csv"
    anonymize_folder(src, dst, mapping)
    rows = _read(dst / "manifest.csv")                        # as the earlier version wrote them
    fields = ["days_from_first_scan" if k == "days_from_anchor" else k for k in rows[0]]
    for r in rows:
        r["days_from_first_scan"] = "999"
        r.pop("days_from_anchor")
    with open(dst / "manifest.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    table = [{k: v for k, v in r.items() if k != "anchor_date"} for r in _files(mapping)]
    with open(mapping, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    anonymize_folder(src, dst, mapping)                       # nothing new: the manifest is rewritten
    man = _read(dst / "manifest.csv")
    assert "days_from_first_scan" not in man[0] and sorted(r["days_from_anchor"] for r in man) == ["0", "157"]
    pid = man[0]["anon_id"]
    assert _anchors(mapping) == {pid: "2025-08-11"}


def test_one_run_at_a_time_on_the_shared_table(tmp_path):
    """R-ANON-07 review S2: while another run holds the ID table (its lock file next to it), a run stops before it
    reads or writes anything; a normal run leaves no lock behind."""
    from alignerseg.anonymize import AnonymizeError

    src = tmp_path / "exports"
    src.mkdir()
    (src / "demo_20940310092448_UpperJaw.stl").write_bytes(_stl_bytes(b"a"))
    mapping = tmp_path / "clinic" / "ids.csv"
    _table(mapping, [dict(anon_id="GLKFXILD", jaw="cbct", case="demo", source="x", sha256="1", anonymized_at="t",
                          anchor_date="")])
    lock = mapping.with_name("ids.csv.lock")
    lock.write_text("dentalct anonymize pid 1")
    before = mapping.read_bytes()
    with pytest.raises(AnonymizeError, match="another run is writing"):
        anonymize_folder(src, tmp_path / "share", mapping)
    assert mapping.read_bytes() == before and lock.exists() and not (tmp_path / "share").exists()
    lock.unlink()
    anonymize_folder(src, tmp_path / "share", mapping)
    assert not lock.exists() and _anchors(mapping) == {"GLKFXILD": "2026-03-10"}


def test_a_race_for_the_anchor_stops_the_run_and_keeps_what_was_done(tmp_path, monkeypatch):
    """R-ANON-07 recheck N2, R4: another run sets the patient's anchor while this run appends its own - this run's row
    is not added (one anchor stays: the other's), the whole run stops before the patient's scan is written, and the
    scans done before keep their manifest rows."""
    import alignerseg.anonymize as A
    from alignerseg.anonymize import AnonymizeError

    src = tmp_path / "exports"
    src.mkdir()
    (src / "democ_20940101092448_UpperJaw.stl").write_bytes(_stl_bytes(b"new patient"))
    (src / "demo_20940310092448_UpperJaw.stl").write_bytes(_stl_bytes(b"known patient"))
    dst, mapping = tmp_path / "share", tmp_path / "clinic" / "ids.csv"
    _table(mapping, [dict(anon_id="GLKFXILD", jaw="cbct", case="demo", source="x", sha256="1", anonymized_at="t",
                          anchor_date="")])
    real = A._append_csv

    def racing(path, fields, rows, key=None):
        if rows and rows[0].get("jaw") == "anchor" and rows[0]["anon_id"] == "GLKFXILD":   # another writer first
            real(path, fields, [dict(anon_id="GLKFXILD", jaw="anchor", case="", source="someone", sha256="",
                                     anonymized_at="t", anchor_date="2025-08-11")])
        return real(path, fields, rows, key=key)

    monkeypatch.setattr(A, "_append_csv", racing)
    with pytest.raises(AnonymizeError, match="at the same time"):
        anonymize_folder(src, dst, mapping)
    anchors = _anchors(mapping)
    assert anchors["GLKFXILD"] == "2025-08-11" and len([r for r in _read(mapping) if r["jaw"] == "anchor"]) == 2
    assert not (dst / "GLKFXILD_upper.ply").exists()
    assert [r["jaw"] for r in _files(mapping) if r["anon_id"] == "GLKFXILD"] == ["cbct"]
    (done,) = _read(dst / "manifest.csv")
    assert done["anon_id"] != "GLKFXILD" and done["days_from_anchor"] == "0" and (dst / done["file"]).exists()
    assert not mapping.with_name("ids.csv.lock").exists()
    monkeypatch.undo()
    anonymize_folder(src, dst, mapping)                       # the next run counts from the table's anchor
    man = {r["file"]: r["days_from_anchor"] for r in _read(dst / "manifest.csv")}
    assert man["GLKFXILD_upper.ply"] == str((dt.date(2026, 3, 10) - dt.date(2025, 8, 11)).days)


def test_the_table_is_rewritten_whole_or_not_at_all(tmp_path, monkeypatch):
    """R-ANON-07 review M6 (recheck S6): a table of an earlier version gets its new column through a temporary file -
    a run that fails while rewriting it leaves the table as it was."""
    import alignerseg.anonymize as A

    src = tmp_path / "exports"
    src.mkdir()
    (src / "demo_20940310092448_UpperJaw.stl").write_bytes(_stl_bytes(b"a"))
    mapping = tmp_path / "clinic" / "ids.csv"
    mapping.parent.mkdir()
    with open(mapping, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["anon_id", "jaw", "case", "source", "sha256", "anonymized_at"])
        w.writeheader()
        w.writerow(dict(anon_id="GLKFXILD", jaw="cbct", case="demo", source="x", sha256="1", anonymized_at="t"))
    before = mapping.read_bytes()

    class DiskFull(csv.DictWriter):
        def writerows(self, rows):
            raise OSError("no space left on device")

    monkeypatch.setattr(A.csv, "DictWriter", DiskFull)
    with pytest.raises(OSError):
        anonymize_folder(src, tmp_path / "share", mapping)
    assert mapping.read_bytes() == before
