"""Round 2 of stage 6, N5(a, c): the floor's label names where it comes from; the record without numbers keeps the
pending reason of canal removed.  usage: patch_n5.py <package dir>"""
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


patch("src/dentalct/params.py", [(
    '''            text = (f"'{n}' = {value} mm is {where} the resolution floor (resolution_limit_mm.floor_mm = {floor} mm): "
                    "no value under the limit is measured, so this class can never be given (decision Л-4)")''',
    '''            text = (f"'{n}' = {value} mm is {where} the resolution floor (resolution_limit_mm: the larger of floor_mm "
                    f"and device_phantom_mm, {floor} mm): no value under the limit is measured, so this class can never "
                    "be given (decision Л-4)")''')])
patch("src/dentalct/predict.py", [(
    '''    """The record of ``segment`` and post-processing under rule 3.6: every field that names a tooth goes (the
    classes found, the per-tooth details of post-processing); the canal split stays."""
    out = {k: v for k, v in info.items() if k not in ("present", "postprocess", "teeth", "pulp", "volumes_mm3")}
    if "postprocess" in info:
        out["postprocess"] = {"canal": (info["postprocess"] or {}).get("canal"),
                              "per_tooth_details": "withheld under rule 3.6 (they name teeth)"}
    return out''',
    '''    """The record of ``segment`` and post-processing under rule 3.6: every field that names a tooth goes (the
    classes found, the per-tooth details of post-processing); the canal split stays, and so does the reason a pending
    cut-off gives for canal it removed - it names no tooth (recheck of stage 6, N5)."""
    out = {k: v for k, v in info.items() if k not in ("present", "postprocess", "teeth", "pulp", "volumes_mm3")}
    if "postprocess" in info:
        pp = info["postprocess"] or {}
        out["postprocess"] = {"canal": pp.get("canal"), "per_tooth_details": "withheld under rule 3.6 (they name teeth)"}
        pending = (pp.get("components") or {}).get("params_pending")
        if pending:
            out["postprocess"]["components"] = {"params_pending": list(pending)}
    return out''')])
patch("tests/test_postprocess.py", [(
    '''def test_unnumbered_teeth_are_split_and_numbered(phantom):''',
    '''def test_the_record_without_numbers_keeps_the_pending_reason_of_canal_removed():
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


def test_unnumbered_teeth_are_split_and_numbered(phantom):''')])
print("ok")
