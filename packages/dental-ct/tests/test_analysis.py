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


def test_dehiscence_only_where_built(analysis):
    df = analysis["teeth"][41]["bone"]["dehiscence_fenestration"]["buccal"]
    assert df.get("dehiscence") and abs(df["margin_below_cej_mm"] - 7.5) <= 1.0
    for f in (31, 32, 42, 11, 21, 12, 22, 33, 43):
        for side, v in analysis["teeth"][f]["bone"]["dehiscence_fenestration"].items():
            assert not v.get("dehiscence"), (f, side, v)
    th = analysis["teeth"][41]["bone"]["thickness_below_crest"]["3.0"]["buccal"]["thickness_mm"]
    assert th == 0.0


def test_restorations_implant_and_sites(phantom, analysis):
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


def test_impacted_third_molar(analysis):
    e = analysis["structures"]["eruption"][38]
    assert e["winter"] == "mesioangular" and e["pell_gregory_depth"] == "C"
    assert e["tip_below_plane_mm"] > 4
    assert "canal" in e


def test_inventory_and_flags(analysis):
    inv = analysis["inventory"]
    assert set(inv["missing"]) == {36, 46}
    assert set(inv["third_molars_absent"]) == {18, 28, 48}
    codes = {(f["code"], f.get("fdi")) for f in analysis["flags"]}
    assert ("dehiscence", 41) in codes and ("unerupted", 38) in codes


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
    assert len(t["axis"]) == 3 and t["envelope_mm"]["buccal"]["cervical"] is not None
    json.dumps(to_json(analysis))           # everything serialisable


def test_pulp_labels_change_nothing_but_add_pulp(tmp_path):
    """A ToothFairy3-style map (pulp separate): same geometry, pulp per tooth, solid tooth meshes."""
    import SimpleITK as sitk

    from dentalct import labels as L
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
    r = analyze_case(ph.hu, lbl, "V2", log=lambda *a: None)
    assert r["label_schema"] == "v2"
    assert r["teeth"][11]["pulp"]["detected"] and r["teeth"][11]["pulp"]["volume_mm3"] > 20
    assert not r["teeth"][21]["pulp"]["detected"]
    assert any(f["code"] == "no_pulp" and f.get("fdi") == 21 for f in r["flags"])
    files = export_meshes(lbl, tmp_path, "V2", values=[11, 111, 21])
    assert set(files) == {11, 111, 21}
