import numpy as np
import SimpleITK as sitk

from dentalct import labels as L
from dentalct.evaluate import evaluate_case
from dentalct.postprocess import clean_components, postprocess_labels


def _img(arr, ref):
    im = sitk.GetImageFromArray(arr.astype(np.uint8))
    im.CopyInformation(ref)
    return im


def test_islands_and_tooth_pieces(phantom):
    lbl = sitk.GetArrayFromImage(phantom.labels).copy()
    sp = np.array(phantom.labels.GetSpacing())[::-1]
    # a stray mandible island far away, and a piece of 21 labelled 11 touching 21
    lbl[2:4, 2:4, 2:4] = L.MANDIBLE
    idx = np.argwhere(lbl == 21)
    piece = idx[np.argsort(idx[:, 2])[-40:]]
    lbl[tuple(piece.T)] = 11
    out, rep = clean_components(lbl, sp)
    assert out[2, 2, 2] == 0
    assert (out == 21).sum() >= (sitk.GetArrayFromImage(phantom.labels) == 21).sum() - 5
    assert any(m[0] == 11 and m[1] == 21 for m in rep["tooth_pieces_moved"])
    assert "params_pending" not in rep                     # no canal removed here


def test_a_canal_island_removed_by_a_pending_cut_off_is_recorded(phantom, approved_params):
    """Review of stage 6, M3: the canals' island cut-off is protective and pending - canal it removed says so in the
    record; approved, nothing to say."""
    lbl = sitk.GetArrayFromImage(phantom.labels).copy()
    sp = np.array(phantom.labels.GetSpacing())[::-1]
    lbl[2:3, 2:3, 2:4] = L.CANAL_LEFT                      # a stray speck of the left canal, far from the canal
    out, rep = clean_components(lbl, sp)
    assert out[2, 2, 2] == 0 and rep["removed_mm3"].get(L.label_name(L.CANAL_LEFT))
    assert rep["params_pending"] == ["param_pending:postprocess_canal_island_min_mm3"]
    out, rep = clean_components(lbl, sp, approved_params)
    assert out[2, 2, 2] == 0 and "params_pending" not in rep


def test_the_record_without_numbers_keeps_the_pending_reason_of_canal_removed():
    """Recheck of stage 6, N5(c): under rule 3.6 the record of post-processing loses every field that names a tooth;
    the reason a pending cut-off gives for canal it removed names none, and stays."""
    import json

    from dentalct.predict import _without_numbers

    why = ["param_pending:postprocess_canal_island_min_mm3"]
    info = {"present": [11, 21], "volumes_mm3": {"tooth_11": 500.0},
            "postprocess": {"canal": {"canal_unsided": False},
                            "components": {"removed_mm3": {"canal_left": 5.4}, "tooth_pieces_moved": [[11, 21, 3.0]],
                                           "tooth_pieces_removed": 2, "params_pending": why}}}
    out = _without_numbers(info)
    assert out["postprocess"] == {"canal": {"canal_unsided": False}, "components": {"params_pending": why},
                                  "per_tooth_details": "withheld under rule 3.6 (they name teeth)"}
    assert not {"present", "volumes_mm3"} & set(out) and "11" not in json.dumps(out)
    info["postprocess"]["components"].pop("params_pending")
    assert "components" not in _without_numbers(info)["postprocess"]


def test_unnumbered_teeth_are_split_and_numbered(phantom):
    gt = sitk.GetArrayFromImage(phantom.labels)
    lbl = gt.copy()
    upper = np.isin(gt, [f for f in L.PERMANENT_FDI if L.jaw_of(f) == "upper"])
    lower = np.isin(gt, [f for f in L.PERMANENT_FDI if L.jaw_of(f) == "lower"])
    lbl[upper] = L.UPPER_TEETH_UNNUMBERED
    lbl[lower] = L.LOWER_TEETH_UNNUMBERED
    lbl[np.isin(gt, L.CANALS)] = L.CANAL_UNSIDED
    out_img, rep = postprocess_labels(_img(lbl, phantom.labels), phantom.hu, log=lambda *a: None)
    out = sitk.GetArrayFromImage(out_img)
    # canals split into the right sides
    for v in L.CANALS:
        assert ((out == v) & (gt == v)).sum() > 0.95 * (gt == v).sum()
    r = evaluate_case(out, gt, np.array(phantom.labels.GetSpacing())[::-1], surface=False)
    erupted = [f for f in r["teeth"]["gt"] if f != 38]
    ok = [f for f in erupted if f in r["teeth"]["identified"]]
    assert len(ok) >= 0.8 * len(erupted), (ok, rep.get("numbering"))
    assert r["teeth"]["detection_f1"] > 0.9


def test_evaluate_case_perfect_and_shifted(phantom):
    gt = sitk.GetArrayFromImage(phantom.labels)
    sp = np.array(phantom.labels.GetSpacing())[::-1]
    r = evaluate_case(gt, gt, sp, surface=True)
    assert r["teeth"]["detection_f1"] == 1.0 and r["classes"][11]["dice"] == 1.0
    assert r["classes"][11]["hd95"] == 0.0
    shifted = np.roll(gt, 2, axis=2)
    r2 = evaluate_case(shifted, gt, sp, surface=True)
    assert 0.3 < r2["classes"][11]["dice"] < 1.0 and r2["classes"][11]["hd95"] > 0.5


def test_pulp_goes_to_the_tooth_around_it():
    from dentalct.postprocess import assign_pulp
    from dentalct.synthetic import PhantomConfig, make_phantom

    ph = make_phantom(PhantomConfig(spacing=0.8, pulp_labels=True))
    lbl = sitk.GetArrayFromImage(ph.labels).copy()
    sp = np.array(ph.labels.GetSpacing())[::-1]
    n11 = int((lbl == 111).sum())
    lbl[lbl == 111] = 121                       # pulp of 11 numbered like the neighbour
    lbl[1:2, 1:3, 1:3] = 136                    # a loose speck of pulp in the air
    out, rep = assign_pulp(lbl, sp)
    assert int((out == 111).sum()) == n11 and out[1, 1, 1] == 0
    assert any(r[0] == 21 and r[1] == 11 for r in rep["pulp_relabelled"])
    full, rep2 = postprocess_labels(_img(lbl, ph.labels), ph.hu, log=lambda *a: None)
    arr = sitk.GetArrayFromImage(full)
    assert int((arr == 111).sum()) == n11 and "pulp" in rep2


def test_pulp_assignment_is_fast_on_noise():
    """A barely trained 77-class model scatters pulp specks everywhere: still fast."""
    import time

    from dentalct.postprocess import assign_pulp

    rng = np.random.default_rng(1)
    lbl = rng.choice(np.array([0, 0, 0, 11, 21, 36, 111, 121, 136, 145], dtype=np.uint8), size=(60, 80, 80))
    t = time.time()
    out, rep = assign_pulp(lbl, (0.5, 0.5, 0.5))
    assert time.time() - t < 10
    pulp = out[np.isin(out, [v + 100 for v in L.PERMANENT_FDI])]
    assert pulp.size and set(np.unique(pulp)) <= {111, 121, 136, 145}
