"""Decisions О2–О3 (0.10.0): with the prior of Ar from data the other side's values whenever the prior chose the side
(О2 в, until the clinic's journal has checked it); the journal itself (О2 а) — the shadow run of a marked case
without its mark, its record, the summary and the rule of 100 confident cases; the safeguard kept for a marked Ar
when asked (О3, one standard); the phantom's ramus continued up to the base.  All on the synthetic prior."""

import json
import math

import numpy as np
import pytest

from dentalceph import cli
from dentalceph import validation as V
from dentalceph.measure import PRIOR_NOT_VALIDATED_UK, measure_case
from dentalceph.prior_journal import binom_tail, operating_characteristics, read_records, summarize
from test_decisions_l import AR_MEASURES, _marked_doc, _s1_case, _single_ar_doc
from test_decisions_m import _cfg_prior


@pytest.fixture(scope="module")
def cfg_prior(tmp_path_factory):
    return _cfg_prior(tmp_path_factory)


@pytest.fixture(scope="module")
def cfg_prior_threshold(tmp_path_factory):
    return _cfg_prior(tmp_path_factory, other_side_with_prior="threshold")


@pytest.fixture(scope="module")
def cfg_prior_mark_lifts(tmp_path_factory):
    """М4 (as before 0.10.1): a usable Л6 mark lifts the safeguard — kept for the comparison after П1 (а)."""
    return _cfg_prior(tmp_path_factory, mark_lifts_safeguard=True)


# ---------------------------------------------------------------------------- О2 (в): the other side's values
def test_other_side_shown_whenever_the_prior_chose(cfg, cfg_prior, cfg_prior_threshold, typical):
    """S1 with the prior: the prior takes the posterior side with P(other) far below 2.5 % and the anterior is
    possible at the point estimates — as decided (О2 в) the other side's values go with it all the same, with the
    clinician's note and the flag ``ar_side_prior_not_validated``, but no «бік неоднозначний» (that stays Н5's);
    with ``other_side_with_prior: threshold`` (Н5 everywhere) — one value, as in 0.9.0; the uniform prior — as before."""
    doc, truth = _s1_case(cfg, typical)
    out = measure_case(doc, cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["side_source"] == "likelihood_prior" and ar["side_probability"]["other"] < 0.025
    assert ar["side_probability"]["other_possible_at_point_estimates"] is True
    assert "ar_side_prior_not_validated" in out["flags"] and "ar_side_ambiguous" not in out["flags"]
    shown = ar["other_side_shown"]
    assert shown["because"] == "prior_not_validated" and shown["prior_not_validated"] is True
    assert "side_ambiguous" not in ar
    assert all("value_if_other_side" in out["measurements"][m] for m in AR_MEASURES)
    assert set(ar["values_if_other_side"]) >= set(AR_MEASURES)
    msg = [m for m in out["messages_uk"] if PRIOR_NOT_VALIDATED_UK in m]
    assert len(msg) == 1 and msg[0].startswith("Бік Ar: ") and "О2" in msg[0] and "менше 0.01" in msg[0]
    # the values themselves are those of the side shown (the posterior, the truth) — the other side only alongside
    for m in AR_MEASURES:
        assert abs(out["measurements"][m]["value"] - truth[m]) < 1.0
    thr = measure_case(doc, cfg_prior_threshold, sigma_mm=0.5)
    a2 = thr["doubling"]["Ar"]
    assert "other_side_shown" not in a2 and "ar_side_prior_not_validated" not in thr["flags"]
    assert all("value_if_other_side" not in thr["measurements"][m] for m in AR_MEASURES)
    uni = measure_case(doc, cfg, sigma_mm=0.5)
    assert "ar_side_prior_not_validated" not in uni["flags"] and "other_side_shown" not in uni["doubling"]["Ar"]


def test_unsure_prior_keeps_the_rule_of_h5_and_adds_the_note(cfg_prior, typical):
    """Ar far from Ba (ψ 2°): the other side ≥ 2.5 % probable — «бік Ar неоднозначний» (Н5) as before, and the note
    of О2 (в) joins its message (one message, not two)."""
    out = measure_case(_single_ar_doc(cfg_prior, typical, 2.0), cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["side_probability"]["other"] >= 0.025
    assert {"ar_side_ambiguous", "ar_side_prior_not_validated"} <= set(out["flags"])
    assert ar["other_side_shown"]["because"] == "threshold" and ar["side_ambiguous"]["p_other"] == \
        pytest.approx(ar["other_side_shown"]["p_other"])
    msgs = [m for m in out["messages_uk"] if m.startswith("Бік Ar")]
    assert len(msgs) == 1 and "неоднозначний" in msgs[0] and PRIOR_NOT_VALIDATED_UK in msgs[0]


def test_geometry_or_mark_chose_the_side_as_before(cfg_prior, typical):
    """The side marked (Л6) — no other side's values and no note; the prior takes no part in the side at all."""
    out = measure_case(_marked_doc(cfg_prior, typical, "posterior"), cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["side_source"] == "marked"
    assert "other_side_shown" not in ar and "ar_side_prior_not_validated" not in out["flags"]


# ---------------------------------------------------------------------------- О2 (а): the journal
def test_rule_of_the_journal():
    """The clinician's numbers: of 100 confident cases ≥ 6 wrong — the prior does not fit; at a true 2.5 % that is a
    false alarm in 4 % of the series, 10 % is found with probability 94 %, 5 % with 38 %."""
    oc = operating_characteristics(100, 5)
    assert oc["0.025"] == pytest.approx(0.040, abs=0.001)
    assert oc["0.1"] == pytest.approx(0.942, abs=0.001) and oc["0.05"] == pytest.approx(0.384, abs=0.001)
    assert binom_tail(10, 0, 0.3) == 1.0 and binom_tail(3, 3, 0.5) == pytest.approx(0.125)

    def rec(agrees, confident=True, chose=True, shown=True):
        return {"agrees": agrees, "confident": confident, "prior_chose": chose, "shown_without_mark": shown}

    s = summarize([rec(True)] * 40 + [rec(False)] * 2, 100, 5)
    assert s["rule"]["verdict"] == "collecting" and s["rule"]["evaluated"] == 42 and s["confident_wrong"] == 2
    # six wrong already among the first confident ones — failed at once, more cases cannot undo it
    s = summarize([rec(False)] * 6 + [rec(True)] * 20, 100, 5)
    assert s["rule"]["verdict"] == "failed" and s["rule"]["wrong"] == 6
    s = summarize([rec(True)] * 95 + [rec(False)] * 5 + [rec(False)] * 30, 100, 5)
    assert s["rule"]["verdict"] == "passed" and s["rule"]["wrong"] == 5 and s["confident"] == 130
    # not confident (P(other) ≥ 2.5 %, the geometry chose, hidden without the mark) — outside the rule
    s = summarize([rec(False, confident=False)] * 10 + [rec(False, confident=False, chose=False)] * 3
                  + [rec(None, confident=False, shown=False)] * 4, 100, 5)
    assert s["rule"]["evaluated"] == 0 and s["prior_chose"] == 10 and s["prior_chose_wrong"] == 10
    assert s["records"] == 17 and s["shown_without_mark"] == 13


def test_journal_record_of_a_marked_case(cfg, cfg_prior, typical):
    """A marked case (ψ 4°) with the prior from data: the same case measured without the mark — the prior's side, its
    probability (the Monte-Carlo's, as the rule of Н5 takes it), shown under the configuration as it is; agrees /
    confident by their definitions.  Without the prior from data or without a mark — no record."""
    for contour in ("posterior", "anterior"):
        doc = _marked_doc(cfg_prior, typical, contour)
        out = measure_case(doc, cfg_prior, sigma_mm=0.5)
        ar = out["doubling"]["Ar"]
        pc = ar["prior_check"]
        assert "ar_prior_check_recorded" in out["flags"]
        assert pc["known_side"] == {"source": "marked", "visible_contour": ar["visible_contour"]}
        wm = pc["without_mark"]
        assert wm["status"] == "shown" and pc["shown_without_mark"] is True
        assert wm["p_source"] == "monte_carlo" and 0.0 <= wm["p_other"] <= 1.0
        # the shadow is what the module gives the same case without the mark
        d2 = json.loads(json.dumps(doc))
        d2["landmarks"]["Ar"].pop("contour_continues_into")
        plain = measure_case(d2, cfg_prior, sigma_mm=0.5)["doubling"]["Ar"]
        assert wm["visible_contour"] == plain["visible_contour"]
        assert pc["agrees"] == (plain["visible_contour"] == ar["visible_contour"])
        assert pc["prior_chose"] == (plain["side_source"] == "likelihood_prior"
                                     and plain["side_probability"]["other_possible_at_point_estimates"])
        assert pc["confident"] == (pc["prior_chose"] and wm["p_other"] < pc["threshold"])
        assert pc["threshold"] == pytest.approx(0.025)
    assert "prior_check" not in measure_case(_marked_doc(cfg, typical, "posterior"), cfg, sigma_mm=0.5)["doubling"]["Ar"]
    plain = measure_case(_single_ar_doc(cfg_prior, typical, 4.0, extra=["RP"]), cfg_prior, sigma_mm=0.5)
    assert "prior_check" not in plain["doubling"]["Ar"] and "ar_prior_check_recorded" not in plain["flags"]


def test_journal_at_a_significant_rotation(cfg_prior, typical):
    """ψ 6°: without the mark the safeguard would hide Ar — the record says so (not shown, so not confident), yet
    keeps the prior's choice (the shadow run lifts the safeguard for itself only).  П1 (а): with the mark it is hidden
    too — recorded all the same (``with_mark: hidden_by_safeguard``)."""
    out = measure_case(_marked_doc(cfg_prior, typical, "posterior", psi=6.0), cfg_prior, sigma_mm=0.5)
    pc = out["doubling"]["Ar"]["prior_check"]
    assert pc["without_mark"]["status"] == "hidden_by_safeguard" and pc["with_mark"] == "hidden_by_safeguard"
    assert pc["shown_without_mark"] is False and pc["confident"] is False
    assert pc["without_mark"]["visible_contour"] in ("posterior", "anterior") and pc["agrees"] is not None


def test_prior_journal_command(tmp_path, cfg_prior, typical, capsys):
    """``dentalceph prior-journal`` reads the case outputs (a directory or files) and reports the rule."""
    for i, contour in enumerate(("posterior", "anterior")):
        doc = _marked_doc(cfg_prior, typical, contour)
        doc["case_id"] = f"CASE{i:04d}"
        out = measure_case(doc, cfg_prior, sigma_mm=0.5)
        (tmp_path / f"CASE{i:04d}_ceph.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "other.json").write_text("{}", encoding="utf-8")       # not a case output: ignored
    recs = read_records([tmp_path])
    assert [r["case_id"] for r in recs] == ["CASE0000", "CASE0001"]
    js = tmp_path / "sum.json"
    rc = cli.main(["--config", str(cfg_prior.root), "prior-journal", str(tmp_path), "--json", str(js)])
    assert rc == 0
    txt = capsys.readouterr().out
    assert "Записів журналу" in txt and "Ще збирається" in txt and "94 %" in txt
    res = json.loads(js.read_text(encoding="utf-8"))
    assert res["records"] == 2 and res["rule"]["verdict"] == "collecting"
    assert res["uncertain_marks"]["records"] == 0 and res["hidden_with_mark"] == 0
    assert "якої у виводі не враховано" not in txt                   # nothing to say — no line


def test_journal_counts_uncertain_marks_and_hidden_marked_apart():
    """П2 (б): the records of marks the output did not use (their side by the sign) are counted apart — among the
    confident and among the wrong of the rule (a wrong one may be the mark's own error); П1 (а): the marked Ar the
    safeguard hid; the coverage table shows both."""
    def rec(agrees, src="marked", confident=True, with_mark="shown"):
        return {"agrees": agrees, "confident": confident, "prior_chose": True, "shown_without_mark": confident,
                "known_side": {"source": src}, "with_mark": with_mark}

    recs = [rec(True)] * 50 + [rec(False, "marked_sign")] * 3 + [rec(True, "marked_sign")] * 7 + [rec(False)] * 2 \
        + [rec(True, confident=False, with_mark="hidden_by_safeguard")] * 4
    s = summarize(recs, 100, 5)
    assert s["uncertain_marks"] == {"records": 10, "confident": 10, "confident_wrong": 3}
    assert s["hidden_with_mark"] == 4 and s["records"] == 66
    assert s["rule"]["wrong"] == 5 and s["rule"]["wrong_uncertain_marks"] == 3 and s["rule"]["verdict"] == "collecting"
    lines = V._journal_lines({"58": {"prior_journal": s}})
    row = next(l_ for l_ in lines if l_.startswith("| 58 |"))
    assert row.startswith("| 58 | 66 (10; 4) |") and "| 10 (3) |" in row and "П2 б" in lines[0]


def test_prior_journal_command_reports_uncertain_and_hidden_marks(tmp_path, cfg_prior, typical, capsys):
    """ψ 1° (the mark's side uncertain — not used, recorded by the sign, П2 б), ψ 6° (the marked Ar hidden by the
    safeguard, П1 а) and ψ 4° (an ordinary marked case): three records, the two kinds counted and said."""
    for i, psi in enumerate((1.0, 6.0, 4.0)):
        doc = _marked_doc(cfg_prior, typical, "posterior", psi=psi)
        doc["case_id"] = f"CASE{i:04d}"
        out = measure_case(doc, cfg_prior, sigma_mm=0.5, samples=300)
        (tmp_path / f"CASE{i:04d}_ceph.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    js = tmp_path / "sum.json"
    assert cli.main(["--config", str(cfg_prior.root), "prior-journal", str(tmp_path), "--json", str(js)]) == 0
    txt = capsys.readouterr().out
    res = json.loads(js.read_text(encoding="utf-8"))
    assert res["records"] == 3 and res["uncertain_marks"]["records"] == 1 and res["hidden_with_mark"] == 1
    assert "якої у виводі не враховано" in txt and "приховано запобіжником (П1 а): 1" in txt


# ---------------------------------------------------------------------------- О3: one standard for the marked
def test_safeguard_kept_for_a_marked_ar_when_asked(cfg_prior, cfg_prior_mark_lifts, typical):
    """ψ 6°, the side marked: М4 (``mark_lifts_safeguard: true``, the comparison) — shown; as decided (П1 а, 06.11:
    ``false``) — hidden like the unmarked, with the flag, the mark reported and a message why (the mark settles the
    side, not the length of the shift).  The journal (О2 а) records it all the same — its side is known from the mark
    (named as it would be had Ar been shown); without the mark the safeguard hides it too, so it is not «confident»."""
    doc = _marked_doc(cfg_prior, typical, "posterior", psi=6.0)
    shown = measure_case(doc, cfg_prior_mark_lifts, sigma_mm=0.5)
    assert "ar_safeguard_lifted_by_mark" in shown["flags"] and shown["measurements"]["S_Ar_Go"]["value"] is not None
    hid = measure_case(doc, cfg_prior, sigma_mm=0.5)
    ar = hid["doubling"]["Ar"]
    assert ar["status"] == "not_determined" and ar["reason"] == "ar_single_contour_significant_rotation"
    assert "ar_safeguard_kept_despite_mark" in hid["flags"] and ar["side_marked"]["contour"] == "posterior"
    assert hid["measurements"]["S_Ar_Go"]["status"] == "hidden_not_determined"
    assert any("П1" in m and "позначка фіксує лише бік" in m for m in hid["messages_uk"])
    sm_ = ar["side_marked"]
    assert sm_["visible_contour"] == shown["doubling"]["Ar"]["visible_contour"] == "posterior"
    assert sm_["side"] in ("+", "-") and sm_["p_other"] < 0.025
    pc_ = ar["prior_check"]
    assert "ar_prior_check_recorded" in hid["flags"] and pc_["with_mark"] == "hidden_by_safeguard"
    assert pc_["known_side"] == {"source": "marked", "visible_contour": "posterior"}
    assert pc_["without_mark"]["status"] == "hidden_by_safeguard" and pc_["confident"] is False
    assert pc_["shown_without_mark"] is False
    assert shown["doubling"]["Ar"]["prior_check"]["with_mark"] == "shown"
    # the prior's choice without the mark is the same record either way (the shadow run does not depend on the switch)
    pc_s = shown["doubling"]["Ar"]["prior_check"]
    assert {k_: pc_s[k_] for k_ in ("agrees", "prior_chose", "confident")} == \
        {k_: pc_[k_] for k_ in ("agrees", "prior_chose", "confident")}
    # below 5° nothing changes
    low = measure_case(_marked_doc(cfg_prior, typical, "posterior", psi=4.0), cfg_prior, sigma_mm=0.5)
    assert low["doubling"]["Ar"]["side_source"] == "marked"
    assert "ar_safeguard_kept_despite_mark" not in low["flags"]


# ---------------------------------------------------------------------------- the phantom: the ramus up to the base
def test_ramus_short_of_the_base_and_one_behind_ba_are_told_apart():
    """A ramus whose drawn top stops below the base (both ends on one side of it) is «short»; one passing behind the
    end of the base (the ends on its two sides) keeps no crossing — the far side."""
    base = np.stack([np.linspace(-30.0, 10.0, 81), np.zeros(81)], axis=-1)       # y = 0, from x −30 to 10 (Ba)
    short = np.stack([np.zeros(20), np.linspace(-30.0, -2.0, 20)], axis=-1)       # up to y −2: below the base
    assert V.first_crossing(short, base) is None
    assert V._below_base(short[0], base) == V._below_base(short[-1], base)
    behind = np.stack([np.full(20, 14.0), np.linspace(-30.0, 8.0, 20)], axis=-1)  # x 14 > the end of the base
    assert V.first_crossing(behind, base) is None
    assert V._below_base(behind[0], base) != V._below_base(behind[-1], base)


def test_phantom_ramus_reaches_the_base(cfg):
    """In the phantoms of the |ψ| 5–8° group no side is left without Ar because its drawn ramus stops short of the
    base (огляд О, M4: such a phantom has its curvature and bend drawn again): every side without a crossing passes
    behind Ba, and the crossings lie on the drawn ramus within the reach of the other phantoms' crossings (≤ 20 mm from
    that side's projected Ar; the regular ones reach 16 mm where the base is steep).  The last resort — Ar put on the base nearest its projected Ar — is rare (93: a steep base, the near side's
    projected Ar 18 mm below it; 1 of the 1500 phantoms of the coverage group)."""
    redrawn, snapped = 0, []
    for i in range(400):
        ph = V.phantom(cfg, np.random.default_rng(i), psi_min_deg=5.0, ar_single=True)
        ai = ph.ar_image
        redrawn += ai["redrawn"] > 0
        snapped += [i] * len(ai.get("ar_snapped") or [])
        for k, cr in enumerate(ai["crossings"]):
            if cr is None:
                ram = ai["ramus"][k]
                assert V._below_base(ram[0], ai["base"]) != V._below_base(ram[-1], ai["base"]), (i, k)
            elif k not in (ai.get("ar_snapped") or []):
                assert float(np.linalg.norm(cr - ai["proj_ar"][k])) <= 20.0, (i, k)
    assert redrawn >= 3 and snapped == [93]                # 64, 301, 326 redrawn; 93 — the last resort


def test_config_checks_the_new_keys(cfg):
    """check-config: other_side_with_prior always / threshold, mark_lifts_safeguard a boolean, prior_check whole
    numbers with 0 ≤ max_wrong < confident_cases."""
    import copy

    from dentalceph.config import check_config

    assert check_config(cfg) == []
    for key, bad in (("other_side_with_prior", "sometimes"), ("mark_lifts_safeguard", "yes"),
                     ("mark_side_rule", "maybe"),
                     ("prior_check", {"confident_cases": 100, "max_wrong": 100}),
                     ("prior_check", {"confident_cases": 100.0, "max_wrong": 5}),
                     ("prior_check", {"confident_cases": 100})):
        c2 = copy.copy(cfg)
        c2.geometry = {**cfg.geometry, "ar_shift": {**cfg.geometry["ar_shift"], key: bad}}
        assert any(key in m for m in check_config(c2)), (key, bad)


# ---------------------------------------------------------------------------- огляд О: the side of the marked contour
def test_review_o_mark_side_llr_is_the_likelihood_of_the_separation():
    """log P(side +1) − log P(side −1) for sep = 2·offset ~ N(±2·half, Σ): 8·offsetᵀΣ⁻¹half — positive along the
    predicted doubling, zero across it with an isotropic spread, scaled by the spread; row-wise for the draws."""
    from dentalceph import bilateral as B

    S = np.diag([2.0, 0.5])
    off, half = np.array([0.6, 0.2]), np.array([1.5, -0.4])
    assert B.mark_side_llr(off, half, S) == pytest.approx(8.0 * off @ np.linalg.solve(S, half))
    # the likelihood ratio itself: two normal densities of the separation
    sep, D2 = 2.0 * off, 2.0 * half
    def ll(mu):
        r = sep - mu
        return -0.5 * r @ np.linalg.solve(S, r)
    assert B.mark_side_llr(off, half, S) == pytest.approx(ll(D2) - ll(-D2))
    assert B.mark_side_llr(np.array([0.0, 1.0]), np.array([1.0, 0.0]), np.eye(2)) == pytest.approx(0.0)
    assert B.mark_side_llr(off, half, 4.0 * S) == pytest.approx(B.mark_side_llr(off, half, S) / 4.0)
    rows = B.mark_side_llr(np.tile(off, (3, 1)), np.stack([half, -half, 2 * half]), S)
    assert rows.shape == (3,) and rows[1] == pytest.approx(-rows[0]) and rows[2] == pytest.approx(2 * rows[0])


def test_review_o_marked_side_drawn_with_its_probability():
    """Монте-Карло: with the spread of the separation known (the contours and the asymmetry — the geometry is drawn
    there explicitly, огляд О2 N5) the marked side is drawn in each draw with its probability (here 0.9 by
    construction), not taken as certain, and flipped with the label's probability; without it — the sign, as before."""
    from dentalceph import bilateral as B

    n = 40000
    om = np.tile([0.1, 0.0], (n, 1))                        # half = h·ω = (1, 0) mm with r = 0, kd = 1
    sf = {"h": (10.0, 0.0), "mid": np.zeros(2), "offset": np.array([math.log(9.0) / 8.0, 0.0]), "cov_draw": np.eye(2)}
    s = B.Mixture._marked_side(sf, np.random.default_rng(3), n, 1.0, np.full(n, 1440.0), np.zeros(2), np.ones(n), om)
    assert float(np.mean(s > 0)) == pytest.approx(0.9, abs=0.01)
    # огляд О2 (N1): the label names the other placed point with probability 0.2 — 0.9·0.8 + 0.1·0.2 = 0.74
    s_l = B.Mixture._marked_side({**sf, "p_label": 0.2}, np.random.default_rng(3), n, 1.0, np.full(n, 1440.0),
                                 np.zeros(2), np.ones(n), om)
    assert float(np.mean(s_l > 0)) == pytest.approx(0.74, abs=0.01)
    sf.pop("cov_draw")
    s0 = B.Mixture._marked_side(sf, np.random.default_rng(3), n, 1.0, np.full(n, 1440.0), np.zeros(2), np.ones(n), om)
    assert bool(np.all(s0 > 0))


def test_review_o_mark_whose_side_the_doubling_cannot_tell_is_not_used(cfg_prior, typical):
    """The side of the marked contour of RP is found from its offset along the predicted doubling there; at a small
    rotation the natural asymmetry can outweigh that doubling (phantoms of the whole population, variant 58: P(other)
    ≥ 2.5 % in 10 % of the marked, all at |ψ| < 2.5°, and there 3 of the 5 disagreements of the journal's confident
    records with the mark — counted as the PRIOR's errors).
    ψ 1° on the module's own model: RP's doubling 1.7 mm, the asymmetry SD along it ≈ 1.8 mm — the mark is not used
    (flag, one message, Ar as without the mark: the prior chooses, О2 в); П2 (б, 06.11): the journal records it all
    the same, its side by the sign of the offset (``known_side.source: marked_sign``); ψ 2° (3.4 mm)
    — the mark used: its P(other) (the label × the mapping as the Monte-Carlo's rotation, g and h see it, огляд О2)
    below 2.5 %, the sides' probabilities 1 − p / p; and since the Monte-Carlo's own draws put the midpoint on the
    other side of the found contour in ≈ 6 % (at this small rotation), the other candidate's values go with it — the
    rule of Н5 for a marked Ar too (огляд О2, N2); at ψ 3° — 1.2 %, one value."""
    out = measure_case(_marked_doc(cfg_prior, typical, "posterior", psi=1.0), cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert "contour_continues_into_side_uncertain" in out["flags"]
    assert "contour_continues_into_not_applicable" not in out["flags"]           # not the rule of the FH distance
    assert ar.get("side_source") != "marked" and "side_marked" not in ar and "ar_side_marked" not in out["flags"]
    assert ar["side_source"] == "likelihood_prior" and "ar_side_prior_not_validated" in out["flags"]
    nu_ = ar["side_marked_not_used"]
    assert nu_["reason"] == "side_uncertain" and nu_["contour"] == "posterior" and nu_["p_other"] >= 0.025
    assert nu_["visible_contour_by_sign"] == "posterior" and nu_["side_by_sign"] in ("+", "-")
    by_sign = next(nm_ for nm_, e_ in ar["sides"].items() if e_["side"] == nu_["side_by_sign"])
    assert by_sign == "visible_posterior"
    pc_ = ar["prior_check"]
    assert "ar_prior_check_recorded" in out["flags"] and pc_["with_mark"] == "shown"
    assert pc_["known_side"]["source"] == "marked_sign" and pc_["known_side"]["visible_contour"] == "posterior"
    assert pc_["known_side"]["mark_side_uncertain"] is True and pc_["known_side"]["mark_p_other"] == nu_["p_other"]
    # the case itself is shown as without the mark — the shadow run (without it) chooses the same side
    assert pc_["without_mark"]["visible_contour"] == ar["visible_contour"] and pc_["shown_without_mark"] is True
    msgs = [m for m in out["messages_uk"] if "за подвоєнням не визначити" in m]
    assert len(msgs) == 1 and "оброблено як без позначки" in msgs[0] and "асиметрію" in msgs[0]
    ok = measure_case(_marked_doc(cfg_prior, typical, "posterior", psi=2.0), cfg_prior, sigma_mm=0.5)
    a2 = ok["doubling"]["Ar"]
    p_o = a2["side_marked"]["p_other"]
    assert a2["side_source"] == "marked" and 0.0 < p_o < 0.025
    assert "contour_continues_into_side_uncertain" not in ok["flags"] and "ar_prior_check_recorded" in ok["flags"]
    sel = next(v for v in a2["sides"].values() if v.get("marked"))
    assert sel["probability"] == pytest.approx(1.0 - p_o)
    assert a2["side_marked"]["p_mapping_point_estimates"] < a2["side_marked"]["p_mapping"]     # the spread counts
    assert "ar_side_ambiguous" in ok["flags"] and a2["other_side_shown"]["because"] == "threshold"
    assert a2["side_probability"]["source"] == "monte_carlo" and a2["side_probability"]["other"] >= 0.025
    assert all("value_if_other_side" in ok["measurements"][m] for m in AR_MEASURES)
    msg = [m for m in ok["messages_uk"] if m.startswith("Бік Ar неоднозначний")]
    assert len(msg) == 1 and "за позначкою Л6" in msg[0]
    three = measure_case(_marked_doc(cfg_prior, typical, "posterior", psi=3.0), cfg_prior, sigma_mm=0.5)
    assert three["doubling"]["Ar"]["side_source"] == "marked" and "ar_side_ambiguous" not in three["flags"]
    # the rule is my addition — in the assumptions whenever it took part (confirm_by_clinician)
    for o_ in (out, ok):
        asm = {a_["parameter"]: a_ for a_ in o_["assumptions"]}
        assert asm["ar_shift.mark_side_rule"]["status"] == "confirm_by_clinician"
        assert asm["ar_shift.mark_side_rule"]["value"] == "probability"
    plain = measure_case(_single_ar_doc(cfg_prior, typical, 4.0), cfg_prior, sigma_mm=0.5)
    assert "ar_shift.mark_side_rule" not in {a_["parameter"] for a_ in plain["assumptions"]}   # no mark — not listed


def test_review_o_old_sign_rule_for_comparison(tmp_path_factory, typical):
    """``mark_side_rule: sign`` — as before 0.10.0: the sign of the offset along the predicted doubling, no probability,
    the mark used at ψ 1° too (for the comparison only)."""
    cfg_s = _cfg_prior(tmp_path_factory, mark_side_rule="sign")
    out = measure_case(_marked_doc(cfg_s, typical, "posterior", psi=1.0), cfg_s, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    assert ar["side_source"] == "marked" and "p_other" not in ar["side_marked"]
    assert "contour_continues_into_side_uncertain" not in out["flags"]
    assert "ar_prior_check_recorded" not in out["flags"]          # the side not judged — no journal record


def test_review_o_display_stats_split_by_who_chose_the_side(cfg_prior):
    """The coverage stats of О2 (в) count the one-value displays apart by who chose the side (the model or the mark),
    the marks by why one was not used (the side of RP not known — огляд О), and the doc renders them."""
    res = V.coverage(cfg_prior, n=12, seed=0, samples=300, mark_side=True, ar_prior_gen={})
    sd = res["side_display"]
    assert set(sd) == {"one_value", "one_value_model", "one_value_marked", "two_values"}
    assert sd["one_value"]["n"] == sd["one_value_model"]["n"] + sd["one_value_marked"]["n"]
    assert sd["one_value"]["wrong"] == sd["one_value_model"]["wrong"] + sd["one_value_marked"]["wrong"]
    assert "side_uncertain" in res["marks"]
    lines = V._display_lines({"58": res})
    assert any(l_.startswith("| одне значення — позначка Л6 |") for l_ in lines)
    assert any(l_.startswith("| одне значення — бік визначила модель |") for l_ in lines)


# ---------------------------------------------------------------------------- огляд О: the independent review
@pytest.mark.parametrize("samples", [1000, 100])
def test_review_o_s1_o2_message_does_not_claim_the_interval_covers_the_other_side(cfg, cfg_prior, typical, samples):
    """S1: the prior chose the side with P(other) < 2.5 % — below the threshold the other side lies outside the 95 %
    interval as a rule, so the message must not say the interval spans both sides: with the Monte-Carlo it says the
    interval is the shown side's and the other side's values may lie outside it; without it (samples 100) — no
    interval at all, nothing about one."""
    doc, _ = _s1_case(cfg, typical)
    out = measure_case(doc, cfg_prior, sigma_mm=0.5, samples=samples)
    msg = [m for m in out["messages_uk"] if m.startswith("Бік Ar: ") and PRIOR_NOT_VALIDATED_UK in m]
    assert len(msg) == 1 and "охоплює обидва боки" not in msg[0]
    has_ci = any((out["measurements"][m]["uncertainty"] or {}).get("ci95") is not None for m in AR_MEASURES)
    assert has_ci == (samples == 1000)
    assert ("за показаним боком" in msg[0]) == has_ci and (("інтервал" in msg[0]) == has_ci)
    if has_ci:                     # and indeed: outside the interval here
        outside = [not (out["measurements"][m]["uncertainty"]["ci95"][0] <= out["measurements"][m]["value_if_other_side"]
                        <= out["measurements"][m]["uncertainty"]["ci95"][1]) for m in AR_MEASURES]
        assert all(outside)


def test_review_o_s1_h5_message_names_the_interval_only_with_one(cfg_prior, typical):
    """Н5 (P(other) ≥ 2.5 %): «the interval spans both sides» with the Monte-Carlo, not without it."""
    doc = _single_ar_doc(cfg_prior, typical, 2.0)
    for samples, has in ((1000, True), (100, False)):
        out = measure_case(doc, cfg_prior, sigma_mm=0.5, samples=samples)
        msgs = [m for m in out["messages_uk"] if m.startswith("Бік Ar неоднозначний")]
        assert len(msgs) == 1 and ("охоплює обидва боки" in msgs[0]) == has, samples


def test_review_o_m1_estimated_psi_group_is_where_the_safeguard_acts(tmp_path_factory):
    """M1: variant 64, phantom 20 — an ambiguous rotation (ψ 1.5°, range up to 5.6°) where the safeguard acts (here
    lifted by the prior): it belongs to the group «estimated ψ significant»; the group follows level_psi exactly."""
    c = _cfg_prior(tmp_path_factory, safeguard_with_prior="lift")
    kw = {"ar_single": True, "ar_prior_gen": {}}
    ph = V.phantom(c, np.random.default_rng(20), sigma_mm=0.5, case_id="COV00000020", **kw)
    out = measure_case(ph.doc, c, sigma_mm=0.5, samples=1000)
    assert out["rotation"]["level_psi"] == "significant" and "ar_safeguard_lifted_by_prior" in out["flags"]
    assert abs(out["rotation"]["psi_deg"]) < 5.0 <= out["rotation"]["psi_range_deg"][1]
    r = V.run_one((c, 20, 0.5, 1000, kw))
    assert "psi_est_ge_5" in r["groups"]
    for i in range(6):
        ri = V.run_one((c, i, 0.5, 300, kw))
        ph_i = V.phantom(c, np.random.default_rng(i), sigma_mm=0.5, case_id=f"COV{i:08d}", **kw)
        lev = measure_case(ph_i.doc, c, sigma_mm=0.5, samples=None)["rotation"]["level_psi"]
        assert ("psi_est_ge_5" in ri["groups"]) == (lev == "significant"), i


def test_review_o_m2_mark_never_hides_an_ar_the_unmarked_case_would_show(tmp_path_factory, typical):
    """M2: ``safeguard_with_prior: lift`` with ``mark_lifts_safeguard: false``, ψ 6°: the prior lifts the safeguard
    without the mark — so the marked Ar is shown too (one standard), with its own flag and message, and recorded in
    the journal; with ``keep`` the marked one stays hidden, as decided (О3)."""
    import copy as _copy

    c = _cfg_prior(tmp_path_factory, safeguard_with_prior="lift", mark_lifts_safeguard=False)
    doc = _marked_doc(c, typical, "posterior", psi=6.0)
    plain = _copy.deepcopy(doc)
    plain["landmarks"]["Ar"].pop("contour_continues_into")
    unmarked = measure_case(plain, c, sigma_mm=0.5)
    marked = measure_case(doc, c, sigma_mm=0.5)
    assert unmarked["measurements"]["S_Ar_Go"]["value"] is not None
    assert marked["measurements"]["S_Ar_Go"]["value"] is not None
    assert "ar_safeguard_lifted_as_unmarked" in marked["flags"] and "ar_safeguard_kept_despite_mark" not in marked["flags"]
    assert any("один стандарт" in m for m in marked["messages_uk"])
    assert marked["doubling"]["Ar"]["side_source"] == "marked" and "prior_check" in marked["doubling"]["Ar"]
    assert "ar_shift.safeguard_with_prior" in {a_["parameter"] for a_ in marked["assumptions"]}
    keep = _cfg_prior(tmp_path_factory)                           # П1 (а): the default
    hid = measure_case(doc, keep, sigma_mm=0.5)
    assert "ar_safeguard_kept_despite_mark" in hid["flags"] and hid["measurements"]["S_Ar_Go"]["value"] is None


def _rec_file(d, name, case_id, agrees, no, sha="aaa", confident=True):
    rec = {"record_no": no, "first_record_no": no,
           "prior": {"file": "priors/x.yaml", "file_sha256": sha, "synthetic": False},
           "known_side": {"source": "marked", "visible_contour": "posterior"}, "without_mark": {}, "agrees": agrees,
           "prior_chose": True, "shown_without_mark": True, "confident": confident, "threshold": 0.025}
    (d / name).write_text(json.dumps({"case_id": case_id, "doubling": {"Ar": {"prior_check": rec}}}), encoding="utf-8")


def test_review_o_m3_journal_counts_a_case_once_the_latest(tmp_path):
    """M3: a case twice (a copy «…_ceph (1).json», the directory and the file both given, measured again) — one record,
    the latest; a path that does not exist — an error, not «0 records»."""
    _rec_file(tmp_path, "CASE0001_ceph.json", "CASE0001", False, 1)
    _rec_file(tmp_path, "CASE0001_ceph (1).json", "CASE0001", True, 2)
    recs = read_records([tmp_path, tmp_path / "CASE0001_ceph.json"])
    assert len(recs) == 1 and recs[0]["agrees"] is True and recs[0]["file"].endswith("(1).json")
    with pytest.raises(FileNotFoundError):
        read_records([tmp_path / "nowhere"])


def test_review_o_m3_first_100_are_by_time_not_by_id(tmp_path):
    """M3: «the first 100 confident» in the order the records were made (Р17: by their numbers, not times) — a case
    measured later whose pseudonymous ID sorts first does not push one of the first 100 out and turn the verdict
    retroactively."""
    for i in range(100):
        _rec_file(tmp_path, f"B{i:03d}_ceph.json", f"B{i:03d}", not (i < 5), i + 1)
    assert summarize(read_records([tmp_path]), 100, 5)["rule"]["verdict"] == "passed"
    _rec_file(tmp_path, "A000_ceph.json", "A000", False, 101)                            # measured after the 100
    recs = read_records([tmp_path])
    assert recs[-1]["case_id"] == "A000" and summarize(recs, 100, 5)["rule"]["verdict"] == "passed"


def test_review_o_m3_record_says_which_prior_and_the_journal_sums_one(tmp_path, cfg_prior, typical, capsys):
    """M3: a record names the prior that made it (file, its sha256, synthetic) and the config hash; prior-journal
    sums up the records of the configs' own prior and says how many of another it left out; m2: the hint for (б)
    uses the configured threshold; a missing path — exit 2."""
    out = measure_case(_marked_doc(cfg_prior, typical, "posterior"), cfg_prior, sigma_mm=0.5)
    rec = out["doubling"]["Ar"]["prior_check"]
    assert rec["prior"]["synthetic"] is True and rec["prior"]["file"] == "priors/ar_synthetic.yaml"
    assert rec["prior"]["file_sha256"] and rec["config_hash"] == cfg_prior.hash
    # Р17: no time in the record — its number comes when the output is written to a folder
    assert rec["record_no"] is None and rec["first_record_no"] is None and "recorded_at" not in rec
    (tmp_path / "X_ceph.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    _rec_file(tmp_path, "Y_ceph.json", "Y", False, 3, sha="other")
    js = tmp_path / "sum.json"
    assert cli.main(["--config", str(cfg_prior.root), "prior-journal", str(tmp_path), "--json", str(js)]) == 0
    txt = capsys.readouterr().out
    res = json.loads(js.read_text(encoding="utf-8"))
    assert res["records"] == 1 and res["other_priors"] == {"other": 1}
    assert "СИНТЕТИЧНЕ" in txt and "іншого апріорного не враховано" in txt
    assert cli.main(["--config", str(cfg_prior.root), "prior-journal", str(tmp_path / "nowhere")]) == 2


def test_review_o_m1_no_record_where_the_prior_could_not_take_part(cfg_prior, typical):
    """m1: without N the prior cannot be placed — the journal has nothing of the prior to record."""
    doc = _marked_doc(cfg_prior, typical, "posterior", psi=4.0)
    doc["landmarks"].pop("N")
    out = measure_case(doc, cfg_prior, sigma_mm=0.5)
    assert out["doubling"]["Ar"].get("side_source") == "marked"
    assert "prior_check" not in out["doubling"]["Ar"] and "ar_prior_check_recorded" not in out["flags"]


@pytest.mark.parametrize("seed", [64, 326])
def test_review_o_m4_phantom_side_without_crossing_passes_behind_ba(cfg, seed):
    """M4: the phantoms the review found — a ramus drawn short of a curved base whose straight continuation misses
    it: the side is not a «far side» any more (its Ar on the base nearest its projected Ar), only one passing behind
    Ba keeps no crossing."""
    ph = V.phantom(cfg, np.random.default_rng(seed), psi_min_deg=5.0, ar_single=True)
    ai = ph.ar_image
    for k, cr in enumerate(ai["crossings"]):
        if cr is None:
            ram = ai["ramus"][k]
            assert V._below_base(ram[0], ai["base"]) != V._below_base(ram[-1], ai["base"]) or \
                k in ai.get("beyond_ba_by_projection", []), (seed, k)


# ---------------------------------------------------------------------------- огляд О2: the re-check
def test_review_o2_n1_the_label_may_name_the_other_placed_point(cfg_prior, typical):
    """N1: «posterior / anterior» names one of the two placed points of RP by their order along FH; with the contours
    0.6 mm apart along FH and σ 0.5 mm per point the order is the reverse of the contours' with probability
    Φ(−0.6 / 0.71) ≈ 0.20 — counted in P(other): the mark is not used (the 0.5 mm rule alone would have let it)."""
    from dentalceph.geometry import primitives as P
    from dentalceph.phantoms import bilateral_pairs, tracing_to_input

    pairs = bilateral_pairs(typical, cfg_prior.geometry, 6.0, 1.0, codes=["Po", "Or", "Co", "RP"])
    a, b = (np.asarray(q, float) for q in pairs["RP"])
    mid = (a + b) / 2.0
    fwd = P.rotate(np.array([1.0, 0.0]), float(P.incl(typical["Po"], typical["Or"])))
    up = P.rotate(fwd, 90.0)
    pairs["RP"] = [mid - 0.3 * fwd - 1.5 * up, mid + 0.3 * fwd + 1.5 * up]
    single = {c: "single" for c, d in cfg_prior.landmarks.items() if d.get("bilateral") and c in typical
              and c not in pairs}
    doc = tracing_to_input(typical, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                           source_to_midsagittal_mm=1440.0)
    doc["landmarks"]["Ar"]["contour_continues_into"] = {"point": "RP", "contour": "posterior"}
    out = measure_case(doc, cfg_prior, sigma_mm=0.5)
    assert "contour_continues_into_not_applicable" not in out["flags"]
    assert "contour_continues_into_side_uncertain" in out["flags"]
    msg = [m for m in out["messages_uk"] if m.startswith("Позначку") and "уздовж FH лише за" in m]
    assert len(msg) == 1 and "0.20" in msg[0]


def test_review_o2_n1_small_rotation_phantom_85(cfg_prior):
    """N1 on the phantom the re-check found: the noisy RP points 0.54 mm apart along FH the other way round from the
    contours (0.45 mm) — the label lands on the other contour; now not used, or with P(other) ≥ 2.5 %."""
    ph = V.phantom(cfg_prior, np.random.default_rng(85), sigma_mm=0.5, case_id="S0085", mark_side=True,
                   ar_prior_gen={}, rot_max_deg=2.5)
    out = measure_case(ph.doc, cfg_prior, sigma_mm=0.5, samples=100)
    ar = out["doubling"]["Ar"]
    assert ar.get("side_source") != "marked" and "contour_continues_into_side_uncertain" in out["flags"]


def test_review_o2_n2_a_mark_used_only_where_the_draws_agree(cfg_prior, typical):
    """N2: ψ 1.6° — at the point estimates the mapping looked sure (P 1.9 %), but with the rotation, g and h drawn
    as in the Monte-Carlo the other side is ≈ 10 % — the mark is not used."""
    out = measure_case(_marked_doc(cfg_prior, typical, "posterior", psi=1.6), cfg_prior, sigma_mm=0.5, samples=500)
    assert "contour_continues_into_side_uncertain" in out["flags"]
    assert out["doubling"]["Ar"].get("side_source") != "marked"


def test_review_o2_n3_a_case_measured_again_keeps_its_place(tmp_path):
    """N3: 101 confident cases, 6 wrong among the first 100 — failed; one of the wrong ones is measured again (still
    wrong) and written over its old output: it keeps its place (the first number), the verdict stays failed.  Р17:
    write_case numbers the records — 1 + the largest number among the outputs of the folder — whatever the record
    said."""
    from dentalceph.measure import write_case

    def out_(cid, agrees):
        rec = {"record_no": None, "first_record_no": None,
               "prior": {"file": "priors/x.yaml", "file_sha256": "aaa"},
               "known_side": {"source": "marked", "visible_contour": "posterior"}, "without_mark": {},
               "agrees": agrees, "prior_chose": True, "shown_without_mark": True, "confident": True,
               "threshold": 0.025}
        return {"case_id": cid, "doubling": {"Ar": {"prior_check": rec}}}
    for i in range(101):
        p = write_case(out_(f"C{(100 - i):03d}", 100 - i >= 6), tmp_path)        # IDs in the reverse order
        rec = json.loads(p.read_text(encoding="utf-8"))["doubling"]["Ar"]["prior_check"]
        assert rec["record_no"] == rec["first_record_no"] == i + 1
    (tmp_path / "ceph" / "notes.json").write_text("{not json", encoding="utf-8")       # skipped, not an error
    assert summarize(read_records([tmp_path / "ceph"]), 100, 5)["rule"]["verdict"] == "passed"   # C100 … C001
    p = write_case(out_("C001", False), tmp_path)
    rec = json.loads(p.read_text(encoding="utf-8"))["doubling"]["Ar"]["prior_check"]
    assert rec["first_record_no"] == 100 and rec["record_no"] == 102
    recs = read_records([tmp_path / "ceph"])
    assert [r_["case_id"] for r_ in recs[:2]] == ["C100", "C099"] and recs[99]["case_id"] == "C001"
    assert len(recs) == 101 and recs[99]["record_no"] == 102


# ---------------------------------------------------------------------------- огляд О3: the third check
def _hidden_but_marked(out, side):
    """П1 (а): the safeguard hid the marked Ar, the mark itself sure — its side kept in the entry and the journal."""
    ar = out["doubling"]["Ar"]
    assert "ar_safeguard_kept_despite_mark" in out["flags"] and "contour_continues_into_side_uncertain" not in out["flags"]
    assert ar["side_marked"]["p_other"] < 0.025 and ar["side_marked"]["visible_contour"] == side
    return ar


def test_review_o3_t1_mark_used_where_the_rotation_solutions_differ_in_sign(cfg_prior, cfg_prior_mark_lifts):
    """T1: variant-58 phantom 3003 (|ψ| 3.7°, ψ range up to 6.3°): the joint fit's two solutions predict RP's
    doubling with opposite signs, so in a third of the draws «+» / «−» name the same contour the other way round —
    counted before as «the other side» (P 0.31, the mark dropped and the safeguard then hid Ar). Aligned to each
    draw's labels the mapping is sure: the mark is used — with М4 Ar shown by it; as decided (П1 а) the safeguard
    acts (the estimated ψ significant) and the mark's side goes to the journal."""
    ph = V.phantom(cfg_prior, np.random.default_rng(3003), sigma_mm=0.5, case_id="RM003", mark_side=True,
                   ar_prior_gen={})
    out = measure_case(ph.doc, cfg_prior_mark_lifts, sigma_mm=0.5, samples=100)
    ar = out["doubling"]["Ar"]
    assert ar.get("side_source") == "marked" and ar["side_marked"]["p_mapping"] < 0.01
    dec = measure_case(ph.doc, cfg_prior, sigma_mm=0.5, samples=100)
    a2 = _hidden_but_marked(dec, ar["visible_contour"])
    assert a2["side_marked"]["p_mapping"] < 0.01 and a2["prior_check"]["with_mark"] == "hidden_by_safeguard"


@pytest.mark.parametrize("psi", [5.0, 7.0])
def test_review_o3_t1_mark_used_with_a_single_tied_pair(cfg_prior, cfg_prior_mark_lifts, typical, psi):
    """T1: RP the only pair (ω tied to it — each draw takes the pair's side ±1 with equal weight), ψ 5° / 7°: before,
    the labels flipped in half the draws (P(other) ≈ 0.5 at every ψ, the mark never used); now the mark is used (М4 —
    Ar shown by it; П1 а — hidden by the safeguard, the mark's side kept)."""
    from dentalceph.phantoms import bilateral_pairs, tracing_to_input

    pairs = bilateral_pairs(typical, cfg_prior.geometry, psi, 1.0, codes=["RP"])
    single = {c: "single" for c, d in cfg_prior.landmarks.items() if d.get("bilateral") and c in typical
              and c not in pairs}
    doc = tracing_to_input(typical, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                           source_to_midsagittal_mm=1440.0)
    doc["landmarks"]["Ar"]["contour_continues_into"] = {"point": "RP", "contour": "posterior"}
    out = measure_case(doc, cfg_prior_mark_lifts, sigma_mm=0.5, samples=100)
    assert out["rotation"]["mc_rotation"] == "single_pair_tied"
    ar = out["doubling"]["Ar"]
    assert ar.get("side_source") == "marked" and ar["side_marked"]["p_other"] < 0.025
    _hidden_but_marked(measure_case(doc, cfg_prior, sigma_mm=0.5, samples=100), ar["visible_contour"])


def test_review_o3_t2_marked_message_names_the_share_of_draws(cfg_prior, typical):
    """T2: a marked Ar at ψ 2° whose draws put the midpoint on the other side of the found contour in ≈ 6 %: the
    message says that — the share of the draws, the second candidate — not «if the anterior contour is visible»."""
    out = measure_case(_marked_doc(cfg_prior, typical, "posterior", psi=2.0), cfg_prior, sigma_mm=0.5)
    msg = [m for m in out["messages_uk"] if m.startswith("Бік Ar неоднозначний")]
    assert len(msg) == 1 and "за позначкою Л6" in msg[0] and "по інший бік знайденого контуру" in msg[0]
    assert "якщо видимий контур" not in msg[0] and "другий кандидат" in msg[0]


def _r17_out(cid, sha="aaa", agrees=True):
    rec = {"record_no": None, "first_record_no": None, "prior": {"file": "priors/x.yaml", "file_sha256": sha},
           "known_side": {"source": "marked", "visible_contour": "posterior"}, "without_mark": {}, "agrees": agrees,
           "prior_chose": True, "shown_without_mark": True, "confident": True, "threshold": 0.025}
    return {"case_id": cid, "doubling": {"Ar": {"prior_check": rec}}}


def test_r17_record_numbers_stay_unique_and_the_first_place_holds(tmp_path):
    """Р17: номер — 1 + найбільший номер серед виходів теки (не серед перших місць: інакше номер повторився б після
    випадку, виміряного знову); випадок, виміряний двічі знову, тримає перше місце; чужий JSON у теці (зламаний чи
    іншої будови) номерам не заважає."""
    from dentalceph.measure import write_case

    def nums(p):
        r_ = json.loads(p.read_text(encoding="utf-8"))["doubling"]["Ar"]["prior_check"]
        return r_["record_no"], r_["first_record_no"]

    assert nums(write_case(_r17_out("A"), tmp_path)) == (1, 1)
    assert nums(write_case(_r17_out("B"), tmp_path)) == (2, 2)
    assert nums(write_case(_r17_out("A"), tmp_path)) == (3, 1)
    assert nums(write_case(_r17_out("A"), tmp_path)) == (4, 1)                 # the first place holds
    assert nums(write_case(_r17_out("C"), tmp_path)) == (5, 5)                 # no number twice
    (tmp_path / "ceph" / "other.json").write_text(json.dumps({"doubling": [1, 2]}), encoding="utf-8")
    (tmp_path / "ceph" / "broken.json").write_text("{", encoding="utf-8")
    assert nums(write_case(_r17_out("D"), tmp_path)) == (6, 6)
    plain = write_case({"case_id": "E", "doubling": {}}, tmp_path)            # no record: nothing numbered
    assert "prior_check" not in json.dumps(json.loads(plain.read_text(encoding="utf-8")))


def test_r17_read_records_by_numbers_one_folder(tmp_path, capsys):
    """Р17: дубль випадку — зміст найпізнішого (більший номер), місце — найменший перший номер того самого апріорного
    (іншого — ні, О3 T3); записи без номера — після пронумерованих; пронумеровані записи з двох тек спільного порядку
    не мають — помилка (і в prior-journal — код 2); запис з датою й часом (вихід до 0.11.0.dev14) — попередження."""
    from dentalceph.prior_journal import JournalError

    d = tmp_path / "ceph"
    d.mkdir()

    def put(name, cid, no, first, sha="aaa", agrees=True, **extra):
        o = _r17_out(cid, sha, agrees)
        o["doubling"]["Ar"]["prior_check"].update(record_no=no, first_record_no=first, **extra)
        (d / name).write_text(json.dumps(o), encoding="utf-8")

    put("X_ceph.json", "X", 5, 2)
    put("X_ceph (1).json", "X", 7, 6, agrees=False)
    put("Y_ceph.json", "Y", 3, 3)
    put("Z_ceph.json", "Z", None, None)
    put("W_ceph.json", "W", 4, 1, sha="bbb")
    put("W_ceph (1).json", "W", 8, 8)
    recs = read_records([d])
    assert [r_["case_id"] for r_ in recs] == ["X", "Y", "W", "Z"]
    assert recs[0]["agrees"] is False and recs[0]["first_record_no"] == 2 and recs[0]["record_no"] == 7
    assert recs[2]["first_record_no"] == 8 and recs[3]["record_no"] is None
    d2 = tmp_path / "other" / "ceph"
    d2.mkdir(parents=True)
    (d2 / "V_ceph.json").write_text((d / "Y_ceph.json").read_text(encoding="utf-8").replace('"Y"', '"V"'),
                                    encoding="utf-8")
    with pytest.raises(JournalError, match="однієї теки"):
        read_records([d, d2])
    capsys.readouterr()
    assert cli.main(["prior-journal", str(d), str(d2)]) == 2
    assert "однієї теки" in capsys.readouterr().out
    put("T_ceph.json", "T", None, None, recorded_at="2091-01-01T10:00:00+00:00")
    assert cli.main(["prior-journal", str(d)]) == 0
    assert "з датою й часом" in capsys.readouterr().out


def test_review_o3_t3_first_time_is_not_carried_over_to_another_prior(tmp_path, cfg_prior, typical):
    """T3: a case first recorded under prior A, measured again under prior B (widened, б): B's journal starts anew —
    the record takes B's own time, not A's place."""
    import copy as _copy

    from dentalceph.measure import write_case

    out = measure_case(_marked_doc(cfg_prior, typical, "posterior", psi=4.0), cfg_prior, sigma_mm=0.5, samples=100)
    for sha in ("A", "B"):
        o = _copy.deepcopy(out)
        r = o["doubling"]["Ar"]["prior_check"]
        r.update(prior={**r["prior"], "file_sha256": sha})
        write_case(o, tmp_path)
    rec = read_records([tmp_path / "ceph"])[0]
    assert rec["prior"]["file_sha256"] == "B" and rec["first_record_no"] == 2 and rec["record_no"] == 2
    # the same prior — the first place kept (N3)
    o = _copy.deepcopy(out)
    o["doubling"]["Ar"]["prior_check"].update(prior={**out["doubling"]["Ar"]["prior_check"]["prior"],
                                                     "file_sha256": "B"})
    write_case(o, tmp_path)
    rec = read_records([tmp_path / "ceph"])[0]
    assert rec["first_record_no"] == 2 and rec["record_no"] == 3


# ---------------------------------------------------------------------------- огляд П: the review of П1 / П2
def _label_uncertain_doc(cfg, typical, dfwd_mm=1.0, dv_mm=3.0, psi=6.0):
    """RP's two contours ``dfwd_mm`` apart along FH (``dv_mm`` across it): which of the two placed points is «posterior»
    is uncertain (огляд О2, N1) — the contour of Ar marked as running into the posterior one, at a rotation ψ."""
    from dentalceph.phantoms import bilateral_pairs, tracing_to_input

    pairs = bilateral_pairs(typical, cfg.geometry, psi, 1.0, codes=["Po", "Or", "Co", "RP"])
    single = {c: "single" for c, d_ in cfg.landmarks.items() if d_.get("bilateral") and c in typical and c not in pairs}
    doc = tracing_to_input(typical, pairs=pairs, contours=single, projection_g=[1.0, 1.0],
                           source_to_midsagittal_mm=1440.0)
    lm = doc["landmarks"]
    a, b = (np.asarray(x, float) for x in lm["RP"]["pair_px"])
    mid = (a + b) / 2.0
    po = np.mean([np.asarray(x, float) for x in lm["Po"]["pair_px"]], axis=0)
    orb = np.mean([np.asarray(x, float) for x in lm["Or"]["pair_px"]], axis=0)
    fwd = (orb - po) / np.linalg.norm(orb - po)
    perp = np.array([-fwd[1], fwd[0]])
    half = (0.5 * dfwd_mm * fwd + 0.5 * dv_mm * perp) * 10.0            # tracing_to_input: 0.1 mm per pixel
    lm["RP"]["pair_px"] = [list(mid - half), list(mid + half)]
    lm["Ar"]["contour_continues_into"] = {"point": "RP", "contour": "posterior"}
    return doc


def test_review_p_m1_hidden_marked_ar_has_one_message(cfg_prior, typical):
    """M1: a marked Ar the safeguard hides (П1 а) gets its own message only — not also the generic one saying that the
    side cannot be told, while the mark told it; the machine-readable reason stays the safeguard's."""
    out = measure_case(_marked_doc(cfg_prior, typical, "posterior", psi=6.0), cfg_prior, sigma_mm=0.5)
    assert "ar_not_determined:single_contour_significant_rotation" in out["flags"]
    assert not any(m.startswith("Ar з одним контуром не визначено") for m in out["messages_uk"])
    assert sum("хоча бік позначено" in m for m in out["messages_uk"]) == 1
    plain = measure_case(_single_ar_doc(cfg_prior, typical, 6.0, extra=["RP"]), cfg_prior, sigma_mm=0.5)
    assert any(m.startswith("Ar з одним контуром не визначено") for m in plain["messages_uk"])


def test_review_p_m1_uncertain_mark_at_a_significant_rotation(cfg_prior, cfg_prior_mark_lifts, typical):
    """m1: the side of the marked contour uncertain (the label: RP's contours 1 mm apart along FH) at ψ 8° (estimated
    ≈ 6°, significant): Ar hidden as any unmarked one (no П1 flag, the generic message) with either setting of the
    switch; the journal records it (``marked_sign``, ``hidden_by_safeguard``), but the count «hidden by П1» leaves it
    out."""
    for c_ in (cfg_prior, cfg_prior_mark_lifts):
        out = measure_case(_label_uncertain_doc(c_, typical, psi=8.0), c_, sigma_mm=0.5, samples=300)
        ar = out["doubling"]["Ar"]
        assert out["rotation"]["level_psi"] == "significant" and "contour_continues_into_side_uncertain" in out["flags"]
        assert ar["status"] == "not_determined" and "ar_safeguard_kept_despite_mark" not in out["flags"]
        assert any(m.startswith("Ar з одним контуром не визначено") for m in out["messages_uk"])
        pc = ar["prior_check"]
        assert pc["known_side"]["source"] == "marked_sign" and pc["with_mark"] == "hidden_by_safeguard"
        assert pc["known_side"]["visible_contour"] == ar["side_marked_not_used"]["visible_contour_by_sign"]
        s = summarize([pc], 100, 5)
        assert s["hidden_with_mark"] == 0 and s["uncertain_marks"]["records"] == 1


def test_review_p_m2_side_by_sign_is_the_sign_of_the_offset(cfg_prior, tmp_path_factory):
    """m2: the side of an unused mark is the sign of its offset along the predicted doubling — the rule ``sign`` as
    before 0.10.0 — not the sign of the likelihood ratio (which weighs the offset by the anisotropic spread): variant-58
    phantoms where the two signs differ (found by the review) name the contour as ``mark_side_rule: sign`` does."""
    cfg_s = _cfg_prior(tmp_path_factory, mark_side_rule="sign")
    for seed in (5000514, 5001153):
        ph = V.phantom(cfg_prior, np.random.default_rng(seed), sigma_mm=0.5, case_id=f"COV{seed % 10 ** 8:08d}",
                       mark_side=True, ar_prior_gen={})
        nu_ = measure_case(ph.doc, cfg_prior, sigma_mm=0.5, samples=100)["doubling"]["Ar"]["side_marked_not_used"]
        by_sign = measure_case(ph.doc, cfg_s, sigma_mm=0.5, samples=100)["doubling"]["Ar"]
        assert by_sign["side_source"] == "marked"
        assert nu_["visible_contour_by_sign"] == by_sign["visible_contour"], seed


def test_review_p_m3_unused_mark_record_is_the_case_itself(cfg_prior, typical):
    """m3: ψ 1°, the mark not used: the record's values are the case's own (the Monte-Carlo the clinician saw), not a
    shadow run's with another seed — P(other), its source, the side, shown."""
    out = measure_case(_marked_doc(cfg_prior, typical, "posterior", psi=1.0), cfg_prior, sigma_mm=0.5)
    ar = out["doubling"]["Ar"]
    wm = ar["prior_check"]["without_mark"]
    assert wm["p_other"] == ar["side_probability"]["other"] and wm["p_source"] == ar["side_probability"]["source"]
    assert wm["visible_contour"] == ar["visible_contour"] and wm["status"] == "shown"
    assert ar["prior_check"]["shown_without_mark"] is True


def test_review_p_m4_no_record_when_ba_is_uncertain(cfg_prior, typical):
    """m4: Ba uncertain — no limit, so the prior takes no part (and no ``ar_prior_unavailable`` either): no record, as
    the docs say (in 0.10.0 a record with nothing in it was written)."""
    doc = _marked_doc(cfg_prior, typical, "posterior", psi=4.0)
    doc["landmarks"]["Ba"]["status"] = "uncertain"
    out = measure_case(doc, cfg_prior, sigma_mm=0.5)
    assert "prior_check" not in out["doubling"]["Ar"] and "ar_prior_check_recorded" not in out["flags"]
