"""Write the result examples (schemas/examples/) from the synthetic cases of `photoanalysis.testing`.

Audit 17.11.2026, P1-02: the hand-written examples showed what the module never gives (L1 `ok` with photo and scan
41 days apart, norms marked verified). The examples are now results of the pipeline itself, so they pass the same
checks as any result (`validate_result` with the texts) and stay in step with the code; the contract test
`test_examples_are_the_generated_ones` compares the files with a fresh run.

    python scripts/make_examples.py          # rewrites schemas/examples/*.json
"""
from __future__ import annotations

import copy
import json
import pathlib
import sys
import uuid
from datetime import datetime, timezone

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "schemas" / "examples"
NOW = datetime(2090, 1, 1, 9, 0, tzinfo=timezone.utc)   # synthetic date (repository rule: years 2090-2099)


def _stable(doc: dict) -> dict:
    """The fields that differ between two runs of the same case."""
    doc["audit"]["run_id"] = str(uuid.uuid5(uuid.NAMESPACE_URL, f"photoanalysis-example:{doc['case_id']}"))
    doc["audit"]["duration_ms"] = 0
    return doc


def full_example() -> dict:
    """Five images: the four frontal views of the synthetic case and a buccal photo whose side nobody confirmed
    (parity undetermined); the scan of the same visit with a lower midline that contradicts the IO photo."""
    from photoanalysis.analyzers.crosscheck.checks import ScanFacts
    from photoanalysis.analyzers.view.models import DoctorView
    from photoanalysis.core.types import NormalizedImage, PatientContext
    from photoanalysis.pipeline.run import ImageInput, run_case
    from photoanalysis.testing import synthetic_case

    case, _ = synthetic_case("case_example_01")
    rng = np.random.default_rng(5)
    buccal = NormalizedImage("img_buccal", rng.integers(60, 200, (900, 1200, 3), dtype=np.uint8), "0" * 64)
    case.images.append(ImageInput(b"", "buccal.jpg", image_id="img_buccal", normalized=buccal, capture_day=0,
                                  view_hint=DoctorView("io_buccal", "right", "both")))
    case.scan.facts = ScanFacts(scan_id="SYNTH_upper", scan_day=0, occlusion_verified=True,
                                lower_to_upper_midline_mm=1.0, width_11_mm=case.scan.widths.width_11_mm,
                                side_check=True)
    case.patient = PatientContext(age_years=29, sex="female", has_stl=True)
    res = run_case(case, now=NOW)
    assert res.problems == [], res.problems
    return _stable(res.result)


def compact_example() -> dict:
    """Three images (smile, lips apart, IO frontal), as the specification's example 8.2."""
    from photoanalysis.pipeline.run import run_case
    from photoanalysis.testing import synthetic_case

    case, _ = synthetic_case("case_example_02")
    case.images = [i for i in case.images if i.image_id != "img_rest"]
    case.annotations.pop("img_rest", None)
    case.head_poses.pop("img_rest", None)
    res = run_case(case, now=NOW)
    assert res.problems == [], res.problems
    return _stable(res.result)


EXAMPLES = {"mvp-case-example.json": full_example, "mvp-case-example.compact.json": compact_example}


def render(doc: dict) -> str:
    """Indented JSON with every list of numbers (points, matrices rows, intervals) on one line."""
    import re

    text = json.dumps(doc, ensure_ascii=False, indent=1)
    scalar = r'(?:-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|null|true|false)'
    flat = re.compile(r"\[\s*(" + scalar + r"(?:,\s*" + scalar + r")*)\s*\]")
    text = flat.sub(lambda m: "[" + ", ".join(x.strip() for x in m.group(1).split(",")) + "]", text)
    return text + "\n"


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "src"))
    for name, build in EXAMPLES.items():
        (OUT / name).write_text(render(build()), encoding="utf-8")
        print(OUT / name)
