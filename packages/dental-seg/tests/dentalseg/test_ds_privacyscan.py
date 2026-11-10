"""NFR-07: the automated privacy scan of logs, reports, previews, archives and model metadata."""

from __future__ import annotations

import json
import zipfile

import numpy as np
import pytest
from PIL import Image, PngImagePlugin

from dentalseg.cli import main
from dentalseg.privacy import privacy_scan, scan_text

SECRET = "Petrenko"                       # stands for a raw file name / surname that only the clinic Mac knows


def test_findings_by_kind_and_place(tmp_path):
    d = tmp_path / "results"
    d.mkdir()
    (d / "doc.json").write_text(json.dumps({"scan_id": "AB12CD34_upper", "note": "scanned 2026-03-01"}))
    (d / "run.log").write_text("[step 1] environment   (20:39:12)\nok\n")
    (d / "clean.md").write_text("mIoU 0.8746, TIA 0.9538 on 600 scans\n")
    info = PngImagePlugin.PngInfo()
    info.add_text("Comment", f"render of {SECRET}_upper")
    Image.fromarray(np.zeros((4, 4, 3), np.uint8)).save(d / "preview.png", pnginfo=info)
    with zipfile.ZipFile(d / "results.zip", "w") as z:
        z.writestr("per_scan.csv", f"name,miou\n{SECRET.lower()}_lower,0.9\n")
        z.writestr("renders/AB12CD34_upper.png", b"not really a png")
    (d / f"{SECRET}_lower.txt").write_text("nothing\n")
    found = privacy_scan([d], deny_values=[SECRET, "x"])           # entries under 3 characters are ignored
    by = {(f["kind"], f["severity"]): [] for f in found}
    for f in found:
        by[(f["kind"], f["severity"])].append(f["where"])
    assert any("doc.json:1" in w for w in by[("date_or_time", "error")])          # an output: error
    assert any("run.log:1" in w for w in by[("date_or_time", "warning")])         # a log: warning
    priv = by[("private_identifier", "error")]
    assert any("preview.png (image metadata)" in w for w in priv) and any("results.zip!per_scan.csv" in w for w in priv)
    assert any("(file name)" in w for w in priv)
    assert any("results.zip!renders/AB12CD34_upper.png" in f["where"] and f["kind"] == "unreadable" for f in found)
    assert not any(SECRET.lower() in f["excerpt"].lower() for f in found)       # excerpts are masked
    assert not any("clean.md" in f["where"] for f in found)


def test_dates_in_model_metadata(tmp_path):
    torch = pytest.importorskip("torch")       # without torch a model file is reported unreadable, never skipped
    torch.save({"model": {}, "meta": {"licence_note": "Teeth3DS+ downloaded 28.10.2026"}}, tmp_path / "model.pt")
    found = privacy_scan([tmp_path])
    assert any("model.pt (model metadata)" in f["where"] and (f["kind"], f["severity"]) == ("date_or_time", "error")
               for f in found)


def test_cli_exit_codes(tmp_path, capsys):
    (tmp_path / "a.md").write_text("all fine\n")
    assert main(["privacy-scan", str(tmp_path)]) == 0
    (tmp_path / "b.json").write_text('{"t": "09:30:00"}')
    deny = tmp_path.parent / "deny.txt"
    deny.write_text(SECRET + "\n")
    assert main(["privacy-scan", str(tmp_path), "--deny", str(deny), "--out", str(tmp_path.parent / "p.md")]) == 2
    assert "1 errors" in (tmp_path.parent / "p.md").read_text()


def test_packaged_data_and_pilot_licence_note_carry_no_date():
    """Our own artefacts pass the scan: the packaged jaw model, and the licence note run 2-2 writes into the pilots'
    model metadata (the permission's date lives in docs/licenses.md, not in models or outputs)."""
    import re
    from pathlib import Path

    from dentalseg.privacy import scan_text

    root = Path(__file__).resolve().parents[2]
    assert [f for f in privacy_scan([root / "src" / "dentalseg" / "data"]) if f["severity"] == "error"] == []
    for script in ("runpod_phase2_run2.sh", "runpod_phase2_run3.sh"):          # the pilots, candidate B
        note = re.search(r'local note="([^"]+)"', (root / "scripts" / script).read_text()).group(1)
        assert "docs/licenses.md" in note and scan_text(note, "note", True) == [], script


def test_digit_runs_inside_digests_are_not_dates():
    """Pod run 2-2: five sha256 values in the leakage index looked like dates to the scan."""
    from dentalseg.privacy import scan_text

    line = "SYNTH0AB_upper,0f1e2d3c4b5a69ef20231105a4dc270c25a15cf0187b3e2,8388.70248"   # synthetic row
    assert scan_text(line, "index.csv", True) == []
    assert scan_text("model_20261115.pt", "x.json", True)[0]["kind"] == "date_or_time"
    assert scan_text("scan 15.11.2026 next to 0f1e2d3c4b5a6978a4dc27", "x.json", True)


def test_digits_after_a_decimal_point_are_not_dates():
    """Pod run 2-3: floats in the edge-case documents (-84.2038041735719) looked like dates to the scan. Digits after
    the point of a number are not a date; a date after a word, an underscore or with separators still is."""
    for line in ('"obb": [-19.775840985755313, -84.2038041735719]', "0.20191123, 1.5", "x = 4.1512345678;"):
        assert scan_text(line, "x.json", True) == [], line
    for line in ("file1.20261115", "scan_20261115.ply", "v1.2026-11-15", "taken 2026-11-15", "at 1699999999.5"):
        assert scan_text(line, "x.json", True), line
