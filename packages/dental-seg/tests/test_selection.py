import numpy as np

from alignerseg.selection import read_selection, select_scans, write_selection


def _summary(n_patients=150, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for p in range(n_patients):
        pid = f"P{p:07d}"
        for v in range(1, 1 + rng.integers(1, 4)):
            for jaw in ("upper", "lower"):
                tag = jaw if v == 1 else f"{jaw}{v}"
                n_missing = int(rng.random() < 0.2) * int(rng.integers(1, 3))
                rows.append({"name": f"{pid}_{tag}", "patient": pid, "jaw": jaw, "tag": tag, "visit": v,
                             "n_teeth": 14 - n_missing + int(rng.random() < 0.3), "n_missing": n_missing,
                             "missing": "15" if n_missing else "", "third_molars": 0,
                             "min_conf": round(float(rng.uniform(0.6, 1.0)), 3),
                             "mean_conf": round(float(rng.uniform(0.85, 1.0)), 3),
                             "n_flags": int(rng.random() < 0.15), "flags": "",
                             "numbering_margin": round(float(rng.uniform(0, 12)), 2),
                             "irregularity_mm": round(float(rng.gamma(2, 0.4)), 2),
                             "crowding_mm": round(float(rng.gamma(1.5, 1.0)), 2),
                             "spacing_mm": round(float(rng.gamma(1, 0.8)), 2),
                             "arch_width_mm": 50, "arch_depth_mm": 40, "occlusal_method": "normals",
                             "error": ""})
    rows.append({"name": "BROKEN01_upper", "patient": "BROKEN01", "error": "ValueError: x"})
    rows.append({"name": "PARTIAL1_lower", "patient": "PARTIAL1", "n_teeth": 4, "jaw": "lower", "error": ""})
    return rows


def test_selection_keeps_test_patients_out_of_training(tmp_path):
    sel = select_scans(_summary(), n_train=120, n_test=36, n_calib=10, max_per_patient=2)
    by = {}
    for r in sel:
        by.setdefault(r["subset"], []).append(r)
    assert len(by["train"]) == 120 and 34 <= len(by["test"]) <= 40
    test_p = {r["patient"] for r in by["test"]}
    assert not test_p & {r["patient"] for r in by["train"]}
    assert {r["patient"] for r in by.get("held_out", [])} <= test_p            # other visits held out
    for p in test_p:                                                          # one visit per test patient
        assert len({r["visit"] for r in by["test"] if r["patient"] == p}) == 1
    counts = {}
    for r in by["train"]:
        counts[r["patient"]] = counts.get(r["patient"], 0) + 1
    assert max(counts.values()) <= 2
    hard = sum(1 for r in by["test"] if float(r["hard_score"]) >= 1)
    assert hard >= 0.6 * len(by["test"])
    assert sum(1 for r in sel if r.get("calib")) == 10
    assert {r["name"] for r in by["excluded"]} == {"BROKEN01_upper", "PARTIAL1_lower"}
    orders = [r["order"] for r in sel if r["order"] != ""]
    assert orders == list(range(1, len(orders) + 1))
    assert all(r.get("calib") for r in sel[:10])                             # calibration first
    # a second round keeps the test patients and the scans already chosen
    write_selection(tmp_path, sel)
    prev = read_selection(tmp_path / "selection.csv")
    sel2 = select_scans(_summary(), n_train=160, n_test=36, n_calib=10, previous=prev)
    t1 = {r["name"] for r in sel if r["subset"] == "train"}
    t2 = {r["name"] for r in sel2 if r["subset"] == "train"}
    assert t1 <= t2 and len(t2) == 160
    assert {r["name"] for r in sel2 if r["subset"] == "test"} == {r["name"] for r in by["test"]}
    assert (tmp_path / "test_patients.txt").read_text().split() == sorted(
        {r["patient"] for r in sel if r["subset"] in ("test", "held_out")})


def test_small_pool_does_not_break():
    sel = select_scans(_summary(n_patients=8, seed=3), n_train=200, n_test=6, n_calib=4)
    subsets = {r["subset"] for r in sel}
    assert "train" in subsets and "test" in subsets


def test_test_set_never_takes_a_small_pool_whole():
    sel = select_scans(_summary(n_patients=8, seed=4), n_train=50, n_test=36, n_calib=2)
    test_p = {r["patient"] for r in sel if r["subset"] == "test"}
    assert 1 <= len(test_p) <= 2                                   # 25% of the patients at most
    assert any(r["subset"] == "train" for r in sel)


def test_declared_mixed_or_primary_dentition_is_excluded():
    """dental-seg G-55 (audit P1-02): a scan declared mixed or primary is never selected for labelling - neither one
    pre-labelled before the list existed nor one that prelabel refused."""
    from alignerseg.dentition import refusal_reason
    from alignerseg.prelabel import REFUSED

    rows = _summary(n_patients=20, seed=5)
    kid = next(r for r in rows if r["name"].endswith("_lower") and not r.get("error"))
    refused = {"name": "P9999999_upper", "patient": "P9999999", "jaw": "upper",
               "error": REFUSED + refusal_reason("primary")}
    sel = select_scans(rows + [refused], n_train=20, n_test=6, n_calib=2, dentition={kid["name"]: "mixed"})
    by = {r["name"]: r for r in sel}
    assert by[kid["name"]]["subset"] == "excluded"
    assert by[kid["name"]]["reasons"].startswith("declared mixed dentition (G-55)")
    assert by["P9999999_upper"]["subset"] == "excluded"
    assert by["P9999999_upper"]["reasons"].startswith("refused: declared primary dentition")
    assert by["BROKEN01_upper"]["reasons"].startswith("pre-labelling failed")        # a failure is still a failure
