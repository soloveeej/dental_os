"""Round 2 of stage 6, N2(a): tests that the three new scope keys are read.  usage: patch_scope_tests.py <package>"""
import sys
from pathlib import Path

PKG = Path(sys.argv[1])


def patch(rel, pairs):
    p = PKG / rel
    s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, (rel, a[:100], s.count(a))
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8")


patch("tests/test_numbers_registered.py", [(
    '''def test_a_float_volume_is_stored_as_integers_only_when_every_slice_holds_integers():''',
    '''def test_the_scopes_its_recheck_found_are_read():
    """Recheck of stage 6, N2(a): the teeth the occlusal plane goes through and the missing teeth an implant site is
    sought for are ``tooth_scope``'s - positions 1-7, third molars (often out of the plane) left out; another value
    moves them (the germ sign's scope: test_dentition.py).  A lower jaw whose crown tips lie in one plane."""
    import numpy as np
    import SimpleITK as sitk

    from dentalct import labels as L
    from dentalct.analysis.context import Case
    from dentalct.analysis.frame import build_jaw_frame
    from dentalct.analysis.structures import implant_sites
    from dentalct.params import load_params

    P = load_params()
    P8 = P.with_changes("tooth_scope", value={**P["tooth_scope"], "occlusal_plane_to_position": 8,
                                              "implant_site_to_position": 8})
    geo = {}
    for q, sign in ((4, -1.0), (3, 1.0)):                   # LPS: the patient's left is +x
        for p in range(1, 9):
            x = sign * (2.0 + 4.5 * (p - 1))
            tip = np.array([x, 0.04 * x * x, 0.0])
            geo[q * 10 + p] = {"crown_tip": tip, "crown_center": tip - np.array([0.0, 0.0, 2.0]), "centroid": tip}
    assert not {38, 48} & set(build_jaw_frame("lower", geo, P).tips_used)
    assert {38, 48} <= set(build_jaw_frame("lower", geo, P8).tips_used)
    # 38 and 48 missing: no site for them under the registry's scope, one each when it reaches position 8
    present = {f: g for f, g in geo.items() if L.position(f) <= 7}
    teeth = {f: {"fdi": f, "crown_center": g["crown_center"].tolist()} for f, g in present.items()}
    arr = np.zeros((8, 8, 8), np.uint8)
    arr[:4] = L.MANDIBLE
    lab, hu = sitk.GetImageFromArray(arr), sitk.GetImageFromArray(np.where(arr > 0, 1200.0, 0.0).astype(np.float32))

    def sites(params):
        case = Case(hu, lab, "probe", params=params)
        return sorted(e["fdi"] for e in implant_sites(case, teeth, {"lower": build_jaw_frame("lower", present, params)}))
    assert sites(P) == [] and sites(P8) == [38, 48]


def test_a_float_volume_is_stored_as_integers_only_when_every_slice_holds_integers():''')])
patch("tests/test_dentition.py", [(
    '''def test_is_blocked_reads_both_checks():''',
    '''def test_the_germ_sign_s_scope_is_the_registry_s(permanent):
    """Recheck of stage 6, N2(a): the positions a germ can be at are ``tooth_scope.germ_to_position`` - 7, as v0 (a
    third molar below the plane is common in adults); counting position 8 too, the phantom's impacted 38 is one."""
    from dentalct.params import load_params

    P = load_params()
    assert DQ.signs(permanent.labels, P)["germs"] == []
    P8 = P.with_changes("tooth_scope", value={**P["tooth_scope"], "germ_to_position": 8})
    assert DQ.signs(permanent.labels, P8)["germs"] == ["lower_left"]


def test_is_blocked_reads_both_checks():''')])
print("ok")
