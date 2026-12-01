"""`dentalface`: the package's commands. A refusal ends with status 2 and one line `refused: <code>` - never a path
of the machine or a text of the input file."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, register, scan, synthetic
from . import params as P


def _read(path: str) -> bytes:
    try:
        return Path(path).read_bytes()
    except OSError:
        raise scan.ImportRefused("file_not_read") from None


def _write_json(folder: str, name: str, doc: dict) -> None:
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def _import(a) -> int:
    doc, ply = scan.import_scan(_read(a.file), state=a.state, source=a.source, case_id=a.case_id,
                                study_id=a.study_id, synthetic=a.synthetic,
                                calibration_declared_by=a.calibration_declared_by)
    scan.write(a.out, doc, ply)
    print(json.dumps({"written": [scan.DOCUMENT_FILE, scan.SURFACE_FILE], "state": doc["state"],
                      "scale": doc["scale"]["status"], "quality_flags": doc["quality"]["flags"]}))
    return 0


def _start(a) -> dict:
    return {"pairs_raw": _read(a.pairs) if a.pairs else None, "already_aligned": bool(a.already_aligned)}


def _report(doc: dict, name: str) -> None:
    print(json.dumps({"written": [name], "registered": doc["registered"], "reason": doc["reason"],
                      "scale_moving_to_fixed": doc["scale_moving_to_fixed"], "mirror": doc["mirror"]["verdict"],
                      "residual_median": doc["fit"]["residual_median"], "residual_p95": doc["fit"]["residual_p95"]}))


def _teeth(a) -> int:
    doc = register.register_teeth(a.face, _read(a.scan), **_start(a))
    _write_json(a.out, register.TEETH_FILE, doc)
    _report(doc, register.TEETH_FILE)
    return 0


def _states(a) -> int:
    doc = register.register_states(a.moving, a.fixed, _read(a.region), **_start(a))
    _write_json(a.out, register.STATES_FILE, doc)
    _report(doc, register.STATES_FILE)
    return 0


def _phantom(a) -> int:
    teeth = _read(a.teeth) if a.teeth else None
    made = synthetic.make(a.out, teeth=teeth, anterior=a.anterior, up=a.up, scale=a.scale, mirrored=a.mirrored,
                          holes=a.holes, noise=a.noise, pick_noise=a.pick_noise, seed=a.seed, step=a.step,
                          symmetric_arch=a.symmetric_arch, case_id=a.case_id)
    print(json.dumps({"written": "made.json", "states": sorted(made["states"])}))
    return 0


def _check_config(_a) -> int:
    p = P.load()
    for name in ("face_scan.v1.schema.json", "face_registration.v1.schema.json", "face_pairs.v1.schema.json",
                 "face_region.v1.schema.json"):
        scan.validator(name)
    print(json.dumps({"version": __version__, "params_sha256": p.sha256, "parameters": len(p.values),
                      "regions": sorted(register.REGIONS)}))
    return 0


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="dentalface", description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command", required=True)
    s = sub.add_parser("import", help="a face scan file as the package's own surface and its checks")
    s.add_argument("file")
    s.add_argument("--state", required=True, choices=scan.STATES)
    s.add_argument("--source", required=True, choices=scan.SOURCES)
    s.add_argument("--case-id", required=True)
    s.add_argument("--study-id", required=True)
    s.add_argument("--synthetic", action="store_true", help="the file is synthetic (the phantom's)")
    s.add_argument("--calibration-declared-by", metavar="ROLE:ID",
                   help="who declares the scanner's passport calibration: the file is then taken as millimetres")
    s.add_argument("--out", required=True)
    s.set_defaults(run=_import)

    def start(s):
        g = s.add_mutually_exclusive_group(required=True)
        g.add_argument("--pairs", help="a face_pairs.v1 file picked on exactly these two files")
        g.add_argument("--already-aligned", action="store_true", help="the files as the scanner's software aligned them")
        s.add_argument("--out", required=True)

    s = sub.add_parser("register-teeth", help="a retractor scan with the upper jaw's intraoral scan, by the teeth")
    s.add_argument("face", help="the folder `import` wrote for the retractor scan")
    s.add_argument("--scan", required=True, help="the upper jaw's intraoral scan (a mesh in millimetres)")
    start(s)
    s.set_defaults(run=_teeth)
    s = sub.add_parser("register-states", help="a face scan with one of another state, within the named region")
    s.add_argument("moving", help="the folder of the scan to place")
    s.add_argument("fixed", help="the folder of the scan it is placed on")
    s.add_argument("--region", required=True, help="a face_region.v1 file marked on the fixed scan")
    start(s)
    s.set_defaults(run=_states)
    s = sub.add_parser("phantom", help="the synthetic head (not a person's face) with what was planted")
    s.add_argument("out")
    s.add_argument("--teeth", help="an intraoral scan to show through the mouth, instead of the package's own arch")
    s.add_argument("--anterior", nargs=3, type=float, metavar=("X", "Y", "Z"))
    s.add_argument("--up", nargs=3, type=float, metavar=("X", "Y", "Z"))
    s.add_argument("--scale", type=float, default=1.0, help="the files' units per millimetre")
    s.add_argument("--mirrored", action="store_true")
    s.add_argument("--holes", type=int, default=0)
    s.add_argument("--noise", type=float, default=0.0)
    s.add_argument("--pick-noise", type=float, default=0.3)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--step", type=float, default=2.0)
    s.add_argument("--symmetric-arch", action="store_true")
    s.add_argument("--case-id", default="SYNTHFC1")
    s.set_defaults(run=_phantom)
    s = sub.add_parser("check-config", help="the parameters and schemas read and hold")
    s.set_defaults(run=_check_config)
    return ap


def main(argv=None) -> int:
    a = parser().parse_args(argv)
    try:
        return a.run(a)
    except (scan.ImportRefused, register.RegistrationRefused) as e:
        print(f"refused: {e.code}", file=sys.stderr)
        return 2
    except P.ParamsError:
        print("refused: params", file=sys.stderr)
        return 2
    except ValueError:
        print("refused: arguments", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
