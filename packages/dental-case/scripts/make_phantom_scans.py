"""A CBCT phantom and intraoral scans of it, made by the modules, for the phase 2 tests and gate of dental-case.

Run from the repository root:

    uv run python packages/dental-case/scripts/make_phantom_scans.py OUT [--spacing 0.7]

- The CBCT (`cbct/`): dental-ct's phantom (`dentalct.synthetic.make_phantom`) missing its own teeth (18, 28, 48, 46
  and 36) and, besides, 34 and 35: an asymmetric lower arch, the asymmetry dental-ct's mirror check reads; the upper
  arch stays symmetric (18 and 28), where the check cannot tell (docs/phase2.md, section 11). Its 38 is erupted
  (`impacted=None`): every tooth of the CBCT is a crown of the scans of its anatomy. Written as `dentalct phantom`
  writes a phantom (`cli.cmd_phantom`): the volume, its label map and the phantom's orientation record.
- A second CBCT (`cbct-germ/`), of another case: the same phantom with dental-ct's own impacted 38 (below the occlusal
  plane, no crown in a scan) and a successor germ beyond the root of 44 (`germs=(44,)`): dental-ct withholds the
  numbers of that quadrant for an adult with such a sign (its rule 3.6).
- A third CBCT (`cbct-fov/`), of a third case: the main phantom in a field of view that holds the lower jaw alone
  (its volume ends at z = 0.1 mm, below the upper crowns' tips at 0.3 mm): dental-ct's inventory writes the upper
  jaw out of its field of view (`not_assessed.missing_upper: out_of_fov`) and its fusion registers no upper jaw.
- The scans, one scan visit per variant: the phantom's crowns as an intraoral scanner sees them (`ios_crowns`),
  moved by a known rigid transform (`random_rigid`) and joined into one mesh per jaw (PLY), each with its dental-seg
  2.0 document written by dental-seg's own command `dentalseg import-v1` from a labels file that holds the
  phantom's own numbers - what a labeller's file holds (`--status labeled`; `--status auto` for the variant that
  stands for a model's output, which dental-seg's pipeline cannot make at this grid: its stand-in network finds no
  crowns of such coarse meshes).
  - `right`: the case's own anatomy (and two more documents of its meshes, `<scan id>.auto.json` and
    `<scan id>.reviewed.json`, for the tests of which document the fusion takes);
  - `right_auto`: the same meshes, status auto;
  - `mirrored`: the right meshes reflected (x -> -x, the faces turned) with every number moved to the other side
    (16 -> 26) - what dental-ct's `mirrored_scan` calls a mirrored export carrying mirrored numbering;
  - `other`: the crowns of another phantom (14 and 24 missing, 34 and 35 present): another anatomy;
  - `lower_only`: the case's lower jaw alone, moved by another transform: a visit of one jaw;
  - `germ_right`: the crowns of the germ phantom (no 38: it is not erupted), for the second CBCT;
  - `moved`: the case's lower jaw with two crowns moved between the studies by known amounts along each tooth's own
    buccal direction (`MOVED`: 43 by 0.8 mm, 33 by 2.0 mm), for the third CBCT with the `right` visit;
  - `wide`: the case's upper jaw with its arch made wider (`WIDE`: every crown's distance from the midline, in the
    CBCT's frame, times 1.10) under the `right` visit's transform: another arch form - the teeth of another
    anatomy for the face scan's tests (platform phase 4), where a scan that only lacks some teeth would not do (a
    face scan's fit with the teeth reads the shape of the arch, never which teeth are there).

The grid is 0.7 mm (dental-ct's analysis takes seconds there); at it the mirror check still tells the asymmetric
lower jaw (measured 30.11.2026: the mirrored copy fits several times worse). `made.json` records how every file was
made, its sha256, each variant's scan ids and its true transform (none for the mirror image: a reflection is no
rigid transform; for `moved`, the jaw's), the moved teeth and the sha256 of this script, which the tests' cache
compares. Synthetic only; the scan names follow dental-seg's scan ids (`<pseudonym>_<jaw>`, the visit's number from
the second visit on, D-26).

This is a development script, not part of the package: it imports the modules (the package itself never does).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

PATIENT = "SYNTHPT1"
CASE_MISSING = (18, 28, 48, 46, 36, 34, 35)
OTHER_MISSING = (18, 28, 48, 46, 36, 14, 24)
VARIANTS = {          # variant: (visit number, labels status, anatomy, transform seed, jaws)
    "right": (1, "labeled", "case", 7, ("upper", "lower")),
    "right_auto": (2, "auto", "case", 13, ("upper", "lower")),
    "mirrored": (3, "labeled", "case", 7, ("upper", "lower")),
    "other": (4, "labeled", "other", 11, ("upper", "lower")),
    "lower_only": (5, "labeled", "case", 17, ("lower",)),
    "germ_right": (1, "labeled", "germ", 7, ("upper", "lower")),     # a visit of the second CBCT's case
    "moved": (2, "labeled", "case", 19, ("lower",)),                  # a visit of the third CBCT's case
    "wide": (6, "labeled", "case", 7, ("upper",)),                    # another arch form, for the face scan's tests
}
CBCTS = {"case": ("cbct", "phantom-asym"), "germ": ("cbct-germ", "phantom-germ"),     # anatomy: folder, file stem
         "fov": ("cbct-fov", "phantom-fov")}
MOVED = {43: 0.8, 33: 2.0}     # test data: the crowns of `moved` moved this far (mm) along the tooth's buccal direction
FOV_TOP = 0.1                  # test data: the top of the third CBCT's volume (mm), below the upper crowns' tips
WIDE = 1.10                    # test data: the factor of `wide`'s distances from the midline (x of the CBCT's frame)
BIN = Path(sys.executable).parent


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scan_id(jaw: str, visit: int) -> str:
    return f"{PATIENT}_{jaw}" + (str(visit) if visit > 1 else "")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out")
    ap.add_argument("--spacing", type=float, default=0.7)
    a = ap.parse_args(argv)

    import numpy as np
    import SimpleITK as sitk
    from alignerseg.io import save_ply
    from dentalct import labels as L
    from dentalct import provenance as PV
    from dentalct.ids import study_id_from_path
    from dentalct.io import read_image, write_image, write_json
    from dentalct.qa import orientation as OQ
    from dentalct.synthetic import PhantomConfig, ios_crowns, make_phantom, random_rigid

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    made: dict = {"made_by": "packages/dental-case/scripts/make_phantom_scans.py", "spacing_mm": a.spacing,
                  "script_sha256": sha256(Path(__file__)), "patient": PATIENT, "cbct": {}, "variants": {}}

    phantoms = {"case": make_phantom(PhantomConfig(spacing=a.spacing, missing=CASE_MISSING, impacted=None)),
                "other": make_phantom(PhantomConfig(spacing=a.spacing, missing=OTHER_MISSING, impacted=None)),
                "germ": make_phantom(PhantomConfig(spacing=a.spacing, missing=CASE_MISSING, germs=(44,)))}
    x, y, z = PhantomConfig().bounds
    phantoms["fov"] = make_phantom(PhantomConfig(spacing=a.spacing, missing=CASE_MISSING, impacted=None,
                                                 bounds=(x, y, (z[0], FOV_TOP))))
    for anatomy, (folder, stem) in CBCTS.items():
        ct = out / folder
        ct.mkdir(exist_ok=True)
        vol, lab = ct / f"{stem}_cbct.nii.gz", ct / f"{stem}_cbct_labels.nii.gz"
        ph = phantoms[anatomy]
        write_image(ph.raw(), vol)
        write_image(ph.labels, lab)
        record = OQ.phantom_record_path(vol)
        write_json(record, OQ.phantom_record(study_id_from_path(vol).study_id, PV.image_digest(read_image(vol)),
                                             PV.image_digest(sitk.ReadImage(str(lab)))))
        made["cbct" if anatomy == "case" else f"cbct_{anatomy}"] = {
            "missing": list(CASE_MISSING), "impacted": ph.config.impacted, "germs": list(ph.config.germs),
            "bounds_mm": [list(b) for b in ph.config.bounds],
            "how": "dentalct.synthetic.make_phantom(PhantomConfig(spacing, missing, impacted, germs, bounds)); its "
                   "record as dentalct phantom writes it",
            "files": {p.name: sha256(p) for p in (vol, lab, record)}}

    crowns_of: dict = {}
    for variant, (visit, status, anatomy, seed, jaws) in VARIANTS.items():
        T = random_rigid(np.random.default_rng(seed), 25, 30)
        key = (anatomy, seed)
        if key not in crowns_of:
            crowns_of[key] = ios_crowns(phantoms[anatomy], transform=T)
        crowns = crowns_of[key]
        d = out / "scans" / variant
        d.mkdir(parents=True, exist_ok=True)
        files = {}
        ids = {}
        for jaw in jaws:
            Vs, Fs, labels, off = [], [], [], 0
            for fdi, (V, F) in sorted(crowns[jaw].items()):
                V = np.asarray(V, float)
                if variant == "moved" and fdi in MOVED:       # moved in the CBCT's frame, then by the scan's transform
                    V = V + T[:3, :3] @ (MOVED[fdi] * phantoms[anatomy].teeth[fdi].b)
                if variant == "wide":                         # back to the CBCT's frame, widened across, and again
                    V = (((V - T[:3, 3]) @ T[:3, :3]) * np.array([WIDE, 1.0, 1.0])) @ T[:3, :3].T + T[:3, 3]
                Vs.append(V)
                Fs.append(np.asarray(F) + off)
                labels.append(np.full(len(V), fdi))
                off += len(V)
            V, F, labs = np.vstack(Vs), np.vstack(Fs), np.concatenate(labels)
            if variant == "mirrored":
                V = V * np.array([-1.0, 1.0, 1.0])                       # numeric: the reflection x -> -x
                F = F[:, ::-1].copy()
                labs = np.array([L.mirror_fdi(int(f)) for f in labs])
            sid = scan_id(jaw, visit)
            mesh = d / f"{sid}.ply"
            save_ply(mesh, V, F)
            teeth = sorted({int(f) for f in labs})
            inst = {f: i for i, f in enumerate(teeth, start=1)}
            v1 = d / f"{sid}.labels.v1.json"
            v1.write_text(json.dumps({"id_patient": PATIENT, "jaw": jaw, "labels": [int(f) for f in labs],
                                      "instances": [inst[int(f)] for f in labs]}), encoding="utf-8")
            # the right visit also gets a second and a third document of the same mesh - the module's own
            # (auto) and a reviewed one - for the tests of which document the fusion takes
            extra = ("auto", "reviewed") if variant == "right" else ()
            for st in (status, *extra):
                where = d if st == status else d / st
                proc = subprocess.run([str(BIN / "dentalseg"), "import-v1", str(v1), "--mesh", str(mesh), "--out",
                                       str(where), "--status", st, "--scan-id", sid], capture_output=True, text=True)
                if proc.returncode != 0:
                    raise SystemExit(f"dentalseg import-v1 failed for {variant} {jaw}: {proc.stdout[-500:]}"
                                     f"{proc.stderr[-500:]}")
                if st != status:
                    (where / f"{sid}.json").replace(d / f"{sid}.{st}.json")
                    where.rmdir()
                    files[f"{sid}.{st}.json"] = sha256(d / f"{sid}.{st}.json")
            v1.unlink()                     # the labels file is dental-seg's input, not a scan's file
            doc = d / f"{sid}.json"
            files[mesh.name] = sha256(mesh)
            files[doc.name] = sha256(doc)
            ids[jaw] = sid
        made["variants"][variant] = {
            "visit": visit, "status": status, "anatomy": anatomy, "missing": list(
                OTHER_MISSING if anatomy == "other" else CASE_MISSING),
            "scan_ids": ids, "files": files,
            "true_transform_cbct_to_scan": None if variant == "mirrored" else T.tolist(),
            "moved_teeth_mm": {str(f): d for f, d in MOVED.items()} if variant == "moved" else {},
            "how": ("ios_crowns of the phantom, moved by random_rigid(default_rng(seed), 25, 30), joined per jaw; "
                    f"dentalseg import-v1 --status {status}")
                   + ("; reflected x -> -x, numbers moved to the other side" if variant == "mirrored" else "")
                   + ("; the MOVED crowns moved along their buccal direction before the transform"
                      if variant == "moved" else "")
                   + (f"; every vertex's x in the CBCT's frame times {WIDE}" if variant == "wide" else "")}
    (out / "made.json").write_text(json.dumps(made, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
