"""Every combination of modalities × every sub-variant row gives a valid case (PLT-COMB-01, PLT-SYN-01).

The 63 non-empty combinations of the six modalities, each with every value of the sub-variant rows that apply
to its modalities (synthetic.VARIANTS: jaws and bite registration of the scans, the dental-ct run, the
cephalogram's age, the photo sets, the face-scan state) and the four states of the clinician's declarations;
then each combination once more with a damaged file at intake. On every case the invariants of `check` hold.
"""
from __future__ import annotations

import itertools
import json
import re
import shutil

from dentalcase import capabilities, case, synthetic

from conftest import MODULE_FIXTURES

DIMENSIONS = {"intraoral_scan": [{"jaws": "both", "bite": True}, {"jaws": "both", "bite": False},
                                 {"jaws": "upper"}, {"jaws": "lower"}],
              "cbct": [{"ct": v} for v in synthetic.VARIANTS["ct"]],
              "ceph": [{"ceph": v} for v in synthetic.VARIANTS["ceph"]],
              "tmj_mri": [{}],
              "photo": [{"photo": v} for v in synthetic.VARIANTS["photo"]],
              "face_scan": [{"face_state": v} for v in synthetic.VARIANTS["face_state"]]}
NUMBERED = {r["id"] for r in capabilities.matrix()["outputs"] if r.get("needs_clinical")}
FIXTURE_NAMES = {e["file"].rsplit("/", 1)[1]
                 for e in json.loads((MODULE_FIXTURES / "fixtures.json").read_text())["files"]}
RESULT_ID = re.compile(r"^dental-(?:seg|ct|ceph|tmj-mri|photo|face):[0-9]+:")


def platform_or_module(c: str) -> bool:
    """A code follows a result id (the module's own) or is one of the platform's own (a glossary term)."""
    name = c.split("=", 1)[0]
    return bool(RESULT_ID.match(c)) or any(name == p or name.startswith(p + ".") for p in capabilities.PLATFORM_CODES)


def variants():
    for combo in synthetic.all_combinations():
        for parts in itertools.product(*(DIMENSIONS[m] for m in combo)):
            for clinical in synthetic.VARIANTS["clinical"]:
                v = {"clinical": clinical}
                for p in parts:
                    v.update(p)
                yield combo, v


def check(doc: dict, combo: tuple, v: dict) -> None:
    assert case.problems(doc) == []
    rows = capabilities.matrix()["outputs"]
    out = {o["output_id"]: o for o in doc["outputs"]}
    assert list(out) == [r["id"] for r in rows]
    results = {r["result_id"]: r for r in doc["module_results"]}
    for row in rows:
        o = out[row["id"]]
        missing = [m for m in row["requires"] if m not in combo]
        missing_any = [g for g in row.get("requires_any", []) if not set(g) & set(combo)]
        if missing or missing_any:
            assert o["reason"] == "data_missing", (row["id"], o)
            continue
        if o["assessment"] != "available":
            # every code is the platform's own (a glossary term) or follows a result id (the module's own)
            for c in o["codes"]:
                assert platform_or_module(c), (row["id"], c)
            continue
        assert o["validation"] == "not_validated" and {"not_validated_notice", "synthetic_data"} <= set(o["notices"])
        sources = [results[rid] for rid in o["sources"]]
        assert o["mode"] == ("clinical" if all(r["mode"] == "clinical" for r in sources) else "research")
        assert ("research_mode" in o["notices"]) == (o["mode"] == "research")
        for r in sources:
            assert r["accepted"] and r["refusal"] is None and r["review"] != "rejected"
            assert r["whole_result_blocked"] is False and not r["module_contradictions"]
            # PLT-ADP-04: every block of a source is on the output, verbatim after the result's id
            assert {f"{r['result_id']}:{b}" for b in r["module_blocks"]} <= set(o["module_blocks"])
        if row.get("available_only_synthetic"):
            assert all(r["synthetic"] is True for r in sources)
        if row["id"] == "smile_face_frontal":
            assert any(c.startswith("images.view_type=eo_frontal") for r in sources for c in r["contents"])
        for c in o["platform_blocks"]:
            assert platform_or_module(c), (row["id"], c)
        if row["id"] in NUMBERED and v["clinical"] != "adult":
            # no tooth number without the declarations, none for a child declared mixed
            assert "numbers_withheld" in o["notices"] and o["platform_blocks"], (row["id"], v)
        # the platform's blocks: the numbers it withholds (declarations, contradictions, a registration the
        # inventory leaves out), and the registrations of a merged output short of the geometric level or of the
        # inventory not placed (phase 2: `:link=`, `:level=`, `:teeth_...=`), each with its notice
        limits = [c for c in o["platform_blocks"]
                  if c.startswith("registration=") and re.search(r":(link|level|teeth_[a-z_]+)=", c)]
        # phase 4: what the platform says of each face scan (its scale, its surface, its frame, its link's level)
        limits += [c for c in o["platform_blocks"]
                   if c.startswith("face=") and re.search(r":(scale|surface|frame|link|level)=", c)]
        withheld = [c for c in o["platform_blocks"] if c not in limits]
        assert ("numbers_withheld" in o["notices"]) == bool(withheld)
        assert ("scale_unverified" in o["notices"]) == any(c.startswith("face=") and ":scale=" in c
                                                           for c in o["platform_blocks"])
        assert ("approximate_link" in o["notices"]) == any(c.endswith(":level=approximate") or ":teeth_approximate=" in c
                                                           for c in o["platform_blocks"])
    assert capabilities.clinical_view(doc) == []                  # nothing is validated on the clinic's data
    if v["clinical"] == "none":
        assert doc["contradictions"] == []
    for r in doc["module_results"]:
        assert r["path"].rsplit("/", 1)[1] not in FIXTURE_NAMES   # the intake's names, never an export's own
    if "face_scan" in combo:
        # phase 4: the state is the accepted result's own; the surface is shown only with the result that names it
        face = next(s for s in doc["studies"] if s["modality"] == "face_scan")
        with_result = v["face_state"] in synthetic.FACE_STATES
        accepted = [r for r in doc["module_results"] if r["study_key"] == face["study_key"] and r["accepted"]]
        assert face["face_scan_state"] == (v["face_state"] if with_result and accepted else "unknown")
        assert len(face["result_ids"]) == (1 if with_result else 0) and len(face["attachments"]) == 1
        shown = [x for x in doc["views"] if x["study_key"] == face["study_key"]]
        assert len(shown) == len(accepted) and all(x["accepted"] and x["structure"] == "face" for x in shown)
        frame = next(f for f in doc["frames"] if f["frame_id"] == f"face:{face['study_key']}")
        assert frame["scale"] == "unverified" and frame["state"] == ("defined" if accepted else "not_defined")
        link = next(x for x in doc["links"] if x["link_id"] == f"face:{face['study_key']}")
        assert link["level"] == "semantic" and link["reasons"] == ["face_not_registered" if accepted else "no_result"]


def test_every_combination_and_sub_variant_gives_a_valid_case(tmp_path):
    n = 0
    seen = set()
    for combo, v in variants():
        where = tmp_path / f"case{n}"
        doc = synthetic.make_case(where, combo, link=True, write=False, **v)
        check(doc, combo, v)
        seen |= {o.get("reason") for o in doc["outputs"]}
        shutil.rmtree(where)
        n += 1
    # 4 declarations × (1 + its values) for each modality, less the empty combination
    assert n == 4 * (5 * 5 * 3 * 2 * 5 * 5) - 4
    for i, combo in enumerate(synthetic.all_combinations()):
        where = tmp_path / f"damaged{i}"
        doc = synthetic.make_case(where, combo, link=True, write=False, damaged=True)
        check(doc, combo, {"clinical": "adult", "face_state": "smile"})
        seen |= {o.get("reason") for o in doc["outputs"]}
        shutil.rmtree(where)
    # every path of assess() but the clinician's rejection was taken (that one: test_capabilities)
    assert seen >= {None, "data_missing", "not_available_in_module_version",
                    "not_implemented_in_this_version", "result_not_accepted", "module_refused", "module_blocked",
                    "contradiction_unresolved"}


def test_the_63_combinations_with_the_default_variant_are_stored_as_documents(tmp_path):
    for i, combo in enumerate(synthetic.all_combinations()):
        doc = synthetic.make_case(tmp_path / f"c{i}", combo, link=True)
        assert case.problems(case.load(tmp_path / f"c{i}" / "case.json")) == []
        assert doc["case_version"] == 1
    assert i + 1 == 63
