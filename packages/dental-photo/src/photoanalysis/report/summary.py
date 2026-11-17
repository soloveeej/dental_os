"""Template summary and per-parameter display texts (spec 3.2 step 10; schema `Summary`).

Wording rule (brief): no diagnoses - "оцінка", "ймовірно"; every sentence names the images it was computed
from, and every parameter's display text adds the method (what it was computed from). A value the doctor typed
in the review is said to be typed, without an interval (audit P0-01).

The texts are a function of the numbers: `rebuild_parameter_texts` writes them again from a stored result (after
a review), and `check_texts` - run by `contracts.validate_result` whenever the configuration is at hand - refuses
a result whose sentence says another number or another side than its parameter.
"""
from __future__ import annotations

import re
from typing import Any

from ..core.config import Config
from ..core.types import ImageState, ParameterResult

TEMPLATE_VERSION = "1.1.0"
DEVIATION_KEYS = {"smile.midline.upper_to_facial_offset": "face", "smile.midline.lower_to_facial_offset": "face",
                  "occlusion.midline.lower_to_upper_offset": "upper", "face.chin_deviation": "chin"}
MINUS = "\u2212"
CANT_KEYS = {"smile.occlusal_cant.interpupillary", "smile.commissure_cant"}
SUMMARY_DECIMALS = {"mm": 1, "deg": 1, "ratio": 2}


def _fmt(x: float, unit: str) -> str:
    s = f"{x:.{SUMMARY_DECIMALS.get(unit, 2)}f}"
    return MINUS + s[1:] if s.startswith("-") else s


def _ci(lo: float, hi: float, unit: str) -> str:
    """' (0.7–2.1)', or ' (−1.6…0.4)' when a bound is negative (a dash next to a minus reads badly)."""
    sep = "\u2013" if lo >= 0 and hi >= 0 else "\u2026"
    return f" ({_fmt(lo, unit)}{sep}{_fmt(hi, unit)})"


def _tidy(text: str) -> str:
    text = re.sub(r"\s+([,.;)])", r"\1", text)
    text = re.sub(r"\(\s+", "(", text)
    text = text.replace(" °", "°")
    return re.sub(r"\s{2,}", " ", text).strip()


def _unit_text(cfg: Config, p: ParameterResult, lang: str) -> str:
    if p.unit == "mm":
        return cfg.text("summary.unit_mm", lang)
    if p.unit == "deg":
        return cfg.text("summary.unit_deg", lang)
    if p.unit == "ratio":
        basis = cfg.param(p.key).get("ratio_basis")
        try:
            return cfg.text(f"basis.{basis}", lang) if basis else ""
        except Exception:  # bases written as formulas ("tr-g : g-sn") need no unit text
            return ""
    return ""


def _name(cfg: Config, p: ParameterResult, lang: str) -> str:
    if p.key == "occlusion.midline.lower_to_upper_offset":
        name = cfg.text("summary.name_lower_to_upper", lang)
    else:
        name = cfg.text(f"param.{p.key}", lang)
    return cfg.text("summary.tooth", lang, name=name, fdi=p.fdi) if p.fdi is not None else name


def _norm_note(cfg: Config, p: ParameterResult, lang: str) -> str:
    if not p.norm_range:
        return ""
    if not p.norm_range.get("verified"):
        return cfg.text("summary.norm_not_verified", lang)
    key = {"within_norm": "summary.flag_within", "above_norm": "summary.flag_above",
           "below_norm": "summary.flag_below", "outside_norm": "summary.flag_outside"}.get(p.flag)
    return cfg.text(key, lang) if key else ""


def _typed_sentence(cfg: Config, p: ParameterResult, lang: str, name: str, images: str) -> str:
    """A value the doctor typed: the number as typed, its direction, no interval, and who gave it."""
    if p.unit == "category":
        return _tidy(cfg.text("summary.typed_category", lang, name=name, value=cfg.text(f"category.{p.value}", lang),
                              images=images))
    unit = _unit_text(cfg, p, lang)
    if p.value != 0 and p.key in DEVIATION_KEYS:
        direction = cfg.text("dir.toward_patient_right" if p.value > 0 else "dir.toward_patient_left", lang)
        if DEVIATION_KEYS[p.key] == "chin":
            return _tidy(cfg.text("summary.typed_chin", lang, value=_fmt(abs(p.value), p.unit), unit=unit,
                                  direction=direction, images=images))
        ref = cfg.text(f"summary.deviation_reference_{DEVIATION_KEYS[p.key]}", lang)
        return _tidy(cfg.text("summary.typed_deviation", lang, name=name, value=_fmt(abs(p.value), p.unit), unit=unit,
                              direction=direction, reference=ref, images=images))
    if p.value != 0 and p.key in CANT_KEYS:
        side = cfg.text("summary.side_right" if p.value > 0 else "summary.side_left", lang)
        return _tidy(cfg.text("summary.typed_cant", lang, name=name, value=_fmt(abs(p.value), p.unit), unit=unit,
                              side=side, norm_note=_norm_note(cfg, p, lang), images=images))
    return _tidy(cfg.text("summary.typed_value", lang, name=name, value=_fmt(p.value, p.unit), unit=unit,
                          norm_note=_norm_note(cfg, p, lang), images=images))


def parameter_sentence(cfg: Config, p: ParameterResult, lang: str = "uk") -> str:
    images = ", ".join(p.source_image_ids) or "—"
    name = _name(cfg, p, lang)
    if p.status == "determined" and p.value_source == "doctor_typed":
        return _typed_sentence(cfg, p, lang, name, images)
    if p.status != "determined":
        reason = cfg.text(cfg.code(p.undetermined_reason or "LOW_CONFIDENCE")["message_key"], lang)
        return _tidy(cfg.text("summary.undetermined", lang, name=name, reason=reason, images=images))
    if p.unit == "category":
        return _tidy(cfg.text("summary.category", lang, name=name, value=cfg.text(f"category.{p.value}", lang), images=images))
    ci = _ci(*p.value_ci95, p.unit) if p.value_ci95 else ""
    unit = _unit_text(cfg, p, lang)
    signed = p.key in DEVIATION_KEYS or p.key in CANT_KEYS
    crosses_zero = bool(p.value_ci95) and p.value_ci95[0] <= 0 <= p.value_ci95[1]
    if signed and crosses_zero:  # the direction is not established: report the signed estimate
        return _tidy(cfg.text("summary.within_error", lang, name=name, value=_fmt(p.value, p.unit), unit=unit, ci=ci,
                              images=images))
    if signed:
        lo, hi = p.value_ci95 if p.value_ci95 else (p.value, p.value)
        if p.value < 0:  # the interval of the magnitude, in increasing order
            lo, hi = -hi, -lo
        ci = _ci(lo, hi, p.unit) if p.value_ci95 else ""
    if p.key in DEVIATION_KEYS:
        direction = cfg.text("dir.toward_patient_right" if p.value >= 0 else "dir.toward_patient_left", lang)
        if DEVIATION_KEYS[p.key] == "chin":
            return _tidy(cfg.text("summary.chin", lang, value=_fmt(abs(p.value), p.unit), unit=unit, ci=ci,
                                  direction=direction, images=images))
        ref = cfg.text(f"summary.deviation_reference_{DEVIATION_KEYS[p.key]}", lang)
        return _tidy(cfg.text("summary.deviation", lang, name=name, value=_fmt(abs(p.value), p.unit), unit=unit, ci=ci,
                              direction=direction, reference=ref, images=images))
    if p.key in CANT_KEYS:
        side = cfg.text("summary.side_right" if p.value >= 0 else "summary.side_left", lang)
        return _tidy(cfg.text("summary.cant", lang, name=name, value=_fmt(abs(p.value), p.unit), unit=unit, ci=ci,
                              side=side, norm_note=_norm_note(cfg, p, lang), images=images))
    return _tidy(cfg.text("summary.value", lang, name=name, value=_fmt(p.value, p.unit), unit=unit, ci=ci,
                          norm_note=_norm_note(cfg, p, lang), images=images))


def display_text(cfg: Config, p: ParameterResult, lang: str = "uk") -> str:
    sentence = parameter_sentence(cfg, p, lang).rstrip(".")
    if p.status == "determined" and p.value_source == "doctor_typed":
        return sentence + "."   # not computed: no method to name
    try:
        method = cfg.text(f"method.{p.method_id}", lang)
    except Exception:
        return sentence + "."
    return _tidy(cfg.text("summary.method", lang, text=sentence, method=method)) + "."


def build_summary(cfg: Config, params: list[ParameterResult], states: list[ImageState], protocol: dict[str, Any],
                  overlay_index: dict[str, list[str]], lang: str = "uk") -> dict[str, Any]:
    analyzed = [s for s in states if s.status == "analyzed"]
    missing = protocol.get("missing", [])
    head_missing = cfg.text("summary.header_missing", lang, n=len(missing)) if missing else ""
    sentences = [{"text": _tidy(cfg.text("summary.header", lang, n_images=len(analyzed), missing=head_missing)),
                  "parameter_ids": [], "image_ids": [s.image_id for s in analyzed] or [s.image_id for s in states][:1],
                  "overlay_ids": []}]
    for p in params:
        spec = cfg.param(p.key)
        if p.status != "determined" and not spec.get("planner_key"):
            continue  # undetermined parameters are listed only when block 3 would need them
        sentences.append({"text": parameter_sentence(cfg, p, lang), "parameter_ids": [p.parameter_id],
                          "image_ids": list(p.source_image_ids),
                          "overlay_ids": sorted({o for i in p.source_image_ids for o in overlay_index.get(i, [])})})
    for s in analyzed:
        if cfg.side_dependent(s.view_type) and (s.parity is None or s.parity.value == "undetermined"):
            sentences.append({"text": cfg.text("summary.confirm_side", lang, image_id=s.image_id), "parameter_ids": [],
                              "image_ids": [s.image_id], "overlay_ids": []})
    if sentences[0]["image_ids"] == []:
        sentences = sentences[1:] or [{"text": "—", "parameter_ids": [], "image_ids": ["none"], "overlay_ids": []}]
    return {"language": lang, "text": " ".join(x["text"] for x in sentences), "sentences": sentences,
            "generator": "template", "template_version": TEMPLATE_VERSION}


# --- texts of a stored result ------------------------------------------------------------------------------
def param_from_json(pj: dict[str, Any]) -> ParameterResult:
    """The fields of a result's `Parameter` that its texts depend on."""
    ci = pj.get("value_ci95")
    return ParameterResult(
        parameter_id=pj["parameter_id"], key=pj["key"], status=pj["status"], unit=pj["unit"], value=pj.get("value"),
        value_ci95=tuple(ci) if ci else None, method_id=pj["method"]["id"], method_version=pj["method"]["version"],
        source_image_ids=list(pj["source_image_ids"]), fdi=pj.get("fdi"), norm_range=pj.get("norm_range"),
        flag=pj.get("flag", "not_evaluated"), undetermined_reason=pj.get("undetermined_reason"),
        value_source=pj.get("value_source", "computed"), overridden_by=pj.get("overridden_by"))


def _sentence_slot(sentences: list[dict[str, Any]]) -> int:
    """Index after the last parameter sentence (before the requests to confirm a side), or after the header."""
    last = [i for i, s in enumerate(sentences) if s["parameter_ids"]]
    return (last[-1] + 1) if last else min(1, len(sentences))


def rebuild_parameter_texts(doc: dict[str, Any], cfg: Config) -> None:
    """Write every parameter's display text and summary sentence again from its numbers (after a review).

    A parameter the summary did not list (an undetermined one block 3 does not need) gets a sentence once it is
    determined - for example by a value the doctor typed - so the approved text names every value in it."""
    lang = doc["summary"]["language"]
    sentences = doc["summary"]["sentences"]
    for pj in doc["parameters"]:
        p = param_from_json(pj)
        pj["display_text"] = display_text(cfg, p, lang)
        text = parameter_sentence(cfg, p, lang)
        own = [s for s in sentences if s["parameter_ids"] == [p.parameter_id]]
        for s in own:
            s["text"] = text
        if not own and (p.status == "determined" or cfg.param(p.key).get("planner_key")):
            image_ids = list(p.source_image_ids) or [i["image_id"] for i in doc["images"]][:1]
            sentences.insert(_sentence_slot(sentences), {"text": text, "parameter_ids": [p.parameter_id],
                                                        "image_ids": image_ids, "overlay_ids": []})
    doc["summary"]["text"] = " ".join(s["text"] for s in sentences)


def check_texts(doc: dict[str, Any], cfg: Config) -> list[str]:
    """The texts say what the numbers say: each parameter's display text and summary sentence are the ones the
    templates give for its value, sign, interval and source (an override that left the old sentence is refused)."""
    problems = []
    lang = doc["summary"]["language"]
    for pj in doc["parameters"]:
        try:
            p = param_from_json(pj)
            expected_sentence, expected_display = parameter_sentence(cfg, p, lang), display_text(cfg, p, lang)
        except Exception as exc:  # an unknown key or category: reported, not raised
            problems.append(f"{pj.get('parameter_id')}: texts cannot be generated ({type(exc).__name__})")
            continue
        if pj.get("display_text") is not None and pj["display_text"] != expected_display:
            problems.append(f"{p.parameter_id}: display_text does not state the value of the parameter")
        for s in doc["summary"]["sentences"]:
            if s["parameter_ids"] == [p.parameter_id] and s["text"] != expected_sentence:
                problems.append(f"{p.parameter_id}: summary sentence does not state the value of the parameter")
    return problems
