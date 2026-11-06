import numpy as np

from dentalct import labels as L

SINGLE = [11, 12, 13, 15, 21, 22, 23, 25, 31, 32, 33, 34, 35, 41, 42, 43, 44, 45]


def test_axes_angles_and_apices(phantom, analysis):
    tr = phantom.truth["teeth"]
    for f in SINGLE:
        t, g = analysis["teeth"][f], tr[f]
        err = np.degrees(np.arccos(np.clip(np.dot(t["axis"], g["axis"]), -1, 1)))
        assert err < 1.5, (f, err)
        assert abs(t["inclination_deg"] - g["torque_deg"]) < 2.0, f
        assert abs(t["angulation_deg"] - g["angulation_deg"]) < 2.0, f
        assert np.linalg.norm(np.array(t["apex"]) - np.array(g["apex"])) < 0.8, f
        assert abs(t["root_length_mm"] - g["root_length"]) < 1.0, f
        assert t["n_roots"] == g["n_roots"], f
    for f in (17, 26, 27, 37, 47):
        t, g = analysis["teeth"][f], tr[f]
        err = np.degrees(np.arccos(np.clip(np.dot(t["axis"], g["axis"]), -1, 1)))
        assert err < 4.0 and t["n_roots"] == g["n_roots"], f


def test_cej_from_enamel(analysis):
    good = [f for f in SINGLE if analysis["teeth"][f]["cej"]["method"] == "enamel"]
    assert len(good) >= len(SINGLE) - 2
    assert analysis["teeth"][16]["cej"]["method"] != "enamel"          # crowned tooth


def test_dehiscence_only_where_built(analysis, analysis_approved):
    # the margin is a measurement: always there
    for res in (analysis, analysis_approved):
        df = res["teeth"][41]["bone"]["dehiscence_fenestration"]["buccal"]
        assert abs(df["margin_below_cej_mm"] - 7.5) <= 1.0
    # the verdict only with approved thresholds (Q8 a)
    df = analysis["teeth"][41]["bone"]["dehiscence_fenestration"]["buccal"]
    assert df["dehiscence"] is None and df["verdicts"]["dehiscence"]["status"] == "disabled"
    assert "param_pending:dehiscence_cej_margin_mm" in df["verdicts"]["dehiscence"]["reasons"]
    assert analysis_approved["teeth"][41]["bone"]["dehiscence_fenestration"]["buccal"]["dehiscence"]
    for f in (31, 32, 42, 11, 21, 12, 22, 33, 43):
        for side, v in analysis_approved["teeth"][f]["bone"]["dehiscence_fenestration"].items():
            assert not v.get("dehiscence"), (f, side, v)
    # no bone on the ray: not determined, never 0 mm (R-MIG-03)
    th = analysis["teeth"][41]["bone"]["thickness_below_crest"]["3.0"]["buccal"]
    assert th["thickness_mm"] is None and "below_resolution" in th["not_assessed"]["thickness_mm"]


def test_restorations_implant_and_sites(phantom, analysis_approved):
    analysis = analysis_approved
    rest = analysis["restorations"]
    assert [c["on_tooth"] for c in rest["crowns"]] == [16]
    imp = rest["implants"][0]
    assert abs(imp["length_mm"] - 10.0) < 1.0 and abs(imp["diameter_mm"] - 4.1) < 0.6
    sites = {s["fdi"]: s for s in analysis["structures"]["implant_sites"]}
    assert sites[36]["status"] == "implant present"
    s46 = sites[46]
    truth = phantom.truth["edentulous_site"]
    expected = truth["crest_z"] - truth["canal_top_z"]
    assert abs(s46["bone_height_mm"] - expected) < 1.5 or s46["limited_by"] == "canal"
    assert abs((s46["available_length_mm"] + 2.0) - expected) < 1.5
    assert s46["ridge_width_mm"]["3"] > 5


def test_impacted_third_molar(analysis, analysis_approved):
    e = analysis_approved["structures"]["eruption"][38]
    assert e["winter"] == "mesioangular" and e["pell_gregory_depth"] == "C" and e["status"]
    assert e["tip_below_plane_mm"] > 4
    assert "canal" in e
    p = analysis["structures"]["eruption"][38]                 # thresholds pending: angle yes, class no
    assert p["winter_angle_deg"] == e["winter_angle_deg"] and p["tip_below_plane_mm"] == e["tip_below_plane_mm"]
    assert p["winter"] is None and p["pell_gregory_depth"] is None and p["status"] is None
    assert {p["verdicts"][k]["status"] for k in ("winter", "pell_gregory_depth", "status")} == {"disabled"}


def test_inventory_and_flags(analysis, analysis_approved):
    inv = analysis["inventory"]
    assert set(inv["missing"]) == {36, 46}
    assert set(inv["third_molars_absent"]) == {18, 28, 48}
    codes = {(f["code"], f.get("fdi")) for f in analysis_approved["flags"]}
    assert ("dehiscence", 41) in codes and ("unerupted", 38) in codes
    pending = {f["code"] for f in analysis["flags"]}
    assert not pending & {"dehiscence", "fenestration", "thin_bone", "unerupted", "root_proximity",
                          "black_triangle", "airway", "bone_level", "short_root", "implant_site"}


def test_sinus_canal_and_airway(phantom, analysis):
    sc = analysis["structures"]["sinus_canal"]
    assert {16, 26}.issubset(sc) and {37, 47}.issubset(sc)
    assert all(v["structure"] == ("sinus" if L.jaw_of(int(k)) == "upper" else "canal")
               for k, v in sc.items())
    aw = analysis["structures"]["airway"]
    true_area = phantom.truth["pharynx_min_area_mm2"]
    assert abs(aw["min_area_mm2"] - true_area) / true_area < 0.15
    assert abs(aw["min_area_level_vs_occlusal_plane_mm"] - phantom.truth["pharynx_min_area_z"]) < 2.0


def test_planner_export_and_json(analysis):
    import json

    from dentalct.analysis.pipeline import planner_export, to_json

    p = to_json(planner_export(analysis))
    t = p["teeth"]["11"]
    assert len(t["axis"]) == 3 and t["envelope_mm"]["buccal"]["cervical"] is None
    assert t["not_assessed"]["envelope_mm"] == ["param_pending:envelope_margin_mm"]
    json.dumps(to_json(analysis))           # everything serialisable


def test_pulp_labels_change_nothing_but_add_pulp(tmp_path):
    """A ToothFairy3-style map (pulp separate): same geometry, pulp per tooth, solid tooth meshes."""
    import SimpleITK as sitk

    from dentalct.analysis import analyze_case
    from dentalct.analysis.context import Case
    from dentalct.mesh import export_meshes
    from dentalct.synthetic import PhantomConfig, make_phantom

    ph = make_phantom(PhantomConfig(spacing=0.6, pulp_labels=True))
    arr = sitk.GetArrayFromImage(ph.labels).copy()
    arr[arr == 121] = 21                        # 21: no pulp visible (e.g. obliterated)
    lbl = sitk.GetImageFromArray(arr)
    lbl.CopyInformation(ph.labels)
    v1 = sitk.GetArrayFromImage(make_phantom(PhantomConfig(spacing=0.6)).labels)
    assert np.array_equal(Case(ph.hu, lbl).lbl, v1)
    r = analyze_case(ph.hu, lbl, "phantom:v2", trust_phantom_id=True, log=lambda *a: None, mode="research")
    assert r["label_schema"] == "v2"
    assert r["teeth"][11]["pulp"]["detected"] and r["teeth"][11]["pulp"]["volume_mm3"] > 20
    assert not r["teeth"][21]["pulp"]["detected"]
    assert any(f["code"] == "no_pulp" and f.get("fdi") == 21 for f in r["flags"])     # research mode only
    assert r["research_use_only"] == "Research use only"
    c = analyze_case(ph.hu, lbl, "phantom:v2", trust_phantom_id=True, log=lambda *a: None)                            # clinical mode
    assert not any(f["code"] in ("no_pulp", "periapical_lucency") for f in c["flags"])
    assert all("periapical" not in t for t in c["teeth"].values()) and "research_use_only" not in c
    files = export_meshes(lbl, tmp_path, "V2", values=[11, 111, 21])
    assert set(files) == {11, 111, 21}
