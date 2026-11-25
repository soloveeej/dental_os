"""Stage 6 (PLAN_uk §3): the clinic test on the clinic Mac. The clinician-reviewed test scans of the collect output
go through the product (the code path of ``dentalseg predict``), the documents are scored against the reviewed labels
- T-01…T-04, bad scans (OUT-50 with the spill of T-17), flags (T-14), tooth confidence (OUT-49), the jaw check of the
swapped name (T-13), runtime - and a zip of what may leave the Mac is written only after a clean privacy scan with
the deny list of the private tables (NFR-07). Synthetic scans and a stand-in network: names with a word prefix."""

import csv
import json
import zipfile
from pathlib import Path

import numpy as np
import pytest

from alignerseg.canonical import estimate_frame
from alignerseg.fdi import class_to_fdi
from alignerseg.io import save_ply
from alignerseg.synth import generate_jaw
from dentalseg import cli
from dentalseg import clinic as cl
from dentalseg import pipeline as pl
from dentalseg.privacy import deny_values_from_tables

PKG = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------------------------------------ fixtures
def _arch(jaw, seed, scale=1.0):
    V, F, cls, _ = generate_jaw(jaw, np.random.default_rng(seed), missing_prob=0.0, third_molar_prob=0.0)
    return V * scale, F, class_to_fdi(np.asarray(cls), jaw)


def _swap(labels, a, b):
    out = labels.copy()
    out[labels == a], out[labels == b] = b, a
    return out


class Stand:
    """A stand-in network: per scan the labels it is told to give and the v1 flags its report carries."""

    def __init__(self, plan):
        self.plan, self.calls = plan, 0

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        self.calls += 1
        labels, flags = self.plan[name]
        teeth = [{"fdi": int(c), "confidence": 0.5 if flags else 0.95} for c in np.unique(labels) if 0 < c < 99]
        frame = estimate_frame(V, F)
        return {"labels": np.asarray(labels).copy(), "frame": frame, "_jaw": jaw,
                "report": {"teeth": teeth, "auto_fixes": [], "flags": list(flags), "orientation": dict(frame.quality)}}


def _jaw_check(res, jaw):
    """The jaw check as the tests want it: the name the scan was predicted under agrees, the other one conflicts."""
    if jaw == res["_jaw"]:
        return None, {"decision": "agree"}
    return {"code": "jaw_label_conflict", "target": "scan", "severity": "review", "reason": "test"}, \
        {"decision": "conflict"}


@pytest.fixture()
def clinic(tmp_path, monkeypatch):
    """A collect output: three reviewed test scans (correct; two teeth swapped and flagged; two teeth swapped and not
    flagged), one in centimetres (refused), one labelled but not reviewed, one deferred, one never returned."""
    root = tmp_path / "labels"
    good_V, good_F, good = _arch("lower", 1)
    flag_V, flag_F, flag_gt = _arch("lower", 2)
    sil_V, sil_F, sil_gt = _arch("upper", 3)
    cm_V, cm_F, cm_gt = _arch("lower", 4, scale=0.1)
    scans = {"CLINAAAA_lower": (good_V, good_F, good, "reviewed", []),
             "CLINBBBB_lower": (flag_V, flag_F, flag_gt, "reviewed", []),
             "CLINBBBB_upper": (sil_V, sil_F, sil_gt, "reviewed", []),
             "CLINCMCM_lower": (cm_V, cm_F, cm_gt, "reviewed", []),
             "CLINDDDD_lower": (good_V, good_F, good, "labeled", []),
             "CLINEEEE_upper": (sil_V, sil_F, sil_gt, "reviewed", ["deferred"])}
    for name, (V, F, lab, status, tags) in scans.items():
        d = root / name.split("_")[0]
        d.mkdir(parents=True, exist_ok=True)
        save_ply(d / f"{name}.ply", V, F)
        (d / f"{name}.json").write_text(json.dumps({"jaw": name.split("_")[1], "labels": lab.tolist(), "tags": tags,
                                                   "meta": {"status": status, "edited_vertices": 5}}))
    with open(tmp_path / "selection.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["name", "subset"])
        w.writeheader()
        w.writerows([{"name": n, "subset": "test"} for n in scans] + [{"name": "CLINFFFF_lower", "subset": "test"},
                                                                      {"name": "CLINAAAA_lower2", "subset": "held_out"}])
    with open(tmp_path / "ids.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["anon_id", "jaw", "case", "source", "sha256", "anonymized_at", "anchor_date"])
        w.writeheader()
        w.writerow({"anon_id": "CLINAAAA", "jaw": "lower", "case": "democard",
                    "source": "X:/exports/demo_20900101000000_LowerJaw.stl", "sha256": "ab" * 32,
                    "anonymized_at": "2090-01-01", "anchor_date": ""})
    plan = {"CLINAAAA_lower": (good, []),
            "CLINBBBB_lower": (_swap(flag_gt, 31, 32), ["low confidence on tooth 31 (0.50)"]),
            "CLINBBBB_upper": (_swap(sil_gt, 11, 12), []),
            "CLINCMCM_lower": (cm_gt, [])}
    net = Stand(plan)
    (tmp_path / "net.pt").write_bytes(b"a stand-in checkpoint")
    meta = {"name": "net", "sha256": "0" * 64, "licence_note": "test"}
    monkeypatch.setattr(cli, "_predictor", lambda a: (net, dict(meta), {"tta_mirror": False, "tta_mirror_base": None}))
    monkeypatch.setattr(pl, "jaw_check", _jaw_check)
    return tmp_path, net


def _run(tmp, *extra):
    return cli.main(["clinic-test", "--labels", str(tmp / "labels"), "--selection", str(tmp / "selection.csv"),
                     "--out", str(tmp / "out"), "--checkpoint", str(tmp / "net.pt"),
                     "--deny-table", str(tmp / "ids.csv"), *extra])


def _rows(path, key="name"):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    return {r[key]: r for r in rows} if key else rows


# ------------------------------------------------------------------------------------------------ the list
def test_only_clinician_reviewed_test_scans_are_taken(clinic):
    tmp, _ = clinic
    rows = {r["name"]: r for r in cl.test_list(tmp / "labels", tmp / "selection.csv")}
    assert sorted(n for n, r in rows.items() if r["included"]) == ["CLINAAAA_lower", "CLINBBBB_lower",
                                                                  "CLINBBBB_upper", "CLINCMCM_lower"]
    assert "not clinician-reviewed" in rows["CLINDDDD_lower"]["reason"]
    assert "deferred" in rows["CLINEEEE_upper"]["reason"]
    assert "not in the collect output" in rows["CLINFFFF_lower"]["reason"]
    assert "CLINAAAA_lower2" not in rows                      # another visit of a test patient: not the test
    trial = cl.test_list(tmp / "labels", tmp / "selection.csv", ("reviewed", "labeled"))
    assert sum(r["included"] for r in trial) == 5


# ------------------------------------------------------------------------------------------------ T-17, OUT-50
def _strip(gt_split, pred_split, right=0):
    """A flat 0.1 mm grid 4 x 2 mm: tooth 11 left of x = gt_split, ``right`` (gingiva or tooth 21) to the right;
    the prediction moves the boundary to pred_split."""
    xs, ys = np.meshgrid(np.arange(41) * 0.1, np.arange(21) * 0.1, indexing="ij")
    V = np.c_[xs.ravel(), ys.ravel(), np.zeros(xs.size)]
    idx = np.arange(xs.size).reshape(41, 21)
    a, b, c, d = idx[:-1, :-1].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel(), idx[:-1, 1:].ravel()
    F = np.r_[np.c_[a, b, c], np.c_[a, c, d]]
    x = V[:, 0] + 1e-9
    return V, F, np.where(x < gt_split, 11, right), np.where(x < pred_split, 11, right)


@pytest.mark.parametrize("right, kind", [(0, "gingival_mm"), (21, "interproximal_mm")])
def test_spill_is_the_99th_percentile_distance_to_the_reference_boundary(right, kind):
    V, F, gt, pred = _strip(2.0, 2.6, right)                   # six columns past the boundary at x = 1.95
    s = cl.spill(V, F, gt, pred)
    assert s[kind] == pytest.approx(0.55, abs=0.02)
    other = "interproximal_mm" if kind == "gingival_mm" else "gingival_mm"
    assert s[other] is None
    V, F, gt, pred = _strip(2.0, 2.0, right)
    assert cl.spill(V, F, gt, pred)[kind] is None                # nothing spills
    gt2 = gt.copy()
    gt2[V[:, 0] > 3.0] = 99                                      # a construction in the reference is not scored
    V, F, _, pred = _strip(2.0, 3.6, right)
    assert cl.spill(V, F, gt2, pred)[kind] < 1.06


def test_a_bad_scan_is_a_wrong_number_or_a_spill_beyond_x():
    assert cl.bad_scan({"all_correct": 1.0, "spill_gingival_mm": 0.9, "spill_interproximal_mm": 0.4}) == (0, "")
    bad, why = cl.bad_scan({"all_correct": 1.0, "spill_gingival_mm": 1.2, "spill_interproximal_mm": ""})
    assert bad == 1 and "gingiva 1.20 mm > X_g 1.0 mm" in why
    bad, why = cl.bad_scan({"all_correct": 1.0, "spill_interproximal_mm": 0.6})
    assert bad == 1 and "neighbouring tooth" in why
    bad, why = cl.bad_scan({"all_correct": 0.0, "missed": "31 32", "extra": ""})
    assert bad == 1 and "31 32" in why
    assert cl.bad_scan({"all_correct": ""})[0] == ""


# ------------------------------------------------------------------------------------------------ statistics
def test_rates_and_the_calibration_error():
    lo, hi = cl.clopper_pearson(27, 30)                          # T-21's example: 27 of 30 -> 73-98 % (exact)
    assert (round(lo, 4), round(hi, 4)) == (0.7347, 0.9789)
    assert cl.clopper_pearson(0, 10)[0] == 0.0 and cl.clopper_pearson(10, 10)[1] == 1.0
    assert cl.ece([0.95] * 20, [1] * 19 + [0])[0] == pytest.approx(0.0)
    e, table = cl.ece([0.9] * 10, [1] * 5 + [0] * 5)
    assert e == pytest.approx(0.4) and [t["n"] for t in table if t["n"]] == [10]


def test_the_targets_are_those_of_the_thresholds_and_the_brief():
    text = (PKG / "docs" / "thresholds.md").read_text(encoding="utf-8")
    rows = {line.split("|")[1].strip(): line for line in text.splitlines() if line.startswith("| T-")}
    for tid, target in cl.TARGETS.values():
        assert target.replace("recall ", "").replace("precision ", "") in rows[tid], (tid, target)
    brief = (PKG / "docs" / "brief" / "dental-seg-prompt-v1.2.md").read_text(encoding="utf-8")
    assert f"≤ {cl.CPU_SECONDS:.0f} s CPU" in brief and f"IoU ≥ {cl.EVENT_IOU:.2f}" in brief


# ------------------------------------------------------------------------------------------------ the run
def test_the_clinic_test_scores_the_products_documents(clinic):
    tmp, _ = clinic
    assert _run(tmp) == 0
    out = tmp / "out"
    rows = _rows(out / "per_scan_net.csv")
    assert sorted(rows) == ["CLINAAAA_lower", "CLINBBBB_lower", "CLINBBBB_upper", "CLINCMCM_lower"]
    good, flagged, silent, cm = (rows[n] for n in sorted(rows))
    assert good["bad"] == "0" and good["flagged"] == "0" and float(good["all_correct"]) == 1.0
    assert flagged["bad"] == "1" and flagged["flagged"] == "1" and "low_tooth_confidence" in flagged["flags"]
    assert silent["bad"] == "1" and silent["flagged"] == "0"     # a silent error: wrong numbers, no flag
    assert cm["failed"] == "1" and "refused" in cm["error"]
    assert {r["jaw_swapped_decision"] for r in (good, flagged, silent)} == {"conflict"}
    teeth = list(_rows(out / "teeth_net.csv", key=None))
    swapped = [t for t in teeth if t["name"] == "CLINBBBB_lower" and t["code"] in ("31", "32")]
    assert len(swapped) == 2 and all(t["event"] == "0" for t in swapped)
    assert all(t["event"] == "1" for t in teeth if t["name"] == "CLINAAAA_lower")
    rep = json.loads((out / "clinic_test.json").read_text(encoding="utf-8"))
    s = rep["routes"]["net"]["summary"]
    f = s["flags"]["flagged"]
    assert (f["recall"]["k"], f["recall"]["n"], f["precision"]["k"], f["precision"]["n"]) == (1, 2, 1, 1)
    assert (f["recall_numbers"]["k"], f["recall_numbers"]["n"], f["precision_numbers"]["n"]) == (1, 2, 1)
    assert (f["silent"], f["false_alarm"]) == (1, 0)
    assert s["jaw"]["swapped_flagged"] == 3 and s["jaw"]["conflict"] == 0
    assert rep["list"] == {"selected": 7, "collected": 6, "included": 4, "patients": 3,
                           "left_out": {"not reviewed": 1, "deferred": 1, "not collected": 1}}
    md = (out / "clinic_test.md").read_text(encoding="utf-8")
    assert "Indicative at n = 30" in md and "Not the clinic test" not in md
    with zipfile.ZipFile(out / "clinic_test_results.zip") as z:
        names = sorted(z.namelist())
    assert names == sorted(["clinic_test.md", "clinic_test.json", "list.csv", "per_scan_net.csv", "teeth_net.csv",
                            "privacy.md"])                       # the documents stay on the Mac
    assert rep["privacy"]["errors"] == 0 and rep["privacy"]["deny_entries"] >= 4


def test_its_documents_are_those_of_dentalseg_predict(clinic):
    tmp, _ = clinic
    assert _run(tmp) == 0
    (tmp / "list.txt").write_text("CLINAAAA_lower\nCLINBBBB_upper\n")
    assert cli.main(["predict", str(tmp / "labels"), "--list", str(tmp / "list.txt"), "--out", str(tmp / "direct"),
                     "--checkpoint", str(tmp / "net.pt"), "--device", "cpu"]) == 0      # the clinic test's device
    assert sorted(p.name for p in (tmp / "direct").glob("*.json") if not p.name.endswith(".v1.json")) == \
        ["CLINAAAA_lower.json", "CLINBBBB_upper.json"]
    for n in ("CLINAAAA_lower", "CLINBBBB_upper"):
        a = json.loads((tmp / "out" / "docs_net" / f"{n}.json").read_text())
        b = json.loads((tmp / "direct" / f"{n}.json").read_text())
        assert a["labels"] == b["labels"] and a["quality"]["flags"] == b["quality"]["flags"]
        assert a["provenance"]["config_sha256"] == b["provenance"]["config_sha256"]


def test_a_stopped_run_resumes_and_new_settings_predict_again(clinic):
    tmp, net = clinic
    assert _run(tmp, "--limit", "2") == 0
    first = net.calls
    assert "Not the clinic test" not in (tmp / "out" / "clinic_test.md").read_text(encoding="utf-8")
    assert _run(tmp) == 0                                       # the two done are not predicted again
    second = net.calls - first
    assert 0 < second < first * 2 + 1
    calls = net.calls
    assert _run(tmp) == 0 and net.calls == calls                 # nothing left to predict
    assert _run(tmp, "--fresh") == 0 and net.calls > calls


def test_a_trial_with_unreviewed_labels_says_so(clinic):
    tmp, _ = clinic
    assert _run(tmp, "--statuses", "reviewed", "labeled") == 0
    md = (tmp / "out" / "clinic_test.md").read_text(encoding="utf-8")
    assert md.splitlines()[2].startswith("**Not the clinic test")


def test_a_private_identifier_in_the_outputs_withholds_the_zip(clinic):
    tmp, _ = clinic
    (tmp / "deny.txt").write_text("CLINBBBB\n")                  # pretend an anonymised ID were a card number
    assert _run(tmp, "--deny", str(tmp / "deny.txt")) == 2
    assert not (tmp / "out" / "clinic_test_results.zip").exists()
    assert "CLINBBBB" not in (tmp / "out" / "privacy.md").read_text(encoding="utf-8")   # masked


def test_nothing_to_test_and_bad_routes_stop_early(clinic, tmp_path):
    tmp, net = clinic
    sel = tmp / "only_unreviewed.csv"
    sel.write_text("name,subset\nCLINDDDD_lower,test\n")
    assert cli.main(["clinic-test", "--labels", str(tmp / "labels"), "--selection", str(sel), "--out",
                     str(tmp / "o2"), "--checkpoint", str(tmp / "net.pt")]) == 2
    assert _run(tmp, "--candidate", f"net={tmp / 'net.pt'}") == 2            # two routes of the same name
    assert _run(tmp, "--candidate", f"other={tmp / 'missing.pt'}") == 2
    assert net.calls == 0


# ------------------------------------------------------------------------------------------------ helpers
def test_an_error_row_carries_no_folder_of_the_mac(tmp_path):
    mesh = tmp_path / "clinic_labeled" / "CLINAAAA" / "CLINAAAA_lower.ply"
    exc = OSError(f"cannot read {mesh} (written 2090-01-01)")
    msg = cl.safe_error(exc, tmp_path / "docs", mesh)
    assert str(tmp_path) not in msg and "2090-01-01" not in msg and msg.startswith("OSError: cannot read <folder>")


def test_the_deny_list_comes_from_the_private_tables(tmp_path):
    p = tmp_path / "ids.csv"
    p.write_text("anon_id,jaw,case,source,sha256,anonymized_at,anchor_date\n"
                 "CLINAAAA,upper,democase,X:\\exp\\demo_20900102000000_UpperJaw.stl,cd,2090-01-02,\n")
    q = tmp_path / "scans_private.csv"
    q.write_text("anon_id;tag;file;case;visit;visit_key;scan_date\nCLINAAAA;upper;demo_scan_file.ply;democase;1;"
                 "democase|1;2090-01-02\n")
    vals, n = deny_values_from_tables([p, q])
    assert n == 2 and "CLINAAAA" not in vals
    assert {"democase", "demo_20900102000000_UpperJaw.stl", "demo_20900102000000_UpperJaw",
            "demo_scan_file.ply", "demo_scan_file", "democase|1"} <= set(vals)


def test_predict_takes_only_the_listed_scans(tmp_path):
    files = [tmp_path / "a" / "LISTAAAA_lower.ply", tmp_path / "b" / "LISTBBBB_upper.ply"]
    (tmp_path / "l.txt").write_text("LISTBBBB_upper.ply\n")
    assert cli.listed_files(files, tmp_path / "l.txt") == [files[1]]
    (tmp_path / "l.txt").write_text("LISTCCCC_lower\n")
    with pytest.raises(ValueError, match="not found"):
        cli.listed_files(files, tmp_path / "l.txt")
    (tmp_path / "l.txt").write_text("LISTAAAA_lower\nLISTAAAA_lower\n")
    with pytest.raises(ValueError, match="more than once"):
        cli.listed_files(files, tmp_path / "l.txt")
