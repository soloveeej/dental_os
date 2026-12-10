"""Collect every numeric leaf (key path pattern -> sample values) of the JSON files of blocked output folders."""
import json, re, sys
from pathlib import Path
sys.path.insert(0, "tests")
import numpy as np
import pytest

from test_dentition import _fake_model, _write_input
from dentalct.synthetic import PhantomConfig, make_phantom, ios_crowns, write_ios_crowns
from dentalct import cli, volmeta
from dentalct.io import image_info, write_image, write_json

work = Path(sys.argv[1])
paths = {}

def walk(o, path):
    if isinstance(o, bool):
        return
    if isinstance(o, (int, float)):
        key = re.sub(r"\[\d+\]", "[]", path)
        key = re.sub(r"\.\d+(?=\.|$)", ".<n>", key)
        paths.setdefault(key, set()).add(o)
    elif isinstance(o, dict):
        for k, v in o.items():
            walk(v, f"{path}.{k}")
    elif isinstance(o, list):
        for v in o:
            walk(v, f"{path}[]")

class MP:
    def setattr(self, obj, name, val):
        setattr(obj, name, val)
mp = MP()
for name, cfg, age, confirm in (("mixed", PhantomConfig(spacing=0.6, germs=(33, 35, 43, 45)), None, True),
                                ("child", PhantomConfig(spacing=0.6), "120M", True),
                                ("unconf", PhantomConfig(spacing=0.6), "040Y", False)):
    ph = make_phantom(cfg)
    _fake_model(ph, mp)
    d = work / name
    (d / "in").mkdir(parents=True, exist_ok=True)
    if confirm:
        inp = _write_input(ph, d / "in", age)
    else:
        inp = d / "in" / "ABCDEFGH_cbct.nii.gz"
        write_image(ph.raw(), inp)
        write_json(volmeta.sidecar_path(inp), volmeta.sidecar("ABCDEFGH_cbct", sex="M", age=age, days_from_first="0",
                   tech={}, info=image_info(ph.raw()), age_source="birth_and_study_dates"))
    write_ios_crowns(ios_crowns(ph), d / "scans", "ABCDEFGH")
    assert cli.main(["run", str(inp), "--model", "x", "--out", str(d / "out"), "--meshes", "--renumber-from-scan",
                     "--scan", str(d / "scans")]) == 0
    for p in sorted((d / "out").rglob("*.json")):
        walk(json.loads(p.read_text()), p.name.replace("ABCDEFGH_cbct", "<ID>"))
for k in sorted(paths):
    vals = sorted(paths[k])
    print(k, vals[:6], "..." if len(vals) > 6 else "")
