"""Audit experiment E1: non-finite angles of non-Python-float types through pb_assess / assemble_joint."""
import math, json, numpy as np
from tmjmri.rules import load_rules
from tmjmri.rules import criteria
from tmjmri import assemble as A
rules = load_rules()
P = rules.param("primary_reference_method")
for label, v in [("float nan", float("nan")), ("np.float64 nan", np.float64("nan")), ("np.float32 nan", np.float32("nan")),
                 ("float inf", float("inf")), ("float -inf", float("-inf")), ("np.float32 +16", np.float32(16.0)),
                 ("str '20'", "20"), ("bool True", True)]:
    try:
        r = criteria.pb_assess({P: v}, rules)
        print(f"{label:16s} -> criterion={r.criterion} borderline={r.borderline} reasons={r.reasons}")
    except Exception as e:
        print(f"{label:16s} -> EXC {type(e).__name__}: {e}")
print("--- through assemble_joint (three thirds, IZ between, np.float32 NaN angle on every slice)")
def joint(v):
    lm = [A.SeriesLandmarks("se_a", [50, 0, 10], [50, 0, 0], [50, -10, 8])]
    sl = [A.ClosedSlice(role=r, pb_angles={P: v}, iz="between", series_ref="se_a", slice_index=i, lateral_order=i)
          for i, r in enumerate(("lateral", "central", "medial"))]
    return A.JointInput(side="L", laterality_method="tag", closed_slices=sl, series_landmarks=lm, closed_pixel_spacing_mm=0.5)
for label, v in [("np.float32 nan", np.float32("nan")), ("float nan", float("nan")), ("5.0", 5.0)]:
    try:
        out = A.assemble_joint(joint(v), rules)
        dc = out["disc_closed"]
        print(f"{label:16s} -> disc_closed.category={dc.get('category')} summary={dc.get('summary')} status={dc.get('status')} "
              f"reasons={dc.get('reasons')} needs_review={dc.get('needs_review')}")
        try:
            json.dumps(out)
            print("                    json.dumps: OK")
        except Exception as e:
            print("                    json.dumps:", type(e).__name__, str(e)[:80])
    except Exception as e:
        print(f"{label:16s} -> EXC {type(e).__name__}: {str(e)[:200]}")
