def test_implant_limits_wait_for_the_margin(analysis, analysis_approved):
    """BT (M07): which structure limits the implant length, and the margin used, depend on the pending margin -
    not given while it is pending; given once it is approved."""
    checked = 0
    for s in analysis["structures"]["implant_sites"]:
        if "available_length_mm" in (s.get("verdicts") or {}):
            checked += 1
            assert s["available_length_mm"] is None and s["limited_by"] is None and s["safety_margin_mm"] is None, \
                s["fdi"]
    assert checked
    s46 = {s["fdi"]: s for s in analysis_approved["structures"]["implant_sites"]}[46]
    assert s46["limited_by"] in ("canal", "end of bone") and s46["available_length_mm"] is not None
