"""R-QA-04 / R-MIG-06: the orientation check, the doctor's confirmation and the outputs without sides."""

import json
import re

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct import labels as L
from dentalct.qa import orientation as OQ
from dentalct.synthetic import PhantomConfig, flip_header, make_phantom

from test_dentition import _fake_model, assert_no_tooth_number

VERIFIED = [{"name": "test_device", "_file": "test.yaml", "match": {"manufacturer": "ACME", "model": "CBCT-1"},
             "orientation": {"lr_header_verified": True,
                             "lr_phantom_test": {"result": "passed", "record": "test record"}}}]
UNVERIFIED = [{**VERIFIED[0], "orientation": {"lr_header_verified": False,
                                              "lr_phantom_test": {"result": "not_done", "record": None}}}]
DEVICE = {"manufacturer": "ACME", "model": "CBCT-1"}
# a side word, also inside identifiers (``lower_left``, ``canal_left``): bounded by anything but a letter
SIDE_WORDS = re.compile(r"(?i)(?<![a-zа-яіїєґ'])(?:left|right|лів(?:ий|а|е|ого|ої|ій|ому|ою|і)|"
                        r"прав(?:ий|а|е|ого|ої|ій|ому|ою|і)|ліворуч|праворуч)(?![a-zа-яіїєґ'])")


@pytest.fixture(scope="module")
def ph():
    return make_phantom(PhantomConfig(spacing=0.6))


@pytest.mark.parametrize("axis", ["lr", "ap", "si"])
def test_anatomy_finds_a_flipped_header_on_every_axis(ph, axis):
    """The labels show a header flipped on any axis (100 % of the phantoms, R-QA-04): up-down and front-back as the
    model would label them too; left-right only because these labels are the phantom's own."""
    assert OQ.anatomy(ph.labels) == {"lr": False, "si": False, "ap": False}
    flipped = OQ.anatomy(flip_header(ph.labels, axis))
    assert flipped[axis] is True and all(v is False for k, v in flipped.items() if k != axis)
    d = OQ.assess(flip_header(ph.labels, axis), study_kind="phantom")
    assert d["status"] == "unconfirmed" and f"anatomy_contradicts_header:{axis}" in d["problems"]
    assert d["reasons"] == ["orientation_unconfirmed"] and OQ.unconfirmed(d)


def test_left_right_needs_a_verified_profile_or_the_doctor(ph):
    """The decision of 06.11: left-right of a clinic scan only from a device profile with a passed phantom test,
    else the doctor confirms; phantoms and open datasets are trusted."""
    for kind in ("phantom", "public"):
        d = OQ.assess(ph.labels, study_kind=kind)
        assert d["status"] == "consistent" and d["lr"]["trusted_because"] and not d["problems"]
    d = OQ.assess(ph.labels, study_kind="clinic", device=DEVICE, profiles=[])
    assert d["status"] == "unconfirmed" and d["problems"] == ["lr_no_device_profile"]
    d = OQ.assess(ph.labels, study_kind="clinic", device=DEVICE, profiles=UNVERIFIED)
    assert d["status"] == "unconfirmed" and d["problems"] == ["lr_header_not_verified"]
    d = OQ.assess(ph.labels, study_kind="clinic", device=DEVICE, profiles=VERIFIED)
    assert d["status"] == "consistent" and "test_device" in d["lr"]["trusted_because"]
    assert OQ.assess(ph.labels, study_kind="unvalidated", device=DEVICE, profiles=[])["status"] == "unconfirmed"
    # a verified device does not cover a header that the anatomy contradicts
    d = OQ.assess(flip_header(ph.labels, "si"), study_kind="clinic", device=DEVICE, profiles=VERIFIED)
    assert d["status"] == "unconfirmed"


def test_profiles_shipped_match_nothing_yet():
    """configs/devices: the clinic's two devices, with header strings still to come from a real export (OQ23) and
    no phantom test passed - they match no scan and trust no left-right."""
    profiles = OQ.load_profiles()
    assert {p["name"] for p in profiles} == {"sirona_axeos", "sirona_orthophos_s_3d"}
    for p in profiles:
        assert p["match"]["manufacturer"] == "verify" and not OQ.lr_verified(p)
        assert OQ.match_profile({"manufacturer": "verify", "model": "verify"}, [p]) is None
    assert OQ.match_profile({"manufacturer": " acme ", "model": "cbct-1"}, VERIFIED) is VERIFIED[0]
    assert OQ.match_profile({"manufacturer": "ACME", "model": "CBCT-2"}, VERIFIED) is None
    assert OQ.match_profile(None, VERIFIED) is None
    half = [{**VERIFIED[0], "orientation": {"lr_header_verified": True, "lr_phantom_test": {"result": "passed"}}}]
    assert not OQ.lr_verified(half[0])                             # a passed test without its record does not count


def test_confirmation_binds_to_the_volume_and_the_doctor(ph):
    doc = OQ.confirmation("ABCDEFGH_cbct", "a" * 64, user="dr-1", role="doctor", event_id="e1")
    assert "at" not in doc["event"] and not re.search(r"\d{4}-\d{2}-\d{2}", json.dumps(doc))   # no date
    d = OQ.assess(ph.labels, study_kind="clinic", device=DEVICE, profiles=[], confirmation_doc=doc,
                  volume_sha256="a" * 64, study_id="ABCDEFGH_cbct")
    assert d["status"] == "confirmed" and d["confirmed_by"] == {"role": "doctor", "event": "e1"}
    assert d["overrides"] == ["lr_no_device_profile"] and not OQ.unconfirmed(d)
    for bad in ({"volume_sha256": "b" * 64}, {"study_id": "ZZZZZZZZ_cbct"}, {"by": {"role": "doctor"}},
                {"by": {"user": "dr-1"}}, {"event": {}}, {"schema_version": "other"}):
        d = OQ.assess(ph.labels, study_kind="clinic", profiles=[], confirmation_doc={**doc, **bad},
                      volume_sha256="a" * 64, study_id="ABCDEFGH_cbct")
        assert d["status"] == "unconfirmed", bad
    # a volume derived by predict carries it over; a confirmation of a flipped header is the doctor's call, recorded
    der = OQ.with_derived(doc, "c" * 64, "predict")
    assert OQ.holds_for(der, {"c" * 64}, "ABCDEFGH_cbct") and OQ.holds_for(der, "a" * 64)
    d = OQ.assess(flip_header(ph.labels, "ap"), study_kind="clinic", profiles=[], confirmation_doc=doc,
                  volume_sha256={"a" * 64}, study_id="ABCDEFGH_cbct")
    assert d["status"] == "confirmed" and "anatomy_contradicts_header:ap" in d["overrides"]


def test_too_little_anatomy_or_a_failed_check_is_unconfirmed(ph, monkeypatch):
    no_front = sitk.GetArrayFromImage(ph.labels).copy()
    no_front[np.isin(no_front, [f for f in L.PERMANENT_FDI if L.position(f) <= 2])] = 0
    img = sitk.GetImageFromArray(no_front)
    img.CopyInformation(ph.labels)
    d = OQ.assess(img, study_kind="phantom")
    assert d["status"] == "unconfirmed" and "anatomy_not_enough:ap" in d["problems"]

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(OQ, "anatomy", boom)
    d = OQ.assess(ph.labels, study_kind="phantom")
    assert d["status"] == "unconfirmed" and d["problems"][0] == "check_failed" and d["error"] == "RuntimeError"
    assert OQ.unconfirmed(None) and OQ.unconfirmed({}) and OQ.unconfirmed({"status": "other"})


def test_library_analysis_of_an_unconfirmed_study_names_no_side(ph):
    """analyze_case on a clinic study without the CLI's device and confirmation: left-right stays unconfirmed, and
    not even the QA record names a quadrant (a quadrant's name is a side)."""
    from dentalct.analysis import analyze_case
    from dentalct.analysis.pipeline import to_json

    r = analyze_case(ph.hu, ph.labels, "ABCDEFGH_cbct", log=lambda *a: None, patient={"age": "040Y"})
    assert r["blocked"]["reasons"] == ["orientation_unconfirmed"] and r["qa"]["orientation"]["status"] == "unconfirmed"
    text = json.dumps(to_json(r), ensure_ascii=False)
    assert "objects_per_jaw" in text and not SIDE_WORDS.findall(text), SIDE_WORDS.findall(text)[:5]


def test_fusion_refuses_an_unconfirmed_orientation(tmp_path, ph):
    """fuse() without the analysis but with an unconfirmed orientation registers nothing and writes no file."""
    from dentalct.fusion import fuse
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    write_ios_crowns(ios_crowns(ph), tmp_path / "scan", "PH")
    ori = OQ.assess(ph.labels, study_kind="clinic", profiles=[])
    res = fuse(ph.labels, [tmp_path / "scan"], tmp_path / "f", "X", log=lambda *a: None, orientation=ori)
    assert res["planner"] is None and res["blocked"]["reasons"] == ["orientation_unconfirmed"]
    assert not (tmp_path / "f").exists() or not any((tmp_path / "f").iterdir())


def test_unsided_mask():
    a = np.array([[[0, 1, 2, 3, 4, 5, 6, 7, 11, 136, 92, 101, 102, 103, 104, 105]]], dtype=np.uint8)
    assert L.to_unnumbered_unsided(a).tolist() == [[[0, 1, 2, 92, 92, 0, 0, 7, 90, 91, 92, 101, 102, 1, 1, 105]]]
    assert L.sided_values([1, 3, 6, 103, 105]) == [3, 6, 103]


# ----------------------------------------------------------------------------------------------
# Breakage test: an unconfirmed clinic scan - no number and no side in any file; confirmed - as usual
# ----------------------------------------------------------------------------------------------

def _side_leaks(folder) -> list[str]:
    out = []
    for p in sorted(folder.rglob("*")):
        if p.suffix == ".json":
            text = json.dumps(json.loads(p.read_text(encoding="utf-8")), ensure_ascii=False)
        elif p.suffix == ".html":
            text = re.sub(r"<style>.*?</style>", "", p.read_text(encoding="utf-8"), flags=re.S)
        elif p.suffix == ".ctbl":
            text = p.read_text(encoding="utf-8")
        else:
            continue
        out += [f"{p.name}: {m.group(0)}" for m in SIDE_WORDS.finditer(text)]
    return out


def test_unconfirmed_orientation_leaves_no_number_and_no_side(tmp_path, monkeypatch, ph):
    """R-QA-04 (BT): a clinic scan of an adult whose orientation nobody confirmed: the mask is unnumbered_unsided
    (no canal side, no sinus), no file names a tooth or a side, the planner file is a status, nothing is fused or
    meshed.  After the doctor's confirmation the same scan gives the usual outputs."""
    from dentalct import cli, fusion, volmeta
    from dentalct.io import image_info, write_image, write_json
    from dentalct.synthetic import ios_crowns, write_ios_crowns

    _fake_model(ph, monkeypatch)
    write_ios_crowns(ios_crowns(ph), tmp_path / "scans", "ABCDEFGH")
    calls = []
    real_fuse = fusion.fuse
    monkeypatch.setattr(fusion, "fuse", lambda *a, **k: calls.append(1) or real_fuse(*a, **k))
    (tmp_path / "in").mkdir()
    inp = tmp_path / "in" / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), inp)
    write_json(volmeta.sidecar_path(inp), volmeta.sidecar("ABCDEFGH_cbct", sex="M", age="040Y", days_from_first="0",
                                                          tech={}, info=image_info(ph.raw()),
                                                          age_source="birth_and_study_dates"))
    out = tmp_path / "out"
    assert cli.main(["run", str(inp), "--model", "x", "--out", str(out), "--meshes", "--no-figures",
                     "--renumber-from-scan", "--scan", str(tmp_path / "scans")]) == 0
    assert not calls                                        # no numbering from the scan, no fusion
    assert_no_tooth_number(out)
    assert not _side_leaks(out), _side_leaks(out)[:10]
    vals = {int(v) for v in np.unique(sitk.GetArrayFromImage(sitk.ReadImage(str(out / "ABCDEFGH_cbct_labels.nii.gz"))))}
    assert not L.sided_values(vals) and L.CANAL_UNSIDED in vals and not L.numbered_values(vals)
    seg = json.loads((out / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "unnumbered_unsided" and seg["qa"]["orientation"]["status"] == "unconfirmed"
    a = json.loads((out / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert a["blocked"]["reasons"] == ["orientation_unconfirmed"] and a["blocked"]["unsided"]
    assert a["qa"]["dentition"]["type"] == "permanent" and not a["qa"]["dentition"]["blocked"]
    assert a["not_assessed"]["numbering"] == ["orientation_unconfirmed"] and a["teeth"] == {}
    p = json.loads((out / "ABCDEFGH_cbct_planner.json").read_text(encoding="utf-8"))
    assert p["status"] == "not_assessable" and p["reasons"] == ["orientation_unconfirmed"] and "teeth" not in p
    html = (out / "ABCDEFGH_cbct_report.html").read_text(encoding="utf-8")
    assert "Орієнтацію знімка не підтверджено" in html and "confirm-orientation" in html
    assert not (out / "meshes").exists()
    assert cli.main(["meshes", "--labels", str(out / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(tmp_path / "m")]) == 2
    # the doctor confirms the anonymised volume: the same run gives teeth, numbers and the usual mask
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-test"]) == 0
    out2 = tmp_path / "out2"
    assert cli.main(["run", str(inp), "--model", "x", "--out", str(out2), "--no-figures"]) == 0
    b = json.loads((out2 / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert not b.get("blocked") and b["teeth"] and b["qa"]["orientation"]["status"] == "confirmed"
    assert b["qa"]["orientation"]["confirmed_by"]["role"] == "doctor"
    seg2 = json.loads((out2 / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg2["mask_variant"] == "fdi"
    conf = json.loads((out2 / "ABCDEFGH_cbct_orientation.json").read_text(encoding="utf-8"))
    assert conf["derived"] and conf["derived"][0]["by"] == "predict"
    assert "Орієнтацію підтвердив лікар" in (out2 / "ABCDEFGH_cbct_report.html").read_text(encoding="utf-8")
    # a confirmation does not carry over to another volume of the same study ID
    other = tmp_path / "other"
    other.mkdir()
    write_image(flip_header(ph.raw(), "lr"), other / "ABCDEFGH_cbct.nii.gz")
    (other / "ABCDEFGH_cbct_orientation.json").write_text((tmp_path / "in" / "ABCDEFGH_cbct_orientation.json")
                                                          .read_text(encoding="utf-8"), encoding="utf-8")
    assert cli.main(["run", str(other / "ABCDEFGH_cbct.nii.gz"), "--model", "x", "--out", str(tmp_path / "out3"),
                     "--no-figures"]) == 0
    c = json.loads((tmp_path / "out3" / "ABCDEFGH_cbct_analysis.json").read_text(encoding="utf-8"))
    assert "orientation_unconfirmed" in c["blocked"]["reasons"] and c["blocked"]["unsided"]
    assert "lr_no_device_profile" in c["qa"]["orientation"]["problems"]      # predict's record, not the mask's
