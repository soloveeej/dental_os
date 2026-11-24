"""Validator for dental-seg 2.0 documents (Phase 0 draft 2; the Phase 1 reference parser replaces it).

Usage:
  dentalseg validate FILE.json [...]          validate documents; exit 1 on any error (warnings printed)
  python3 -m dentalseg.validate --self-test DIR   every DIR/valid example passes without errors or warnings;
                                              every DIR/invalid example fails on exactly the rule in its name
                                              (a W-rule: no errors and exactly that warning)

Errors (rules beyond JSON Schema):
  R01 per-vertex / per-face array lengths match mesh counts
  R03 tooth membership on vertices and faces: each tooth id occurs, its vertices and faces carry its code,
      every instance id used belongs to a tooth, references to teeth exist
  R04 tooth code belongs to the document's jaw
  R05 mesial_direction follows the quadrant (+x mesial in 1, 3, 5, 7; distal in 2, 4, 6, 8)
  R07 dentition follows the code (51-85 primary)
  R08 supernumerary <=> code 211-248; then fdi is null and nearest_fdi = code - 200; otherwise fdi = code
  R09 a field is null <=> it is named in the nearest `null_reasons` (dotted path from that object)
  R10 rigid transforms: rotation block orthonormal with determinant +1, last row 0 0 0 1;
      from_canonical = inverse(to_canonical); bite transform rigid; tooth-frame axes orthonormal, det +1
  R12 no dates or timestamps in any string value (privacy, D-06)
  R13 object vertices/faces carry 99 and no tooth instance; nothing outside a tooth instance carries a tooth code
  R14 complete edentulism => no teeth; no teeth on a non-edentulous arch => flag no_teeth_detected
  R15 tooth ids and object ids unique
  R16 curve of Spee only on the lower arch
  R18 longitudinal reference: lower arch never palatal; palatal needs residual and threshold; low confidence
      when the pair spans expansion or the residual exceeds the threshold; stable_teeth listed when used
  R19 tooth codes 11-85 unique per document (supernumerary codes may repeat)
  R20 tag `deferred` <=> meta.deferred_reason set
  R21 scan_id jaw suffix matches `jaw`
  R22 orientation: disagreeing cues need >= 2 candidate poses; `uncertain` needs flag orientation_uncertain
  R23 Kennedy class IV has no modification spaces
  R24 units: rescaled <=> units_detected is set and not mm; a rescale carries flag rescaled_units, or
      units_declared when the user stated the unit (IN-06, G-20)
  R25 second route (draft 5, G-49): flag second_route_disagrees <=> provenance.second_route is set and does not
      agree; a document without a second route has no such flag
Warnings:
  W06 position vs the side-to-quadrant table and table version. A position mismatch was a warning while
      side_table.json said verified = false; the table is verified (conv-1, CONV-02, G-26), so it is an
      error now. A document made under another table version keeps a warning.
"""
import json
import pathlib
import re
import sys

import jsonschema
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent / "schemas"
SCHEMAS = {
    "dental-seg/2.0": "dental-seg-2.0.schema.json",
    "dental-seg-occlusion/2.0": "dental-seg-occlusion-2.0.schema.json",
    "dental-seg-longitudinal/2.0": "dental-seg-longitudinal-2.0.schema.json",
}
SIDE = json.loads((HERE / "side_table.json").read_text(encoding="utf-8"))
from .privacy import DATE_RES, has_date  # noqa: E402,F401 - one set of date patterns (R12, scrub)
TOL = 1e-6


def site(code):
    """Permanent site code of a tooth code (primary 5x->1x ..., supernumerary 2xx->xx)."""
    if code >= 200:
        return code - 200
    q, t = divmod(code, 10)
    return (q - 4) * 10 + t if q >= 5 else code


def quadrant(code):
    return (code - 200) // 10 if code >= 200 else code // 10


def det3(m):
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def is_rotation(r):
    if abs(det3(r) - 1.0) > TOL:
        return False
    return all(abs(sum(r[i][k] * r[j][k] for k in range(3)) - (1.0 if i == j else 0.0)) <= TOL
               for i in range(3) for j in range(3))


def check_rigid(m4, name, errors):
    if not is_rotation([row[:3] for row in m4[:3]]) or any(abs(a - b) > TOL for a, b in zip(m4[3], (0, 0, 0, 1))):
        errors.append(("R10", f"{name} is not rigid (rotation must be orthonormal with determinant +1; scale is separate)"))


def matmul4(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def check_null_reasons(doc, errors):
    def walk(node, anchor, rel):
        if isinstance(node, dict):
            if "null_reasons" in node:
                for key in node["null_reasons"]:
                    cur, ok = node, True
                    for part in key.split("."):
                        if isinstance(cur, dict) and part in cur:
                            cur = cur[part]
                        else:
                            ok = False
                            break
                    if not ok:
                        errors.append(("R09", f"null_reasons names a missing field '{key}'"))
                    elif cur is not None:
                        errors.append(("R09", f"null_reasons names non-null field '{key}'"))
                anchor, rel = node, []
            for k, v in node.items():
                if k == "null_reasons":
                    continue
                if v is None:
                    if anchor is None or ".".join(rel + [k]) not in anchor.get("null_reasons", {}):
                        errors.append(("R09", f"null field '{'.'.join(rel + [k])}' has no reason"))
                else:
                    walk(v, anchor, rel + [k] if anchor is not None else rel)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    walk(item, None, [])
                elif item is None:
                    errors.append(("R09", "null inside an array"))

    walk(doc, None, [])


def check_dates(node, errors, path="$"):
    if isinstance(node, dict):
        for k, v in node.items():
            check_dates(v, errors, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            check_dates(v, errors, f"{path}[{i}]")
    elif isinstance(node, str) and not re.fullmatch(r"[0-9a-f]{64}", node):
        if has_date(node):
            errors.append(("R12", f"date or time in {path}"))


def flag_codes(doc, target="scan"):
    return {f["code"] for f in doc["quality"]["flags"] if f["target"] == target}


def semantic_scan(doc):
    e, w = [], []
    n_v, n_f = doc["mesh"]["n_vertices"], doc["mesh"]["n_faces"]
    for key in ("labels", "instances", "object_instances"):
        if len(doc[key]) != n_v:
            e.append(("R01", f"{key} has {len(doc[key])} entries, mesh has {n_v} vertices"))
    for key in ("face_labels", "face_instances", "face_object_instances"):
        if len(doc[key]) != n_f:
            e.append(("R01", f"{key} has {len(doc[key])} entries, mesh has {n_f} faces"))
    for key in ("probability", "uncertain"):
        st = doc["per_vertex"][key]
        if st and st["encoding"] == "inline" and len(st["data"]) != n_v:
            e.append(("R01", f"per_vertex.{key} has {len(st['data'])} entries, mesh has {n_v} vertices"))
    if e:
        return e, w
    jaw = doc["jaw"]
    m = re.match(r"^[A-Za-z0-9]+_(upper|lower)\d*$", doc["scan_id"])
    if m and m.group(1) != jaw:
        e.append(("R21", f"scan_id says {m.group(1)}, jaw says {jaw}"))
    teeth = {t["instance_id"]: t for t in doc["teeth"]}
    if len(teeth) != len(doc["teeth"]):
        e.append(("R15", "duplicate tooth instance_id"))
    objs = {o["object_id"]: o for o in doc["objects"]}
    if len(objs) != len(doc["objects"]):
        e.append(("R15", "duplicate object_id"))
    normal_codes = [t["code"] for t in doc["teeth"] if t["code"] < 200]
    dup = sorted({c for c in normal_codes if normal_codes.count(c) > 1})
    if dup:
        e.append(("R19", f"tooth code(s) {dup} used by more than one tooth"))
    for level, lab_key, inst_key, oinst_key in (("vertex", "labels", "instances", "object_instances"),
                                                ("face", "face_labels", "face_instances", "face_object_instances")):
        labs, inst, oinst = (np.asarray(doc[k], dtype=np.int64) for k in (lab_key, inst_key, oinst_key))
        used = set(np.unique(inst).tolist()) - {0}
        for k in sorted(used - set(teeth)):
            e.append(("R03", f"{inst_key} uses undeclared tooth {k}"))
        for t in doc["teeth"]:
            if level == "vertex" and t["instance_id"] not in used:
                e.append(("R03", f"tooth {t['instance_id']} ({t['code']}) has no vertices in instances"))
            bad = int(((inst == t["instance_id"]) & (labs != t["code"])).sum())
            if bad:
                e.append(("R03", f"{bad} {level}s of tooth {t['instance_id']} carry another code"))
        obj_bad = (oinst != 0) & ((labs != 99) | (inst != 0))
        tooth_out = (inst == 0) & (((labs >= 11) & (labs <= 85)) | ((labs >= 211) & (labs <= 248)))
        first = np.flatnonzero(obj_bad | tooth_out)
        if len(first):
            i = int(first[0])
            if obj_bad[i]:
                e.append(("R13", f"{level} {i}: object {level} must carry 99 and no tooth instance"))
            else:
                e.append(("R13", f"{level} {i}: tooth code {int(labs[i])} outside any tooth instance"))
        for oid in sorted(set(np.unique(oinst).tolist()) - {0} - set(objs)):
            e.append(("R13", f"{oinst_key} uses undeclared object {oid}"))
    for t in doc["teeth"]:
        iid, code = t["instance_id"], t["code"]
        for ref in t["covered_by_objects"]:
            if ref not in objs:
                e.append(("R03", f"tooth {iid} references missing object {ref}"))
        for c in t["contacts"]:
            if c["neighbour_instance_id"] not in teeth:
                e.append(("R03", f"tooth {iid} contact references a missing tooth"))
        q_site = site(code) // 10
        jaw_ok = q_site in ((1, 2) if jaw == "upper" else (3, 4))
        if not jaw_ok:
            e.append(("R04", f"tooth {code} is not in the {jaw} jaw"))
        want_mesial = "+x" if quadrant(code) % 2 == 1 else "-x"
        if t["mesial_direction"] != want_mesial:
            e.append(("R05", f"tooth {code}: mesial_direction must be {want_mesial}"))
        if jaw_ok:
            s = site(code)
            side = "+x" if s // 10 == SIDE[jaw]["+x"] else "-x"
            want_pos = s % 10 + (0 if side == "+x" else 8)
            if t["position"] != want_pos:
                (e if SIDE["verified"] else w).append(
                    ("W06", f"tooth {code}: position {t['position']} differs from {want_pos} under side table "
                            f"{SIDE['version']} (verified={SIDE['verified']})"))
        if code < 200:
            want_dent = "primary" if 51 <= code <= 85 else "permanent"
            if t["dentition"] != want_dent:
                e.append(("R07", f"tooth {code}: dentition must be {want_dent}"))
        is_super = 211 <= code <= 248
        if t["supernumerary"] != is_super:
            e.append(("R08", f"tooth {code}: supernumerary must be {is_super}"))
        if is_super and (t["fdi"] is not None or t["nearest_fdi"] != code - 200):
            e.append(("R08", f"tooth {code}: fdi must be null and nearest_fdi {code - 200}"))
        if not is_super and (t["fdi"] != code or t["nearest_fdi"] is not None):
            e.append(("R08", f"tooth {code}: fdi must be {code} and nearest_fdi null"))
        if t["frame"] is not None and not is_rotation(t["frame"]["axes"]):
            e.append(("R10", f"tooth {code}: frame axes are not a right-handed orthonormal basis"))
    for f in doc["quality"]["flags"]:
        tg = f["target"]
        if isinstance(tg, dict) and "tooth" in tg and tg["tooth"] not in teeth:
            e.append(("R03", f"flag {f['code']} targets missing tooth {tg['tooth']}"))
        if isinstance(tg, dict) and "object" in tg and tg["object"] not in objs:
            e.append(("R13", f"flag {f['code']} targets missing object {tg['object']}"))
    state = doc["edentulous"]["state"]
    if doc["scene"]["edentulous"] != state:
        e.append(("R14", "scene.edentulous and edentulous.state disagree"))
    if state == "complete" and doc["teeth"]:
        e.append(("R14", "complete edentulism with teeth"))
    if state != "complete" and not doc["teeth"] and "no_teeth_detected" not in flag_codes(doc):
        e.append(("R14", "no teeth on a non-edentulous arch without flag no_teeth_detected"))
    k = doc["edentulous"]["kennedy"]
    if k is not None and "IV" in (k["class"], k["override"]) and k["modifications"] not in (0, None):
        e.append(("R23", "Kennedy class IV cannot have modification spaces"))
    if doc["arch"] is not None and doc["arch"]["curve_of_spee"] is not None and jaw != "lower":
        e.append(("R16", "curve of Spee reported on an upper arch"))
    if ("deferred" in doc["tags"]) != (doc["meta"]["deferred_reason"] is not None):
        e.append(("R20", "tag deferred and meta.deferred_reason must go together"))
    ori = doc["frames"]["orientation"]
    if not ori["cues_agree"] and ori["candidate_poses"] < 2:
        e.append(("R22", "cues disagree but only one candidate pose was evaluated"))
    if ori["uncertain"] and "orientation_uncertain" not in flag_codes(doc):
        e.append(("R22", "orientation uncertain without flag orientation_uncertain"))
    mesh = doc["mesh"]
    if mesh["rescaled"] != (mesh["units_detected"] not in (None, "mm")):
        e.append(("R24", "mesh.rescaled does not match units_detected"))
    if mesh["rescaled"] and not {"rescaled_units", "units_declared"} & flag_codes(doc):
        e.append(("R24", "rescaled scan without flag rescaled_units or units_declared"))
    route = (doc.get("provenance") or {}).get("second_route")
    flagged = "second_route_disagrees" in flag_codes(doc)
    if route is None and flagged:
        e.append(("R25", "flag second_route_disagrees without provenance.second_route"))
    elif route is not None and flagged != (not route.get("agrees")):
        e.append(("R25", "provenance.second_route.agrees and flag second_route_disagrees do not match"))
    if doc["frames"]["side_table_version"] != SIDE["version"]:
        w.append(("W06", f"side_table_version {doc['frames']['side_table_version']!r} is not {SIDE['version']!r}"))
    to_c, from_c = doc["frames"]["to_canonical"], doc["frames"]["from_canonical"]
    check_rigid(to_c, "to_canonical", e)
    prod = matmul4(to_c, from_c)
    if any(abs(prod[i][j] - (1.0 if i == j else 0.0)) > TOL for i in range(4) for j in range(4)):
        e.append(("R10", "from_canonical is not the inverse of to_canonical"))
    return e, w


def semantic_occlusion(doc):
    e = []
    if doc["bite_transform"] is not None:
        check_rigid(doc["bite_transform"]["lower_to_upper"], "bite_transform", e)
    return e, []


def semantic_longitudinal(doc):
    e = []
    ref = doc["reference"]
    if doc["jaw"] == "lower" and ref["relative_to"] == "palatal":
        e.append(("R18", "lower arch cannot use the palatal reference"))
    if ref["relative_to"] == "palatal":
        if ref["residual_mad_mm"] is None or ref["threshold_mm"] is None:
            e.append(("R18", "palatal reference needs residual and threshold"))
        else:
            must = bool(ref["spans_expansion"]) or ref["residual_mad_mm"] > ref["threshold_mm"]
            if must and not ref["palatal_reference_low_confidence"]:
                e.append(("R18", "palatal_reference_low_confidence must be true"))
    if ref["relative_to"] == "stable_teeth" and not ref["stable_teeth"]:
        e.append(("R18", "stable_teeth must be listed"))
    return e, []


PER_ELEMENT_CODES = ("labels", "face_labels")
PER_ELEMENT_INTS = ("instances", "object_instances", "face_instances", "face_object_instances")
_SCHEMA_CACHE = {}


def _schema(kind):
    if kind not in _SCHEMA_CACHE:
        _SCHEMA_CACHE[kind] = json.loads((HERE / SCHEMAS[kind]).read_text(encoding="utf-8"))
    return _SCHEMA_CACHE[kind]


def _per_element(doc, schema):
    """The schema's item constraints of the per-vertex / per-face arrays, checked with numpy (jsonschema
    walks them one element at a time: seconds per scan). Returns (first error or None, a shallow copy of
    the document with those arrays cut to one element for the structural check)."""
    stub = dict(doc)
    codes = np.asarray(schema["$defs"]["label_code"]["enum"], dtype=np.int64)
    for key in PER_ELEMENT_CODES + PER_ELEMENT_INTS:
        arr = doc.get(key)
        if not isinstance(arr, list):
            continue                                   # the structural check reports it
        for i, x in enumerate(arr):
            t = type(x)
            if t is not int and not (t is float and x.is_integer()):
                return f"{key}/{i}: {x!r} is not an integer", stub
        a = np.asarray(arr, dtype=np.int64)
        bad = np.flatnonzero(~np.isin(a, codes) if key in PER_ELEMENT_CODES else a < 0)
        if len(bad):
            i = int(bad[0])
            return f"{key}/{i}: {int(a[i])} is not " + ("a label code" if key in PER_ELEMENT_CODES else ">= 0"), stub
        stub[key] = arr[:1]
    return None, stub


def validate(doc):
    """Return (errors, warnings), each a list of (rule, message); no errors means valid."""
    kind = doc.get("schema") if isinstance(doc, dict) else None
    if kind not in SCHEMAS:
        return [("SCHEMA", f"unknown schema {kind!r}")], []
    schema = _schema(kind)
    stub = doc
    if kind == "dental-seg/2.0":
        err, stub = _per_element(doc, schema)
        if err:
            return [("SCHEMA", err)], []
    errs = sorted(jsonschema.Draft202012Validator(schema).iter_errors(stub), key=lambda x: list(x.path))
    if errs:
        return [("SCHEMA", f"{'/'.join(map(str, errs[0].path)) or '$'}: {errs[0].message[:160]}")], []
    out = []
    check_null_reasons(stub, out)
    check_dates(stub, out)
    fn = {"dental-seg/2.0": semantic_scan, "dental-seg-occlusion/2.0": semantic_occlusion}.get(kind,
                                                                                           semantic_longitudinal)
    e, w = fn(doc)
    return out + e, w


def self_test(example_dir) -> bool:
    example_dir = pathlib.Path(example_dir)
    ok, n_valid, n_invalid = True, 0, 0
    for p in sorted((example_dir / "valid").glob("*.json")):
        errs, warns = validate(json.loads(p.read_text(encoding="utf-8")))
        n_valid += 1
        if errs or warns:
            ok = False
            print(f"FAIL valid {p.name}: {errs or warns}")
    for p in sorted((example_dir / "invalid").glob("*.json")):
        expected = p.stem.split("__")[1]
        errs, warns = validate(json.loads(p.read_text(encoding="utf-8")))
        n_invalid += 1
        # a warning rule is caught as a warning; W06 (position vs the side table) is an error once the table
        # is verified (CONV-02, G-26), so it is then caught among the errors
        as_warning = expected.startswith("W") and not (expected == "W06" and SIDE["verified"])
        found = warns if as_warning else errs
        got = sorted({r for r, _ in found})
        if got != [expected] or (as_warning and errs):
            ok = False
            print(f"FAIL invalid {p.name}: expected only {expected}, got errors {errs[:3]} warnings {warns[:3]}")
        else:
            print(f"ok   {p.name}: {found[0][1]}")
    print(f"{n_valid} valid examples passed, {n_invalid} invalid examples caught on their own rule"
          if ok else "SELF-TEST FAILED")
    return ok


if __name__ == "__main__":
    if sys.argv[1:2] == ["--self-test"]:
        sys.exit(0 if self_test(sys.argv[2] if len(sys.argv) > 2 else "tests/data/schema") else 1)
    bad = False
    for f in sys.argv[1:]:
        errs, warns = validate(json.loads(pathlib.Path(f).read_text(encoding="utf-8")))
        print(f, "OK" if not errs else errs, "warnings:" if warns else "", warns or "")
        bad |= bool(errs)
    sys.exit(1 if bad else 0)
