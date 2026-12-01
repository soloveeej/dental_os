"""The package as a leaf: what it imports, what it holds, what it promises (PLT-SEC-03 of the platform)."""
import ast
import json
import sys
import tomllib
from pathlib import Path

import yaml

import dentalface
from dentalface import params as P
from dentalface import register, scan

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "dentalface"
ALLOWED = {"numpy", "scipy", "jsonschema", "yaml", "dentalface"}
# no way out of the computer: nothing that opens a connection or starts another program
FORBIDDEN = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "poplib", "imaplib", "telnetlib", "xmlrpc",
             "requests", "httpx", "aiohttp", "subprocess", "multiprocessing", "webbrowser", "asyncio", "ctypes"}
OTHER_MODULES = {"dentalseg", "alignerseg", "dentalct", "dentalceph", "tmjmri", "photoanalysis", "dentalcase"}


def imports(path: Path) -> set[str]:
    out = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            out.add(node.module.split(".")[0])
    return out


def test_the_package_imports_only_its_declared_libraries_and_no_other_module_of_the_repository():
    files = sorted(SRC.rglob("*.py"))
    assert len(files) >= 8
    for f in files:
        found = imports(f)
        assert not found & FORBIDDEN, (f.name, found & FORBIDDEN)
        assert not found & OTHER_MODULES, (f.name, found & OTHER_MODULES)
        third_party = {m for m in found if m not in sys.stdlib_module_names}
        assert third_party <= ALLOWED, (f.name, third_party - ALLOWED)


def test_the_package_keeps_no_scan_no_image_and_no_pod_script():
    kept = [p for p in ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts
            and ".pytest_cache" not in p.parts and not any(part.endswith(".egg-info") for part in p.parts)]
    assert kept
    for p in kept:
        assert p.suffix.lower() not in {".ply", ".stl", ".obj", ".png", ".jpg", ".jpeg", ".zip", ".npz"}, p.name
        assert "runpod" not in p.name.lower() and p.suffix != ".sh", p.name


def test_the_version_the_parameters_and_the_schemas_hold():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == dentalface.__version__ and project["name"] == "dental-face"
    p = P.load()
    assert set(p.values) == set(P.NAMES) and len(p.sha256) == 64
    raw = yaml.safe_load(P.FILE.read_text(encoding="utf-8"))
    assert "not validated" in raw["status"]
    for name in ("face_scan.v1", "face_registration.v1", "face_pairs.v1", "face_region.v1"):
        schema = json.loads((SRC / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))
        assert schema["additionalProperties"] is False and schema["$id"] == f"dental-face/{name}"
        scan.validator(f"{name}.schema.json")


def test_a_damaged_parameter_file_is_refused(tmp_path):
    raw = yaml.safe_load(P.FILE.read_text(encoding="utf-8"))
    for change in ({"band_final_fraction": 0.5}, {"mirror_ratio": 1.5}, {"pairs_min": 2}, {"min_points": -1}):
        doc = json.loads(json.dumps(raw))
        for k, v in change.items():
            doc["parameters"][k]["value"] = v
        assert P.problems(doc), change
    doc = json.loads(json.dumps(raw))
    doc["parameters"]["made_up"] = {"value": 1, "what": "x"}
    assert P.problems(doc)
    del raw["parameters"]["seed"]
    assert P.problems(raw)


def test_every_region_is_named_from_a_source_and_every_output_says_research():
    for name, r in register.REGIONS.items():
        assert "doi:" in r["source"] and r["uk"] and r["en"], name
    assert dentalface.INTENDED_USE.startswith("Research use only")
    assert scan.NOTICES["research"][1].startswith("Research use only")
