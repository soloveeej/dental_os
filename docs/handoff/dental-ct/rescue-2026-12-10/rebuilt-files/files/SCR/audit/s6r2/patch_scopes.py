"""Round 2 of stage 6, N2(a) and N2(d): the occlusal plane's, the implant sites' and the germ sign's FDI scopes and
the inference grid's tolerance become registry keys.  usage: patch_scopes.py <package dir>"""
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


patch("configs/thresholds.yaml", [
    ("""  tooth_scope:
    value: {sinus_from_position: 3, canal_from_position: 4, tad_pair_from_position: 2}
    start_value: {sinus_from_position: 3, canal_from_position: 4, tad_pair_from_position: 2}""",
     """  tooth_scope:
    value: {sinus_from_position: 3, canal_from_position: 4, tad_pair_from_position: 2, occlusal_plane_to_position: 7,
      implant_site_to_position: 7, germ_to_position: 7}
    start_value: {sinus_from_position: 3, canal_from_position: 4, tad_pair_from_position: 2,
      occlusal_plane_to_position: 7, implant_site_to_position: 7, germ_to_position: 7}"""),
    ("""    label_uk: які зуби вимірюються до пазухи, до каналу, які пари - ділянки мінігвинтів
    note: >-
      Upper teeth from sinus_from_position on are measured to the sinus of their side, lower teeth from
      canal_from_position on to the canal; a pair of neighbours is a TAD site when one of them is at
      tad_pair_from_position or further back (the central incisors' pair is none). Scopes of the code, v0's (review of
      stage 6 of the audit of 17.11.2026, S3); which teeth a measure covers is the doctor's to confirm.""",
     """    label_uk: які зуби вимірюються до пазухи й до каналу, які пари - ділянки мінігвинтів, які зуби задають оклюзійну
      площину, для яких відсутніх шукають ділянку імплантата, які можуть бути зачатком
    note: >-
      Upper teeth from sinus_from_position on are measured to the sinus of their side, lower teeth from
      canal_from_position on to the canal; a pair of neighbours is a TAD site when one of them is at
      tad_pair_from_position or further back (the central incisors' pair is none); a jaw's occlusal plane goes through
      the crown tips of its teeth up to occlusal_plane_to_position (third molars, often out of the plane, left out)
      when they are enough for it (min_teeth_plane), else through all its teeth; implant sites are sought for missing
      teeth up to implant_site_to_position, between the present teeth up to it; the dentition check (QA10,
      protective) counts a tooth object deep under the plane as a germ up to germ_to_position (a third molar below
      the plane is common in adults) - a change there changes a protective check, so it needs the phase-4
      validation. Scopes of the code, v0's (review of stage 6 of the audit of 17.11.2026, S3, and its recheck, N2);
      which teeth a measure covers is the doctor's to confirm."""),
    ("""    value: {spacing_mm: 0.3, resample_below_factor: 0.95}
    start_value: {spacing_mm: 0.3, resample_below_factor: 0.95}""",
     """    value: {spacing_mm: 0.3, resample_below_factor: 0.95, inference_rtol: 0.01}
    start_value: {spacing_mm: 0.3, resample_below_factor: 0.95, inference_rtol: 0.01}"""),
    ("""      the model is trained on; --spacing overrides it). Inference resamples to the model's own grid.""",
     """      the model is trained on; --spacing overrides it). Inference resamples to the model's own grid unless the
      volume's spacing is within inference_rtol of it on every axis (relative; v0's 1 %, recheck of stage 6 of the
      audit of 17.11.2026, N2)."""),
    ("""      v0: the plane of a jaw needs crown tips of at least 3 teeth (1-7, else any).""",
     """      v0: the plane of a jaw needs crown tips of at least 3 teeth (1-7 - tooth_scope.occlusal_plane_to_position -
      else any)."""),
    ("""      A tooth object at positions 1-7 whose crown tip lies deeper than this under its jaw's occlusal plane is a""",
     """      A tooth object at positions 1-7 (tooth_scope.germ_to_position) whose crown tip lies deeper than this under its
      jaw's occlusal plane is a"""),
])
patch("src/dentalct/analysis/frame.py", [
    ('''    """Plane through crown tips of teeth 1-7 (robust: impacted teeth fall out), arch through crown
    centres.  ``geo``: per-tooth raw geometry with 'crown_tip', 'crown_center', 'centroid'.  The plane needs
    ``min_teeth_plane`` teeth (protective); the outlier rule is ``plane_fit``."""
    P = P or load_params()
    fit = P["plane_fit"]
    need = P["min_teeth_plane"]
    cand = [f for f in geo if L.jaw_of(f) == jaw and L.position(f) <= 7]  # numeric: FDI position''',
     '''    """Plane through crown tips of the teeth up to ``tooth_scope.occlusal_plane_to_position`` (1-7; robust:
    impacted teeth fall out), arch through crown centres.  ``geo``: per-tooth raw geometry with 'crown_tip',
    'crown_center', 'centroid'.  The plane needs ``min_teeth_plane`` teeth (protective); the outlier rule is
    ``plane_fit``."""
    P = P or load_params()
    fit = P["plane_fit"]
    need = P["min_teeth_plane"]
    to = int(P["tooth_scope"]["occlusal_plane_to_position"])
    cand = [f for f in geo if L.jaw_of(f) == jaw and L.position(f) <= to]''')])
patch("src/dentalct/analysis/structures.py", [
    ('''    """Sites of missing teeth 1-7: crest, bone height, distance to the canal or the sinus floor, ridge width
    (measurements) and the available implant length with the margin (verdict on the margin)."""
    P = case.P
    smp = P["structure_sampling"]''',
     '''    """Sites of missing teeth up to ``tooth_scope.implant_site_to_position`` (1-7): crest, bone height, distance to
    the canal or the sinus floor, ridge width (measurements) and the available implant length with the margin (verdict
    on the margin)."""
    P = case.P
    smp = P["structure_sampling"]
    to = int(P["tooth_scope"]["implant_site_to_position"])'''),
    ('''            present = {p: q * 10 + p for p in range(1, 8) if q * 10 + p in teeth}  # numeric: FDI code
            for p in range(1, 8):''',
     '''            present = {p: q * 10 + p for p in range(1, to + 1) if q * 10 + p in teeth}  # numeric: FDI code
            for p in range(1, to + 1):'''),
    ('''                elif mes is not None:
                    if p > 7:  # numeric: FDI position
                        continue
''', '''                elif mes is not None:
''')])
patch("src/dentalct/qa/dentition.py", [
    ("GERM_POSITIONS = 7     # numeric: positions 1-7; a third molar below the plane is common in adults\n", ""),
    ('PARAMETERS = ("dentition_adult_age_years", "dentition_germ_depth_mm", "dentition_object_min_mm3")',
     'PARAMETERS = ("dentition_adult_age_years", "dentition_germ_depth_mm", "dentition_object_min_mm3", "tooth_scope")'),
    ('''    depth = P["dentition_germ_depth_mm"]
''', '''    depth = P["dentition_germ_depth_mm"]
    germ_to = int(P["tooth_scope"]["germ_to_position"])      # a third molar below the plane is common in adults
'''),
    ('"germ": f in L.PERMANENT_FDI and L.position(f) <= GERM_POSITIONS',
     '"germ": f in L.PERMANENT_FDI and L.position(f) <= germ_to')])
patch("src/dentalct/predict.py", [(
    '''    if not np.allclose(image.GetSpacing(), sp_xyz, rtol=0.01):  # numeric: the model's grid, within 1 %''',
    '''    if not np.allclose(image.GetSpacing(), sp_xyz, rtol=float(P["training_grid"]["inference_rtol"])):''')])
patch("tests/test_v0_fixes.py", [('"dentition.py": {"STRUCT26", "POSITIONS", "GERM_POSITIONS"},',
                                  '"dentition.py": {"STRUCT26", "POSITIONS"},')])
patch("README.md", [
    ("зачаток — зуб на позиціях 1–7,\n    коронка якого глибше 4 мм під оклюзійною площиною;",
     "зачаток — зуб на позиціях 1–7\n    (`tooth_scope`), коронка якого глибше 4 мм під оклюзійною площиною;"),
    ("зачаток (зуб на\n  позиціях 1–7, коронка",
     "зачаток (зуб на\n  позиціях 1–7 — `tooth_scope`, коронка")])
print("ok")
