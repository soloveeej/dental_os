"""Round 3 of stage 6 (its second recheck - ready for main; R-a, R-b, N-a ... N-e): the TAD sites' crest of a pair a
gap apart, the reason's wording, an estimated CEJ marks the pair, conditional expressions and dict keys in the numbers
rule, the scope note.  usage: patch.py <package dir>"""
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


patch("src/dentalct/analysis/bone.py", [
    ('''    assessed.  A gap that is measured - above the resolution limit - is no contact either: the crowns do not touch, and
    the contact-to-crest distance (Tarnow's, for teeth in contact) and the papilla risk are not assessed
    (``no_contact``; the recheck of stage 6, N1: 41-31 on the phantom, 0.8 mm apart, read 0.3 mm from the lowest of
    their tied places, on the roots)."""''',
     '''    assessed.  A gap that is measured - not below the resolution limit - is no contact either: a gap is seen at this
    resolution, and the contact-to-crest distance (Tarnow's, for teeth in contact) and the papilla risk are not
    assessed (``no_contact``; the recheck of stage 6, N1: 41-31 on the phantom, 0.8 mm apart, read 0.3 mm from the
    lowest of their tied places, on the roots); the crest under the place where such crowns come closest is the
    pair's all the same, kept for the TAD sites (``_place_to_crest_mm``, internal; the second recheck, R-a).  With
    either tooth's CEJ estimated, where the crowns are cut is an estimate: the gap and the distance to the crest are
    limited (``cej_not_found``; the second recheck, N-c)."""'''),
    ('''    gap = distance(res, "contact_gap_mm", gap_mm, case.res)
    if gap is not None:
        # the crowns do not touch at this resolution: no contact point - neither a distance from it to the crest nor
        # the papilla's risk (the recheck of stage 6, N1)
        res["space_mm"] = round(gap, 1)
        set_na(res, "contact_to_crest_mm", "no_contact")
        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), None)
        set_na(res, "papilla_risk", "dependency:contact_to_crest_mm")
        return res
    # the walk leaves the crowns and runs through the gum to the septum; one that never leaves a tooth before the bone,
    # or enters one again, runs along a root (the teeth tilted against the occlusal normal), and the bone it meets
    # there is no crest of this pair (review of stage 6, M4: 14.8 mm for 13-12 on the phantom, inside the canine).
    # Inside a tooth is past its surface: a walk along a crown's wall, at the inside fraction itself, is in the gum
    in_tooth = case.sample_mask(case.teeth, pts) > case.inside
    first = hit[0] if len(hit) else len(r)
    left = np.flatnonzero(~in_tooth[:first])          # the walk's places out of every tooth before the bone
    through_root = not len(left) or bool(in_tooth[left[0]:first].any())
    if len(hit) and hit[0] > 0 and not through_root:
        res["contact_to_crest_mm"] = round(float(r[hit[0]]), 1)
        dist = res["contact_to_crest_mm"]''',
     '''    gap = distance(res, "contact_gap_mm", gap_mm, case.res)
    # the walk leaves the crowns and runs through the gum to the septum; one that never leaves a tooth before the bone,
    # or enters one again, runs along a root (the teeth tilted against the occlusal normal), and the bone it meets
    # there is no crest of this pair (review of stage 6, M4: 14.8 mm for 13-12 on the phantom, inside the canine).
    # Inside a tooth is past its surface: a walk along a crown's wall, at the inside fraction itself, is in the gum
    in_tooth = case.sample_mask(case.teeth, pts) > case.inside
    first = hit[0] if len(hit) else len(r)
    left = np.flatnonzero(~in_tooth[:first])          # the walk's places out of every tooth before the bone
    through_root = not len(left) or bool(in_tooth[left[0]:first].any())
    crest_mm = round(float(r[hit[0]]), 1) if len(hit) and hit[0] > 0 and not through_root else None
    estimated = bool(a.get("_cej_estimated") or b.get("_cej_estimated"))
    if gap is not None:
        # a gap seen at this resolution: no contact point - neither a distance from it to the crest nor the papilla's
        # risk (the recheck of stage 6, N1); the crest under the place where the crowns come closest stays the
        # pair's, for the TAD sites (its second recheck, R-a)
        res["space_mm"] = round(gap, 1)
        set_na(res, "contact_to_crest_mm", "no_contact")
        set_verdict(res, "papilla_risk", P, ("black_triangle_risk_mm", "black_triangle_high_mm"), None)
        set_na(res, "papilla_risk", "dependency:contact_to_crest_mm")
        if crest_mm is not None:
            res["_place_to_crest_mm"] = crest_mm
        if estimated:
            set_limited(res, "contact_gap_mm", "cej_not_found")
        return res
    if crest_mm is not None:
        res["contact_to_crest_mm"] = crest_mm
        if estimated:                       # the crowns cut at an estimated CEJ (second recheck, N-c)
            set_limited(res, "contact_to_crest_mm", "cej_not_found")
        dist = res["contact_to_crest_mm"]'''),
])
patch("src/dentalct/analysis/structures.py", [(
    '''        idd = interdental.get(f"{a}-{b}") or {}
        if "contact_point" not in idd:
            continue
        res = {"pair": [a, b], "inter_radicular_mm": {}}
        if idd.get("contact_to_crest_mm") is None:
            # the levels are depths below the crest: with no crest found under the contact there are none - never
            # depths below the contact point instead (review of stage 6 of the audit of 17.11.2026, B1)''',
    '''        idd = interdental.get(f"{a}-{b}") or {}
        res = {"pair": [a, b], "inter_radicular_mm": {}}
        # the crest: under the contact, or - crowns a gap apart (no contact, recheck of stage 6, N1) - under the place
        # where they come closest (its second recheck, R-a)
        crest_mm = idd.get("contact_to_crest_mm")
        if crest_mm is None:
            crest_mm = idd.get("_place_to_crest_mm")
        if crest_mm is None or "contact_point" not in idd:
            # the levels are depths below the crest: with no crest found under the contact there are none - never
            # depths below the contact point instead (review of stage 6 of the audit of 17.11.2026, B1); a pair
            # without its interdental record says so too, never a silent gap (its second recheck, N-e)'''),
    ('''        start = np.array(idd["contact_point"]) - axis * float(idd["contact_to_crest_mm"])''',
     '''        start = np.array(idd["contact_point"]) - axis * float(crest_mm)'''),
])
patch("src/dentalct/analysis/bone.py", [(
    "from .status import ", "from .status import ")])           # (import check below)
patch("configs/reasons.yaml", [(
    '''    uk: не оцінено (коронки не торкаються — проміжок виміряно)
    en: not assessed (the crowns do not touch - their gap is measured)''',
    '''    uk: не оцінено (між коронками за цієї роздільності видно проміжок — точки контакту немає)
    en: not assessed (a gap between the crowns is seen at this resolution - no contact point)''')])
patch("tools/schemas/reasons.py", [(
    '''        "коронки двох сусідніх зубів не торкаються: проміжок між ними виміряно (вище межі розрізнення), тож точки "
        "контакту немає - відстані від контакту до гребеня (Tarnow - для зубів у контакті) і ризику сосочка не "
        "оцінено (повторна перевірка етапу 6 аудиту 17.11.2026, N1)", "R-PER-03",
        "не оцінено (коронки не торкаються — проміжок виміряно)",
        "not assessed (the crowns do not touch - their gap is measured)"),''',
    '''        "між коронками двох сусідніх зубів за цієї роздільності видно проміжок (не нижче межі розрізнення), тож "
        "точки контакту немає - відстані від контакту до гребеня (Tarnow - для зубів у контакті) і ризику сосочка не "
        "оцінено (повторна перевірка етапу 6 аудиту 17.11.2026, N1; друга - формулювання)", "R-PER-03",
        "не оцінено (між коронками за цієї роздільності видно проміжок — точки контакту немає)",
        "not assessed (a gap between the crowns is seen at this resolution - no contact point)"),''')])
patch("configs/thresholds.yaml", [(
    '''      teeth up to implant_site_to_position, between the present teeth up to it; the dentition check (QA10,
      protective) counts a tooth object deep under the plane as a germ up to germ_to_position (a third molar below
      the plane is common in adults) - a change there changes a protective check, so it needs the phase-4
      validation.''',
    '''      teeth up to implant_site_to_position, between the present teeth up to it; the dentition check (QA10,
      protective) counts a tooth object deep under the plane as a germ up to germ_to_position (a third molar below
      the plane is common in adults) - a change of germ_to_position, or of occlusal_plane_to_position (the plane
      QA10 measures against), changes a protective check, so it needs the phase-4 validation.''')])
# N-d: the three conditional expressions the wider rule reads
patch("src/dentalct/age_units.py", [(
    '''        return (d - b).days // (7 if unit == "W" else 1)''',
    '''        return (d - b).days // (7 if unit == "W" else 1)  # numeric: days in a week (unit)''')])
patch("src/dentalct/cli.py", [(
    '''    version = 3 if a.like == "toothfairy3" else 2''',
    '''    version = 3 if a.like == "toothfairy3" else 2  # numeric: the ToothFairy dataset's version (a name)''')])
patch("src/dentalct/datasets.py", [(
    '''        idx = schema.to_index(fdi, ignore_value=255 if ignore_value is not None else None)''',
    '''        idx = schema.to_index(fdi, ignore_value=255 if ignore_value is not None else None)  # numeric: the ignore label''')])
print("ok")
