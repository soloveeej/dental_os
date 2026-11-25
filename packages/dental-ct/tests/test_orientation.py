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

VERIFIED = [{"name": "test_device", "_file": "test.yaml",
             "match": {"manufacturer": "ACME", "model": "CBCT-1", "software_versions": "VA20A\\4.3"},
             "orientation": {"lr_header_verified": True,
                             "lr_phantom_test": {"result": "passed", "record": "test record",
                                                 "export_path": "test export, settings as tested"}}}]
UNVERIFIED = [{**VERIFIED[0], "orientation": {"lr_header_verified": False,
                                              "lr_phantom_test": {"result": "not_done", "record": None}}}]
DEVICE = {"manufacturer": "ACME", "model": "CBCT-1", "software_versions": "VA20A\\4.3"}
# a side word, also inside identifiers (``lower_left``, ``canal_left``): bounded by anything but a letter
SIDE_WORDS = re.compile(r"(?i)(?<![a-zа-яіїєґ'])(?:left|right|лів(?:ий|а|е|ого|ої|ій|ому|ою|і)|"
                        r"прав(?:ий|а|е|ого|ої|ій|ому|ою|і)|ліворуч|праворуч)(?![a-zа-яіїєґ'])"
                        r"|(?<![\w\-/])(?:[LR]|Q[1-8])(?![\w\-/])")     # m-8: "L", "R", a quadrant "Q3"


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
    d = OQ.assess(flip_header(ph.labels, axis), study_kind="phantom", trust_phantom_id=True)
    assert d["status"] == "unconfirmed" and d["problems"] == [f"anatomy_contradicts_header:{axis}"]
    assert d["reasons"] == ["orientation_unconfirmed"] and OQ.unconfirmed(d)


def _one_jaw(ph, jaw):
    arr = sitk.GetArrayFromImage(ph.labels).copy()
    other = [L.MANDIBLE if jaw == "upper" else L.MAXILLA] + [f for f in L.PERMANENT_FDI if L.jaw_of(f) != jaw]
    arr[np.isin(arr, other)] = 0
    img = sitk.GetImageFromArray(arr)
    img.CopyInformation(ph.labels)
    return img


@pytest.mark.parametrize("jaw", ["upper", "lower"])
@pytest.mark.parametrize("axis", [None, "lr", "ap", "si"])
def test_a_one_jaw_volume_is_judged_up_down_by_its_grey_values(ph, jaw, axis):
    """S3: a volume of one jaw (a small field of view) has no opposing jaw to put above or below: up-down comes from
    where the enamel lies, which only the grey image shows - with it every flipped header is found; the label map
    alone tells nothing on that axis (its values are no densities)."""
    lab, img = _one_jaw(ph, jaw), ph.hu
    if axis:
        lab, img = flip_header(lab, axis), flip_header(img, axis)
    assert OQ.anatomy(lab, img) == {k: k == axis for k in ("lr", "si", "ap")}
    assert OQ.anatomy(lab)["si"] is None
    d = OQ.assess(lab, study_kind="phantom", trust_phantom_id=True)          # no grey image: not judged
    assert d["status"] == "unconfirmed" and "anatomy_not_enough:si" in d["problems"]
    d = OQ.assess(lab, study_kind="phantom", trust_phantom_id=True, image=img)
    assert (d["status"] == "consistent") is (axis is None)
    # up-down contradicted by the enamel vote, whose numbers are pending: the reason names them; contradicted on
    # another axis (up-down agreeing), or judged without the vote, it does not (review of stage 6, M3 - mutant O1)
    vote = "param_pending:orientation_enamel_vote"
    assert (vote in d.get("reasons", [])) is (axis == "si"), d
    assert vote not in OQ.assess(lab, study_kind="phantom", trust_phantom_id=True).get("reasons", [])


def test_left_right_needs_a_verified_profile_or_the_doctor(ph):
    """The decision of 06.11: left-right of a clinic scan only from a device profile with a passed phantom test,
    else the doctor confirms.  A phantom is trusted by the record `dentalct phantom` wrote for its voxels (or a
    library caller's word for its own phantom) - never by its ID; an open-dataset ID gets no trust (C4)."""
    d = OQ.assess(ph.labels, study_kind="phantom", trust_phantom_id=True)
    assert d["status"] == "consistent" and "library call" in d["lr"]["trusted_because"] and not d["problems"]
    rec = OQ.phantom_record("phantom:x", "a" * 64, "b" * 64)
    d = OQ.assess(ph.labels, study_kind="phantom", phantom_doc=rec, volume_sha256="a" * 64)
    assert d["status"] == "consistent" and "its record" in d["lr"]["trusted_because"]
    der = OQ.with_derived(rec, "c" * 64, "predict")
    assert OQ.assess(ph.labels, study_kind="phantom", phantom_doc=der, volume_sha256="c" * 64)["status"] == \
        "consistent"
    for doc, digest in ((None, "a" * 64), (rec, "c" * 64), (rec, "b" * 64), ({**rec, "schema_version": "x"}, "a" * 64)):
        d = OQ.assess(ph.labels, study_kind="phantom", phantom_doc=doc, volume_sha256=digest)
        assert d["status"] == "unconfirmed" and d["problems"] == ["lr_phantom_without_record"], (doc, digest)
    # nor can a doctor's look make a phantom of a volume without its record
    conf = OQ.confirmation("phantom:x", "c" * 64, user="dr-1", role="doctor", event_id="e1")
    d = OQ.assess(ph.labels, study_kind="phantom", confirmation_doc=conf, volume_sha256="c" * 64,
                  study_id="phantom:x")
    assert d["status"] == "unconfirmed" and d["confirmation_does_not_cover"] == ["lr_phantom_without_record"]
    d = OQ.assess(ph.labels, study_kind="public", profiles=[])
    assert d["status"] == "unconfirmed" and d["problems"] == ["lr_no_device_profile"]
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
    assert OQ.match_profile({**DEVICE, "manufacturer": " acme ", "model": "cbct-1"}, VERIFIED) is VERIFIED[0]
    assert OQ.match_profile({**DEVICE, "model": "CBCT-2"}, VERIFIED) is None
    assert OQ.match_profile(None, VERIFIED) is None
    half = [{**VERIFIED[0], "orientation": {"lr_header_verified": True, "lr_phantom_test": {"result": "passed"}}}]
    assert not OQ.lr_verified(half[0])                             # a passed test without its record does not count
    assert all(p["match"]["software_versions"] == "verify" and
               p["orientation"]["lr_phantom_test"]["export_path"] == "verify" for p in profiles)


def test_device_trust_covers_the_export_path_only(ph, tmp_path):
    """S5, S-5: the decision trusts a device *and export path*: a test record without the export path it covers (or
    with `verify`) trusts nothing, and neither does a profile whose match does not pin that path by the software
    version - such a profile would trust every export of the device; check-config refuses it."""
    import shutil

    import yaml

    from dentalct.params import check_config, config_dir

    test = VERIFIED[0]["orientation"]["lr_phantom_test"]
    for path in (None, "", "verify", " Verify "):
        prof = {**VERIFIED[0], "orientation": {"lr_header_verified": True, "lr_phantom_test": {**test, "export_path": path}}}
        assert not OQ.lr_verified(prof), path
    assert OQ.lr_verified(VERIFIED[0])
    for sw in (None, "", "verify"):                       # the path not pinned: no trust (S-5)
        loose = {**VERIFIED[0], "match": {**VERIFIED[0]["match"], "software_versions": sw}}
        assert not OQ.lr_verified(loose), sw
    pinned = VERIFIED
    assert OQ.match_profile({**DEVICE, "software_versions": "va20a\\4.3"}, pinned) is pinned[0]
    for sw in (None, "VA20B\\4.3", "SomeOtherViewer 1.0 re-export"):
        assert OQ.match_profile({**DEVICE, "software_versions": sw}, pinned) is None
        d = OQ.assess(ph.labels, study_kind="clinic", device={**DEVICE, "software_versions": sw}, profiles=pinned)
        assert d["status"] == "unconfirmed" and d["problems"] == ["lr_no_device_profile"], sw
    # check-config reads the device profiles: "verified" without what lr_verified needs is an error
    cfg = tmp_path / "cfg"
    shutil.copytree(config_dir(), cfg)
    f = cfg / "devices" / "sirona_axeos.yaml"
    doc = yaml.safe_load(f.read_text(encoding="utf-8"))
    doc["match"].update(manufacturer="ACME", model="CBCT-1")           # software_versions still verify
    doc["orientation"] = {"lr_header_verified": True, "lr_phantom_test": {
        "result": "passed", "record": "phase 4 protocol 1", "export_path": "Sidexis 4.3, DICOM export"}}
    f.write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
    errors, _ = check_config(cfg)
    assert any("sirona_axeos.yaml" in e and "software_versions" in e for e in errors), errors
    assert OQ.assess(ph.labels, study_kind="clinic", device=DEVICE, config=cfg)["status"] == "unconfirmed"
    assert check_config()[0] == []                                     # the shipped profiles pass


def test_confirmation_binds_to_the_volume_and_the_doctor(ph):
    doc = OQ.confirmation("ABCDEFGH_cbct", "a" * 64, user="dr-1", role="doctor", event_id="e1")
    assert "at" not in doc["event"] and not re.search(r"\d{4}-\d{2}-\d{2}", json.dumps(doc))   # no date
    d = OQ.assess(ph.labels, study_kind="clinic", device=DEVICE, profiles=[], confirmation_doc=doc,
                  volume_sha256="a" * 64, study_id="ABCDEFGH_cbct")
    assert d["status"] == "confirmed" and d["confirmed_by"] == {"role": "doctor", "event": "e1"}
    assert d["overrides"] == ["lr_no_device_profile"] and not OQ.unconfirmed(d)
    for bad in ({"volume_sha256": "b" * 64}, {"study_id": "ZZZZZZZZ_cbct"}, {"by": {"role": "doctor"}},
                {"by": {"user": "dr-1"}}, {"by": {"user": "dr-1", "role": "assistant"}},
                {"by": {"user": "dr-1", "role": ""}}, {"event": {}}, {"schema_version": "other"}):
        d = OQ.assess(ph.labels, study_kind="clinic", profiles=[], confirmation_doc={**doc, **bad},
                      volume_sha256="a" * 64, study_id="ABCDEFGH_cbct")
        assert d["status"] == "unconfirmed", bad
    # a volume derived by predict carries it over
    der = OQ.with_derived(doc, "c" * 64, "predict")
    assert OQ.holds_for(der, {"c" * 64}, "ABCDEFGH_cbct") and OQ.holds_for(der, "a" * 64)


def test_a_confirmation_covers_only_the_contradictions_the_doctor_saw(ph):
    """S4: a plain confirmation covers what a look settles (no device profile, too little anatomy); a contradiction
    of the labels found after it is not covered until the doctor confirms again naming it (--acknowledge)."""
    flipped = flip_header(ph.labels, "ap")
    kw = dict(study_kind="clinic", profiles=[], volume_sha256={"a" * 64}, study_id="ABCDEFGH_cbct")
    plain = OQ.confirmation("ABCDEFGH_cbct", "a" * 64, user="dr-1", role="doctor", event_id="e1")
    assert plain["acknowledges"] == {"contradictions": []}
    d = OQ.assess(flipped, confirmation_doc=plain, **kw)
    assert d["status"] == "unconfirmed" and d["confirmation_does_not_cover"] == ["anatomy_contradicts_header:ap"]
    other = OQ.confirmation("ABCDEFGH_cbct", "a" * 64, user="dr-1", role="doctor", event_id="e2",
                            contradictions=["si"])
    assert OQ.assess(flipped, confirmation_doc=other, **kw)["status"] == "unconfirmed"
    seen = OQ.confirmation("ABCDEFGH_cbct", "a" * 64, user="dr-1", role="doctor", event_id="e3",
                           contradictions=["ap", "ap"])
    d = OQ.assess(flipped, confirmation_doc=seen, **kw)
    assert d["status"] == "confirmed" and d["overrides"] == ["anatomy_contradicts_header:ap", "lr_no_device_profile"]
    assert seen["acknowledges"]["contradictions"] == ["ap"]
    # an acknowledgement is no blank cheque for the other axes
    assert OQ.assess(flip_header(flipped, "si"), confirmation_doc=seen, **kw)["status"] == "unconfirmed"


def test_too_little_anatomy_or_a_failed_check_is_unconfirmed(ph, monkeypatch):
    no_front = sitk.GetArrayFromImage(ph.labels).copy()
    no_front[np.isin(no_front, [f for f in L.PERMANENT_FDI if L.position(f) <= 2])] = 0
    img = sitk.GetImageFromArray(no_front)
    img.CopyInformation(ph.labels)
    d = OQ.assess(img, study_kind="phantom", trust_phantom_id=True)
    assert d["status"] == "unconfirmed" and d["problems"] == ["anatomy_not_enough:ap"]

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(OQ, "anatomy", boom)
    d = OQ.assess(ph.labels, study_kind="phantom", trust_phantom_id=True)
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
    from dentalct.qa import dentition as DQ

    dent = DQ.assess(ph.labels, "040Y")
    ori = OQ.assess(ph.labels, study_kind="clinic", profiles=[])
    res = fuse(ph.labels, [tmp_path / "scan"], tmp_path / "f", "X", log=lambda *a: None, orientation=ori,
               dentition=dent)
    assert res["planner"] is None and res["blocked"]["reasons"] == ["orientation_unconfirmed"]
    # S6: no record is no clearance - without the orientation (or the dentition) nothing is registered either
    res = fuse(ph.labels, [tmp_path / "scan"], tmp_path / "f", "X", log=lambda *a: None, dentition=dent)
    assert res["planner"] is None and res["blocked"]["reasons"] == ["orientation_unconfirmed"]
    ok = OQ.assess(ph.labels, study_kind="phantom", trust_phantom_id=True)
    res = fuse(ph.labels, [tmp_path / "scan"], tmp_path / "f", "X", log=lambda *a: None, orientation=ok)
    assert res["planner"] is None and "mixed_dentition" in res["blocked"]["reasons"]
    assert not (tmp_path / "f").exists() or not any((tmp_path / "f").iterdir())


def test_unsided_mask():
    a = np.array([[[0, 1, 2, 3, 4, 5, 6, 7, 11, 136, 92, 101, 102, 103, 104, 105]]], dtype=np.uint8)
    assert L.to_unnumbered_unsided(a).tolist() == [[[0, 1, 2, 92, 92, 0, 0, 7, 90, 91, 92, 101, 102, 1, 1, 105]]]
    assert L.sided_values([1, 3, 6, 103, 105]) == [3, 6, 103]


# ----------------------------------------------------------------------------------------------
# Breakage test: an unconfirmed clinic scan - no number and no side in any file; confirmed - as usual
# ----------------------------------------------------------------------------------------------

def _side_leaks(folder) -> list[str]:
    """Side words in every file of a folder (S12): its name, the metadata of a volume, the text of anything else."""
    import gzip

    out = []
    for p in sorted(folder.rglob("*")):
        if p.is_dir():
            continue
        out += [f"name {p.name}: {m.group(0)}" for m in SIDE_WORDS.finditer(p.name)]
        name = p.name.lower()
        if name.endswith((".nii.gz", ".nii", ".nrrd", ".mha")):
            img = sitk.ReadImage(str(p))
            text = " ".join(img.GetMetaData(k) for k in img.GetMetaDataKeys())
        elif name.endswith(".json"):
            text = json.dumps(json.loads(p.read_text(encoding="utf-8")), ensure_ascii=False)
        elif name.endswith(".html"):
            text = re.sub(r"<style>.*?</style>", "", p.read_text(encoding="utf-8"), flags=re.S)
        else:
            data = gzip.open(p).read() if name.endswith(".gz") else p.read_bytes()
            text = data.decode("utf-8", errors="replace")
        out += [f"{p.name}: {m.group(0)}" for m in SIDE_WORDS.finditer(text)]
    return out


def test_side_checker_reads_every_file(tmp_path):
    """The checker itself: a side in a file name, a CSV, a text file and a volume's metadata is found."""
    (tmp_path / "ABCDEFGH_cbct_canal_left.stl").write_bytes(b"solid")
    (tmp_path / "x.csv").write_text("where\nlower right\n", encoding="utf-8")
    (tmp_path / "y.txt").write_text("ліва сторона", encoding="utf-8")
    (tmp_path / "z.txt").write_text("tooth in Q3, canal L", encoding="utf-8")
    sitk.WriteImage(sitk.Image(4, 4, 4, sitk.sitkUInt8), str(tmp_path / "v.nii"))
    raw = bytearray((tmp_path / "v.nii").read_bytes())
    raw[148:148 + 80] = b"left side".ljust(80, b"\0")          # the NIfTI-1 descrip field
    (tmp_path / "v.nii").write_bytes(bytes(raw))
    found = _side_leaks(tmp_path)
    assert {f.split(":")[0] for f in found} == {"name ABCDEFGH_cbct_canal_left.stl", "x.csv", "y.txt", "z.txt",
                                                "v.nii"}
    assert len([f for f in found if f.startswith("z.txt")]) == 2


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
    write_json(volmeta.sidecar_path(inp), volmeta.sidecar("ABCDEFGH_cbct", sex="M", age="040Y", days_from_anchor="0",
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
    # M14: a confirmation that does not hold for the input is not carried over to predict's volume
    assert not (tmp_path / "out3" / "ABCDEFGH_cbct_orientation.json").exists()
    # C5: `dentalct meshes` checks the map's orientation as predict does: predict's confirmed map gives STL ...
    assert cli.main(["meshes", "--labels", str(out2 / "ABCDEFGH_cbct_labels.nii.gz"), "--out", str(tmp_path / "m2")]) == 0
    assert (tmp_path / "m2" / "ABCDEFGH_cbct_tooth_47.stl").is_file()
    assert not list((tmp_path / "m2").glob("*canal*"))              # no canal surface, ever (R-SEG-13, audit P1-08)
    # ... an FDI map of the same study whose volume nobody confirmed gives none, nor does a raw file name
    (tmp_path / "loose").mkdir()
    write_image(ph.labels, tmp_path / "loose" / "ABCDEFGH_cbct_labels.nii.gz")
    assert cli.main(["meshes", "--labels", str(tmp_path / "loose" / "ABCDEFGH_cbct_labels.nii.gz"),
                     "--out", str(tmp_path / "m3")]) == 2
    assert not (tmp_path / "m3").exists() or not any((tmp_path / "m3").iterdir())
    write_image(ph.labels, tmp_path / "loose" / "Kovalenko_Olena_labels.nii.gz")
    with pytest.raises(SystemExit) as e:
        cli.main(["meshes", "--labels", str(tmp_path / "loose" / "Kovalenko_Olena_labels.nii.gz"),
                  "--out", str(tmp_path / "m4")])
    assert "anonymiser ID" in str(e.value) and not (tmp_path / "m4").exists()


def test_a_phantom_is_trusted_by_its_record_and_a_clinic_volume_never_runs_as_one(tmp_path, monkeypatch, ph):
    """C4: `dentalct phantom` writes a record bound to the phantom's voxels; predict trusts the phantom's left-right
    by it and carries it to its own volume.  Without the record a phantom: ID is unconfirmed; a clinic volume (its
    name or its sidecar) is refused as a phantom or an open-dataset case."""
    from dentalct import cli, volmeta
    from dentalct import provenance as PV
    from dentalct.io import image_info, read_image, write_image, write_json

    assert cli.main(["phantom", str(tmp_path / "ph"), "--name", "t", "--spacing", "1.5"]) == 0
    vol = tmp_path / "ph" / "phantom-t_cbct.nii.gz"
    rec = OQ.read_phantom_record(vol)
    assert rec["study_id"] == "phantom:t_cbct" and OQ.phantom_holds(rec, PV.image_digest(read_image(vol)))
    lab = tmp_path / "ph" / "phantom-t_cbct_labels.nii.gz"         # named for the same study as the volume
    assert rec["labels_sha256"] == PV.image_digest(sitk.ReadImage(str(lab)))
    assert not OQ.phantom_holds(rec, PV.image_digest(sitk.ReadImage(str(lab))))   # the voxels of a volume bind it

    _fake_model(ph, monkeypatch)
    inp = tmp_path / "in" / "phantom-p_cbct.nii.gz"
    write_image(ph.raw(), inp)
    write_json(OQ.phantom_record_path(inp), OQ.phantom_record("phantom:p_cbct", PV.image_digest(read_image(inp)),
                                                              PV.image_digest(ph.labels)))
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(tmp_path / "o1")]) == 0
    seg = json.loads((tmp_path / "o1" / "phantom-p_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "fdi" and seg["qa"]["orientation"]["status"] == "consistent"
    copied = json.loads((tmp_path / "o1" / "phantom-p_cbct_phantom.json").read_text(encoding="utf-8"))
    assert copied["derived"][0]["volume_sha256"] == seg["provenance"]["inputs"]["image_sha256"]
    OQ.phantom_record_path(inp).unlink()
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(tmp_path / "o2")]) == 0
    seg = json.loads((tmp_path / "o2" / "phantom-p_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "unnumbered_unsided" and \
        seg["qa"]["orientation"]["problems"] == ["lr_phantom_without_record"]
    assert not (tmp_path / "o2" / "phantom-p_cbct_phantom.json").exists()
    # a clinic volume dressed as a phantom or an open-dataset case: refused before any work
    clinic = tmp_path / "in" / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), clinic)
    for sid in ("phantom:test", "pub:tf3:case001"):
        with pytest.raises(SystemExit) as e:
            cli.main(["predict", str(clinic), "--model", "x", "--out", str(tmp_path / "o3"), "--study-id", sid])
        assert "clinic volume" in str(e.value)
    write_json(volmeta.sidecar_path(inp), volmeta.sidecar("ABCDEFGH_cbct", sex="F", age="150M", days_from_anchor="0",
                                                          tech={}, info=image_info(ph.raw())))
    with pytest.raises(SystemExit) as e:
        cli.main(["run", str(inp), "--model", "x", "--out", str(tmp_path / "o4")])
    assert "clinic volume" in str(e.value) and not (tmp_path / "o3").exists() and not (tmp_path / "o4").exists()


def _unknown_age_sidecar(inp, ph):
    """The anonymiser's sidecar of a study whose header had no age data (the image decides the dentition)."""
    from dentalct import volmeta
    from dentalct.io import image_info, write_json

    write_json(volmeta.sidecar_path(inp), volmeta.sidecar(inp.name.split(".")[0], sex="F", age="",
                                                          days_from_anchor="0", tech={}, info=image_info(ph.raw())))


def test_a_contradiction_found_after_the_confirmation_needs_the_doctor_again(tmp_path, monkeypatch, ph, capsys):
    """S4 end to end: the doctor confirmed the volume before predict; the labels then show the jaws the other way
    round - the confirmation does not cover that, predict names the axis, and only a confirmation that names it
    (--acknowledge) clears the study."""
    from dentalct import cli, predict
    from dentalct.io import image_info, write_image

    _fake_model(ph, monkeypatch)

    def upside_down(img, model, roi=True, log=print, P=None):
        info = {"model": "model_ct.zip", "model_kind": "dentalct", "folds": ["0"], "model_sha256": "ab" * 32,
                "device": "cpu", "input": image_info(img), "warnings": []}
        return predict.SegResult(flip_header(ph.hu, "si"), flip_header(ph.labels, "si"), info)

    monkeypatch.setattr(predict, "segment", upside_down)
    inp = tmp_path / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), inp)
    _unknown_age_sidecar(inp, ph)       # a clinic volume without its sidecar would block by rule 3.6 (recheck N2)
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-1"]) == 0
    capsys.readouterr()
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(tmp_path / "o1"), "--no-postprocess"]) == 0
    seg = json.loads((tmp_path / "o1" / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "unnumbered_unsided"
    assert seg["qa"]["orientation"]["confirmation_does_not_cover"] == ["anatomy_contradicts_header:si"]
    # m-9: the unconfirmed study's folder (with predict's copy of the confirmation) names no side either
    assert (tmp_path / "o1" / "ABCDEFGH_cbct_orientation.json").is_file()
    assert not _side_leaks(tmp_path / "o1"), _side_leaks(tmp_path / "o1")[:5]
    assert_no_tooth_number(tmp_path / "o1")
    assert "--acknowledge si" in capsys.readouterr().out
    assert cli.main(["confirm-orientation", str(inp), "--by", "dr-1", "--acknowledge", "si"]) == 0
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(tmp_path / "o2"), "--no-postprocess"]) == 0
    seg = json.loads((tmp_path / "o2" / "ABCDEFGH_cbct_segmentation.json").read_text(encoding="utf-8"))
    assert seg["mask_variant"] == "fdi" and seg["qa"]["orientation"]["status"] == "confirmed"
    assert "anatomy_contradicts_header:si" in seg["qa"]["orientation"]["overrides"]


def test_a_label_map_is_bound_to_its_study(tmp_path, monkeypatch, ph):
    """S-2, S-3 (recheck): a command runs one study - a label map named for another study, a --study-id other than
    the volume's own, or the anonymiser's sidecar of another study next to a file stops it (another ID would take
    that study's age, trust or records); a phantom vouches only for its own label map."""
    from dentalct import cli, volmeta
    from dentalct import provenance as PV
    from dentalct.io import image_info, read_image, write_image, write_json

    assert cli.main(["phantom", str(tmp_path / "ph"), "--name", "demo", "--spacing", "1.5"]) == 0
    phantom_vol = tmp_path / "ph" / "phantom-demo_cbct.nii.gz"
    case = tmp_path / "case"
    case.mkdir()
    clinic_map = case / "ABCDEFGH_cbct_labels.nii.gz"
    write_image(ph.labels, clinic_map)
    write_json(case / "ABCDEFGH_cbct.json", volmeta.sidecar("ABCDEFGH_cbct", sex="F", age="150M", days_from_anchor="0",
                                                            tech={}, info=image_info(ph.raw())))
    # N2: the phantom as --image, the clinic map as labels
    for cmd in (["meshes", "--labels", str(clinic_map), "--image", str(phantom_vol), "--out", str(tmp_path / "m")],
                ["analyze", "--image", str(phantom_vol), "--labels", str(clinic_map), "--out", str(tmp_path / "a"),
                 "--no-figures"]):
        with pytest.raises(SystemExit, match="names a clinic volume"):
            cli.main(cmd)
    # the clinic map renamed as the phantom's: the name passes, but the phantom's record does not vouch for it
    disguised = tmp_path / "ph" / "phantom-demo_cbct_labels.nii.gz"
    write_image(ph.labels, disguised)                           # not the phantom's own label map
    assert cli.main(["meshes", "--labels", str(disguised), "--image", str(phantom_vol), "--out", str(tmp_path / "m")]) == 2
    assert not (tmp_path / "m").exists() or not list((tmp_path / "m").glob("*.stl"))
    # N8: one study's map with another study's volume
    two = tmp_path / "two"
    two.mkdir()
    write_image(ph.raw(), two / "ABCDEFGH_cbct2.nii.gz")
    with pytest.raises(SystemExit, match="named for study ABCDEFGH_cbct, not ABCDEFGH_cbct2"):
        cli.main(["meshes", "--labels", str(clinic_map), "--image", str(two / "ABCDEFGH_cbct2.nii.gz"),
                  "--out", str(tmp_path / "m")])
    with pytest.raises(SystemExit, match="not named for study"):
        write_image(ph.labels, two / "edited.nii.gz")
        cli.main(["analyze", "--image", str(two / "ABCDEFGH_cbct2.nii.gz"), "--labels", str(two / "edited.nii.gz"),
                  "--out", str(tmp_path / "a")])
    # N1: --study-id of another study, for confirm-orientation and run
    inp = tmp_path / "anon" / "ABCDEFGH_cbct.nii.gz"
    write_image(ph.raw(), inp)
    write_json(volmeta.sidecar_path(inp), volmeta.sidecar("ABCDEFGH_cbct", sex="F", age="150M", days_from_anchor="0",
                                                          tech={}, info=image_info(ph.raw())))
    _fake_model(ph, monkeypatch)
    for cmd in (["confirm-orientation", str(inp), "--by", "dr-test", "--study-id", "ABCDEFGH_cbct2"],
                ["run", str(inp), "--model", "x", "--out", str(tmp_path / "o"), "--meshes", "--study-id",
                 "ABCDEFGH_cbct2"]):
        with pytest.raises(SystemExit, match="named for study ABCDEFGH_cbct, not ABCDEFGH_cbct2"):
            cli.main(cmd)
    # a raw-named copy of the volume next to the anonymiser's sidecar of another study: refused too
    raw = tmp_path / "anon" / "scan.nii.gz"
    write_image(ph.raw(), raw)
    write_json(volmeta.sidecar_path(raw), volmeta.sidecar("ABCDEFGH_cbct", sex="F", age="150M", days_from_anchor="0",
                                                          tech={}, info=image_info(ph.raw())))
    with pytest.raises(SystemExit, match="sidecar next to the input names another study"):
        cli.main(["run", str(raw), "--model", "x", "--out", str(tmp_path / "o"), "--study-id", "QWERTYUI_cbct"])
    assert not (tmp_path / "o").exists() and not OQ.confirmation_path(inp).exists()
    assert PV.image_digest(read_image(inp))
