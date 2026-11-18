"""Stage R, part 1 (ADR-0020): the report generator and its glossary.

SYNTHETIC findings only (prompt section 14): the example documents of tmjmri.examples.
"""

from __future__ import annotations

import ast
import copy
import json
import re
from pathlib import Path

import pytest
import yaml

from tmjmri import assemble as A
from tmjmri import examples as EX
from tmjmri.cli import main as cli_main
from tmjmri.report import (GlossaryGap, ReportRefused, build_document, draft_reasons, fill_report_text,
                           findings_digest, load_glossary, report_html, report_text, reviewable_items, write_report)
from tmjmri.report.document import DOMAIN_ALIASES, VERBATIM_DOMAINS
from tmjmri.report.glossary import Glossary, GlossaryError, Terms
from tmjmri.rules import geometry, load_rules
from tmjmri.schemas import load_schema, validation_errors

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "tmjmri"
GLOSSARY = load_glossary()
RULES = load_rules()


@pytest.fixture(scope="module")
def findings():
    return EX.build_examples()["tmj_findings"]


def _final(findings):
    """The findings as a complete review leaves them: every item accepted (the sides too)."""
    f = copy.deepcopy(findings)
    f["review"].update(status="accepted", reviewer="clinician",
                       items=[{"joint": j["side"], "item": item, "decision": "accepted", "comment": None}
                              for j in f["joints"] for item in reviewable_items(j)])
    for j in f["joints"]:
        j["laterality_confirmed"] = True
    return f


def _missing(fn):
    T = Terms(GLOSSARY, "uk")
    fn(T)
    T2 = Terms(GLOSSARY, "en")
    fn(T2)
    return sorted(set(T.missing + T2.missing))


# ---------------------------------------------------------------- the vocabulary of the findings

def _schema_domains() -> dict[str, set]:
    """Every enumerated field of the findings schema under the domain name the report uses: the
    $defs name for a shared enumeration, else the property path from the nearest named object."""
    schema = load_schema("findings")
    defs = schema["$defs"]
    out: dict[str, set] = {}

    def walk(node, path, seen=()):
        if not isinstance(node, dict):
            return
        ref = node.get("$ref", "")
        if ref.startswith("#/$defs/"):
            name = ref.split("/")[-1]
            d = defs[name]
            if "enum" in d or "const" in d:
                out.setdefault(name, set()).update(v for v in d.get("enum", [d.get("const")]) if v is not None)
            elif name not in seen:
                walk(d, name, seen + (name,))
            return
        if "enum" in node or "const" in node:
            out.setdefault(path, set()).update(v for v in node.get("enum", [node.get("const")]) if v is not None)
        for sub in node.get("allOf", []):
            walk(sub, path, seen)
        for k, v in (node.get("properties") or {}).items():
            walk(v, f"{path}.{k}" if path else k, seen)
        for k in ("items", "additionalProperties", "propertyNames"):
            if isinstance(node.get(k), dict):
                walk(node[k], path, seen)

    walk(schema, "")
    return out


# fixed texts and identifiers the report shows otherwise than as values
NOT_VALUES = {"schema_version", "software.name", "disclaimer.uk", "disclaimer.en", "out_of_scope_notice.uk",
              "out_of_scope_notice.en", "laterality_notice.uk", "laterality_notice.en",
              "joint.side",                                   # section titles ui.joint_R / ui.joint_L
              "condyle_fossa_position.research_parameter",    # always true; the item's title says it
              "intended_use", "joint.wilkes_imaging_estimate.label",  # fixed English texts: text.*
              "joint.acceptance_exclusions",                  # codes: reason.*
              "review.items.joint", "review.items.item"}      # shown as the joint and the item they name


def test_the_glossary_names_every_enumerated_value_of_the_findings():
    domains = _schema_domains()
    assert "pb_criterion" in domains and "disc_open.opening_adequacy" in domains   # the walk works

    def look(T):
        for domain, values in domains.items():
            if domain in NOT_VALUES or domain in VERBATIM_DOMAINS:
                continue
            for v in values:
                T.value(DOMAIN_ALIASES.get(domain, domain), v)
        for code in domains["joint.acceptance_exclusions"]:
            T.reason(code)
        for text in domains["intended_use"] | domains["joint.wilkes_imaging_estimate.label"]:
            T.text(text)
        inventory = load_schema("series_inventory")["$defs"]["series"]["properties"]["plane"]["properties"]["label"]
        for plane in inventory["enum"]:
            T.value("plane", plane)
    assert _missing(look) == []


# Strings of the producing modules that look like codes but never reach a findings document.
NOT_FINDINGS = {"first_file", "git", "uid",            # private ref table and git, inventory.py / assemble.py
                "localizer",                           # a series flag of the inventory
                "translation_mm", "disc_shift_mm",     # JointInput fields (assemble.py)
                "fs_fluid", "non_fs_t2",               # values of JointInput.marrow_edema_sequence
                "failed_gates", "mouth_unknown_sag"}   # series groups never named in used_for
PRODUCERS = ["assemble.py", "rules/criteria.py", "rules/aggregate.py", "rules/geometry.py", "ingest/gates.py",
             "ingest/inventory.py", "ingest/laterality.py", "rules/engine.py"]
CODE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)+$")


def _consts(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.IfExp):
        return _consts(node.body) + _consts(node.orelse)
    return []


def _harvest(tree) -> set[str]:
    """Strings collected into reasons: elements of list / set / tuple literals, arguments of
    append / add, and module constants in capitals."""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.List, ast.Set, ast.Tuple)):
            for e in n.elts:
                out.update(_consts(e))
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("append", "add"):
            for a in n.args:
                out.update(_consts(a))
        elif (isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
              and n.targets[0].id.isupper()):
            out.update(_consts(n.value))
    return out


def _structural() -> set[str]:
    """Names that are not codes: properties and enumerations of every schema, the rules'
    parameters, tables, domains and their inputs and outputs."""
    names = set()

    def walk(s):
        if isinstance(s, dict):
            for k, v in s.items():
                if k == "properties" and isinstance(v, dict):
                    names.update(v)
                if k == "enum":
                    names.update(x for x in v if isinstance(x, str))
                if k == "required":
                    names.update(v)
                walk(v)
        elif isinstance(s, list):
            for x in s:
                walk(x)

    for p in (SRC / "schemas").glob("*.json"):
        walk(json.loads(p.read_text(encoding="utf-8")))
    names |= set(RULES.params) | set(RULES.tables) | set(RULES.domains)
    for t in RULES.tables.values():
        names |= set(t.inputs) | set(t.outputs)
    return names


def _gates():
    """Gate names of the joint availability (ingest/gates.py) and every reason its gates give."""
    tree = ast.parse((SRC / "ingest" / "gates.py").read_text(encoding="utf-8"))
    names, reasons, series = set(), set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Dict) and n.values and all(
                isinstance(v, ast.Call) and getattr(v.func, "id", "") in ("_gate", "_marrow_gate") for v in n.values):
            names |= {k.value for k in n.keys}
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_gate":
            for a in n.args[1:]:
                for lst in (x for x in ast.walk(a) if isinstance(x, ast.List)):
                    for e in lst.elts:
                        reasons.update(c for c in _consts(e) if ":" not in c)
        if isinstance(n, ast.FunctionDef) and n.name == "series_gates":
            for c in ast.walk(n):
                if (isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr == "append"
                        and getattr(c.func.value, "id", "") == "failed"):
                    series.update(_consts(c.args[0]))
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.startswith("series_gate:"):
            series.add(n.value.split(":", 1)[1])
    series.discard("")                                   # the f-string's own prefix
    return names, reasons, series


def test_the_glossary_names_every_reason_code_the_code_can_produce():
    harvested = set()
    for mod in PRODUCERS:
        harvested |= {s for s in _harvest(ast.parse((SRC / mod).read_text(encoding="utf-8"))) if CODE.match(s)}
    domain_values = {str(v) for vs in _schema_domains().values() for v in vs}
    codes = harvested - (_structural() - domain_values) - domain_values - NOT_FINDINGS
    # rule flags, the reasons of the anatomical check, and codes that are also field names
    codes |= {f for t in RULES.tables.values() for r in t.rules for f in r.flags} - {"needs_review"}
    codes |= set(geometry.ORIENTATION_CONDITIONS.values())
    codes |= {A.NOT_CHECKED, A.CROSS_SERIES_MISMATCH, A.WITHOUT_PARTNER, "aspect_assumed_square", "research_parameter",
              "pixel_spacing_missing", "field_strength_unvalidated", "field_strength_unknown"}
    kinds = ("orientation_contradicts_anatomy", A.CROSS_SERIES_MISMATCH, A.NOT_CHECKED)
    codes |= {f"series_not_processed:{k}" for k in kinds} | {f"series_not_processed_{k}" for k in kinds}
    codes |= {f"not_assessed:{name}" for name in RULES.tables["radiologist_routing"].inputs}
    codes |= {f"param_pending:{p}" for p in RULES.params}
    gates, gate_reasons, series_codes = _gates()
    assert {"disc_closed", "reduction", "effusion", "marrow"} <= gates                  # the walk works
    assert {"no_open_mouth_sagittal", "mouth_state_inferred_from_order", "non_reference_sequence_only"} <= gate_reasons
    assert {"fewer_than_3_slices", "fewer_than_3_slices_on_this_joint"} <= series_codes
    for side in ("r", "l"):
        for gate in gates:
            for r in gate_reasons | {f"series_gate.{c}" for c in series_codes}:
                codes.add(f"{side}_{gate}:{r}")
    assert len(codes) > 150
    assert _missing(lambda T: [T.reason(c) for c in sorted(codes)]) == []


def test_the_glossary_names_every_fixed_text_and_series_group():
    tree = ast.parse((SRC / "assemble.py").read_text(encoding="utf-8"))
    texts = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values):
                if isinstance(k, ast.Constant) and k.value in ("note", "basis"):
                    texts.update(_consts(v))
    texts |= {"CBCT", "CT"}                       # a DJD candidate's basis may be the modality itself
    texts -= {"rejected_by_clinician"}            # a basis of the planner flags (flags_from_findings), not a text
    assert {"MRI", "Subluxation is a clinical diagnosis."} <= texts
    gates_tree = ast.parse((SRC / "ingest" / "gates.py").read_text(encoding="utf-8"))
    groups = set()
    for n in ast.walk(gates_tree):
        if isinstance(n, ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "closed_sag_pd_t1" for k in n.keys):
            groups |= {k.value for k in n.keys}
    groups -= {"present", "failed_gates", "mouth_unknown_sag"}   # never in used_for (study_from_inventory)
    assert len(groups) >= 9
    assert _missing(lambda T: ([T.text(t) for t in texts], [T.used_for(f"{s}_{g}") for s in "rl" for g in groups])) == []


def _pages_alike(a: str, b: str) -> bool:
    """Two pages are the same when they are equal with each embedded PNG replaced by the SHA-256
    of its pixels (the PNG bytes depend on the compressor of the platform)."""
    import base64

    from tmjmri.report.keyimage import png_content_sha256

    def norm(page: str) -> str:
        return re.sub(r"data:image/png;base64,([A-Za-z0-9+/=]+)",
                      lambda m: "png:" + png_content_sha256(base64.b64decode(m.group(1))), page)

    return norm(a) == norm(b)


# ---------------------------------------------------------------- the glossary file

def test_terms_claimed_from_the_clinicians_texts_are_in_them_verbatim():
    """A term marked as taken from a text must be found there: a wrong attribution would present
    our wording as his (an invented reference)."""
    def norm(s):
        return re.sub(r"\s+", " ", s.replace("’", "'").replace("ʼ", "'")).casefold()

    def his(paths):
        # his words only: the header comments of the input files are ours
        return norm(" ".join(re.sub(r"<!--.*?-->", " ", p.read_text(encoding="utf-8"), flags=re.S) for p in paths))

    cd = (ROOT / "docs" / "clinical-definitions.md").read_text(encoding="utf-8")
    terminology = cd[cd.index("## Terminology"):cd.index("## 4.1")]
    inputs = ROOT / "docs" / "inputs"
    sources = {
        "terminology": norm(terminology),
        "prompt": his([inputs / "prompt-v1.md"]),
        "answers": his(sorted(inputs.glob("answers-*.md"))),
        "decision": his(sorted(inputs.glob("decisions-*.md"))),
    }
    wrong = [k for k, e in GLOSSARY.entries.items() if e.src in sources and norm(e.uk) not in sources[e.src]]
    assert wrong == []
    assert sum(e.src in sources for e in GLOSSARY.entries.values()) == 161


RAW_GLOSSARY = yaml.safe_load((SRC / "report" / "glossary.yaml").read_text(encoding="utf-8"))


def _approved(raw=RAW_GLOSSARY):
    """The glossary as if the clinician had approved every proposed term (a test fixture: no such
    approval exists; the reference says so)."""
    d = copy.deepcopy(raw)
    ref = "test fixture, not an approval of the clinician"
    for e in d["entries"].values():
        if e["src"] == "proposed":
            e.update(src="approved", ref=ref)
    d["status"] = "approved"
    d["approvals"] = d["approvals"] + [{"version": d["glossary_version"], "date": "2026-11-12", "ref": ref}]
    return d


def _draft(raw=None, keys=("ui.none",)):
    """An approved glossary with some terms back to `proposed` (a term added after the approval)."""
    d = copy.deepcopy(raw or _approved())
    d["status"] = "draft"
    for k in keys:
        d["entries"][k] = {"en": d["entries"][k]["en"], "uk": d["entries"][k]["uk"], "src": "proposed"}
    return d


def test_the_glossary_file_keeps_its_rules():
    base = _approved()
    assert Glossary(base).approved and Glossary(RAW_GLOSSARY).status == "draft"
    for key, change, msg in [
        ("ui.none", {"src": "nowhere"}, "src must be"),
        ("ui.none", {"src": "prompt", "ref": None}, "names where"),
        ("ui.none", {"uk": ""}, "non-empty"),
        ("ui.banner_draft", {"uk": "ЧЕРНЕТКА"}, "same placeholders"),
        ("ui.none", {"extra": 1}, "unknown fields"),
        ("ui.none", {"ref": "decision 2026-11-11, item 9"}, "must name an approval"),
    ]:
        bad = copy.deepcopy(base)
        bad["entries"][key].update(change)
        with pytest.raises(GlossaryError, match=msg):
            Glossary(bad)
    with_proposed = _draft()
    with_proposed["status"] = "approved"
    with pytest.raises(GlossaryError, match="no proposed entries"):
        Glossary(with_proposed)
    newer = copy.deepcopy(base)
    newer["glossary_version"] = "9.9.9"
    with pytest.raises(GlossaryError, match="approval of version 9.9.9"):
        Glossary(newer)
    unproposed = copy.deepcopy(base)
    unproposed["status"] = "draft"
    with pytest.raises(GlossaryError, match="draft glossary has proposed"):
        Glossary(unproposed)
    for approvals in ([{"version": "0.1.0", "date": "2026-11-12"}], {"version": "0.1.0"}):
        malformed = copy.deepcopy(base)
        malformed["approvals"] = approvals
        with pytest.raises(GlossaryError, match="approval"):
            Glossary(malformed)
    draft = Glossary(_draft())
    assert draft.status == "draft" and draft.proposed() == ["ui.none"] and draft.approvals


# ---------------------------------------------------------------- what every report says

def test_every_report_carries_the_fixed_blocks(findings):
    for lang in ("uk", "en"):
        text, page = report_text(findings, lang), report_html(findings, lang)
        for block in (findings["disclaimer"][lang], findings["laterality_notice"][lang],
                      findings["out_of_scope_notice"][lang], GLOSSARY.get("ui.red_flags_not_assessed").__dict__[lang],
                      GLOSSARY.get("text.intended_use").__dict__[lang]):
            assert block in text
            assert block.replace("'", "&#x27;") in page
        assert f'<html lang="{lang}">' in page
    assert "Результат автоматичного аналізу. Висновок формує лікар." in findings["report_text"]["uk"]


def test_a_report_is_a_draft_until_the_review_is_done_and_every_side_confirmed(findings):
    assert [c for c, _ in draft_reasons(findings)] == ["review_status", "no_reviewer", "side_unconfirmed"]
    page = report_html(findings, "uk")
    assert 'class="draft synthetic"' in page and 'class="watermark"' in page and "ЧЕРНЕТКА" in page
    final = _final(findings)
    assert draft_reasons(final) == []
    for lang in ("uk", "en"):
        doc = build_document(final, lang, GLOSSARY)
        assert not doc.draft and doc.watermark == ""
        assert not any(getattr(i, "kind", "") == "banner_draft" for i in doc.items)
        assert 'class="watermark"' not in report_html(final, lang)
    one = copy.deepcopy(final)
    one["joints"][1]["laterality_confirmed"] = False
    one["review"]["items"] = [d for d in one["review"]["items"] if (d["joint"], d["item"]) != ("L", "laterality")]
    assert draft_reasons(one) == [("side_unconfirmed", ["L"])]
    assert "бік не підтверджено лікарем: Лівий СНЩС (L)" in report_html(one, "uk")
    assert "бік не підтверджено лікарем: Лівий СНЩС (L)".upper() in report_text(one, "uk")
    nobody = copy.deepcopy(final)
    nobody["review"]["reviewer"] = "  "
    assert draft_reasons(nobody) == [("no_reviewer", None)]
    edited = copy.deepcopy(final)
    edited["review"]["status"] = "edited"
    edited["review"]["items"][1].update(decision="rejected", comment="synthetic reason")
    assert draft_reasons(edited) == []
    undecided = copy.deepcopy(final)
    del undecided["review"]["items"][2]                    # an item without a decision under status accepted
    gone = (undecided["joints"][0]["side"], reviewable_items(undecided["joints"][0])[2])
    assert draft_reasons(undecided) == [("items_without_decision", [gone])]
    assert gone == ("R", "disc_open")
    assert "немає рішення лікаря щодо: Правий СНЩС (R): Відкритий рот (максимальне відкривання)" \
        in report_html(undecided, "uk")
    rejected = copy.deepcopy(final)
    rejected["review"]["status"] = "rejected"
    with pytest.raises(ReportRefused):
        report_text(rejected, "uk")


def test_synthetic_findings_say_so_and_real_ones_do_not(findings):
    assert findings["synthetic"] is True
    banner = {lang: GLOSSARY.get("ui.banner_synthetic").__dict__[lang] for lang in ("uk", "en")}
    for lang in ("uk", "en"):
        assert banner[lang].upper() in report_text(findings, lang) and banner[lang] in report_html(findings, lang)
    real = copy.deepcopy(findings)
    real["synthetic"] = False
    for lang in ("uk", "en"):
        assert banner[lang].upper() not in report_text(real, lang) and banner[lang] not in report_html(real, lang)
    unlabelled = copy.deepcopy(findings)
    del unlabelled["synthetic"]
    assert validation_errors("findings", unlabelled)
    assert A.build_findings(EX.synthetic_study(), [], RULES, now=EX.FIXED_NOW, record_git_sha=False)["synthetic"] is False


def test_the_glossary_banner_counts_the_terms_of_the_page_that_await_approval(findings):
    def banners(doc):
        return [i.text for i in doc.items if getattr(i, "kind", "") == "banner_glossary"]

    approved = build_document(findings, "uk", Glossary(_approved()))
    assert banners(approved) == [] and approved.proposed_terms == []
    assert approved.footer[1] == "Глосарій 0.3.0 (затверджено лікарем)"
    draft = build_document(findings, "uk", Glossary(_draft(keys=("ui.none", "ui.dash", "ui.software"))))
    assert draft.proposed_terms == ["ui.dash", "ui.none", "ui.software"]
    assert banners(draft) == ["Терміни звіту взято з глосарію 0.3.0, який лікар ще не затвердив "
                              "(запропонованих нами термінів: 3)."]
    assert "чернетка" in draft.footer[1]
    unused = build_document(findings, "uk", Glossary(_draft(keys=("value.osseous_finding.type.osteophyte",))))
    assert banners(unused) == [] and unused.proposed_terms == []          # a draft term this page does not show
    assert "чернетка" in unused.footer[1]
    packaged = build_document(findings, "uk", GLOSSARY)
    assert packaged.proposed_terms == ["ui.col_decision"] and len(banners(packaged)) == 1


def test_a_code_the_glossary_does_not_name_stops_the_report(findings, tmp_path):
    bad = copy.deepcopy(findings)
    bad["joints"][0]["disc_closed"]["reasons"].append("zz_not_a_code")
    bad["joints"][1]["dc_tmd_candidates"][0]["note"] = "Some new note."
    with pytest.raises(GlossaryGap) as err:
        report_text(bad, "uk")
    assert err.value.keys == ["reason.zz_not_a_code", "text:Some new note."]
    src = tmp_path / "f.json"
    src.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
    assert cli_main(["report", str(src), "--out", str(tmp_path / "out")]) == 6
    assert not (tmp_path / "out").exists()


def test_every_category_shows_its_measurements_and_rules(findings):
    for lang, translation in (("uk", "14,2"), ("en", "14.2")):
        text = report_text(findings, lang)
        for j in findings["joints"]:
            for name in ("disc_closed", "disc_open", "direction", "effusion", "bone_marrow", "osseous"):
                for tr in j[name]["rule_trace"]:
                    assert tr["rule_id"] in text and tr["source"] in text
        assert "48°" in text and "38°" in text and translation in text and "10:24" in text
    uk = report_text(findings, "uk")
    assert "зміщення диска з вправленням [disc displacement with reduction (DDwR)]" in uk
    assert "Вправлення: є" in uk                                   # a field's own word before the shared "так"
    assert "Інтермітивний блок — клінічний критерій; не оцінювався." in uk       # fixed texts translated
    en = report_text(findings, "en")
    assert "disc displacement with reduction (DDwR)" in en and "[" not in en.split("Technical details")[0]


def test_the_evidence_comes_before_the_systems_result(findings):
    for lang in ("uk", "en"):
        doc = build_document(findings, lang, GLOSSARY)
        tables = [t for s in doc.items if hasattr(s, "items") for t in s.items
                  if getattr(t, "caption", None) == GLOSSARY.get("ui.items_caption").__dict__[lang]]
        assert len(tables) == 2
        header = tables[0].header
        T = GLOSSARY.get
        evidence, result = header.index(T("ui.col_evidence").__dict__[lang]), header.index(T("ui.col_result").__dict__[lang])
        assert evidence < result
        disc = tables[0].rows[0]
        assert disc[0] == T("field.disc_closed").__dict__[lang]
        assert "48°" in disc[evidence] and "48°" not in disc[result]
        assert T("value.disc_closed_category.displaced").__dict__[lang] in disc[result]
        assert "DCS-03" in disc[header.index(T("ui.col_rules").__dict__[lang])]


def test_the_page_is_self_contained_and_escapes_what_it_shows(findings):
    f = _final(findings)
    f["review"]["status"] = "edited"
    f["review"]["reviewer"] = "<b>dr</b>"
    f["review"]["edits"] = [{"path": "joints/0/effusion/larheim", "old": "moderate", "new": "marked",
                             "comment": "<script>alert(1)</script>"}]
    page = report_html(f, "uk")
    assert "<script" not in page and "&lt;script&gt;alert(1)&lt;/script&gt;" in page and "&lt;b&gt;dr&lt;/b&gt;" in page
    for outside in ("http://", "https://", " src=", "<link", "@import", "url("):
        assert outside not in page
    assert "marked" in report_text(f, "en") and "Зміни, внесені лікарем" in report_text(f, "uk")


def test_report_text_is_derived_and_names_its_findings(findings):
    plain = copy.deepcopy(findings)
    plain["report_text"] = {"uk": None, "en": None}
    filled = fill_report_text(plain)
    assert validation_errors("findings", filled) == []
    assert filled["report_text"]["uk"] == report_text(plain, "uk") == findings["report_text"]["uk"]
    assert findings_digest(filled) == findings_digest(plain)
    assert findings_digest(plain) in filled["report_text"]["en"]
    changed = copy.deepcopy(plain)
    changed["joints"][0]["effusion"]["larheim"] = "marked"
    assert findings_digest(changed) != findings_digest(plain)
    assert report_html(plain, "en") == report_html(plain, "en")     # deterministic


def _every_branch(findings):
    """The example findings with every optional part of the report filled (still schema-valid)."""
    f = _final(findings)
    f.update(models={"disc_seg": "0.0.1"})        # red_flags_assessed is always false (findings 0.12.0)
    f["software"]["git_sha"] = "0" * 40
    f["study"].update(patient_age_years=15.0, pediatric_mode="yes", ood_flags=["vendor_unvalidated"],
                      limitations=["mouth_state_inferred_from_order", "single_joint_or_side_unresolved"])
    f["study"]["quality"] = {"status": "limited", "reasons": ["r_disc_closed:series_gate.fewer_than_3_slices",
                                                              "l_effusion:non_reference_sequence_only"]}
    j = f["joints"][0]
    j["laterality_confidence"] = 0.9
    j["red_flags"] = [{"type": "mass", "description": "free text", "contrast_recommended": True, "routing": "radiologist",
                       "evidence": []}]
    j["dc_tmd_candidates"].append({"diagnosis": "DJD", "subtype": None, "basis": "CBCT", "confidence": 0.5, "note": None})
    j["disc_closed"]["confidence"] = 0.8
    j["disc_closed"]["evidence"].append({"kind": "overlay", "series_ref": "se_x", "slice_index": 1, "slice_role": "lateral",
                                         "image_ref": "a" * 64 + ".png", "description": "free text"})
    s = j["disc_closed"]["per_slice"][0]
    s.update(pb_borderline=True, aspect_assumed_square=True, angles_assessable=False, condyle_radius_mm=4.0,
             shaefer_reference_point_lps_mm=[1.0, 2.0, 3.0], shaefer_reference_note="perpendicular_misses_condyle")
    j["morphology"].update(category="biconcave", perforation_suspected="no", fragmentation_suspected="unknown")
    j["retrodiscal"].update(signal="increased_t2", posterior_attachment_tear_suspected="unknown")
    j["effusion"].update(area_mm2=12.5, volume_mm3=30.0, sequence_used="T2")
    j["condyle_mobility"]["mobility"] = "not_assessable"
    j["osseous"].update(status="assessed", djd_category="djd", djd_grade=2, modality_basis="CBCT", cbct_recommended="no",
                        findings=[{"type": "surface_erosion", "location": "condyle", "size_mm": 2.5,
                                   "visible_in_two_orientations": True, "merged_with_erosion": True, "evidence_ref": "e1"}])
    j["wilkes_imaging_estimate"].update(status="assessed", stage="II")
    j["instrument_check"].update(result="submaximal", reasons=["mri_opening_submaximal_vs_jma"])
    j["limitations"] += ["series_not_processed:cross_series_mismatch", "param_pending:apex_tolerance_mm"]
    j["acceptance_eligible"], j["acceptance_exclusions"] = False, ["series_without_cross_series_partner"]
    f["review"].update(status="edited", edits=[{"path": "joints/0/effusion/larheim", "old": "moderate", "new": "marked",
                                                "comment": None}])
    return f


def test_every_part_of_the_report_renders_in_both_languages(findings):
    full = _every_branch(findings)
    assert validation_errors("findings", full) == []
    for lang in ("uk", "en"):
        text = report_text(full, lang)
        assert "a" * 64 + ".png" in text and "free text" in text and "apex_tolerance_mm" in text
    uk = report_text(full, "uk")
    assert "правий суглоб, позиція диска, закритий рот: серія не пройшла ворота якості: менше 3 зрізів" in uk
    assert "серію не оброблено: міжсерійна звірка виявила розбіжність у групі серій" in uk
    empty = copy.deepcopy(full)
    empty["joints"] = []
    assert [c for c, _ in draft_reasons(empty)] == ["no_joints"] and report_text(empty, "en")


def test_paediatric_cases_carry_the_notice(findings):
    child = copy.deepcopy(findings)
    child["study"]["pediatric_mode"] = "yes"
    notice = GLOSSARY.get("ui.pediatric_notice")
    assert notice.uk in report_text(child, "uk") and notice.uk not in report_text(findings, "uk")
    assert notice.en in report_text(child, "en")


def test_cli_report_writes_the_pages_and_refuses_what_it_must(findings, tmp_path):
    src = tmp_path / "f.json"
    src.write_text(json.dumps(findings, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    assert cli_main(["report", str(src), "--out", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["report.en.html", "report.uk.html", "tmj_findings.json"]
    written = json.loads((out / "tmj_findings.json").read_text(encoding="utf-8"))
    assert written["report_text"]["uk"] == report_text(findings, "uk") and not validation_errors("findings", written)
    bad = copy.deepcopy(findings)
    del bad["review"]
    src.write_text(json.dumps(bad), encoding="utf-8")
    assert cli_main(["report", str(src), "--out", str(tmp_path / "o1")]) == 1 and not (tmp_path / "o1").exists()
    rejected = copy.deepcopy(findings)
    rejected["review"].update(status="rejected", comment="synthetic reason")
    src.write_text(json.dumps(rejected), encoding="utf-8")
    assert cli_main(["report", str(src), "--out", str(tmp_path / "o2")]) == 5 and not (tmp_path / "o2").exists()
    unreasoned = copy.deepcopy(findings)
    unreasoned["review"]["status"] = "rejected"            # a rejection without its reason: invalid findings
    src.write_text(json.dumps(unreasoned), encoding="utf-8")
    assert cli_main(["report", str(src), "--out", str(tmp_path / "o4")]) == 1 and not (tmp_path / "o4").exists()
    with pytest.raises(ValueError, match="schema"):
        write_report(bad, tmp_path / "o3")
    src.write_text(json.dumps(findings, ensure_ascii=False), encoding="utf-8")
    cloud = tmp_path / "cloud"
    assert cli_main(["dataset", "cloud-init", str(cloud)]) == 0
    assert cli_main(["report", str(src), "--out", str(cloud / "r")]) == 5 and not (cloud / "r").exists()


def test_the_committed_examples_are_the_generated_ones(tmp_path):
    from tmjmri.report.keyimage import png_content_sha256

    paths = EX.write_examples(tmp_path)
    names = sorted(p.name for p in paths)
    assert "tmj_report.synthetic.uk.html" in names and "tmj_report.synthetic.en.html" in names
    committed = sorted(str(p.relative_to(ROOT / "examples")) for p in (ROOT / "examples").rglob("*") if p.is_file())
    assert committed == sorted(str(p.relative_to(tmp_path)) for p in paths)       # nothing stale left behind
    for p in paths:
        rel = p.relative_to(tmp_path)
        if p.suffix == ".png":       # an image is its pixels (the name): the compressor may differ elsewhere
            assert png_content_sha256((ROOT / "examples" / rel).read_bytes()) == png_content_sha256(p.read_bytes()) \
                == p.stem, rel
        elif p.suffix == ".html":    # a page embeds its images: compared with each image as its pixels' hash
            assert _pages_alike((ROOT / "examples" / rel).read_text(encoding="utf-8"), p.read_text(encoding="utf-8")), rel
        else:
            assert (ROOT / "examples" / rel).read_text(encoding="utf-8") == p.read_text(encoding="utf-8"), rel
    doc = json.loads((ROOT / "examples" / "tmj_findings.synthetic.json").read_text(encoding="utf-8"))
    assert doc["synthetic"] is True and doc["report_text"]["uk"] and not validation_errors("findings", doc)
