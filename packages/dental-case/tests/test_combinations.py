"""Every combination of modalities × every sub-variant row gives a valid case (PLT-COMB-01, PLT-SYN-01).

The 63 non-empty combinations of the six modalities, each with every value of the sub-variant rows that apply
to its modalities (synthetic.VARIANTS: jaws and bite registration of the scans, the dental-ct run, the
cephalogram's age, the photo sets, the face-scan state) and the three states of the clinician's declarations.
On every case the invariants below hold.
"""
from __future__ import annotations

import itertools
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
WHOLE = capabilities.WHOLE_RESULT_BLOCKS
NUMBERED = {r["id"] for r in capabilities.matrix()["outputs"] if r.get("needs_clinical")}
FIXTURE_NAMES = {e["file"].rsplit("/", 1)[1] for e in
                 __import__("json").loads((MODULE_FIXTURES / "fixtures.json").read_text())["files"]}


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
            continue
        assert o["validation"] == "not_validated" and {"not_validated_notice", "synthetic_data"} <= set(o["notices"])
        for rid in o["sources"]:
            r = results[rid]
            assert r["accepted"] and r["refusal"] is None and r["review"] != "rejected"
            assert not any(b.startswith(WHOLE) for b in r["module_blocks"])
            # PLT-ADP-04: every block of a source is on the output, verbatim after the result's id
            assert {f"{rid}:{b}" for b in r["module_blocks"]} <= set(o["module_blocks"])
        if row["id"] in NUMBERED:
            assert v["clinical"] == "adult", (row["id"], v)     # no numbers without declarations, none for a child
    assert capabilities.clinical_view(doc) == []                  # nothing is validated on the clinic's data
    if v["clinical"] == "none":
        assert doc["contradictions"] == []
    for r in doc["module_results"]:
        assert r["path"].rsplit("/", 1)[1] not in FIXTURE_NAMES   # the intake's names, never an export's own
    if "face_scan" in combo:
        face = next(s for s in doc["studies"] if s["modality"] == "face_scan")
        assert face["face_scan_state"] == v["face_state"] and face["result_ids"] == []


def test_every_combination_and_sub_variant_gives_a_valid_case(tmp_path):
    n = 0
    seen_reasons = set()
    for combo, v in variants():
        where = tmp_path / f"case{n}"
        doc = synthetic.make_case(where, combo, link=True, write=False, **v)
        check(doc, combo, v)
        seen_reasons |= {o.get("reason") for o in doc["outputs"]}
        shutil.rmtree(where)
        n += 1
    assert n == 3 * (5 * 5 * 3 * 2 * 4 * 5) - 3                  # 3 declarations × (1 + values) per modality
    # every path of assess() was taken somewhere
    assert seen_reasons >= {None, "data_missing", "no_module", "not_available_in_module_version",
                            "not_implemented_in_this_version", "module_blocked", "awaiting_clinician",
                            "contradiction_unresolved"}


def test_the_63_combinations_with_the_default_variant_are_stored_as_documents(tmp_path):
    for i, combo in enumerate(synthetic.all_combinations()):
        doc = synthetic.make_case(tmp_path / f"c{i}", combo, link=True)
        assert case.problems(case.load(tmp_path / f"c{i}" / "case.json")) == []
        assert doc["case_version"] == 1
    assert i + 1 == 63
