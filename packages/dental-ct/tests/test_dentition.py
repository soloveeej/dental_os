"""Rule 3.6: the dentition check and the block of the numbering (R-QA-08, R-FUS-06, R-MIG-05; phase 2, 2.2)."""

import gzip
import json
import re

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct import labels as L
from dentalct.qa import dentition as DQ
from dentalct.synthetic import PhantomConfig, make_phantom

GERMS = (33, 35, 43, 45)


@pytest.fixture(scope="module")
def permanent():
    return make_phantom(PhantomConfig(spacing=0.6))


@pytest.fixture(scope="module")
def mixed():
    """Successor germs under four lower teeth, labelled like the teeth above them (the model has no primary
    classes): two signs at once - germs, and nine tooth objects in the lower left quadrant."""
    return make_phantom(PhantomConfig(spacing=0.6, germs=GERMS))


def _relabel(img: sitk.Image, fn) -> sitk.Image:
    out = sitk.GetImageFromArray(fn(sitk.GetArrayFromImage(img).copy()).astype(np.uint8))
    out.CopyInformation(img)
    return out


# ----------------------------------------------------------------------------------------------
# The check
# ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("age, blocked, kind, basis", [
    (None, False, "permanent", ["age_unknown", "no_sign"]),
    ("150M", True, "unknown", ["age_under_adult"]),          # a minor: blocked whatever the image (V-03 pending)
    ("215M", True, "unknown", ["age_under_adult"]),          # 17 years 11 months
    ("018Y", False, "permanent", ["adult"]),
    ("045Y", False, "permanent", ["adult"])])
def test_permanent_dentition_by_age(permanent, age, blocked, kind, basis):
    d = DQ.assess(permanent.labels, age)
    assert (d["blocked"], d["type"], d["basis"]) == (blocked, kind, basis)
    assert DQ.blocked(d) is blocked and ("reasons" in d) is blocked
    if blocked:
        assert d["reasons"][0] == "mixed_dentition"
        assert "param_pending:dentition_adult_age_years" in d["reasons"]
    assert not d.get("segments")


def test_mixed_dentition_signs(mixed):
    s = DQ.signs(mixed.labels)
    assert s["germs"] == ["lower_left", "lower_right"] and s["germ_objects"] == len(GERMS)
    assert s["extra_objects"] == ["lower_left"]               # 7 teeth + 2 germs; lower right has 6 + 2 = 8
    assert s["objects_per_segment"]["lower_right"] == DQ.POSITIONS
    assert not s["primary_classes"] and not s["jaws_without_plane"]
    for age in (None, "120M"):
        d = DQ.assess(mixed.labels, age)
        assert d["blocked"] and d["type"] == "mixed"
        assert {"germs", "extra_objects"} <= set(d["basis"])
        assert "param_pending:dentition_germ_depth_mm" in d["reasons"]


def test_adult_with_signs_withholds_quadrants(mixed):
    """An adult: a persistent primary tooth next to a retained successor - the numbers of those quadrants are not
    assessed, the rest is as usual (no block)."""
    d = DQ.assess(mixed.labels, "034Y", age_source="sidecar")
    assert not d["blocked"] and d["type"] == "permanent" and d["age"] == {"value": "034Y", "source": "sidecar"}
    assert set(d["segments"]) == {"lower_left", "lower_right"}
    assert all(r[0] == "no_class:primary_tooth" for r in d["segments"].values())


def test_signs_that_leave_the_dentition_undetermined(permanent):
    """Fail-safe: no teeth, teeth without numbers, no plane in either jaw, a check that fails - all block when
    the age is unknown."""
    no_teeth = _relabel(permanent.labels, lambda a: np.where(np.isin(a, L.PERMANENT_FDI), 0, a))
    d = DQ.assess(no_teeth, None)
    assert d["blocked"] and d["type"] == "unknown" and "no_teeth" in d["basis"]
    d = DQ.assess(_relabel(permanent.labels, L.to_unnumbered), None)
    assert d["blocked"] and "unnumbered_teeth" in d["basis"]
    keep = {11, 21, 31, 41}                                    # two teeth per jaw: no plane anywhere
    few = _relabel(permanent.labels, lambda a: np.where(np.isin(a, L.PERMANENT_FDI) & ~np.isin(a, list(keep)), 0, a))
    d = DQ.assess(few, None)
    assert d["blocked"] and "no_plane" in d["basis"]
    assert not DQ.assess(few, "040Y")["blocked"]               # an adult with few teeth: nothing to block
    upper_two = _relabel(permanent.labels, lambda a: np.where(np.isin(a, L.PERMANENT_FDI) & (a < 30)
                                                              & ~np.isin(a, [11, 21]), 0, a))
    d = DQ.assess(upper_two, None)
    assert not d["blocked"] and d["signs"]["borrowed_plane"] == ["upper"]   # the upper jaw takes the lower plane


def test_germs_measured_against_the_opposing_plane(mixed):
    """A jaw with too few teeth for its own plane (two lower teeth, each with its germ): the germs are found against
    the upper plane, as the analysis borrows it."""
    lower_two = _relabel(mixed.labels, lambda a: np.where(np.isin(a, L.PERMANENT_FDI) & (a > 30)
                                                          & ~np.isin(a, [33, 43]), 0, a))
    d = DQ.assess(lower_two, None)
    assert d["signs"]["borrowed_plane"] == ["lower"] and d["signs"]["germ_objects"] == 2
    assert d["blocked"] and "germs" in d["basis"]


def test_check_that_fails_blocks(permanent, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("geometry")
    monkeypatch.setattr(DQ, "signs", boom)
    d = DQ.assess(permanent.labels, None)
    assert d["blocked"] and d["type"] == "unknown" and d["basis"] == ["age_unknown", "check_failed"]
    assert d["signs"] == {"error": "RuntimeError"}
    assert DQ.blocked(None) and DQ.blocked({}) and DQ.blocked({"type": "permanent"})   # no verdict = blocked


def test_primary_class_in_the_map(permanent):
    """A model with primary classes (51-85): a primary tooth blocks a child's study and withholds an adult's
    quadrant."""
    prim = _relabel(permanent.labels, lambda a: np.where(a == 14, 54, np.where(a == 114, 154, a)))
    d = DQ.assess(prim, None)
    assert d["blocked"] and d["type"] == "mixed" and d["signs"]["primary_classes"] == ["upper_right"]
    a = DQ.assess(prim, "030Y")
    assert not a["blocked"] and list(a["segments"]) == ["upper_right"]
    only = _relabel(permanent.labels, lambda a: np.where(np.isin(a, L.PERMANENT_FDI) & (a % 10 <= 5), a + 40, 0))
    assert DQ.assess(only, None)["type"] == "primary"


def test_parameters_drive_the_check(permanent, mixed):
    """The protective parameters act: an approved adult age of 16 (with its validation in the source) clears a
    16-year-old; a germ depth deeper than the germs leaves only the extra objects; no object big enough - no
    teeth, and so the block."""
    from dentalct.params import load_params

    P = load_params()
    a16 = P.with_changes("dentition_adult_age_years", value=16, status="approved", approved_by="dr-test",
                         approved_at="1970-01-02", source="V-03")
    assert not DQ.assess(permanent.labels, "200M", a16)["blocked"]
    assert DQ.assess(permanent.labels, "190M", a16)["blocked"]
    deep = P.with_changes("dentition_germ_depth_mm", value=60.0, status="approved", approved_by="dr-test",
                          approved_at="1970-01-02")
    d = DQ.assess(mixed.labels, None, deep)
    assert d["blocked"] and "germs" not in d["basis"] and "extra_objects" in d["basis"]
    big = P.with_changes("dentition_object_min_mm3", value=1e6, status="approved", approved_by="dr-test",
                         approved_at="1970-01-02")
    assert "no_teeth" in DQ.assess(permanent.labels, None, big)["basis"]


def test_unnumbered_mask():
    a = np.array([[[0, 1, 2, 3, 11, 111, 36, 136, 55, 155, 9, 92, 103]]], dtype=np.uint8)
    u = L.to_unnumbered(a)
    assert u.tolist() == [[[0, 1, 2, 3, 90, 90, 91, 91, 90, 90, 9, 92, 103]]]
    assert not L.numbered_values(np.unique(u)) and L.numbered_values([11, 111, 9, 90]) == [11, 111]


# ----------------------------------------------------------------------------------------------
# Breakage test: under the block no file of the output folder carries a tooth number
# ----------------------------------------------------------------------------------------------

FDI = r"(?:1[1-8]|2[1-8]|3[1-8]|4[1-8]|5[1-5]|6[1-5]|7[1-5]|8[1-5])"
NUMBERED_TEXT = [
    re.compile(rf"(?i)(?:tooth|teeth|зуб\w*|fdi|pulp|пульп\w*)[\s_:#№-]{{0,3}}{FDI}(?!\d)"),
    re.compile(rf"(?<![\d.,]){FDI}\s*[–-]\s*{FDI}(?![\d.,])"),                       # a pair "31–32"
    re.compile(rf"<td>\s*{FDI}\b[^<]*</td>"),                                         # a table cell "36"
    re.compile(r"(?i)\b(?:різц\w*|різець|ікл[оаи]\w*|премоляр\w*|моляр\w*|incisor\w*|canine\w*|premolar\w*|"
               r"molar\w*|cuspid\w*)")]                                               # names of tooth types
WHOLE_NUMBER = re.compile(rf"^{FDI}$")
TOOTHY_WORDS = {"tooth", "teeth", "pulp", "fdi", "numbered", "numbering", "split", "pieces", "relabelled", "pair",
                "pairs", "abutments"}
FDI_VALUES = set(L.PERMANENT_FDI + L.DECIDUOUS_FDI) | {L.PULP_OFFSET + f for f in L.PERMANENT_FDI + L.DECIDUOUS_FDI}


def _text_leaks(text: str) -> list[str]:
    return [m.group(0) for rx in NUMBERED_TEXT for m in rx.finditer(text)]


def _json_leaks(obj, path="") -> list[str]:
    """Tooth numbers in a JSON document: forbidden keys with content, keys and strings naming a tooth, and integers
    with a tooth's value anywhere under a key about teeth (``postprocess.components.tooth_split: [[33, 150]]``)."""
    out = []
    if isinstance(obj, bool):
        return out
    if isinstance(obj, int) and obj in FDI_VALUES and TOOTHY_WORDS & set(re.split(r"[._\[\]]+", path.lower())):
        return [f"{path} = {obj}"]
    if isinstance(obj, dict):
        reasons = path.rsplit(".", 1)[-1] in ("not_assessed", "limited")     # {what: [reason codes]}
        for k, v in obj.items():
            here = f"{path}.{k}"
            if k in ("teeth", "pulp", "fdi", "on_tooth", "abutments", "pair", "pairs", "teeth_used", "frames",
                     "inventory") and v and not reasons:
                out.append(f"{here} = {str(v)[:40]}")
            if WHOLE_NUMBER.match(str(k)):
                out.append(f"key {here}")
            out += [f"{here}: {x}" for x in _text_leaks(str(k))]
            out += _json_leaks(v, here)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += _json_leaks(v, f"{path}[{i}]")
    elif isinstance(obj, str):
        if WHOLE_NUMBER.match(obj):
            out.append(f"{path} = {obj}")
        out += [f"{path}: {x}" for x in _text_leaks(obj)]
    return out


def assert_no_tooth_number(folder) -> list[str]:
    """Every file of an output folder (R-QA-08): label maps without tooth or pulp classes, NIfTI metadata, JSON
    keys and strings, HTML text and the colour table without tooth numbers or names of tooth types; no mesh."""
    seen = []
    for p in sorted(folder.rglob("*")):
        if p.is_dir():
            continue
        seen.append(p.name)
        name = p.name.lower()
        assert not name.endswith((".stl", ".ply", ".obj")), f"a mesh under the block: {p.name}"
        rest = name.removeprefix(p.name.split("_")[0].lower())         # the study's pseudonym may hold digits
        assert not re.search(rf"(?<![a-z0-9]){FDI}(?![0-9])", rest), p.name
        if name.endswith((".nii.gz", ".nii")):
            img = sitk.ReadImage(str(p))
            for k in img.GetMetaDataKeys():
                assert not _text_leaks(img.GetMetaData(k)), (p.name, k)
            if "label" in name:
                vals = np.unique(sitk.GetArrayFromImage(img))
                assert not L.numbered_values(vals), (p.name, L.numbered_values(vals))
        elif name.endswith(".json"):
            leaks = _json_leaks(json.loads(p.read_text(encoding="utf-8")))
            assert not leaks, (p.name, leaks[:10])
        elif name.endswith((".html", ".htm")):
            text = re.sub(r"<style>.*?</style>|data:image/[a-z]+;base64,[A-Za-z0-9+/=]+", "",
                          p.read_text(encoding="utf-8"), flags=re.S)
            assert "Зубна формула" not in text and "<img" not in text, p.name
            assert not _text_leaks(text), (p.name, _text_leaks(text)[:10])
        elif name.endswith(".ctbl"):
            for line in p.read_text(encoding="utf-8").splitlines():
                if line and not line.startswith("#"):
                    assert not L.numbered_values([int(line.split()[0])]), (p.name, line)
                    assert not _text_leaks(line), (p.name, line)
        else:
            data = gzip.open(p).read() if name.endswith(".gz") else p.read_bytes()
            assert not _text_leaks(data.decode("utf-8", errors="replace")), p.name
    return seen


def _fake_model(ph, monkeypatch):
    from dentalct import cli, predict
    from dentalct.io import image_info

    class FakeModel:
        index_to_value = np.array(sorted({int(v) for v in np.unique(sitk.GetArrayFromImage(ph.labels))}),
                                  dtype=np.uint8)

    def fake_segment(img, model, roi=True, log=print):
        info = {"model": "model_ct.zip", "model_kind": "dentalct", "folds": ["0"], "model_sha256": "ab" * 32,
                "device": "cpu", "input": image_info(img), "warnings": [],
                "present": [int(v) for v in FakeModel.index_to_value if v]}
        return predict.SegResult(sitk.Image(ph.hu), sitk.Image(ph.labels), info)

    monkeypatch.setattr(predict, "segment", fake_segment)
    monkeypatch.setattr(cli, "_load_model", lambda a: FakeModel())


def _write_input(ph, folder, age):
    from dentalct import volmeta
    from dentalct.io import image_info, write_image, write_json

    inp = folder / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), inp)
    from dentalct import cli

    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0      # rule 3.6 alone, not R-QA-04
    write_json(volmeta.sidecar_path(inp), volmeta.sidecar(
        "ABCDEFGH_cbct", sex="F", age=age or "", days_from_first="0", tech={}, info=image_info(ph.raw()),
        age_source="birth_and_study_dates" if age else None))
    return inp


@pytest.mark.parametrize("ph_name, age", [("mixed", None), ("permanent", "120M")])
def test_block_leaves_no_tooth_number_anywhere(tmp_path, monkeypatch, request, ph_name, age):
    """R-QA-08 / R-FUS-06 (BT): a mixed dentition (age unknown) and a child (permanent-looking image) go through
    predict, analyze, fusion and meshes: the folder holds the unnumbered mask, segmentation.json, the sidecar, the
    analysis, a status-only planner file and the report - none names a tooth; no fusion, no mesh."""
    from dentalct import cli
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    from dentalct import fusion

    ph = request.getfixturevalue(ph_name)
    _fake_model(ph, monkeypatch)
    calls = []
    monkeypatch.setattr(fusion, "fuse", lambda *a, **k: calls.append(k) or {"planner": None})
    (tmp_path / "in").mkdir()
    inp = _write_input(ph, tmp_path / "in", age)
    scans = write_ios_crowns(ios_crowns(ph), tmp_path / "scans", "ABCDEFGH")
    out = tmp_path / "out"
    assert scans
    args = ["run", str(inp), "--model", "x", "--out", str(out), "--meshes", "--renumber-from-scan", "--scan",
            str(tmp_path / "scans")]
    assert cli.main(args) == 0
    files = assert_no_tooth_number(out)
    assert set(files) >= {"ABCDEFGH_cbct_labels.nii.gz", "ABCDEFGH_cbct_segmentation.json", "ABCDEFGH_cbct.json",
                          "ABCDEFGH_cbct_analysis.json", "ABCDEFGH_cbct_planner.json", "ABCDEFGH_cbct_report.html"}
    assert not (out / "fusion").exists() and not (out / "meshes").exists()
    assert not calls                                           # the CLI does not even try the fusion
    a = json.loads((out / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["blocked"]["rule"] == "3.6" and a["qa"]["status"] == "limited"
    assert a["not_assessed"]["numbering"][0] == "mixed_dentition" and a["teeth"] == {} and a["frames"] == {}
    assert a["qa"]["dentition"]["type"] == ("mixed" if ph_name == "mixed" else "unknown")
    assert a["structures"]["airway"]["volume_cm3"] > 0                     # what does not need the numbers stays
    p = json.loads((out / "ABCDEFGH_cbct_planner.json").read_text(encoding="utf-8"))
    assert p["status"] == "not_assessable" and p["reasons"][0] == "mixed_dentition"
    assert not {"teeth", "frames", "envelope_mm"} & set(p) and p["provenance"]["inputs"]["labels_sha256"]
    seg = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "unnumbered" and seg["qa"]["dentition"]["blocked"]
    vals = set(np.unique(sitk.GetArrayFromImage(sitk.ReadImage(str(out / "ABCDEFGH_cbct_labels.nii.gz")))))
    assert {L.UPPER_TEETH_UNNUMBERED, L.LOWER_TEETH_UNNUMBERED} <= vals
    html = (out / "ABCDEFGH_cbct_report.html").read_text(encoding="utf-8")
    assert "правило 3.6" in html and "Не оцінено" in html


def test_fusion_refuses_under_the_block(tmp_path, mixed):
    """R-FUS-06 at the library level: fuse() with a blocked analysis, or without one on a mixed dentition, registers
    nothing and writes no file."""
    from dentalct.analysis import analyze_case
    from dentalct.fusion import fuse
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    write_ios_crowns(ios_crowns(mixed), tmp_path / "scan", "PH")
    r = analyze_case(mixed.hu, mixed.labels, "phantom:mixed", log=lambda *a: None)
    assert r["blocked"]
    for analysis in (r, None):
        out = tmp_path / ("with" if analysis else "without")
        res = fuse(mixed.labels, [tmp_path / "scan"], out, "phantom-mixed", analysis=analysis, log=lambda *a: None)
        assert res["planner"] is None and res["blocked"]["reasons"][0] == "mixed_dentition"
        assert not out.exists() or not any(out.iterdir())
    # an adult's study goes through (the quadrants' numbers are withheld, not the fusion)
    adult = DQ.assess(mixed.labels, "034Y")
    res = fuse(mixed.labels, [tmp_path / "scan"], tmp_path / "adult", "phantom-mixed", log=lambda *a: None,
               dentition=adult)
    assert "blocked" not in res and res.get("lower")


def test_analyze_alone_blocks_a_numbered_map(tmp_path, permanent):
    """A numbered label map (e.g. from 3D Slicer) of a child, analysed without predict: the outputs follow
    rule 3.6 all the same - the age comes from the sidecar next to the image."""
    from dentalct import cli
    from dentalct.io import write_image

    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "150M")
    labels = tmp_path / "in" / "ABCDEFGH_cbct_labels.nii.gz"
    write_image(permanent.labels, labels)
    out = tmp_path / "out"
    assert cli.main(["analyze", "--image", str(inp), "--labels", str(labels), "--out", str(out), "--no-figures"]) == 0
    assert_no_tooth_number(out)
    assert json.loads((out / "ABCDEFGH_cbct_planner.json").read_text(encoding="utf-8"))["status"] == "not_assessable"
    # the meshes of that map: refused
    assert cli.main(["meshes", "--labels", str(labels), "--out", str(tmp_path / "m")]) == 2
    assert not (tmp_path / "m").exists() or not list((tmp_path / "m").glob("*.stl"))


def test_leak_checker_catches_numbers(tmp_path, permanent):
    """The checker itself: a tooth number in each kind of file is found."""
    from dentalct.io import write_image, write_json

    cases = {"a.json": {"teeth": {"36": {}}}, "b.json": {"x": "tooth_36"}, "c.json": {"36": 1},
             "d.json": {"pair": [31, 32]}, "e.json": {"note": "зуб 46 нижче площини"},
             "f.json": {"note": "lower left first molar"},
             "g.json": {"postprocess": {"components": {"tooth_split": [[33, 150.2]]}}}}
    for name, doc in cases.items():
        d = tmp_path / name.split(".")[0]
        d.mkdir()
        write_json(d / name, doc)
        with pytest.raises(AssertionError):
            assert_no_tooth_number(d)
    d = tmp_path / "mask"
    d.mkdir()
    write_image(permanent.labels, d / "X_labels.nii.gz")
    with pytest.raises(AssertionError):
        assert_no_tooth_number(d)
    d = tmp_path / "html"
    d.mkdir()
    (d / "r.html").write_text("<table><tr><td>36</td></tr></table>", encoding="utf-8")
    with pytest.raises(AssertionError):
        assert_no_tooth_number(d)
    d = tmp_path / "mesh"
    d.mkdir()
    (d / "upper_teeth.stl").write_bytes(b"solid")
    with pytest.raises(AssertionError):
        assert_no_tooth_number(d)


# ----------------------------------------------------------------------------------------------
# Adult with a persistent primary tooth: quadrants withheld
# ----------------------------------------------------------------------------------------------

def test_adult_quadrants_are_not_exported(tmp_path, mixed):
    from dentalct.analysis import analyze_case
    from dentalct.analysis.pipeline import planner_export
    from dentalct.report import build_report

    r = analyze_case(mixed.hu, mixed.labels, "phantom:adult_mixed", log=lambda *a: None, patient={"age": "034Y"})
    assert not r.get("blocked") and r["qa"]["status"] == "not_run" and r["qa"]["checks_not_run"]
    lower = [f for f in r["teeth"] if L.jaw_of(f) == "lower"]
    upper = [f for f in r["teeth"] if L.jaw_of(f) == "upper"]
    assert lower and upper
    assert all(r["teeth"][f]["not_assessed"]["numbering"][0] == "no_class:primary_tooth" for f in lower)
    assert not any((r["teeth"][f].get("not_assessed") or {}).get("numbering") for f in upper)
    p = planner_export(r)
    assert sorted(int(f) for f in p["teeth"]) == sorted(upper)
    assert set(p["not_assessed"]) == {f"teeth.{f}" for f in lower}
    html = build_report(r, tmp_path / "r.html", figures=False).read_text(encoding="utf-8")
    assert "не оцінено" in html and "(номер?)" in html and "нижній лівий" in html
