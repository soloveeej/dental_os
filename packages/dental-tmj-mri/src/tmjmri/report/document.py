"""The report as a document model built from `tmj_findings.json` (ADR-0007, ADR-0020).

The text and the HTML report are two renderings of this one model, so they cannot say different
things. The model shows only what the findings hold, in the words of the glossary: no threshold,
norm or reference is added here. Per item the measurements and evidence come before the
system's category (evidence first, risk R8), and every category names the rules that gave it.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Union

from .glossary import Glossary, GlossaryGap, Terms


class ReportRefused(RuntimeError):
    """No report for these findings (the clinician rejected them)."""


@dataclass
class Field:
    label: str
    value: str


@dataclass
class Para:
    text: str
    kind: str = "p"          # p | notice | banner_draft | banner_synthetic | banner_glossary


@dataclass
class Table:
    header: list[str]
    rows: list[list[str]]
    caption: str | None = None


@dataclass
class Section:
    title: str
    items: list["Item"] = field(default_factory=list)
    kind: str = "section"    # section | joint


Item = Union[Field, Para, Table, Section]


@dataclass
class Document:
    lang: str
    title: str
    draft: bool
    synthetic: bool
    items: list[Item]
    footer: list[str]
    watermark: str = ""      # printed on every page of a draft


BLOCKS = ("disc_closed", "disc_open", "direction", "morphology", "condyle_mobility", "effusion",
          "bone_marrow", "osseous", "retrodiscal", "condyle_fossa_position", "lateral_pterygoid")
METHODS = ("condyle_centre_vertical", "eminence_slope_perpendicular", "frankfort_perpendicular")
FINAL_REVIEW = ("accepted", "edited")
# Enumerated fields shown under another domain's words (the schema repeats the enumeration).
DOMAIN_ALIASES = {
    "disc_closed.reference_method": "reference_method",
    "disc_closed.secondary_reference_method": "reference_method",
    "series_brief.plane": "plane",
}
# Enumerated fields shown as they are (Roman stage numbers, DJD grade numbers).
VERBATIM_DOMAINS = frozenset({"joint.wilkes_imaging_estimate.stage", "osseous.djd_grade"})


def findings_digest(findings: dict[str, Any]) -> str:
    """SHA-256 of the findings with `report_text` emptied: the report names the findings it shows."""
    doc = copy.deepcopy(findings)
    doc["report_text"] = {"uk": None, "en": None}
    return hashlib.sha256(json.dumps(doc, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def draft_reasons(findings: dict[str, Any]) -> list[tuple[str, Any]]:
    """Why the report is a draft; empty = final. A report is final only when the clinician's
    review is accepted (or edited) by a named reviewer and the side of every joint is confirmed
    (prompt section 5: a side error is a critical defect; findings: laterality_confirmed).
    Rejected findings get no report."""
    review = findings["review"]
    if review["status"] == "rejected":
        raise ReportRefused("the clinician rejected these findings: no report")
    out: list[tuple[str, Any]] = []
    if review["status"] not in FINAL_REVIEW:
        out.append(("review_status", review["status"]))
    if not (review.get("reviewer") or "").strip():
        out.append(("no_reviewer", None))
    unconfirmed = [j["side"] for j in findings["joints"] if not j["laterality_confirmed"]]
    if unconfirmed:
        out.append(("side_unconfirmed", unconfirmed))
    if not findings["joints"]:
        out.append(("no_joints", None))
    return out


class _Builder:
    def __init__(self, findings: dict[str, Any], glossary: Glossary, lang: str):
        self.f = findings
        self.g = glossary
        self.T = Terms(glossary, lang)
        self.lang = lang

    # ------------------------------------------------------------------ small helpers
    def num(self, x: Any, unit: str = "") -> str:
        if x is None:
            return self.T.t("ui.dash")
        s = f"{x:g}" if isinstance(x, float) else str(x)
        if self.lang == "uk":
            s = s.replace(".", ",")
        return s + unit

    def yn(self, v: Any) -> str:
        """true / false / null (unknown)."""
        return self.T.t("value.any.unknown") if v is None else self.T.value("any", bool(v))

    def val(self, domain: str, v: Any) -> str:
        domain = DOMAIN_ALIASES.get(domain, domain)
        if domain in VERBATIM_DOMAINS:
            return self.T.t("ui.dash") if v is None else str(v)
        return self.T.value(domain, v)

    def reasons(self, codes: list[str]) -> str:
        return "; ".join(self.T.reason(c) for c in codes) if codes else self.T.t("ui.none")

    def lbl(self, key: str) -> str:
        return self.T.t(f"field.{key}")

    def line(self, key: str, value: str) -> str:
        return f"{self.lbl(key)}: {value}"

    def evidence(self, items: list[dict[str, Any]]) -> list[str]:
        out = []
        for ev in items:
            parts = [self.val("evidence_item.kind", ev["kind"])]
            if ev.get("series_ref"):
                parts.append(self.T.t("ui.series_ref", ref=ev["series_ref"]))
            if ev.get("slice_index") is not None:
                parts.append(self.T.t("ui.slice_index", index=ev["slice_index"]))
            if ev.get("slice_role"):
                parts.append(self.val("slice_role", ev["slice_role"]))
            parts.append(self.T.t("ui.image_ref", ref=ev["image_ref"]) if ev.get("image_ref")
                         else self.T.t("ui.image_pending"))
            if ev.get("description"):
                parts.append(self.T.t("ui.untranslated", text=ev["description"]))
            out.append(", ".join(parts))
        return out

    def rule_ids(self, block: dict[str, Any], key: str = "rule_trace") -> str:
        seen: dict[str, str] = {}
        for tr in block.get(key, []):
            seen.setdefault(tr["rule_id"], tr.get("rule_status", "approved"))
        if not seen:
            return self.T.t("ui.dash")
        return ", ".join(rid if st == "approved" else self.T.t("ui.rule_provisional", rule=rid)
                         for rid, st in seen.items())

    def status_cell(self, block: dict[str, Any]) -> str:
        parts = [self.val("finding_meta.status", block["status"]),
                 self.val("finding_meta.validation_status", block["validation_status"])]
        if block.get("confidence") is not None:
            parts.append(self.T.t("ui.confidence", value=self.num(block["confidence"])))
        if block["needs_review"]:
            parts.append(self.T.t("ui.needs_review"))
        if block["reasons"]:
            parts.append(self.reasons(block["reasons"]))
        return "; ".join(parts)

    # ------------------------------------------------------------------ the blocks
    def disc_closed(self, b: dict[str, Any]) -> tuple[list[str], list[str], list[Item]]:
        ev = []
        angles = b.get("pb_angle_by_method") or {}
        clocks = b.get("pb_clock_by_method") or {}
        criteria = b.get("pb_criterion_by_method") or {}
        for m in METHODS:
            if angles.get(m) is None and m not in criteria:
                continue
            ev.append(self.T.t("ui.pb_angle", method=self.val("reference_method", m),
                               angle=self.num(angles.get(m)), clock=clocks.get(m) or self.T.t("ui.dash"),
                               criterion=self.val("pb_criterion", criteria.get(m))))
        ev.append(self.line("disc_closed.pb_criterion", self.val("pb_criterion", b["pb_criterion"])))
        ev.append(self.line("disc_closed.iz_criterion", self.val("iz_criterion", b["iz_criterion"])))
        ev.append(self.line("disc_closed.reference_method", self.val("disc_closed.reference_method",
                                                                     b["reference_method"])))
        if b.get("secondary_reference_method"):
            ev.append(self.line("disc_closed.secondary_reference_method",
                                self.val("disc_closed.secondary_reference_method", b["secondary_reference_method"])))
        if b.get("pb_line_landmark"):
            ev.append(self.line("disc_closed.pb_line_landmark",
                                self.val("disc_closed.pb_line_landmark", b["pb_line_landmark"])))
        if "pb_borderline" in b:
            ev.append(self.line("disc_closed.pb_borderline", self.yn(b["pb_borderline"])))
        if "beyond_drace_10deg" in b:
            ev.append(self.line("disc_closed.beyond_drace_10deg", self.yn(b["beyond_drace_10deg"])))
        res = [self.line("disc_closed.category", self.val("disc_closed_category", b["category"])),
               self.line("disc_closed.summary", self.val("summary", b["summary"])),
               self.line("disc_closed.position_detail", self.val("position_detail", b["position_detail"]))]
        extra: list[Item] = []
        if b.get("per_slice"):
            hdr = [self.lbl(k) for k in ("per_slice.slice_role", "per_slice.series_ref", "per_slice.slice_index",
                                         "disc_closed.per_slice.visibility", "disc_closed.per_slice.angles",
                                         "disc_closed.per_slice.pb_criterion", "disc_closed.per_slice.iz_criterion",
                                         "disc_closed.per_slice.notes", "disc_closed.per_slice.category",
                                         "per_slice.rule_id")]
            rows = []
            for s in b["per_slice"]:
                angles = "; ".join(f"{self.val('reference_method', m)} {self.num(a)}°"
                                   for m, a in (s.get("pb_angle_by_method") or {}).items() if a is not None)
                notes = []
                if s.get("pb_borderline"):
                    notes.append(self.lbl("disc_closed.pb_borderline"))
                if s.get("pb_tangent_offset_deg") is not None:
                    notes.append(self.line("disc_closed.per_slice.pb_tangent_offset_deg",
                                           self.num(s["pb_tangent_offset_deg"], "°")))
                if s.get("condyle_radius_mm") is not None:
                    notes.append(self.line("disc_closed.per_slice.condyle_radius_mm", self.num(s["condyle_radius_mm"])))
                if s.get("shaefer_reference_point_lps_mm"):
                    notes.append(self.line("disc_closed.per_slice.shaefer_reference_point_lps_mm",
                                           ", ".join(self.num(x) for x in s["shaefer_reference_point_lps_mm"])))
                if s.get("shaefer_reference_note"):
                    notes.append(self.val("disc_closed.per_slice.shaefer_reference_note", s["shaefer_reference_note"]))
                if s.get("aspect_assumed_square"):
                    notes.append(self.T.reason("aspect_assumed_square"))
                if s.get("angles_assessable") is False:
                    notes.append(self.T.t("ui.angles_not_assessable"))
                rows.append([self.val("slice_role", s["slice_role"]), s.get("series_ref") or self.T.t("ui.dash"),
                             self.num(s.get("slice_index")),
                             self.val("disc_closed.per_slice.visibility", s.get("visibility")),
                             angles or self.T.t("ui.dash"),
                             self.val("pb_criterion", s.get("pb_criterion")),
                             self.val("iz_criterion", s.get("iz_criterion")),
                             "; ".join(notes) or self.T.t("ui.dash"),
                             self.val("disc_closed_category", s["category"]), s.get("rule_id") or self.T.t("ui.dash")])
            extra.append(Table(hdr, rows, caption=self.T.t("ui.per_slice_closed")))
        return ev, res, extra

    def disc_open(self, b):
        ev = [self.line("disc_open.opening_adequacy", self.val("disc_open.opening_adequacy", b["opening_adequacy"])),
              self.line("disc_open.opening_standardized", self.yn(b["opening_standardized"]))]
        if b.get("mouth_state_source"):
            ev.append(self.line("disc_open.mouth_state_source",
                                self.val("disc_open.mouth_state_source", b["mouth_state_source"])))
        res = [self.line("disc_open.reduction", self.val("reduction", b["reduction"])),
               self.line("disc_open.ddwor_subtype", self.val("ddwor_subtype", b["ddwor_subtype"]))]
        extra: list[Item] = []
        if b.get("per_slice"):
            hdr = [self.lbl(k) for k in ("per_slice.slice_role", "per_slice.series_ref", "per_slice.slice_index",
                                         "disc_open.per_slice.iz_open_criterion", "disc_open.per_slice.reduction",
                                         "per_slice.rule_id")]
            rows = [[self.val("slice_role", s["slice_role"]), s.get("series_ref") or self.T.t("ui.dash"),
                     self.num(s.get("slice_index")), self.val("iz_criterion", s.get("iz_open_criterion")),
                     self.val("reduction", s["reduction"]), s.get("rule_id") or self.T.t("ui.dash")]
                    for s in b["per_slice"]]
            extra.append(Table(hdr, rows, caption=self.T.t("ui.per_slice_open")))
        return ev, res, extra

    def direction(self, b):
        ev = [self.line("direction.coronal_available", self.yn(b["coronal_available"]))]
        res = [self.line("direction.sagittal_component", self.val("sagittal_component", b["sagittal_component"])),
               self.line("direction.ml_component", self.val("ml_component", b["ml_component"])),
               self.line("direction.extent", self.val("direction.extent", b["extent"]))]
        return ev, res, []

    def morphology(self, b):
        res = [self.line("morphology.category", self.val("morphology.category", b["category"]))]
        for k in ("perforation_suspected", "fragmentation_suspected"):
            if k in b:
                res.append(self.line(f"morphology.{k}", self.val("tri", b[k])))
        return [], res, []

    def condyle_mobility(self, b):
        ev = [self.line("condyle_mobility.condyle_translation_mm", self.num(b.get("condyle_translation_mm"))),
              self.line("condyle_mobility.apex_offset_mm", self.num(b.get("apex_offset_mm")))]
        res = [self.line("condyle_mobility.translation_category",
                         self.val("condyle_mobility.translation_category", b["translation_category"]))]
        if b["mobility"] != b["translation_category"]:
            res.append(self.line("condyle_mobility.mobility", self.val("condyle_mobility.mobility", b["mobility"])))
        return ev, res, []

    def effusion(self, b):
        ev = [self.line("effusion.grading_basis", self.val("effusion.grading_basis", b["grading_basis"]))]
        if b.get("sequence_used"):
            ev.append(self.line("effusion.sequence_used", self.val("sequence_class", b["sequence_used"])))
        for k in ("area_mm2", "volume_mm3"):
            if b.get(k) is not None:
                ev.append(self.line(f"effusion.{k}", self.num(b[k])))
        res = [self.line("effusion.rdc_tmd", self.val("effusion.rdc_tmd", b["rdc_tmd"])),
               self.line("effusion.larheim", self.val("effusion.larheim", b["larheim"])),
               self.line("effusion.binary", self.val("effusion.binary", b["binary"]))]
        return ev, res, []

    def bone_marrow(self, b):
        res = [self.line("bone_marrow.category", self.val("bone_marrow.category", b["category"])),
               self.line("bone_marrow.osteonecrosis_suspected", self.val("tri", b["osteonecrosis_suspected"]))]
        return [], res, []

    def osseous(self, b):
        ev = []
        for o in b["findings"]:
            parts = [f"{self.val('osseous_finding.type', o['type'])} ({self.val('osseous_finding.location', o['location'])})"]
            if o.get("size_mm") is not None:
                parts.append(self.line("osseous_finding.size_mm", self.num(o["size_mm"])))
            if "visible_in_two_orientations" in o:
                parts.append(self.line("osseous_finding.visible_in_two_orientations",
                                       self.yn(o["visible_in_two_orientations"])))
            if o.get("merged_with_erosion"):
                parts.append(self.lbl("osseous_finding.merged_with_erosion"))
            if o.get("evidence_ref"):
                parts.append(self.T.t("ui.image_ref", ref=o["evidence_ref"]))
            ev.append("; ".join(parts))
        if not b["findings"]:
            ev.append(self.line("osseous.findings", self.T.t("ui.none")))
        ev.append(self.line("osseous.modality_basis", self.val("osseous.modality_basis", b["modality_basis"])))
        res = [self.line("osseous.djd_category", self.val("osseous.djd_category", b["djd_category"]))]
        if b.get("djd_grade") is not None:
            res.append(self.line("osseous.djd_grade", self.val("osseous.djd_grade", b["djd_grade"])))
        res.append(self.line("osseous.cbct_recommended", self.val("tri", b["cbct_recommended"])))
        return ev, res, []

    def retrodiscal(self, b):
        res = [self.line("retrodiscal.signal", self.val("retrodiscal.signal", b["signal"]))]
        if "posterior_attachment_tear_suspected" in b:
            res.append(self.line("retrodiscal.posterior_attachment_tear_suspected",
                                 self.val("tri", b["posterior_attachment_tear_suspected"])))
        return [], res, []

    def condyle_fossa_position(self, b):
        ev = [self.line("condyle_fossa_position.method", self.val("condyle_fossa_position.method", b["method"]))]
        res = []
        for s in b["per_slice"]:
            role = self.val("slice_role", s["slice_role"])
            ev.append(self.T.t("ui.joint_spaces", role=role, anterior=self.num(s.get("anterior_space_mm")),
                               posterior=self.num(s.get("posterior_space_mm")), index=self.num(s.get("index_pct"))))
            res.append(f"{role}: {self.val('condyle_fossa_position.per_slice.category', s['category'])}")
        if not b["per_slice"]:
            res.append(self.T.t("ui.dash"))
        return ev, res, []

    def lateral_pterygoid(self, b):
        return [], [self.line("lateral_pterygoid.category", self.val("lateral_pterygoid.category", b["category"]))], []

    # ------------------------------------------------------------------ joint and study
    def candidates(self, cands: list[dict[str, Any]]) -> list[str]:
        out = []
        for c in cands:
            s = self.val("candidate.diagnosis", c["diagnosis"])
            if c.get("subtype"):
                s += f" — {self.val('ddwor_subtype', c['subtype'])}"
            s += f"; {self.line('candidate.basis', self.T.text(c['basis']))}"
            if c.get("note"):
                s += f"; {self.T.text(c['note'])}"
            if c.get("confidence") is not None:
                s += f"; {self.T.t('ui.confidence', value=self.num(c['confidence']))}"
            out.append(s)
        return out

    def joint(self, j: dict[str, Any]) -> Section:
        T = self.T
        items: list[Item] = [
            Field(self.lbl("joint.laterality_method"), self.val("joint.laterality_method", j["laterality_method"])),
            Field(self.lbl("joint.laterality_confirmed"), self.yn(j["laterality_confirmed"])),
        ]
        if j.get("laterality_confidence") is not None:
            items.append(Field(self.lbl("joint.laterality_confidence"), self.num(j["laterality_confidence"])))
        cands = self.candidates(j["dc_tmd_candidates"])
        items.append(Field(self.lbl("joint.dc_tmd_candidates"), "\n".join(cands) if cands else T.t("ui.none")))
        items.append(Field(self.lbl("joint.radiologist_reading_recommended"),
                           f"{self.val('tri', j['radiologist_reading_recommended'])}"
                           + (f" — {self.reasons(j['routing_reasons'])}" if j["routing_reasons"] else "")
                           + f"; {T.t('ui.col_rules')}: {self.rule_ids(j, 'routing_trace')}"))
        items.append(Field(self.lbl("joint.needs_review"),
                           self.yn(j["needs_review"]) + (f" — {self.reasons(j['review_reasons'])}"
                                                         if j["review_reasons"] else "")))
        items.append(Field(self.lbl("joint.limitations"), self.reasons(j["limitations"])))
        header = [T.t("ui.col_item"), T.t("ui.col_evidence"), T.t("ui.col_result"), T.t("ui.col_status"),
                  T.t("ui.col_rules")]
        rows, extras = [], []
        for name in BLOCKS:
            b = j[name]
            ev, res, extra = getattr(self, name)(b)
            ev = ev + self.evidence(b.get("evidence", []))
            rows.append([self.lbl(name), "\n".join(ev) or T.t("ui.dash"), "\n".join(res), self.status_cell(b),
                         self.rule_ids(b)])
            extras += extra
        items.append(Table(header, rows, caption=T.t("ui.items_caption")))
        items += extras
        w = j["wilkes_imaging_estimate"]
        items.append(Field(self.lbl("joint.wilkes_imaging_estimate"),
                           f"{self.val('joint.wilkes_imaging_estimate.status', w['status'])}"
                           + (f"; {self.val('joint.wilkes_imaging_estimate.stage', w['stage'])}" if w["stage"] else "")
                           + f" ({T.text(w['label'])})"))
        ic = j.get("instrument_check")
        if ic:
            items.append(Field(self.lbl("joint.instrument_check"),
                               f"{self.val('joint.instrument_check.comparison', ic['comparison'])}: "
                               f"{self.val('joint.instrument_check.result', ic['result'])}"
                               + (f" — {self.reasons(ic['reasons'])}" if ic["reasons"] else "")))
        flags = []
        for rf in j["red_flags"]:
            s = f"{self.val('red_flag.type', rf['type'])} → {self.val('red_flag.routing', rf['routing'])}"
            if rf.get("contrast_recommended"):
                s += f"; {self.lbl('red_flag.contrast_recommended')}"
            if rf.get("description"):
                s += f"; {T.t('ui.untranslated', text=rf['description'])}"
            flags.append(s)
        items.append(Field(self.lbl("joint.red_flags"), "\n".join(flags) if flags else T.t(
            "ui.red_flags_none" if not self.f["red_flags_assessed"] else "ui.none")))
        items.append(Field(self.lbl("joint.acceptance_eligible"),
                           self.yn(j["acceptance_eligible"]) + (f" — {self.reasons(j['acceptance_exclusions'])}"
                                                                if j["acceptance_exclusions"] else "")))
        side = j["side"]
        return Section(T.t(f"ui.joint_{side}"), items, kind="joint")

    def study(self) -> list[Item]:
        T, s = self.T, self.f["study"]
        sc = s["scanner"]
        scanner = ", ".join(x for x in (self.val("study.scanner.vendor", sc["vendor"]), sc.get("model")) if x)
        rows: list[Item] = [
            Field(self.lbl("study.pseudo_id"), s["pseudo_id"]),
            Field(self.lbl("study.acquired_at"), s.get("acquired_at") or T.t("ui.dash")),
            Field(self.lbl("study.patient_age_years"), self.num(s.get("patient_age_years"))),
            Field(self.lbl("study.pediatric_mode"), self.val("tri", s["pediatric_mode"])),
        ]
        if s["pediatric_mode"] == "yes":
            rows.append(Para(T.t("ui.pediatric_notice"), "notice"))
        rows += [
            Field(self.lbl("study.scanner"), scanner),
            Field(self.lbl("study.scanner.field_T"), self.num(sc.get("field_T"))),
            Field(self.lbl("study.scanner.field_validated"), self.yn(sc["field_validated"])),
            Field(self.lbl("study.quality"), self.val("study.quality.status", s["quality"]["status"])
                  + (f" — {self.reasons(s['quality']['reasons'])}" if s["quality"]["reasons"] else "")),
            Field(self.lbl("study.ood_flags"), self.reasons(s.get("ood_flags", []))),
            Field(self.lbl("study.limitations"), self.reasons(s.get("limitations", []))),
        ]
        hdr = [self.lbl(k) for k in ("series_brief.series_ref", "series_brief.sequence_class",
                                     "series_brief.fat_suppressed", "series_brief.plane", "series_brief.side",
                                     "series_brief.mouth_state", "series_brief.used_for")]
        srows = [[b["series_ref"], self.val("sequence_class", b["sequence_class"]), self.yn(b.get("fat_suppressed")),
                  self.val("series_brief.plane", b["plane"]), self.val("series_brief.side", b["side"]),
                  self.val("series_brief.mouth_state", b["mouth_state"]),
                  "; ".join(T.used_for(u) for u in b.get("used_for", [])) or T.t("ui.dash")]
                 for b in s["series_found"]]
        rows.append(Table(hdr, srows, caption=T.t("ui.series_caption")))
        return rows

    def technical(self) -> Section:
        T, f = self.T, self.f
        sw = f["software"]
        models = "; ".join(f"{k} {v}" for k, v in sorted(f["models"].items())) or T.t("ui.none")
        items: list[Item] = [
            Field(T.t("ui.software"), f"{sw['name']} {sw['version']}" + (f" ({sw['git_sha']})" if sw.get("git_sha") else "")),
            Field(T.t("ui.schema_version"), f["schema_version"]),
            Field(T.t("ui.generated_at"), f["generated_at"]),
            Field(T.t("ui.rules"), f"{f['rules_version']} (SHA-256 {f['rules_sha256']})"),
            Field(T.t("ui.provisional_params"), ", ".join(f.get("rules_provisional_params", [])) or T.t("ui.none")),
            Field(T.t("ui.models"), models),
        ]
        hdr = [T.t("ui.trace_where"), T.t("ui.trace_rule"), T.t("ui.trace_io"), T.t("ui.trace_source")]
        for j in f["joints"]:
            # one row per distinct decision; the slices that took the same decision are listed together
            merged: dict[tuple, list[str]] = {}
            sources = [(name, j[name].get("rule_trace", [])) for name in BLOCKS]
            sources.append(("joint.radiologist_reading_recommended", j.get("routing_trace", [])))
            for name, trace in sources:
                for tr in trace:
                    rule = (f"{tr['table']} / {tr['rule_id']} "
                            f"({self.val('rule_trace_item.rule_status', tr.get('rule_status', 'approved'))})")
                    io = (", ".join(f"{k}={v}" for k, v in sorted(tr.get("inputs", {}).items())) + " → "
                          + ", ".join(f"{k}={v}" for k, v in sorted(tr.get("outputs", {}).items())))
                    roles = merged.setdefault((name, rule, io, tr["source"]), [])
                    if tr.get("slice_role"):
                        roles.append(self.val("slice_role", tr["slice_role"]))
            rows = [[self.lbl(name) + (f" ({', '.join(roles)})" if roles else ""), rule, io, source]
                    for (name, rule, io, source), roles in merged.items()]
            items.append(Table(hdr, rows or [[T.t("ui.dash")] * 4],
                               caption=T.t("ui.trace_caption", side=T.t(f"ui.joint_{j['side']}"))))
        return Section(T.t("ui.section_technical"), items)

    def review(self) -> Section:
        T, r = self.T, self.f["review"]
        items: list[Item] = [Field(self.lbl("review.status"), self.val("review.status", r["status"])),
                             Field(self.lbl("review.reviewer"), r.get("reviewer") or T.t("ui.dash"))]
        if r["edits"]:
            hdr = [self.lbl(k) for k in ("review.edits.path", "review.edits.old", "review.edits.new",
                                         "review.edits.comment")]
            rows = [[e["path"], json.dumps(e["old"], ensure_ascii=False), json.dumps(e["new"], ensure_ascii=False),
                     e.get("comment") or T.t("ui.dash")] for e in r["edits"]]
            items.append(Table(hdr, rows, caption=T.t("ui.edits_caption")))
        return Section(T.t("ui.section_review"), items)

    # ------------------------------------------------------------------ the document
    def build(self) -> Document:
        T, f = self.T, self.f
        reasons = draft_reasons(f)
        synthetic = bool(f.get("synthetic"))
        items: list[Item] = []
        if synthetic:
            items.append(Para(T.t("ui.banner_synthetic"), "banner_synthetic"))
        if reasons:
            why = []
            for code, arg in reasons:
                if code == "review_status":
                    why.append(T.t("ui.draft_review_status", status=self.val("review.status", arg)))
                elif code == "side_unconfirmed":
                    why.append(T.t("ui.draft_side_unconfirmed",
                                   sides=", ".join(T.t(f"ui.joint_{s}") for s in arg)))
                else:
                    why.append(T.t(f"ui.draft_{code}"))
            items.append(Para(T.t("ui.banner_draft", reasons="; ".join(why)), "banner_draft"))
        if not self.g.approved:
            items.append(Para(T.t("ui.banner_glossary", version=self.g.version, count=len(self.g.proposed())),
                              "banner_glossary"))
        notices = [Para(f["disclaimer"][self.lang], "notice"),
                   Para(T.text(f["intended_use"]), "notice"),
                   Para(f["laterality_notice"][self.lang], "notice"),
                   Para(f["out_of_scope_notice"][self.lang], "notice"),
                   Para(T.t("ui.red_flags_not_assessed" if not f["red_flags_assessed"] else "ui.red_flags_assessed"),
                        "notice")]
        items.append(Section(T.t("ui.section_notices"), notices))
        items.append(Section(T.t("ui.section_study"), self.study()))
        order = {"R": 0, "L": 1}
        for j in sorted(f["joints"], key=lambda j: order[j["side"]]):
            items.append(self.joint(j))
        items.append(self.review())
        items.append(self.technical())
        footer = [T.t("ui.footer_findings", digest=findings_digest(f)),
                  T.t("ui.footer_glossary", version=self.g.version,
                      status=self.val("glossary.status", self.g.status))]
        doc = Document(self.lang, T.t("ui.title"), bool(reasons), synthetic, items, footer,
                       T.t("ui.watermark_draft") if reasons else "")
        if T.missing:
            raise GlossaryGap(T.missing)
        return doc


def build_document(findings: dict[str, Any], lang: str, glossary: Glossary) -> Document:
    """The report document; raises ReportRefused for rejected findings and GlossaryGap when
    the glossary does not name a code of the findings."""
    return _Builder(findings, glossary, lang).build()
