"""`dentalface`: the package's commands. A refusal ends with status 2 and one line `refused: <code>` - never a path
of the machine or a text of the input file; a refusal over the clinic's ID table adds a second line, the package's
own words on what to do with the table. Nothing the package did not foresee reaches the screen either: such an
error ends with status 1 and `failed: internal_error`. A library's warning is no line of the screen (it carries the
path of its source): a numeric one - an overflow, a division by zero the code did not provide for - is such an
unforeseen error and ends the command the same way, nothing written on numbers nobody checked; any other is dropped."""
from __future__ import annotations

import argparse
import json
import sys
import warnings
from pathlib import Path

from . import __version__, deid, register, scan, synthetic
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


REGISTERED = ("case", "date", "private")                     # the arguments of the clinic's path (with --ids)
BY_HAND = ("case_id", "study_id", "days_from_anchor")       # the arguments of the synthetic path (with --synthetic)


def _import(a) -> int:
    """Two paths, never mixed. The clinic's: the scan is registered in the shared ID table and takes the patient's
    ID and its tag from it (deid.py). The synthetic one: ids given by hand, no table - for the phantom's files
    only, and said so in the result (`synthetic: true`)."""
    given = {k for k in (*REGISTERED, *BY_HAND) if getattr(a, k) is not None}
    if a.ids is not None:
        if a.synthetic or given & set(BY_HAND) or a.case is None:
            raise scan.ImportRefused("arguments", "--ids with --case (and --date), nothing of the synthetic path")
        done = deid.import_face(a.file, a.out, a.ids, case=a.case, day=a.date, state=a.state, source=a.source,
                                calibration_declared_by=a.calibration_declared_by, declared_unit=a.declared_unit,
                                private_csv=a.private)
        answer = {"folder": done["folder"], "already_imported": bool(done["already"]), "new_id": done["new_id"],
                  "days_from_anchor": done["days_from_anchor"]}
        if done["imported"]:
            doc, _ = scan.load(Path(a.out) / done["folder"])
            answer.update(written=[scan.DOCUMENT_FILE, scan.SURFACE_FILE], state=doc["state"],
                          scale=doc["scale"]["status"], quality_flags=doc["quality"]["flags"])
        print(json.dumps(answer))
        return 0
    if not a.synthetic:
        raise scan.ImportRefused("ids_required", "a scan that is not synthetic is registered: --ids and --case")
    if given & set(REGISTERED) or a.case_id is None or a.study_id is None:
        raise scan.ImportRefused("arguments", "--synthetic with --case-id and --study-id, nothing of the clinic's path")
    doc, ply = scan.import_scan(_read(a.file), state=a.state, source=a.source, case_id=a.case_id,
                                study_id=a.study_id, synthetic=True,
                                calibration_declared_by=a.calibration_declared_by, declared_unit=a.declared_unit,
                                days_from_anchor=a.days_from_anchor)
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
                          symmetric_arch=a.symmetric_arch, case_id=a.case_id, days_from_anchor=a.days_from_anchor)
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
    g = s.add_argument_group("the clinic's path: the scan registered in the shared ID table")
    g.add_argument("--ids", help="the clinic's ID table (ids.csv): the scan takes the patient's ID and its tag "
                                 "from it and is written to OUT/<ID>_<tag>/")
    g.add_argument("--case", help="the clinic's name of the case, as the ID table holds it")
    g.add_argument("--date", metavar="YYYY-MM-DD", help="the day the scan was taken: only its days from the "
                                                        "patient's anchor are written")
    g.add_argument("--private", help="this tool's private table (default: faces_private.csv next to the ID table)")
    g = s.add_argument_group("the synthetic path: the phantom's files, ids by hand, no table")
    g.add_argument("--synthetic", action="store_true", help="the file is synthetic; it is written to OUT itself")
    g.add_argument("--case-id")
    g.add_argument("--study-id")
    g.add_argument("--days-from-anchor", type=int)
    s.add_argument("--calibration-declared-by", metavar="clinician:ID",
                   help="the clinician who declares the scanner's passport calibration (with --declared-unit)")
    s.add_argument("--declared-unit", choices=scan.DECLARED_UNITS,
                   help="the unit of the file the calibrated scanner exports, as that clinician declares it")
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
    s.add_argument("--days-from-anchor", type=int, help="a day from the anchor for every state's result")
    s.set_defaults(run=_phantom)
    s = sub.add_parser("check-config", help="the parameters and schemas read and hold")
    s.set_defaults(run=_check_config)
    return ap


def main(argv=None) -> int:
    a = parser().parse_args(argv)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            warnings.simplefilter("error", RuntimeWarning)
            return a.run(a)
    except (scan.ImportRefused, register.RegistrationRefused) as e:
        print(f"refused: {e.code}", file=sys.stderr)
        return 2
    except deid.DeidError as e:
        print(f"refused: {e.code}", file=sys.stderr)
        if e.code in deid.TABLE_CODES:          # the package's own words on the table, never a path or a case name
            print(str(e), file=sys.stderr)
        return 2
    except P.ParamsError:
        print("refused: params", file=sys.stderr)
        return 2
    except ValueError:
        print("refused: arguments", file=sys.stderr)
        return 2
    except Exception:           # noqa: BLE001 - nothing unforeseen prints a traceback with the machine's paths
        print("failed: internal_error", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
