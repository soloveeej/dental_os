"""Rule 3.6: the dentition check and the block of the numbering (R-QA-08, R-FUS-06, R-MIG-05; phase 2, 2.2)."""

import gzip
import json
import re
import shutil
from html.parser import HTMLParser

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
    assert not d["blocked"] and d["type"] == "permanent"
    assert d["age"] == {"value": "034Y", "source": "sidecar", "status": None}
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
    d = DQ.assess(few, "040Y")                                 # an adult with few teeth: the age decides, and
    assert not d["blocked"] and d["signs_not_checked"] == ["germs"]   # what could not be checked is said (the
    #                                                                   user's decision of 08.11.2026, 1 a)
    for bad in (no_teeth, _relabel(permanent.labels, L.to_unnumbered)):   # S1: nothing numbered to judge
        d = DQ.assess(bad, "040Y")
        assert d["blocked"] and d["type"] == "unknown" and d["basis"][0] == "adult"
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
    d = DQ.assess(permanent.labels, "040Y")                    # S1: whatever the age - never "permanent"
    assert d["blocked"] and d["type"] == "unknown" and d["basis"] == ["adult", "check_failed"]
    assert DQ.blocked(None) and DQ.blocked({}) and DQ.blocked({"type": "permanent"})   # no verdict = blocked


def _germs_unnumbered(mixed) -> sitk.Image:
    """The mixed phantom with its four germs (the smaller object of each germ's label) without a number - a
    numbering pass that gave up on them, or an edit."""
    from scipy import ndimage

    arr = sitk.GetArrayFromImage(mixed.labels).copy()
    for f in GERMS:
        lab, n = ndimage.label(arr == f, structure=DQ.STRUCT26)
        assert n == 2
        small = 1 + int(np.argmin(np.bincount(lab.ravel())[1:]))
        arr[lab == small] = L.LOWER_TEETH_UNNUMBERED
    out = sitk.GetImageFromArray(arr)
    out.CopyInformation(mixed.labels)
    return out


def test_unnumbered_tooth_objects_next_to_numbered_ones(mixed):
    """S2: tooth objects without a number cannot be counted per quadrant nor measured as germs - an undetermined
    sign: blocked with the age unknown, both quadrants of their jaw withheld in an adult."""
    lbl = _germs_unnumbered(mixed)
    d = DQ.assess(lbl, None)
    assert d["blocked"] and d["type"] == "unknown" and d["basis"] == ["age_unknown", "unnumbered_objects"]
    assert d["signs"]["unnumbered_objects"] == {"lower": len(GERMS)} and not d["signs"]["germs"]
    a = DQ.assess(lbl, "034Y")
    assert not a["blocked"] and set(a["segments"]) == {"lower_left", "lower_right"}
    assert all("dependency:numbering" in r for r in a["segments"].values())


def test_the_reasons_name_only_the_parameters_behind_the_decision(permanent, mixed):
    """m3 (spec 2.5): the parameter that limited the output - the age when the age decided, the germ depth and the
    object size when the signs did."""
    def pending(rs):
        return {r.split(":", 1)[1] for r in rs if r.startswith("param_pending:")}

    assert pending(DQ.assess(permanent.labels, "150M")["reasons"]) == {"dentition_adult_age_years"}
    few = _relabel(permanent.labels, lambda a: np.where(np.isin(a, L.PERMANENT_FDI) & ~np.isin(a, [11, 21, 31, 41]), 0, a))
    assert pending(DQ.assess(few, None)["reasons"]) == {"min_teeth_plane"}      # no plane: the plane's own parameter
    assert pending(DQ.assess(mixed.labels, None)["reasons"]) == {"dentition_germ_depth_mm", "dentition_object_min_mm3"}
    seg = DQ.assess(mixed.labels, "034Y")["segments"]
    assert pending(seg["lower_left"]) == {"dentition_adult_age_years", "dentition_germ_depth_mm",
                                          "dentition_object_min_mm3"}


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
                          approved_at="1970-01-02", source="V-03")       # softer: only with its validation (m4)
    d = DQ.assess(mixed.labels, None, deep)
    assert d["blocked"] and "germs" not in d["basis"] and "extra_objects" in d["basis"]
    big = P.with_changes("dentition_object_min_mm3", value=1e6, status="approved", approved_by="dr-test",
                         approved_at="1970-01-02", source="V-03")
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
PULP = r"(?:1(?:1[1-8]|2[1-8]|3[1-8]|4[1-8]|5[1-5]|6[1-5]|7[1-5]|8[1-5]))"
NUMBERED_TEXT = [
    re.compile(rf"(?i)(?:tooth|teeth|зуб\w*|fdi|pulp|пульп\w*|номер\w*)[\s_:#№.\-]{{0,3}}{FDI}(?!\d)"),
    re.compile(rf"(?<![\d.,]){FDI}\s*[–-]\s*{FDI}(?![\d.,])"),                       # a pair "31–32"
    re.compile(rf"<t[dh][^>]*>\s*(?:{FDI}|{PULP})(?![\d.,])[^<]*</t[dh]>"),            # a table cell "36", class='n'
    re.compile(rf"<li[^>]*>\s*{FDI}(?![\d.,])"),                                      # a list item "36 ..."
    re.compile(rf">\s*{FDI}\??\s*<"),                                                 # an element of "36" alone
    re.compile(r"(?i)\b(?:різц\w*|різець|ікл[оаи]\w*|премоляр\w*|моляр\w*|incisor\w*|canine\w*|premolar\w*|"
               r"molar\w*|cuspid\w*)")]                                               # names of tooth types
WHOLE_NUMBER = re.compile(rf"^(?:{FDI}|{PULP})$")
FDI_VALUES = set(L.PERMANENT_FDI + L.DECIDUOUS_FDI) | {L.PULP_OFFSET + f for f in L.PERMANENT_FDI + L.DECIDUOUS_FDI}
# S12: every number in a JSON file whose value is a tooth or pulp code is a leak, unless it sits under one of these
# keys - sizes, coordinates, voxels, counts, volumes, settings (an explicit list: a new numeric field must be added
# here on purpose)
NUMERIC_KEYS = {"size_xyz", "spacing_mm", "spacing_xyz", "fov_mm", "origin", "direction", "roi_zyx",
                "days_from_anchor", "limit_mm", "native_voxel_mm", "voxel_mm", "length_mm", "min_area_mm2",
                "min_area_point", "trim_fraction", "volume_cm3", "objects", "germ_objects", "objects_per_segment",
                "objects_per_jaw", "unnumbered_objects", "volumes_mm3", "parameters", "kvp", "tube_current_ma",
                "exposure_time_ms", "seconds", "changed_voxels", "kept_fraction", "acquisition", "geometry"}


# m-8: in running text any token with a tooth's or a pulp's value is a leak ("47: on the left side ...",
# "36/37 overlap", "check 36, 37 and 46"); a decimal ("0,36"), a hex digest ("71ab...") or a word is no token. The
# reports' own counts are said in the phrases below
LETTER = "0-9A-Za-zА-ЯҐЄІЇа-яґєії_"
TOKEN = re.compile(rf"(?<![{LETTER}])(?<![0-9][.,])(?:{FDI}|{PULP})(?![{LETTER}]|[.,][0-9])")
SAFE_PHRASES = re.compile(r"Пунктів без оцінки — \d+")


def _text_leaks(text: str) -> list[str]:
    return [m.group(0) for rx in NUMBERED_TEXT for m in rx.finditer(text)]


def _token_leaks(text: str) -> list[str]:
    return [m.group(0) for m in TOKEN.finditer(SAFE_PHRASES.sub("", text))]


class _Html(HTMLParser):
    """Text nodes (no style or script) and attribute values of an HTML file."""

    def __init__(self):
        super().__init__()
        self.texts, self.attrs, self._skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        self._skip += tag in ("style", "script")
        self.attrs += [v for k, v in attrs if v and not str(v).startswith("data:")]

    def handle_endtag(self, tag):
        self._skip -= tag in ("style", "script")

    def handle_data(self, data):
        if not self._skip:
            self.texts.append(data)


def _json_leaks(obj, path="", keys=()) -> list[str]:
    """Tooth numbers in a JSON document, structurally: any number (or whole-number string) with a tooth's or a
    pulp's value outside the numeric keys above, keys naming or holding a tooth number (``teeth.36``, ``36_root``),
    and text naming a tooth."""
    out = []
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        if not NUMERIC_KEYS & set(keys) and float(obj).is_integer() and int(obj) in FDI_VALUES:
            out.append(f"{path} = {obj}")
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            here = f"{path}.{k}"
            if any(WHOLE_NUMBER.match(tok) for tok in re.split(r"[._\-\s:]+", str(k))):
                out.append(f"key {here}")
            out += [f"{here}: {x}" for x in _text_leaks(str(k))]
            out += _json_leaks(v, here, (*keys, str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += _json_leaks(v, f"{path}[{i}]", keys)
    elif isinstance(obj, str):
        if not NUMERIC_KEYS & set(keys):
            out += [f"{path}: {x} in {obj[:60]!r}" for x in _token_leaks(obj)]
        out += [f"{path}: {x}" for x in _text_leaks(obj)]
    return out


def assert_no_tooth_number(folder) -> list[str]:
    """Every file of an output folder (R-QA-08): label maps without tooth or pulp classes, NIfTI metadata, JSON
    numbers, keys and strings, HTML text and the colour table without tooth numbers or names of tooth types, file
    names without a tooth number after the study's pseudonym; no mesh."""
    seen = []
    for p in sorted(folder.rglob("*")):
        if p.is_dir():
            continue
        seen.append(p.name)
        name = p.name.lower()
        assert not name.endswith((".stl", ".ply", ".obj")), f"a mesh under the block: {p.name}"
        rest = name.removeprefix(p.name.split("_")[0].lower())         # the study's pseudonym may hold digits
        assert not re.search(rf"(?<![0-9])(?:{FDI}|{PULP})(?![0-9])", rest), p.name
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
            parsed = _Html()
            parsed.feed(p.read_text(encoding="utf-8"))
            leaks = [x for t in parsed.texts + parsed.attrs for x in _token_leaks(t)]
            assert not leaks, (p.name, leaks[:10])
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

    def fake_segment(img, model, roi=True, log=print, P=None):
        info = {"model": "model_ct.zip", "model_kind": "dentalct", "folds": ["0"], "model_sha256": "ab" * 32,
                "device": "cpu", "input": image_info(img), "warnings": [],
                "present": [int(v) for v in FakeModel.index_to_value if v]}
        return predict.SegResult(sitk.Image(ph.hu), sitk.Image(ph.labels), info)

    monkeypatch.setattr(predict, "segment", fake_segment)
    monkeypatch.setattr(cli, "_load_model", lambda a: FakeModel())


def _write_input(ph, folder, age, status=None):
    from dentalct import volmeta
    from dentalct.io import image_info, write_image, write_json

    inp = folder / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), inp)
    from dentalct import cli

    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0      # rule 3.6 alone, not R-QA-04
    write_json(volmeta.sidecar_path(inp), volmeta.sidecar(
        "ABCDEFGH_cbct", sex="F", age=age or "", days_from_anchor="0", tech={}, info=image_info(ph.raw()),
        age_source="birth_and_study_dates" if age else None, age_status=status))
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
    real_fuse = fusion.fuse                    # a spy on the real fusion, so that whatever it would write is checked
    monkeypatch.setattr(fusion, "fuse", lambda *a, **k: calls.append(k) or real_fuse(*a, **k))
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
    # the blocked report says what v0 is, as the normal one does (audit P1-07; review of stage 4, M18)
    assert "На Sirona не валідовано" in html and "Об'єм не переглянуто повністю" in html
    # M04: predict alone with --meshes under the block writes no mesh either
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(tmp_path / "p"), "--meshes"]) == 0
    assert_no_tooth_number(tmp_path / "p")
    assert not (tmp_path / "p" / "meshes").exists()


def test_fusion_refuses_under_the_block(tmp_path, mixed):
    """R-FUS-06 at the library level: fuse() with a blocked analysis, or without one on a mixed dentition, registers
    nothing and writes no file."""
    from dentalct.analysis import analyze_case
    from dentalct.fusion import fuse
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    write_ios_crowns(ios_crowns(mixed), tmp_path / "scan", "PH")
    r = analyze_case(mixed.hu, mixed.labels, "phantom:mixed", trust_phantom_id=True, log=lambda *a: None)
    assert r["blocked"]
    for analysis in (r, None):
        out = tmp_path / ("with" if analysis else "without")
        res = fuse(mixed.labels, [tmp_path / "scan"], out, "phantom-mixed", analysis=analysis, log=lambda *a: None)
        assert res["planner"] is None and res["blocked"]["reasons"][0] == "mixed_dentition"
        assert not out.exists() or not any(out.iterdir())
    # an adult's study goes through (the quadrants' numbers are withheld, not the fusion)
    from dentalct.qa import orientation as OQ

    adult = DQ.assess(mixed.labels, "034Y")
    res = fuse(mixed.labels, [tmp_path / "scan"], tmp_path / "adult", "phantom-mixed", log=lambda *a: None,
               dentition=adult, orientation=OQ.assess(mixed.labels, study_kind="phantom", trust_phantom_id=True))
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
    # the meshes of that map: refused - also with its volume, whose confirmation clears the orientation: the
    # dentition alone stops them (C5)
    for extra in ([], ["--image", str(inp)]):
        assert cli.main(["meshes", "--labels", str(labels), "--out", str(tmp_path / "m"), *extra]) == 2
        assert not (tmp_path / "m").exists() or not list((tmp_path / "m").glob("*.stl"))


def test_leak_checker_catches_numbers(tmp_path, permanent):
    """The checker itself: a tooth number in each kind of file is found."""
    from dentalct.io import write_image, write_json

    cases = {"a.json": {"teeth": {"36": {}}}, "b.json": {"x": "tooth_36"}, "c.json": {"36": 1},
             "d.json": {"pair": [31, 32]}, "e.json": {"note": "зуб 46 нижче площини"},
             "f.json": {"note": "lower left first molar"},
             "g.json": {"postprocess": {"components": {"tooth_split": [[33, 150.2]]}}},
             # S12 (E18): numbers under keys without a tooth word, as floats, in keys, after "номер"
             "h.json": {"present": [1, 2, 36]}, "i.json": {"classes_present": [11]}, "j.json": {"changes": [[43, 33]]},
             "k.json": {"x": 36.0}, "l.json": {"not_assessed": {"teeth.36": ["no_class:primary_tooth"]}},
             "m.json": {"36_root": "a.stl"}, "n.json": {"note": "номер 36 не оцінено"},
             "o.json": {"qa": {"dentition": {"signs": {"classes": [11, 12]}}}}, "p.json": {"x": "136"},
             # m-8 (recheck): forms in running text, the post-processing's own messages
             "q.json": {"note": "36/37 overlap"}, "r.json": {"note": "check 36, 37 and 46"},
             "s.json": {"numbering_flags": ["47: on the left side of the midline"]},
             "t.json": {"flags": ["34/35: arch order looks reversed"]}}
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
    for i, html in enumerate(("<table><tr><td>36</td></tr></table>", "<table><tr><td class='n'>36</td></tr></table>",
                              "<table><tr><th>36</th></tr></table>", "<ul><li>36 — коронка</li></ul>",
                              "<svg><text x='1'>36</text></svg>", "<p>номер 36</p>", "<p>Позначка: 36 і 37</p>",
                              "<span title='36'>x</span>")):
        d = tmp_path / f"html{i}"
        d.mkdir()
        (d / "r.html").write_text(html, encoding="utf-8")
        with pytest.raises(AssertionError):
            assert_no_tooth_number(d)
    d = tmp_path / "name"
    d.mkdir()
    (d / "ABCDEFGH_cbct_tooth36.txt").write_text("x", encoding="utf-8")
    with pytest.raises(AssertionError):
        assert_no_tooth_number(d)
    # what the blocked outputs do hold passes: sizes, counts, volumes under their keys
    d = tmp_path / "fine"
    d.mkdir()
    write_json(d / "ABCDEFGH_cbct_x.json", {"grid": {"size_xyz": [36, 48, 11]}, "signs": {"objects": 27},
                                            "volumes_mm3": {"mandible": 36.0}, "present": [1, 2, 90, 91, 92],
                                            "inputs": {"image_sha256": "71ab440bce7b" + "0" * 52},
                                            "note": "spacing 0,36 mm; v0.2.0.dev4"})
    (d / "r.html").write_text("<p>Пунктів без оцінки — 14.</p><p>71ab440bce7b</p>", encoding="utf-8")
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

    r = analyze_case(mixed.hu, mixed.labels, "phantom:adult_mixed", trust_phantom_id=True, log=lambda *a: None, patient={"age": "034Y"})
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
    # m11: the odontogram marks those numbers too; the upper ones stay plain
    assert all(f">{f}?<" in html for f in lower) and not any(f">{f}?<" in html for f in upper)


def test_a_result_whose_checks_block_gets_the_blocked_report(tmp_path, mixed):
    """m6: the report follows the checks, not only the "blocked" key; no report carries a date (m9)."""
    from dentalct.analysis import analyze_case
    from dentalct.report import build_report

    r = analyze_case(mixed.hu, mixed.labels, "phantom:mixed", trust_phantom_id=True, log=lambda *a: None)
    assert r["blocked"]
    bare = {k: v for k, v in r.items() if k != "blocked"}
    (tmp_path / "rep").mkdir()
    html = build_report(bare, tmp_path / "rep" / "r.html", figures=False).read_text(encoding="utf-8")
    assert "Нумерацію зубів заблоковано" in html and "Зубна формула" not in html
    assert_no_tooth_number(tmp_path / "rep")
    assert "Сформовано" not in html and not re.search(r"\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2}", html)


# ----------------------------------------------------------------------------------------------
# Review fixes: the configuration in force, renumbering, withheld quadrants, console lines (C6, C7, S7, S8)
# ----------------------------------------------------------------------------------------------

def test_predict_decides_under_the_configuration_in_force(tmp_path, monkeypatch, permanent):
    """C6: an approved stricter adult age (21 years) blocks a 19-year-old at predict already - no numbered mask, no
    tooth list, no mesh; a predict record made under one configuration is refused under another."""
    import shutil

    import yaml

    from dentalct import cli
    from dentalct.params import config_dir

    cfg = tmp_path / "cfg"
    shutil.copytree(config_dir(), cfg)
    doc = yaml.safe_load((cfg / "thresholds.yaml").read_text(encoding="utf-8"))
    doc["parameters"]["dentition_adult_age_years"].update(value=21, status="approved", approved_by="dr-test",
                                                         approved_at="1970-01-02")
    (cfg / "thresholds.yaml").write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    _fake_model(permanent, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "019Y")
    out = tmp_path / "out"
    assert cli.main(["run", str(inp), "--model", "x", "--out", str(out), "--meshes", "--no-figures",
                     "--config", str(cfg)]) == 0
    assert_no_tooth_number(out)
    seg = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "unnumbered" and seg["qa"]["dentition"]["basis"][0] == "age_under_adult"
    assert not (out / "meshes").exists()
    # the same predict record under the package's configuration: refused, not reused
    labels = out / "ABCDEFGH_cbct_labels.nii.gz"
    assert cli.main(["analyze", "--image", str(out / "ABCDEFGH_cbct_image.nii.gz"), "--labels", str(labels),
                     "--out", str(tmp_path / "a"), "--no-figures"]) == 2
    assert not (tmp_path / "a" / "ABCDEFGH_cbct_analysis.json").exists()
    # and predict without --config: the package's start value (18 years) clears the 19-year-old
    out2 = tmp_path / "out2"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out2), "--meshes"]) == 0
    seg = json.loads((out2 / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "fdi" and list((out2 / "meshes").glob("*_tooth_*.stl"))
    assert cli.main(["meshes", "--labels", str(out2 / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(tmp_path / "m"),
                     "--config", str(cfg)]) == 2                    # predict's record, another configuration


def test_renumbering_from_the_scan_is_checked_before_anything_is_written(tmp_path, monkeypatch, permanent, capsys):
    """C7: the model gave teeth 33 and 34 their contralateral numbers 43 and 44 (lower right then holds eight
    objects: no sign); the scan's numbering maps 43 to 33 and 44 to 34.  Without a doctor's confirmation nothing is
    renumbered (R-FUS-01; audit 17.11.2026, P1-01).  Confirmed, the change is refused: two scan crowns (33 and 43)
    sit on CBCT number 43, so the label holds two teeth and the change would move both - nothing with the scan's
    numbers is written (no renumbered map, no first-pass fusion file) and the console names no change."""
    from dentalct import cli
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    wrong = _relabel(permanent.labels, lambda a: np.where(a == 33, 43, np.where(a == 34, 44, a)))

    class Ph:
        hu, labels = permanent.hu, wrong

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", None)
    write_ios_crowns(ios_crowns(permanent), tmp_path / "scans", "ABCDEFGH")
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(tmp_path / "p"), "--no-postprocess",
                     "--meshes"]) == 0
    seg = json.loads((tmp_path / "p" / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "fdi" and seg["qa"]["dentition"]["signs"]["objects_per_segment"][
        "lower_right"] == DQ.POSITIONS                    # eight objects in lower right: no sign yet
    assert list((tmp_path / "p" / "meshes").glob("*_tooth_*.stl"))
    capsys.readouterr()
    out = tmp_path / "a"
    args = ["analyze", "--image", str(tmp_path / "p" / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
            str(tmp_path / "p" / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(out), "--no-figures",
            "--renumber-from-scan", "--scan", str(tmp_path / "scans")]
    assert cli.main(args) == 0                                  # the proposal only: the CBCT numbers stay
    console = capsys.readouterr().out
    a = json.loads((out / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["provenance"]["inputs"]["labels_renumbered_from_scan"] is False
    assert not (out / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz").exists()
    assert "renumbered from the scan" not in console and "the CBCT numbers stay" in console
    fu = json.loads((out / "fusion" / "ABCDEFGH_cbct_fusion.json").read_text(encoding="utf-8"))
    assert fu["numbering_proposal"]["changes"] == [[43, 33], [44, 34]]
    # two scan crowns on CBCT 43, and 43 two separate parts in the map (review of stages 2-3, minor 9)
    assert {p["kind"] for p in fu["numbering_proposal"]["problems"]} == {"shared", "split"}
    out2 = tmp_path / "a2"
    args2 = [x if x != str(out) else str(out2) for x in args] + ["--confirm-renumbering", "43:33,44:34", "--by", "D1"]
    with pytest.raises(SystemExit, match="label holds two teeth"):
        cli.main(args2)
    console = capsys.readouterr().out
    assert not (out2 / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz").exists() and not (out2 / "fusion").exists()
    assert not (out2 / "ABCDEFGH_cbct_renumbering.json").exists() and not (out2 / "ABCDEFGH_cbct_analysis.json").exists()
    assert "renumbered from the scan" not in console


def test_withheld_quadrants_are_left_out_of_meshes_and_lists(tmp_path, monkeypatch, mixed):
    """S7: an adult with a persistent primary tooth in both lower quadrants: their teeth get no mesh, are not in
    segmentation.json's tooth list and are not exported in the scan frame; the upper jaw is as usual."""
    from dentalct import cli
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    _fake_model(mixed, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(mixed, tmp_path / "in", "034Y")
    write_ios_crowns(ios_crowns(mixed), tmp_path / "scans", "ABCDEFGH")
    out = tmp_path / "out"
    assert cli.main(["run", str(inp), "--model", "x", "--out", str(out), "--meshes", "--no-figures",
                     "--scan", str(tmp_path / "scans")]) == 0
    seg = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["numbering_not_assessed"] == ["lower_left", "lower_right"]
    assert seg["teeth"] and all(L.jaw_of(f) == "upper" for f in seg["teeth"])
    meshed = {int(m.group(1)) for p in (out / "meshes").glob("*.stl") for m in [re.search(r"_tooth_(\d+)\.stl$", p.name)]
              if m}
    assert meshed and all(L.jaw_of(f) == "upper" for f in meshed)
    assert (out / "meshes" / "ABCDEFGH_cbct_mandible.stl").is_file()           # the bone is no tooth number
    sf = json.loads((out / "fusion" / "ABCDEFGH_cbct_planner_scan_frame.json").read_text(encoding="utf-8"))
    assert sf["teeth"] and all(L.jaw_of(int(f)) == "upper" for f in sf["teeth"])
    stl = {int(p.name.split("_")[2]) for p in (out / "fusion").glob("*_root.stl")}
    assert stl and all(L.jaw_of(f) == "upper" for f in stl)
    assert set(sf["not_assessed"]) >= {f"teeth.{f}" for f in (31, 32, 41, 42)}
    fu = json.loads((out / "fusion" / "ABCDEFGH_cbct_fusion.json").read_text(encoding="utf-8"))
    assert fu["numbering_not_assessed"] == ["lower_left", "lower_right"]            # m-7
    a = json.loads((out / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert len(a["provenance"]["configs"]["devices"]) == 64                           # m-6: the device profiles


def test_postprocessing_lines_wait_for_the_checks(tmp_path, monkeypatch, permanent, capsys):
    """S8: the post-processing names teeth on the console ("[check] 36: ..."); under the block (a child) its lines
    are not shown - only their count; with nothing blocked they are."""
    from dentalct import cli, postprocess

    def naming(lbl, img, log=print, P=None):
        log("[check] 36: on the right side of the midline")
        return lbl, {"canal": None}

    monkeypatch.setattr(postprocess, "postprocess_labels", naming)
    _fake_model(permanent, monkeypatch)
    for age, shown in (("120M", False), ("040Y", True)):
        d = tmp_path / age
        d.mkdir()
        inp = _write_input(permanent, d, age)
        capsys.readouterr()
        assert cli.main(["predict", str(inp), "--model", "x", "--out", str(d / "out")]) == 0
        console = capsys.readouterr().out
        assert ("36: on the right side" in console) is shown, console
        assert ("1 line(s) of the post-processing not shown" in console) is not shown


def test_predict_reads_anonymised_volumes_only(tmp_path, monkeypatch, permanent):
    """m5, m8: a DICOM export is refused (its age would never reach the checks); in a folder of volumes, predict's own
    outputs are not taken for studies."""
    from dentalct import cli
    from dentalct.io import write_image
    from dentalct.synthetic import write_dicom_series

    _fake_model(permanent, monkeypatch)
    write_dicom_series(permanent.raw(), tmp_path / "dicom" / "s", patient_name="Kovalenko^Olena")
    for cmd in ("predict", "run"):
        with pytest.raises(SystemExit) as e:
            cli.main([cmd, str(tmp_path / "dicom"), "--model", "x", "--out", str(tmp_path / "o"), "--study-id",
                      "ABCDEFGH_cbct"])
        assert "anonymise it first" in str(e.value)
    folder = tmp_path / "vols"
    folder.mkdir()
    _write_input(permanent, folder, "040Y")
    for suffix in ("_image", "_labels", "_labels_scan_numbering"):
        write_image(permanent.labels, folder / f"ABCDEFGH_cbct{suffix}.nii.gz")
    assert cli.main(["predict", str(folder), "--model", "x", "--out", str(tmp_path / "out")]) == 0
    # one study (the outputs straight in --out), not four of the same ID overwriting each other in out/<ID>/
    assert (tmp_path / "out" / "ABCDEFGH_cbct_segmentation.json").is_file() and not (tmp_path / "out" / "ABCDEFGH_cbct").exists()


def test_a_germ_at_a_molar_position_is_a_sign():
    """M08: positions 1-7 carry germs in a mixed dentition (a second molar's germ at 7); only the third molar (8) is
    left out, since one below the plane is common in adults."""
    ph = make_phantom(PhantomConfig(spacing=0.6, germs=(37, 47)))
    s = DQ.signs(ph.labels)
    assert s["germs"] == ["lower_left", "lower_right"] and s["germ_objects"] == 2 and not s["extra_objects"]
    d = DQ.assess(ph.labels, None)
    assert d["blocked"] and d["basis"] == ["age_unknown", "germs"]


def test_the_germ_sign_s_scope_is_the_registry_s(permanent):
    """Recheck of stage 6, N2(a): the positions a germ can be at are ``tooth_scope.germ_to_position`` - 7, as v0 (a
    third molar below the plane is common in adults); counting position 8 too, the phantom's impacted 38 is one."""
    from dentalct.params import load_params

    P = load_params()
    assert DQ.signs(permanent.labels, P)["germs"] == []
    P8 = P.with_changes("tooth_scope", value={**P["tooth_scope"], "germ_to_position": 8})
    assert DQ.signs(permanent.labels, P8)["germs"] == ["lower_left"]


def test_is_blocked_reads_both_checks():
    """M06: a result without the "blocked" key is blocked when either check did not clear it - the orientation as
    much as the dentition - and its planner file is a status."""
    from dentalct.analysis.pipeline import is_blocked

    ok_dent = {"type": "permanent", "blocked": False}
    ok_ori = {"status": "consistent"}
    assert not is_blocked({"qa": {"dentition": ok_dent, "orientation": ok_ori}})
    assert is_blocked({"qa": {"dentition": ok_dent, "orientation": {"status": "unconfirmed"}}})
    assert is_blocked({"qa": {"dentition": ok_dent}})
    assert is_blocked({"qa": {"dentition": {"type": "mixed", "blocked": True}, "orientation": ok_ori}})
    assert is_blocked({"qa": {"orientation": ok_ori}})


def test_an_edited_map_is_checked_again(tmp_path, monkeypatch, permanent):
    """predict's records hold only for its own, unedited map: a map edited afterwards (3D Slicer) gets the checks
    again - an edit that adds a primary tooth class blocks the numbering (age unknown)."""
    from dentalct import cli
    from dentalct.io import write_image

    _fake_model(permanent, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", None)
    out = tmp_path / "p"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    seg = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert not seg["qa"]["dentition"]["blocked"]
    labels = out / "ABCDEFGH_cbct_labels.nii.gz"
    write_image(_relabel(sitk.ReadImage(str(labels)), lambda a: np.where(a == 14, 54, a)), labels)
    assert cli.main(["analyze", "--image", str(out / "ABCDEFGH_cbct_image.nii.gz"), "--labels", str(labels),
                     "--out", str(tmp_path / "a"), "--no-figures"]) == 0
    a = json.loads((tmp_path / "a" / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["blocked"]["rule"] == "3.6" and a["provenance"]["labels_source"] == "edited_after_model"
    assert a["qa"]["dentition"]["type"] == "mixed"
    assert_no_tooth_number(tmp_path / "a")


def test_the_mesh_gate_itself_refuses(tmp_path, permanent):
    """The mesh export checks the records itself too (every command checks before it, so this layer is tested on
    its own): a blocked dentition, an unconfirmed orientation or a missing record - no mesh."""
    from dentalct import cli
    from dentalct.qa import orientation as OQ

    ok_d = DQ.assess(permanent.labels, "040Y")
    ok_o = OQ.assess(permanent.labels, study_kind="phantom", trust_phantom_id=True)
    for d, o in ((DQ.assess(permanent.labels, "120M"), ok_o), (ok_d, {"status": "unconfirmed"}), (None, ok_o),
                 (ok_d, None)):
        assert cli._gated_meshes(permanent.labels, tmp_path / "m", "X", d, o) is None
    assert not (tmp_path / "m").exists()


def test_an_age_that_arrives_after_predict_is_checked(tmp_path, monkeypatch, permanent):
    """S-4 (recheck): predict ran while the age was unknown (no age data in the sidecar, no sign: the usual mask);
    the sidecar of the 12-year-old comes afterwards, next to the volume and to the outputs (as migrate rewrites a
    sidecar and its copies) - analyze and meshes check the age, block, and predict's files lose their numbers.
    Next to the outputs only, it differs from the volume's: analyze and meshes refuse the folder and write nothing
    (the user's decision of 11.11.2026).  (Without any sidecar a clinic volume blocks at once: recheck N2.)"""
    import shutil

    from dentalct import cli

    _fake_model(permanent, monkeypatch)
    (tmp_path / "in").mkdir()
    (tmp_path / "later").mkdir()
    later = _write_input(permanent, tmp_path / "later", "150M")      # the 12-year-old's sidecar, arriving later
    inp = _write_input(permanent, tmp_path / "in", None)             # predict runs with no age data
    out = tmp_path / "p"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out)]) == 0
    seg = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "fdi" and seg["qa"]["dentition"]["age"]["value"] is None
    shutil.copy(later.with_name("ABCDEFGH_cbct.json"), out / "ABCDEFGH_cbct.json")
    labels = out / "ABCDEFGH_cbct_labels.nii.gz"
    before = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
    with pytest.raises(SystemExit, match="gives another age than its copy in this folder"):
        cli.main(["meshes", "--labels", str(labels), "--out", str(tmp_path / "m")])
    with pytest.raises(SystemExit, match="gives another age than its copy in this folder"):
        cli.main(["analyze", "--image", str(out / "ABCDEFGH_cbct_image.nii.gz"), "--labels", str(labels),
                  "--out", str(tmp_path / "a"), "--no-figures"])
    assert {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()} == before
    assert not (tmp_path / "m").exists() and not (tmp_path / "a").exists()
    shutil.copy(later.with_name("ABCDEFGH_cbct.json"), inp.with_name("ABCDEFGH_cbct.json"))
    assert cli.main(["meshes", "--labels", str(labels), "--out", str(tmp_path / "m")]) == 2
    assert cli.main(["analyze", "--image", str(out / "ABCDEFGH_cbct_image.nii.gz"), "--labels", str(labels),
                     "--out", str(tmp_path / "a"), "--no-figures"]) == 0
    a = json.loads((tmp_path / "a" / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["blocked"]["rule"] == "3.6" and a["qa"]["dentition"]["basis"][0] == "age_under_adult"
    assert_no_tooth_number(tmp_path / "a")
    assert_no_tooth_number(out)                                      # predict's files follow the block


def test_meshes_refuse_a_partly_numbered_map(tmp_path, mixed):
    """M12 (recheck): an adult's map whose germs have no number - `meshes` takes no map with unnumbered teeth, even
    when its orientation is confirmed and the dentition check would only withhold a jaw."""
    from dentalct import cli
    from dentalct.io import write_image

    (tmp_path / "in").mkdir()
    inp = _write_input(mixed, tmp_path / "in", "034Y")
    labels = tmp_path / "in" / "ABCDEFGH_cbct_labels.nii.gz"
    write_image(_germs_unnumbered(mixed), labels)
    assert cli.main(["meshes", "--labels", str(labels), "--image", str(inp), "--out", str(tmp_path / "m")]) == 2
    assert not (tmp_path / "m").exists() or not list((tmp_path / "m").glob("*.stl"))


def test_numbering_flags_stay_out_of_a_blocked_study(tmp_path, monkeypatch, permanent, capsys):
    """X7 (recheck): a child's map in which the model gave 37 the number 47 - the post-processing flags it with a
    tooth number and a side; under the block the flag reaches neither a file nor the console."""
    from dentalct import cli

    wrong = _relabel(permanent.labels, lambda a: np.where(a == 37, 47, a))

    class Ph:
        hu, labels = permanent.hu, wrong

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "120M")
    capsys.readouterr()
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(tmp_path / "p")]) == 0
    console = capsys.readouterr().out
    assert "post-processing not shown" in console and not _token_leaks(console.split("->")[0])
    assert_no_tooth_number(tmp_path / "p")
    # the same map of an adult: the flag is there (the test map does trigger it)
    d = tmp_path / "adult"
    d.mkdir()
    inp = _write_input(permanent, d, "040Y")
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(d / "p")]) == 0
    assert "47" in json.dumps(json.loads((d / "p" / "ABCDEFGH_cbct_segmentation.json").read_text())
                              ["postprocess"]["numbering_flags"])


def test_a_map_renumbered_from_the_scan_supersedes_predict_s(tmp_path, monkeypatch, permanent):
    """S-1 (recheck): the scan's numbering replaced numbers of predict's map (an adult, nothing blocks): predict's
    record says so, `meshes` refuses predict's map and takes the renumbered one."""
    from dentalct import cli
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    swapped = _relabel(permanent.labels, lambda a: np.where(a == 12, 13, np.where(a == 13, 12, a)))

    class Ph:
        hu, labels = permanent.hu, swapped

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "040Y")
    write_ios_crowns(ios_crowns(permanent), tmp_path / "scans", "ABCDEFGH")
    p = tmp_path / "p"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(p), "--no-postprocess"]) == 0
    assert cli.main(["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(p / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(p), "--no-figures", "--renumber-from-scan",
                     "--scan", str(tmp_path / "scans"), "--confirm-renumbering", "12:13,13:12", "--by", "D1"]) == 0
    seg = json.loads((p / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["superseded_by"] == "ABCDEFGH_cbct_labels_scan_numbering.nii.gz" and seg["mask_variant"] == "fdi"
    assert cli.main(["meshes", "--labels", str(p / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(tmp_path / "m")]) == 2
    assert cli.main(["meshes", "--labels", str(p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz"), "--image",
                     str(p / "ABCDEFGH_cbct_image.nii.gz"), "--out", str(tmp_path / "m2")]) == 0
    assert (tmp_path / "m2" / "ABCDEFGH_cbct_tooth_12.stl").is_file()


def test_an_unreadable_header_age_blocks_like_a_minor(tmp_path, monkeypatch, permanent, capsys):
    """The user's decision of 08.11.2026 (2 a): the header holds an age that does not read - rule 3.6 blocks the
    numbering as for a minor, whatever the image; no age at all leaves it to the signs, as before.  predict,
    analyze and meshes all read the status from the anonymiser's sidecar."""
    from dentalct import cli

    d = DQ.assess(permanent.labels, None, age_status="unreadable")
    assert d["blocked"] and d["type"] == "unknown" and d["basis"][0] == "age_unreadable"
    assert "param_pending:dentition_adult_age_years" in d["reasons"]
    assert d["age"] == {"value": None, "source": None, "status": "unreadable"}
    assert not DQ.assess(permanent.labels, None, age_status="unknown")["blocked"]
    assert not DQ.assess(permanent.labels, "045Y", age_status="known")["blocked"]
    _fake_model(permanent, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", None, status="unreadable")
    out = tmp_path / "p"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(out), "--meshes"]) == 0
    seg = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["qa"]["dentition"]["basis"][0] == "age_unreadable" and not (out / "meshes").exists()
    labels = out / "ABCDEFGH_cbct_labels.nii.gz"
    assert cli.main(["analyze", "--image", str(out / "ABCDEFGH_cbct_image.nii.gz"), "--labels", str(labels),
                     "--out", str(tmp_path / "a"), "--no-figures"]) == 0
    a = json.loads((tmp_path / "a" / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["blocked"]["rule"] == "3.6" and a["qa"]["dentition"]["age"]["status"] == "unreadable"
    report = (tmp_path / "a" / "ABCDEFGH_cbct_report.html").read_text(encoding="utf-8")
    assert "однозначного віку на дату знімка з них не виходить" in report
    assert_no_tooth_number(out)
    assert_no_tooth_number(tmp_path / "a")
    # the same image with a numbered map edited in a viewer: meshes checks it again, with the sidecar's status
    edited = tmp_path / "e"
    edited.mkdir()
    from dentalct.io import write_image

    write_image(permanent.labels, edited / "ABCDEFGH_cbct_labels.nii.gz")
    (edited / "ABCDEFGH_cbct.json").write_text((out / "ABCDEFGH_cbct.json").read_text(encoding="utf-8"),
                                               encoding="utf-8")
    capsys.readouterr()
    assert cli.main(["meshes", "--labels", str(edited / "ABCDEFGH_cbct_labels.nii.gz"), "--image",
                     str(out / "ABCDEFGH_cbct_image.nii.gz"), "--out", str(tmp_path / "m")]) == 2
    assert "rule 3.6" in capsys.readouterr().out                      # the dentition's gate, not the orientation's
    # review E6: analyze's own check of a map that is not predict's, with the sidecar's status
    assert cli.main(["analyze", "--image", str(out / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(edited / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(tmp_path / "a2"), "--no-figures"]) == 0
    a2 = json.loads((tmp_path / "a2" / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a2["qa"]["dentition"]["basis"][0] == "age_unreadable"
    assert_no_tooth_number(tmp_path / "a2")
    # review E8: the library call with the sidecar's patient block
    from dentalct.analysis import analyze_case

    r = analyze_case(permanent.hu, permanent.labels, "phantom:age", trust_phantom_id=True, log=lambda *a: None,
                     patient={"sex": "F", "age": None, "age_source": None, "age_status": "unreadable"})
    assert r["qa"]["dentition"]["basis"][0] == "age_unreadable" and r["blocked"]["rule"] == "3.6"


def test_a_record_made_without_the_age_status_is_checked_again(permanent):
    """A predict record of an earlier version has no age status: it is not taken as made with this one."""
    old = {"age": {"value": None, "source": None}}
    assert not DQ.same_age(old, None, "unreadable") and not DQ.same_age(old, None, None)
    assert DQ.same_age({"age": {"value": None, "source": None, "status": "unknown"}}, None, "unknown")
    assert not DQ.same_age({"age": {"value": None, "source": None, "status": "unknown"}}, None, "unreadable")


# ----------------------------------------------------------------------------------------------
# Review of stages 2-3 of the audit of 17.11.2026: the path after a confirmed renumbering (S6, minors 4-6)
# ----------------------------------------------------------------------------------------------

def test_a_confirmed_change_the_recheck_blocks_writes_nothing_with_numbers(tmp_path, monkeypatch, permanent, capsys):
    """C7 (review S6): the scan calls 15 a primary 55; the doctor confirms 15:55; the renumbered map holds a primary
    number and the age is unknown, so rule 3.6 blocks the study: no renumbered map, no journal, no fusion, no number on
    the console; predict's own numbers are withdrawn."""
    import re

    from dentalct import cli
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    class Ph:
        hu, labels = permanent.hu, permanent.labels

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", None)
    crowns = ios_crowns(permanent)
    crowns["upper"][55] = crowns["upper"].pop(15)
    write_ios_crowns(crowns, tmp_path / "scans", "ABCDEFGH")
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(tmp_path / "p"), "--no-postprocess",
                     "--meshes"]) == 0
    seg = json.loads((tmp_path / "p" / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "fdi" and not seg["qa"]["dentition"]["blocked"]
    capsys.readouterr()
    out = tmp_path / "a"
    assert cli.main(["analyze", "--image", str(tmp_path / "p" / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(tmp_path / "p" / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(out), "--no-figures",
                     "--scan", str(tmp_path / "scans"), "--confirm-renumbering", "15:55", "--by", "D1"]) == 0
    console = capsys.readouterr().out
    a = json.loads((out / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["blocked"]["rule"] == "3.6"
    assert not (out / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz").exists() and not (out / "fusion").exists()
    assert not (out / "ABCDEFGH_cbct_renumbering.json").exists()
    assert_no_tooth_number(out)
    assert "renumbered from the scan" not in console
    assert not re.search(r"'(?:scan|cbct)':\s*(?:[1-4][1-8]|[5-8][1-5])", console), console
    seg = json.loads((tmp_path / "p" / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "unnumbered" and seg["numbers_withdrawn"]


def test_a_confirmed_change_whose_map_fails_the_orientation_check_is_blocked(tmp_path, monkeypatch, permanent,
                                                                             capsys):
    """C6 (review S6): the renumbered map is checked for its orientation again; when that check does not clear it,
    nothing with the scan's numbers is written - not even for a moment - and the analysis is blocked; the console
    says so and announces no renumbering (author mutant S6b: without the recheck the blocked analysis removed the
    files again, so only the console told)."""
    from dentalct import cli
    from dentalct import provenance as PV
    from dentalct.qa import orientation as OQ
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    swapped = _relabel(permanent.labels, lambda a: np.where(a == 12, 13, np.where(a == 13, 12, a)))

    class Ph:
        hu, labels = permanent.hu, swapped

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "040Y")
    write_ios_crowns(ios_crowns(permanent), tmp_path / "scans", "ABCDEFGH")
    p = tmp_path / "p"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(p), "--no-postprocess"]) == 0
    first = PV.image_digest(sitk.ReadImage(str(p / "ABCDEFGH_cbct_labels.nii.gz")))
    real = OQ.assess

    def assess(lbls, **kw):           # the renumbered map (any other map than predict's) fails the check
        r = real(lbls, **kw)
        return r if PV.image_digest(lbls) == first else {**r, "status": "unconfirmed", "problems": ["synthetic"]}

    monkeypatch.setattr(OQ, "assess", assess)
    out = tmp_path / "a"
    capsys.readouterr()
    assert cli.main(["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
                     str(p / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(out), "--no-figures",
                     "--scan", str(tmp_path / "scans"), "--confirm-renumbering", "12:13,13:12", "--by", "D1"]) == 0
    console = capsys.readouterr().out
    a = json.loads((out / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["blocked"]["rule"] == "orientation" and not (out / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz").exists()
    assert not (out / "ABCDEFGH_cbct_renumbering.json").exists() and not (out / "fusion").exists()
    assert "the orientation check blocks the study" in console, console
    assert "renumbered from the scan" not in console and "D1" not in console, console


def test_the_journal_names_the_doctor_the_outputs_do_not_and_a_later_run_removes_it(tmp_path, monkeypatch, permanent,
                                                                                     capsys):
    """Minors 4-6 of the review of stages 2-3: who confirmed a renumbering is in the journal only (the outputs name
    the role and the event); the journal is written before the renumbered map; predict's meshes, which carry the old
    numbers, are removed; a later analysis in the same folder without a confirmation removes the renumbered map and
    its journal (the analysis keeps the CBCT numbers)."""
    from dentalct import cli
    from dentalct import doctor_age as DA
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    swapped = _relabel(permanent.labels, lambda a: np.where(a == 12, 13, np.where(a == 13, 12, a)))

    class Ph:
        hu, labels = permanent.hu, swapped

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "040Y")
    write_ios_crowns(ios_crowns(permanent), tmp_path / "scans", "ABCDEFGH")
    p = tmp_path / "p"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(p), "--no-postprocess", "--meshes"]) == 0
    assert (p / "meshes" / "ABCDEFGH_cbct_tooth_12.stl").exists()
    capsys.readouterr()
    args = ["analyze", "--image", str(p / "ABCDEFGH_cbct_image.nii.gz"), "--labels",
            str(p / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(p), "--scan", str(tmp_path / "scans")]
    assert cli.main(args + ["--confirm-renumbering", "12:13,13:12", "--by", "DOCTORX"]) == 0
    console = capsys.readouterr().out
    journal = json.loads((p / "ABCDEFGH_cbct_renumbering.json").read_text(encoding="utf-8"))
    assert journal["confirmed_by"] == "DOCTORX" and journal["role"] == "doctor" and journal["event_id"]
    for name in ("ABCDEFGH_cbct_analysis.json", "ABCDEFGH_cbct_planner.json", "ABCDEFGH_cbct_report.html",
                 "fusion/ABCDEFGH_cbct_fusion.json", "fusion/ABCDEFGH_cbct_planner_scan_frame.json"):
        text = (p / name).read_text(encoding="utf-8")
        assert "DOCTORX" not in text, name
    a = json.loads((p / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["provenance"]["inputs"]["renumbering"]["event_id"] == journal["event_id"]
    assert not list((p / "meshes").glob("ABCDEFGH_cbct_tooth_*.stl")) and "removed" in console
    assert "ABCDEFGH_cbct_renumbering.json" in {f.name for f in DA.analysis_files(p, "ABCDEFGH_cbct")}   # C8
    # a later run without a confirmation: the renumbered map and its journal go, the analysis keeps the CBCT numbers
    capsys.readouterr()
    out2 = tmp_path / "again"
    shutil.copytree(p, out2)
    assert cli.main([x.replace(str(p), str(out2)) for x in args]) == 0
    assert not (out2 / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz").exists()
    assert not (out2 / "ABCDEFGH_cbct_renumbering.json").exists()
    a2 = json.loads((out2 / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a2["provenance"]["inputs"]["labels_renumbered_from_scan"] is False
    assert "of an earlier run removed" in capsys.readouterr().out


def test_the_confirmation_arguments_are_checked(tmp_path, permanent):
    """Review of stages 2-3, mutants C2 and C3: a number named twice, and a confirmation without a scan, are refused
    before anything runs."""
    from dentalct import cli

    with pytest.raises(SystemExit, match="names 16 twice"):
        cli._renumbering_arg("16:17,16:18")
    with pytest.raises(SystemExit, match="CBCT:scan pairs"):
        cli._renumbering_arg("16-17")
    img, lbl = str(tmp_path / "ABCDEFGH_cbct.nii.gz"), str(tmp_path / "ABCDEFGH_cbct_labels.nii.gz")
    with pytest.raises(SystemExit, match="needs the scan"):
        cli.main(["analyze", "--image", img, "--labels", lbl, "--out", str(tmp_path / "a"),
                  "--confirm-renumbering", "16:17", "--by", "D1"])
    with pytest.raises(SystemExit, match="needs --by"):
        cli.main(["analyze", "--image", img, "--labels", lbl, "--out", str(tmp_path / "a"), "--scan", str(tmp_path),
                  "--confirm-renumbering", "16:17"])
    assert not (tmp_path / "a").exists()
