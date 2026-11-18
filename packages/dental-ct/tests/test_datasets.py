import json

import numpy as np
import pytest
import SimpleITK as sitk

from dentalct import labels as L
from dentalct.datasets import (LicenceError, build_dataset, make_splits, read_nnunet_dataset,
                               write_nnunet_splits)
from dentalct.preprocess import flip_axes
from dentalct.synthetic import PhantomConfig, make_phantom

TF2_NAMES = {0: "background", 1: "Lower Jawbone", 2: "Upper Jawbone", 3: "Left Inferior Alveolar Canal",
             4: "Right Inferior Alveolar Canal", 5: "Left Maxillary Sinus", 6: "Right Maxillary Sinus",
             7: "Pharynx", 8: "Bridge", 9: "Crown", 10: "Implant"}


def _tf2_labels():
    names = dict(TF2_NAMES)
    q_words = {1: "Upper Right", 2: "Upper Left", 3: "Lower Left", 4: "Lower Right"}
    pos_words = {1: "Central Incisor", 2: "Lateral Incisor", 3: "Canine", 4: "First Premolar",
                 5: "Second Premolar", 6: "First Molar", 7: "Second Molar",
                 8: "Third Molar (Wisdom Tooth)"}
    for v in range(11, 49):
        q, p = divmod(v, 10)
        names[v] = f"{q_words[q]} {pos_words[p]}" if 1 <= p <= 8 else f"NA_{v}"
    return {n: v for v, n in names.items()}


FILLED_RECORD = """### Запис про письмовий дозвіл ToothFairy3

| Поле | Значення |
|---|---|
| Дата листа | 2090-01-01 |
| Від кого (установа, роль) | synthetic university, dataset owners |
| Що дозволено | synthetic: training a commercial model |
| Кого покриває | synthetic: every contributor |
| Де зберігається оригінал | synthetic archive |
"""


@pytest.fixture(autouse=True)
def _permission_record(tmp_path, monkeypatch):
    """A filled synthetic record of the ToothFairy3 permission: product datasets of ToothFairy3 need one (audit
    17.11.2026, P2-07); the test of the refusal points the variable at an unfilled record."""
    rec = tmp_path / "licences_filled.md"
    rec.write_text(FILLED_RECORD, encoding="utf-8")
    monkeypatch.setenv("DENTALCT_LICENCES_MD", str(rec))


@pytest.fixture(scope="module")
def tf2_like(tmp_path_factory):
    root = tmp_path_factory.mktemp("tf2") / "Dataset112_ToothFairy2"
    (root / "imagesTr").mkdir(parents=True)
    (root / "labelsTr").mkdir()
    for i, cid in enumerate(["F001", "P002", "P003", "P004"]):
        ph = make_phantom(PhantomConfig(spacing=1.0, seed=i))
        img, lbl = ph.hu, ph.labels
        if cid == "P004":       # voxels mirrored, header unchanged: must be caught
            arr = flip_axes(sitk.GetArrayFromImage(lbl), {"lr_flipped": True})
            l2 = sitk.GetImageFromArray(arr)
            l2.CopyInformation(lbl)
            lbl = l2
        sitk.WriteImage(sitk.Cast(img, sitk.sitkInt16), str(root / "imagesTr" / f"{cid}_0000.mha"))
        sitk.WriteImage(lbl, str(root / "labelsTr" / f"{cid}.mha"))
    (root / "dataset.json").write_text(json.dumps({"channel_names": {"0": "CT"}, "labels": _tf2_labels(),
                                                   "numTraining": 4, "file_ending": ".mha"}))
    return root


def test_build_product_dataset(tf2_like, tmp_path):
    cases = read_nnunet_dataset(tf2_like, "toothfairy2")
    assert {c.meta["fov"] for c in cases} == {"full", "partial"}
    res = build_dataset(cases, tmp_path, "product", workers=1, log=lambda *a: None)
    out = tmp_path / "Dataset501_DentalCTv1"
    assert res["ok"] == 3 and res["failed"] == 1
    assert res["failed_cases"][0][0] == "P004" and "anatomy" in res["failed_cases"][0][1]
    dj = json.loads((out / "dataset.json").read_text())
    assert sorted(dj["labels"].values()) == list(range(43))
    assert dj["dentalct"]["purpose"] == "product"
    assert dj["dentalct"]["intensity_reference"]["air"] < -800
    lbl = sitk.GetArrayFromImage(sitk.ReadImage(str(out / "labelsTr" / "F001.nii.gz")))
    assert lbl.max() <= 42 and len(np.unique(lbl)) > 25
    img = sitk.ReadImage(str(out / "imagesTr" / "F001_0000.nii.gz"))
    assert np.allclose(np.array(img.GetDirection()).reshape(3, 3), np.eye(3))
    sp = make_splits(out, n_val=1, val_full_fov=1)
    assert len(sp["val"]) == 1 and len(sp["train"]) == 2
    p = write_nnunet_splits(out, tmp_path / "pre")
    assert json.loads(p.read_text())[0]["val"] == sp["val"]
    # fixing flips on request
    res2 = build_dataset(cases, tmp_path / "b", "product", workers=1, fix_flips=True,
                         log=lambda *a: None)
    assert res2["ok"] == 4


def test_non_commercial_refused_for_product(tf2_like, tmp_path, monkeypatch):
    from dentalct import datasets as D

    monkeypatch.setitem(D.SOURCES, "nc_test", D.Source("nc_test", "NC test set", "CC BY-NC-SA 4.0", False))
    cases = read_nnunet_dataset(tf2_like, "nc_test")
    with pytest.raises(LicenceError):
        build_dataset(cases, tmp_path, "product", workers=1, log=lambda *a: None)
    res = build_dataset(cases[:1], tmp_path, "personal", workers=1, log=lambda *a: None)
    assert "personal" in res["folder"] and "Dataset601" in res["folder"]


def test_a_toothfairy3_product_dataset_needs_the_permission_record(tmp_path, monkeypatch):
    """P2-07 (review of stage 5, minor 9): the CLI's product import asks the same record as the pod script - unfilled,
    half filled or missing, no ToothFairy3 product dataset; personal weights need none, ToothFairy2 needs none."""
    from dentalct.datasets import CaseFiles, check_licences

    tf3 = [CaseFiles("P001", "x.nii.gz", "y.nii.gz", "toothfairy3")]
    unfilled = tmp_path / "unfilled.md"
    unfilled.write_text(FILLED_RECORD.replace("2090-01-01", "не записано"), encoding="utf-8")
    for path in (unfilled, tmp_path / "missing.md"):
        monkeypatch.setenv("DENTALCT_LICENCES_MD", str(path))
        with pytest.raises(LicenceError, match="record of the owners' written permission is not filled"):
            check_licences(tf3, "product")
        check_licences(tf3, "personal")
        check_licences([CaseFiles("P001", "x", "y", "toothfairy2")], "product")
    monkeypatch.setenv("DENTALCT_LICENCES_MD", str(tmp_path / "licences_filled.md"))
    check_licences(tf3, "product")


def test_toothfairy3_product_dataset_with_rpi_volume(tmp_path):
    """ToothFairy3 goes into the product (owners' permission), schema v2 with pulp.  Every case is
    stored in RPI (voxels rotated against the header) and gets the authors' fix; a case stored
    upside down on top of that is still put right by anatomy."""
    from dentalct.datasets import SOURCES
    from dentalct.synthetic import write_toothfairy2_like

    root = write_toothfairy2_like(tmp_path / "tf3", n=2, spacing=1.2, ending=".nii.gz", version=3)
    img_p, lbl_p = root / "imagesTr" / "P001_0000.nii.gz", root / "labelsTr" / "P001.nii.gz"
    flips = {"si_flipped": True}
    for path in (img_p, lbl_p):
        im = sitk.ReadImage(str(path))
        arr = flip_axes(sitk.GetArrayFromImage(im), flips)
        out = sitk.GetImageFromArray(arr)
        out.CopyInformation(im)
        sitk.WriteImage(out, str(path))
    assert SOURCES["toothfairy3"].commercial and "permission" in SOURCES["toothfairy3"].permission
    cases = read_nnunet_dataset(root, "toothfairy3", v2=True)
    logs = []
    res = build_dataset(cases, tmp_path / "raw", "product", schema_name="v2-tf3", workers=1,
                        fix_flips=True, log=logs.append)
    assert res["ok"] == 2 and "Dataset502_DentalCTv2tf3" in res["folder"]
    assert any("authors' orientation fix" in m for m in logs)
    assert any("orientation fixed by anatomy" in m and "si in 1 of 2" in m for m in logs)
    assert SOURCES["toothfairy3"].raw_flip_axes == (1, 2)
    out = tmp_path / "raw" / "Dataset502_DentalCTv2tf3"
    dj = json.loads((out / "dataset.json").read_text())
    assert len(dj["labels"]) == 78 and dj["dentalct"]["schema"] == "dentalct-v2-tf3"
    assert "permission" in dj["dentalct"]["sources"]["toothfairy3"]["permission"]
    ref = sitk.GetArrayFromImage(sitk.ReadImage(str(out / "labelsTr" / "F000.nii.gz")))
    fixed = sitk.GetArrayFromImage(sitk.ReadImage(str(out / "labelsTr" / "P001.nii.gz")))
    fdi = L.SCHEMA_V2_TF3.to_fdi(fixed)
    assert any(L.is_pulp(v) for v in np.unique(fdi))
    from dentalct.preprocess import check_label_orientation
    img = sitk.ReadImage(str(out / "imagesTr" / "P001_0000.nii.gz"))
    assert not any(check_label_orientation(fdi, img).values())
    assert ref.shape == fixed.shape


def test_pulp_merged_into_tooth_in_v1(tmp_path):
    root = tmp_path / "tf3"
    (root / "imagesTr").mkdir(parents=True)
    (root / "labelsTr").mkdir()
    ph = make_phantom(PhantomConfig(spacing=1.0))
    lbl = sitk.GetArrayFromImage(ph.labels).astype(np.uint8)
    core = np.zeros_like(lbl, dtype=bool)
    from scipy import ndimage
    core = ndimage.binary_erosion(lbl == 11, iterations=1)
    lbl[core] = 111
    li = sitk.GetImageFromArray(lbl)
    li.CopyInformation(ph.labels)
    from dentalct.synthetic import rpi_like     # stored like the real ToothFairy3
    sitk.WriteImage(rpi_like(sitk.Cast(ph.hu, sitk.sitkInt16)), str(root / "imagesTr" / "S001_0000.nii.gz"))
    sitk.WriteImage(rpi_like(li), str(root / "labelsTr" / "S001.nii.gz"))
    names = _tf2_labels()
    names["Upper Right Central Incisor Pulp"] = 111
    (root / "dataset.json").write_text(json.dumps({"channel_names": {"0": "CT"}, "labels": names,
                                                   "file_ending": ".nii.gz"}))
    res = build_dataset(read_nnunet_dataset(root, "toothfairy3"), tmp_path / "raw", "personal",
                        workers=1, log=lambda *a: None)
    out = sitk.GetArrayFromImage(sitk.ReadImage(str(next((tmp_path / "raw").rglob("labelsTr/S001.nii.gz")))))
    idx11 = L.SCHEMA_V1.to_index(np.array([11], dtype=np.uint8))[0]
    assert res["ok"] == 1
    assert (out == idx11).sum() >= (lbl == 11).sum() + (lbl == 111).sum() - 5


def test_toothfairy3_orientation_does_not_depend_on_anatomy(tmp_path):
    """The authors' fix is applied to every ToothFairy3 case, so a case whose anatomy cannot judge
    front and back (no incisors, as in a cropped volume) still comes out the right way round."""
    from dentalct.synthetic import write_toothfairy2_like

    root = write_toothfairy2_like(tmp_path / "tf3", n=1, spacing=1.2, ending=".nii.gz", version=3)
    lbl_p = root / "labelsTr" / "F000.nii.gz"
    im = sitk.ReadImage(str(lbl_p))
    arr = sitk.GetArrayFromImage(im)
    incisors = [v for v in L.PERMANENT_FDI if L.position(v) <= 2]
    arr[np.isin(arr, incisors + [L.PULP_OFFSET + v for v in incisors])] = 0
    out_im = sitk.GetImageFromArray(arr)
    out_im.CopyInformation(im)
    sitk.WriteImage(out_im, str(lbl_p))
    logs = []
    res = build_dataset(read_nnunet_dataset(root, "toothfairy3", v2=True), tmp_path / "raw", "product",
                        schema_name="v2-tf3", workers=1, fix_flips=True, log=logs.append)
    assert res["ok"] == 1
    out = tmp_path / "raw" / "Dataset502_DentalCTv2tf3"
    manifest = (out / "manifest.csv").read_text()
    assert "unsure:ap_flipped" in manifest and "flipped:" not in manifest.replace("unsure:ap_flipped", "")
    assert any("could not judge" in m and "ap in 1 of 1" in m for m in logs)
    fdi = L.SCHEMA_V2_TF3.to_fdi(sitk.GetArrayFromImage(sitk.ReadImage(str(out / "labelsTr" / "F000.nii.gz"))))
    canines = [v for v in L.PERMANENT_FDI if L.position(v) == 3]
    molars = [v for v in L.PERMANENT_FDI if L.position(v) in (6, 7)]
    y_canine = np.argwhere(np.isin(fdi, canines))[:, 1].mean()
    y_molar = np.argwhere(np.isin(fdi, molars))[:, 1].mean()
    assert y_canine < y_molar            # LPS: +y is posterior, canines in front of the molars


def _without_incisors(path):
    im = sitk.ReadImage(str(path))
    arr = sitk.GetArrayFromImage(im)
    incisors = [v for v in L.PERMANENT_FDI if L.position(v) <= 2]
    arr[np.isin(arr, incisors + [L.PULP_OFFSET + v for v in incisors])] = 0
    out_im = sitk.GetImageFromArray(arr)
    out_im.CopyInformation(im)
    sitk.WriteImage(out_im, str(path))


def test_unjudged_cases_follow_their_set(tmp_path, monkeypatch):
    """The real ToothFairy3 download: after the authors' fix every case anatomy could judge was
    upside down and back to front.  A case without incisors (front/back cannot be judged) must be
    turned like the rest of its set instead of being kept as the header says - once."""
    import csv
    from dentalct import datasets
    from dentalct.synthetic import write_toothfairy2_like

    monkeypatch.setattr(datasets, "SET_VOTE_MIN_JUDGED", 2)
    root = write_toothfairy2_like(tmp_path / "tf3", n=6, spacing=1.2, ending=".nii.gz", version=3)
    for p in list((root / "imagesTr").glob("*.nii.gz")) + list((root / "labelsTr").glob("*.nii.gz")):
        im = sitk.ReadImage(str(p))           # RPI as before, plus upside down and back to front
        turned = sitk.GetImageFromArray(np.ascontiguousarray(sitk.GetArrayFromImage(im)[::-1, ::-1, :]))
        turned.CopyInformation(im)
        sitk.WriteImage(turned, str(p))
    _without_incisors(root / "labelsTr" / "P005.nii.gz")
    out = tmp_path / "raw" / "Dataset502_DentalCTv2tf3"
    canines = [v for v in L.PERMANENT_FDI if L.position(v) == 3]
    molars = [v for v in L.PERMANENT_FDI if L.position(v) in (6, 7)]
    upper = [v for v in L.PERMANENT_FDI if L.jaw_of(v) == "upper"]
    lower = [v for v in L.PERMANENT_FDI if L.jaw_of(v) == "lower"]

    def check_all():
        for cid in ("F000", "P001", "F002", "P003", "F004", "P005"):
            fdi = L.SCHEMA_V2_TF3.to_fdi(sitk.GetArrayFromImage(
                sitk.ReadImage(str(out / "labelsTr" / f"{cid}.nii.gz"))))
            at = lambda vals, axis: np.argwhere(np.isin(fdi, vals))[:, axis].mean()   # noqa: E731
            assert at(canines, 1) < at(molars, 1), cid        # LPS: +y posterior
            assert at(upper, 0) > at(lower, 0), cid            # LPS: +z superior

    for run in (1, 2):                      # the second run converts nothing and flips nothing again
        logs = []
        res = datasets.build_dataset(read_nnunet_dataset(root, "toothfairy3", v2=True), tmp_path / "raw",
                                     "product", schema_name="v2-tf3", workers=1, fix_flips=True,
                                     log=logs.append)
        assert res["ok"] == 6
        rows = {r["case_id"]: r for r in csv.DictReader(open(out / "manifest.csv", encoding="utf-8"))}
        assert rows["P005"]["flags"].count("set_flipped:ap_flipped") == 1
        assert "unsure:ap_flipped" in rows["P005"]["flags"]
        assert all("ap_flipped" in r["flags"] and "si_flipped" in r["flags"] for r in rows.values())
        assert any("flipped like the rest of their set" in m and "ap in 1 of 6" in m for m in logs)
        assert not any("kept as the header says" in m for m in logs)
        note = any("by set: P ap: 1 unjudged cases flipped like the set (anatomy flipped 2 of 2" in m
                   for m in logs)
        assert note == (run == 1)
        check_all()


def test_set_vote_needs_enough_judged_cases(tmp_path):
    """With too few judged cases in the set the unjudged case keeps the header's orientation."""
    from dentalct import datasets
    from dentalct.synthetic import write_toothfairy2_like

    root = write_toothfairy2_like(tmp_path / "tf3", n=2, spacing=1.2, ending=".nii.gz", version=3)
    _without_incisors(root / "labelsTr" / "P001.nii.gz")
    logs = []
    res = datasets.build_dataset(read_nnunet_dataset(root, "toothfairy3", v2=True), tmp_path / "raw",
                                 "product", schema_name="v2-tf3", workers=1, fix_flips=True,
                                 log=logs.append)
    assert res["ok"] == 2
    assert any("kept as the header says" in m and "ap in 1 of 2" in m for m in logs)
    assert any("by set: P ap: only 0 judged cases" in m for m in logs)
    assert datasets.case_set("ToothFairy3P_0123") == "ToothFairy3P_" and datasets.case_set("F000") == "F"


def test_exact_duplicates_stay_together_and_the_test_list_leaves_training(tf2_like, tmp_path):
    """Phase 4, sections 3-4 (dental-ct audit of 17.11.2026, P1-09; M25): a case imported twice under two IDs is one
    group by its voxel hash; the test list's cases leave imagesTr for imagesTs (nnU-Net plans and normalises on
    imagesTr), the copies of a test case leave training, the test cases are in neither train nor val; a test ID the
    dataset does not hold is refused; without the list everything goes back."""
    import csv
    import shutil

    src = tmp_path / "src"
    shutil.copytree(tf2_like, src)
    shutil.copy(src / "imagesTr" / "F001_0000.mha", src / "imagesTr" / "P005_0000.mha")      # the same scan again
    shutil.copy(src / "labelsTr" / "F001.mha", src / "labelsTr" / "P005.mha")
    dj = json.loads((src / "dataset.json").read_text())
    dj["numTraining"] = 5
    (src / "dataset.json").write_text(json.dumps(dj))
    logs = []
    build_dataset(read_nnunet_dataset(src, "toothfairy2"), tmp_path / "raw", "product", workers=1,
                  target_spacing=1.0, log=logs.append)
    out = tmp_path / "raw" / "Dataset501_DentalCTv1"
    with open(out / "manifest.csv", newline="", encoding="utf-8") as fh:
        rows = {r["case_id"]: r for r in csv.DictReader(fh)}
    ok = {c for c, r in rows.items() if r["ok"] == "True"}
    assert ok == {"F001", "P002", "P003", "P005"} and all(len(rows[c]["voxel_sha256"]) == 64 for c in ok)
    assert rows["F001"]["voxel_sha256"] == rows["P005"]["voxel_sha256"] != rows["P002"]["voxel_sha256"]
    # the hash is of the volume as read, in LPS, before resampling (phase 4, section 3.2, step 2): an import with other
    # settings writes another array, and its copy of the scan still has the same hash
    from dentalct.datasets import lps_voxel_sha256

    src_img = sitk.ReadImage(str(src / "imagesTr" / "F001_0000.mha"))
    assert rows["F001"]["voxel_sha256"] == lps_voxel_sha256(src_img) and rows["F001"]["voxel_sha256_of"] == "lps_int16"
    build_dataset([c for c in read_nnunet_dataset(src, "toothfairy2") if c.case_id == "F001"], tmp_path / "raw12",
                  "product", workers=1, target_spacing=1.2, log=lambda *a: None)
    out12 = tmp_path / "raw12" / "Dataset501_DentalCTv1"
    with open(out12 / "manifest.csv", newline="", encoding="utf-8") as fh:
        assert next(csv.DictReader(fh))["voxel_sha256"] == rows["F001"]["voxel_sha256"]
    shape = sitk.ReadImage(str(out / "imagesTr" / "F001_0000.nii.gz")).GetSize()
    assert sitk.ReadImage(str(out12 / "imagesTr" / "F001_0000.nii.gz")).GetSize() != shape     # resampled to 1.2 mm
    assert any("exact duplicates" in x and "F001=P005" in x for x in logs)
    with pytest.raises(ValueError, match="not in the dataset") as e:
        make_splits(out, n_val=1, val_full_fov=1, test_ids=["X999"])
    assert "X999" not in str(e.value) and "1 of the 1" in str(e.value)       # how many, never which (logs go to chat)
    with pytest.raises(ValueError, match="failed to import"):
        make_splits(out, n_val=1, val_full_fov=1, test_ids=["P004"])
    sp = make_splits(out, n_val=1, val_full_fov=1, test_ids=["F001"], test_list_sha256="ab" * 32)
    assert sp["test"] == ["F001"] and sp["excluded_duplicates_of_test"] == ["P005"]
    assert sp["duplicate_groups"] == [["F001", "P005"]] and sp["test_list_sha256"] == "ab" * 32
    assert not {"F001", "P005"} & set(sp["train"] + sp["val"]) and set(sp["train"] + sp["val"]) == {"P002", "P003"}
    assert (out / "imagesTs" / "F001_0000.nii.gz").exists() and (out / "labelsTs" / "F001.nii.gz").exists()
    assert (out / "imagesExcluded" / "P005_0000.nii.gz").exists()
    assert sorted(p.name for p in (out / "imagesTr").iterdir()) == ["P002_0000.nii.gz", "P003_0000.nii.gz"]
    assert json.loads((out / "dataset.json").read_text())["numTraining"] == 2
    assert json.loads(write_nnunet_splits(out, tmp_path / "pre").read_text())[0]["train"] == sp["train"]
    # the other copy as the test: the former test case is now the copy that leaves training
    sp = make_splits(out, n_val=1, val_full_fov=1, test_ids=["P005"])
    assert sp["test"] == ["P005"] and sp["excluded_duplicates_of_test"] == ["F001"]
    assert sorted(p.name for p in (out / "imagesTs").iterdir()) == ["P005_0000.nii.gz"]
    assert sorted(p.name for p in (out / "labelsExcluded").iterdir()) == ["F001.nii.gz"]
    assert not (out / "imagesExcluded" / "P005_0000.nii.gz").exists()
    sp = make_splits(out, n_val=1, val_full_fov=1, test_ids=["F001"], test_list_sha256="ab" * 32)
    # a re-import keeps the moved cases where they are (converted already) ...
    build_dataset(read_nnunet_dataset(src, "toothfairy2"), tmp_path / "raw", "product", workers=1,
                  target_spacing=1.0, log=lambda *a: None)
    assert not (out / "imagesTr" / "F001_0000.nii.gz").exists()
    # ... a fresh conversion in imagesTr wins over an older copy elsewhere, and leaves no copy behind
    stale = out / "imagesExcluded" / "F001_0000.nii.gz"
    stale.write_bytes(b"old")
    (out / "imagesTs" / "F001_0000.nii.gz").replace(out / "imagesTr" / "F001_0000.nii.gz")
    (out / "labelsTs" / "F001.nii.gz").replace(out / "labelsTr" / "F001.nii.gz")
    make_splits(out, n_val=1, val_full_fov=1, test_ids=["F001"])
    assert sitk.ReadImage(str(out / "imagesTs" / "F001_0000.nii.gz")).GetSize()      # the real volume, not "old"
    assert not stale.exists() and not (out / "imagesTr" / "F001_0000.nii.gz").exists()
    # ... a file of no case of the split leaves imagesTr: imagesTr is exactly train + val (nnU-Net plans on it)
    import shutil

    shutil.copy(out / "imagesTr" / "P002_0000.nii.gz", out / "imagesTr" / "Q999_0000.nii.gz")
    logs = []
    sp = make_splits(out, n_val=1, val_full_fov=1, test_ids=["F001"], log=logs.append)
    tr = sorted(p.name[: -len("_0000.nii.gz")] for p in (out / "imagesTr").iterdir())
    assert tr == sorted(sp["train"] + sp["val"]) and (out / "imagesExcluded" / "Q999_0000.nii.gz").exists()
    assert any("belong to no case" in x for x in logs)
    # ... and without the test list every case is back in training (said in the log), the duplicates together
    logs = []
    sp = make_splits(out, n_val=1, val_full_fov=1, log=logs.append)
    assert any("held out 1 test case" in x and "go back to training" in x for x in logs)
    assert sp["test"] == [] and set(sp["train"] + sp["val"]) == {"F001", "P002", "P003", "P005"}
    assert ({"F001", "P005"} <= set(sp["train"])) or ({"F001", "P005"} <= set(sp["val"]))
    assert json.loads((out / "dataset.json").read_text())["numTraining"] == 4
    assert not any((out / f"images{d}" / "F001_0000.nii.gz").exists() for d in ("Ts", "Excluded"))


def test_a_manifest_of_an_earlier_version_is_hashed_from_the_source(tf2_like, tmp_path):
    """A row converted before the hash existed (or hashed from the written, resampled volume) is hashed again from its
    source on the next import, so the groups never mix two kinds of hash."""
    import csv

    from dentalct.datasets import lps_voxel_sha256

    cases = read_nnunet_dataset(tf2_like, "toothfairy2")[:2]
    build_dataset(cases, tmp_path / "raw", "product", workers=1, target_spacing=1.0, log=lambda *a: None)
    out = tmp_path / "raw" / "Dataset501_DentalCTv1"
    with open(out / "manifest.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["voxel_sha256"], r["voxel_sha256_of"] = "0" * 64, ""
    with open(out / "manifest.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    build_dataset(cases, tmp_path / "raw", "product", workers=1, target_spacing=1.0, log=lambda *a: None)
    with open(out / "manifest.csv", newline="", encoding="utf-8") as fh:
        again = {r["case_id"]: r for r in csv.DictReader(fh)}
    for c in cases:
        assert again[c.case_id]["voxel_sha256"] == lps_voxel_sha256(sitk.ReadImage(c.image))
