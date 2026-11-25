"""The scan -> photo contract (photo audit P2-02; the platform's request ЗК-11), on the model of CONV-10.

dental-photo reads a scan segmented by dental-seg: the 2.0 document (``<scan_id>.json``) with the mesh dental-seg
read, its labelled export ``<scan_id>_segmented.ply``, or its v1 export (``<scan_id>.v1.json``). The packages meet
only through these files, as docs/architecture.md requires:
  * the photo module's table of dental-seg codes (``packages/dental-photo/config/seg_label_codes.csv``) reads every
    code of dental-seg's ``label_codes.csv`` as dental-seg's own v1 down-mapping does: a tooth stays its number, a
    region that goes to gingiva is gingiva, everything that goes to 99 is not a tooth, and 211-248 are supernumerary;
  * a synthetic scan with an attachment, regions, an artifact, an unknown patch and a supernumerary tooth is put
    through ``dentalseg``'s pipeline with a stand-in network that returns those codes (PLY, and an STL that
    dental-seg welds); the photo module, in its own environment, measures from each of dental-seg's files exactly
    what it measures from the labels themselves; a scan dental-seg refuses (a declared mixed dentition) is not used.
The second test needs dental-photo's own environment (``cd packages/dental-photo && uv venv && uv pip install -e
".[dev]"``) and is skipped without it."""

import csv
import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SEG_CODES = ROOT / "packages/dental-seg/src/dentalseg/schemas/label_codes.csv"
PHOTO_CODES = ROOT / "packages/dental-photo/config/seg_label_codes.csv"
PHOTO_PY = ROOT / "packages/dental-photo/.venv/bin/python"


def _rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_photo_reads_every_dental_seg_code_as_dental_seg_defines_it():
    seg = {int(r["code"]): r for r in _rows(SEG_CODES)}
    photo = {int(r["code"]): r["role"] for r in _rows(PHOTO_CODES)}
    assert sorted(photo) == sorted(seg), (sorted(set(seg) ^ set(photo)))
    for code, r in seg.items():
        v1 = int(r["v1_code"])
        if 211 <= code <= 248:
            want = "supernumerary"
        elif r["kind"] == "tooth":
            assert v1 == code, code
            want = "tooth"
        elif v1 == 0:
            want = "gingiva"
        else:
            assert v1 == 99, code
            want = "other"
        assert photo[code] == want, (code, r["kind"], r["name"], photo[code])


# --- dental-seg's pipeline into the photo module ----------------------------------------------------------------------
MAKE = r"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path("packages/dental-photo/tests/stl").resolve()))
from test_stl_synthetic import build_jaw
from test_seg2 import coded, write_ply
from photoanalysis.stl import write_stl
from photoanalysis.stl.seg2 import code_roles
out = Path(sys.argv[1])
roles = code_roles()
v1 = lambda c: int(c) if roles[int(c)] == "tooth" else (0 if roles[int(c)] == "gingiva" else 99)
made = {}
for name, gap in (("SYNTHPLY", 0.0), ("SYNTHSTL", 0.2)):
    up, lo = build_jaw("upper", gap=gap), build_jaw("lower", gap=gap)
    for jaw, mesh, codes in (("upper", up, coded(up)), ("lower", lo, lo.labels)):
        stem = f"{name}_{jaw}"
        write_ply(out / f"truth_{stem}.ply", mesh.vertices, mesh.faces)
        (out / f"truth_{stem}.json").write_text(json.dumps({"jaw": jaw, "labels": [v1(c) for c in codes]}))
        if name == "SYNTHPLY":
            write_ply(out / f"{stem}.ply", mesh.vertices, mesh.faces)
        else:
            write_stl(out / f"{stem}.stl", mesh.vertices, mesh.faces)
        made[stem] = {"codes": [int(c) for c in codes], "vertices": mesh.vertices.tolist()}
(out / "made.json").write_text(json.dumps(made))
"""

MEASURE = r"""
import json, sys
from pathlib import Path
from photoanalysis.pipeline.scan_facts import scan_input_from_files
d = Path(sys.argv[1])
def measure(up_mesh, up_labels, lo_mesh, lo_labels):
    scan, audit = scan_input_from_files(d / up_mesh, d / up_labels, d / lo_mesh, d / lo_labels, scan_id="S")
    f = scan.facts
    return {"widths": None if scan.widths is None else [scan.widths.width_11_mm, scan.widths.width_21_mm,
                                                        scan.widths.sigma_mm],
            "crowns": {str(k): v[0] for k, v in sorted(scan.crowns.items())}, "side_check": f.side_check,
            "occlusion": [f.occlusion_verified, f.occlusion_reason], "midline": f.lower_to_upper_midline_mm,
            "not_usable": f.not_usable, "supernumerary_near": f.supernumerary_near}
print(json.dumps({k: measure(*v) for k, v in json.loads(sys.argv[2]).items()}))
"""


class StandIn:
    """A stand-in network: the codes the scan was made with - by vertex for a PLY (dental-seg keeps its vertices), by
    position for an STL that dental-seg welded (its teeth are apart, so no position is shared by two teeth)."""

    def __init__(self, vertices, codes, V, F):
        from scipy.spatial import cKDTree

        from alignerseg.canonical import estimate_frame

        vertices, V = np.asarray(vertices), np.asarray(V)
        if len(V) == len(vertices) and np.abs(V - vertices).max() < 1e-4:
            nearest = np.arange(len(V))
        else:
            dist, nearest = cKDTree(vertices).query(V)
            assert dist.max() < 1e-4
        self.labels, self.frame = np.asarray(codes)[nearest], estimate_frame(V, F)

    def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
        teeth = [{"fdi": int(c), "confidence": 0.99} for c in np.unique(self.labels) if 11 <= c <= 48]
        return {"labels": self.labels.copy(), "frame": self.frame,
                "report": {"teeth": teeth, "auto_fixes": [], "flags": [], "orientation": dict(self.frame.quality)}}


def _photo(script, *args):
    proc = subprocess.run([str(PHOTO_PY), "-c", script, *map(str, args)], cwd=ROOT, capture_output=True, text=True,
                          timeout=600)
    assert proc.returncode == 0, proc.stderr[-3000:]
    return proc.stdout


@pytest.mark.skipif(not PHOTO_PY.exists(), reason="dental-photo has no environment (CLAUDE.md rule 9)")
def test_a_scan_through_dentalseg_is_measured_by_photo_as_its_own_labels(tmp_path):
    from alignerseg.io import load_mesh
    from dentalseg import pipeline as PL

    _photo(MAKE, tmp_path)
    made = json.loads((tmp_path / "made.json").read_text())
    for stem, m in made.items():
        mesh = tmp_path / (f"{stem}.ply" if stem.startswith("SYNTHPLY") else f"{stem}.stl")
        loaded = load_mesh(mesh)
        net = StandIn(m["vertices"], m["codes"], loaded.vertices, loaded.faces)
        doc = PL.predict_scan(net, mesh, tmp_path / "seg", meshes=stem.startswith("SYNTHPLY"))
        assert not [f for f in doc["quality"]["flags"] if f["severity"] == "refuse"], doc["quality"]["flags"]
    # dental-seg refuses a declared mixed dentition: a refusal document for the same upper scan
    refusal = PL.predict_scan(None, tmp_path / "SYNTHPLY_upper.ply", tmp_path / "refused", dentition="mixed")
    assert refusal["meta"]["deferred_reason"] and not refusal["teeth"]

    s = "seg/"
    runs = {
        "truth": ["truth_SYNTHPLY_upper.ply", "truth_SYNTHPLY_upper.json",
                  "truth_SYNTHPLY_lower.ply", "truth_SYNTHPLY_lower.json"],
        "document": ["SYNTHPLY_upper.ply", s + "SYNTHPLY_upper.json", "SYNTHPLY_lower.ply", s + "SYNTHPLY_lower.json"],
        "segmented_export": [s + "SYNTHPLY_upper_segmented.ply", s + "SYNTHPLY_upper.json",
                             s + "SYNTHPLY_lower_segmented.ply", s + "SYNTHPLY_lower.json"],
        "v1_export": ["SYNTHPLY_upper.ply", s + "SYNTHPLY_upper.v1.json", "SYNTHPLY_lower.ply",
                      s + "SYNTHPLY_lower.v1.json"],
        "truth_stl": ["truth_SYNTHSTL_upper.ply", "truth_SYNTHSTL_upper.json",
                      "truth_SYNTHSTL_lower.ply", "truth_SYNTHSTL_lower.json"],
        "document_stl": ["SYNTHSTL_upper.stl", s + "SYNTHSTL_upper.json", "SYNTHSTL_lower.stl",
                         s + "SYNTHSTL_lower.json"],
        "refused": ["SYNTHPLY_upper.ply", "refused/SYNTHPLY_upper.json", "SYNTHPLY_lower.ply",
                    s + "SYNTHPLY_lower.json"],
    }
    got = json.loads(_photo(MEASURE, tmp_path, json.dumps(runs)))
    truth = got["truth"]
    assert truth["widths"] and truth["side_check"] is True and truth["occlusion"][0] is True, truth
    for k in ("document", "segmented_export", "v1_export"):
        for field in ("widths", "crowns", "side_check", "occlusion", "midline", "not_usable"):
            assert got[k][field] == truth[field], (k, field, got[k][field], truth[field])
    assert got["document"]["supernumerary_near"] == got["segmented_export"]["supernumerary_near"] == [17]
    assert got["v1_export"]["supernumerary_near"] == []            # v1 folds 217 into 99: the position is lost
    a, b = got["document_stl"], got["truth_stl"]                   # float32 corners welded: equal within 1e-6 mm
    assert a["widths"] == pytest.approx(b["widths"], abs=1e-6) and a["crowns"] == pytest.approx(b["crowns"], abs=1e-6)
    assert (a["side_check"], a["occlusion"]) == (b["side_check"], b["occlusion"]) and b["widths"]
    assert (a["midline"] is None) == (b["midline"] is None)
    if a["midline"] is not None:
        assert a["midline"] == pytest.approx(b["midline"], abs=1e-6)
    r = got["refused"]
    assert r["widths"] is None and r["crowns"] == {} and r["midline"] is None
    assert r["not_usable"] == ["upper refused: primary_permanent_ambiguous", "upper deferred: primary_or_supernumerary"]
