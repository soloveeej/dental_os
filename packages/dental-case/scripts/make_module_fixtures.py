"""Regenerate the module-output fixtures of dental-case's tests from the modules themselves.

Run from the repository root:

    uv run python packages/dental-case/scripts/make_module_fixtures.py

Every fixture is either a module's own committed example (copied byte for byte) or written by the module's own
command or pipeline on the module's own synthetic phantom; nothing is edited, except that a final newline is added
where a module writes none (the repository's end-of-file hook). The dental-seg documents
come from `dentalseg.pipeline.predict_scan` with a stand-in network that returns the phantom's own labels - the
approach of the repository test `tests/test_seg_ct_fusion.py` (CONV-10) - because the segmentation model is not in
git. `fixtures.json` records how each file was made and its sha256. The repository test
`tests/test_case_contracts.py` checks that the modules still write what these fixtures hold.

The face scans (phase 4) are dental-face's own synthetic head - a parametric surface, not a person's face
(`dentalface phantom`, at a coarse step so that the three surfaces stay small) - each state as its import wrote it:
the result and the surface, byte for byte. They are the only face surfaces in git (decision Д-97): the repository
test `tests/test_face_surfaces.py` makes the head again and holds every committed surface to it.

This is a development script, not part of the package: it imports the modules (the package itself never does).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "packages" / "dental-case" / "tests" / "data" / "modules"
# kept out of git (size): the phantom's dental-seg documents (600-800 KB each, per-vertex labels) and the outputs
# that only repeat another fixture's format; tests/test_case_contracts.py makes them anew every run
NOT_COMMITTED = ("dental-seg/SYNTH", "dental-ct/clinical/planner", "dental-ct/clinical/fusion",
                 "dental-ceph/profile_left")
BIN = Path(sys.executable).parent
PATIENT = "SYNTHPT1"          # the synthetic patient's pseudonym where a module takes one (8 capitals/digits)
# dental-photo lives outside the workspace (Python >= 3.12): its own environment, made as CLAUDE.md rule 9 says
PHOTO_PY = ROOT / "packages" / "dental-photo" / ".venv" / "bin" / "python"
# `failed`: no photo at all - the module writes a failed result, its own refusal
PHOTO_VARIANTS = {"intraoral_only": ("img_io",), "extraoral_only": ("img_smile", "img_apart", "img_rest"),
                  "failed": ()}
PHOTO_SCRIPT = """
import json, sys
from datetime import datetime, timezone
from photoanalysis.pipeline.run import run_case
from photoanalysis.testing import synthetic_case
keep, out = set(sys.argv[1].split(",")), sys.argv[2]
case, _ = synthetic_case("SYNTHPT1")
case.images = [i for i in case.images if i.image_id in keep]
for table in (case.annotations, case.head_poses):
    for k in [k for k in table if k not in keep]:
        table.pop(k)
res = run_case(case, now=datetime(2090, 1, 1, 9, 0, tzinfo=timezone.utc))
assert res.result is not None, res.problems
open(out, "w", encoding="utf-8").write(json.dumps(res.result, ensure_ascii=False, indent=1) + chr(10))
"""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args: str) -> None:
    proc = subprocess.run([str(BIN / args[0]), *args[1:]], capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"{args[0]} {args[1]} failed ({proc.returncode}):\n{proc.stderr[-2000:]}")


def record(made: list, module: str, src: Path, name: str, how: str, variant: str) -> None:
    dst = made_out[0] / module / name
    dst.parent.mkdir(parents=True, exist_ok=True)
    data = src.read_bytes()
    # the repository's end-of-file hook wants a final newline; some modules write none (the JSON is the same)
    dst.write_bytes(data if data.endswith(b"\n") else data + b"\n")
    made.append({"module": module, "file": f"{module}/{name}", "sha256": sha256(dst), "how": how,
                 "variant": variant})


FACE_STEP = "6"         # the head's grid step in millimetres: coarse, to keep the committed surfaces small
FACE_STATES = ("retractor", "rest", "smile")


def face_scans(made: list, work: Path) -> None:
    """dental-face's synthetic head in its three states, each imported by the module: the result and the surface it
    wrote (a binary file: copied as it is)."""
    face = work / "face"
    run("dentalface", "phantom", str(face), "--step", FACE_STEP, "--case-id", PATIENT)
    how = f"dentalface phantom --step {FACE_STEP} (the synthetic head; its own import of each state)"
    for state in FACE_STATES:
        record(made, "dental-face", face / state / "face_scan.json", f"{state}/face_scan.json", how,
               f"state {state}, scale unverified")
        dst = made_out[0] / "dental-face" / state / "face.ply"
        shutil.copyfile(face / state / "face.ply", dst)
        made.append({"module": "dental-face", "file": f"dental-face/{state}/face.ply", "sha256": sha256(dst),
                     "how": how + ": the surface that import wrote", "variant": f"state {state}, surface"})


def seg_from_phantom(made: list, ct_dir: Path, work: Path) -> None:
    """dental-seg documents of the phantom's scan crowns: one per jaw, and the refusal for a declared mixed
    dentition (written before any network runs: pipeline G-55)."""
    import numpy as np
    from alignerseg.canonical import estimate_frame
    from alignerseg.io import load_mesh, save_ply
    from dentalseg import pipeline as PL

    class LabelsAsGiven:
        def __init__(self, labels, V, F):
            self.labels, self.frame = labels, estimate_frame(V, F)

        def predict(self, V, F, jaw, name="scan", flip_occlusal=False, flip_anterior=False):
            teeth = [{"fdi": int(c), "confidence": 0.99} for c in np.unique(self.labels) if c]
            return {"labels": self.labels.copy(), "frame": self.frame,
                    "report": {"teeth": teeth, "auto_fixes": [], "flags": [],
                               "orientation": dict(self.frame.quality)}}

    crowns = sorted((ct_dir / "scan" / "crowns").glob("*.stl"))
    by_jaw: dict[str, list] = {"upper": [], "lower": []}
    for p in crowns:
        fdi = int(p.stem.rsplit("_", 1)[1])
        by_jaw["upper" if fdi // 10 in (1, 2, 5, 6) else "lower"].append((fdi, p))
    for jaw, teeth in by_jaw.items():
        Vs, Fs, labels, off = [], [], [], 0
        for fdi, p in sorted(teeth):
            m = load_mesh(p)
            V, F = m.vertices, m.faces
            Vs.append(V)
            Fs.append(F + off)
            labels.append(np.full(len(V), fdi))
            off += len(V)
        V, F, lab = np.vstack(Vs), np.vstack(Fs), np.concatenate(labels)
        mesh = work / "scans" / f"{PATIENT}_{jaw}.ply"
        save_ply(mesh, V, F)
        doc = PL.predict_scan(LabelsAsGiven(lab, V, F), mesh, work / "seg", crowns=False, dentition="permanent")
        record(made, "dental-seg", work / "seg" / f"{PATIENT}_{jaw}.json", f"{PATIENT}_{jaw}.json",
               "dentalseg.pipeline.predict_scan on the dental-ct phantom's crowns (stand-in network, CONV-10)",
               f"auto, permanent dentition declared, jaw {jaw}, flags {[f['severity'] for f in doc['quality']['flags']]}")
        if jaw == "upper":
            child = work / "scans" / f"SYNTHCH1_{jaw}.ply"
            shutil.copyfile(mesh, child)
            ref = PL.predict_scan(None, child, work / "seg_child", dentition="mixed")
            assert any(f["severity"] == "refuse" for f in ref["quality"]["flags"])
            record(made, "dental-seg", work / "seg_child" / f"SYNTHCH1_{jaw}.json", f"SYNTHCH1_{jaw}.json",
                   "dentalseg.pipeline.predict_scan with --dentition mixed (refused before the network, G-55)",
                   "refusal: declared mixed dentition")


def ct_small_field(made: list, work: Path) -> None:
    """A phantom volume cut to its lower 101 slices (the lower jaw and its teeth; the maxilla, the upper teeth and
    the sinuses lie above), with the label map cut the same way and the phantom's orientation record written for
    the cut voxels exactly as `dentalct phantom` writes it (cli.cmd_phantom): a small field of view of one jaw."""
    import SimpleITK as sitk
    from dentalct import provenance as PV
    from dentalct.ids import study_id_from_path
    from dentalct.io import read_image, write_image, write_json
    from dentalct.qa import orientation as OQ
    from dentalct.synthetic import PhantomConfig, make_phantom

    d = work / "ct_small"
    d.mkdir()
    ph = make_phantom(PhantomConfig())
    vol, lab = d / "phantom-small_cbct.nii.gz", d / "phantom-small_cbct_labels.nii.gz"
    write_image(ph.raw()[:, :, :101], vol)
    write_image(ph.labels[:, :, :101], lab)
    write_json(OQ.phantom_record_path(vol), OQ.phantom_record(study_id_from_path(vol).study_id,
                                                              PV.image_digest(read_image(vol)),
                                                              PV.image_digest(sitk.ReadImage(str(lab)))))
    run("dentalct", "analyze", "--image", str(vol), "--labels", str(lab), "--out", str(d / "out"), "--no-figures",
        "--mode", "research")
    record(made, "dental-ct", d / "out" / "phantom-small_cbct_analysis.json", "small_field/analysis.json",
           "dentalct analyze --mode research on the phantom cut to its lower 101 slices, with its record",
           "small field of view: lower jaw only")


def ct_pulp(made: list, work: Path) -> None:
    """The phantom with the pulp of every tooth labelled apart (its PhantomConfig.pulp_labels: 100 + FDI, as
    ToothFairy3 - dental-ct's label schema v2), its orientation record written exactly as `dentalct phantom` writes it
    (cli.cmd_phantom), analysed by `dentalct analyze` in research and in clinical mode: the pulp as dental-ct gives it
    (lens 6, E-5; Д-236)."""
    import SimpleITK as sitk
    from dentalct import provenance as PV
    from dentalct.ids import study_id_from_path
    from dentalct.io import read_image, write_image, write_json
    from dentalct.qa import orientation as OQ
    from dentalct.synthetic import PhantomConfig, make_phantom

    d = work / "ct_pulp"
    d.mkdir()
    ph = make_phantom(PhantomConfig(pulp_labels=True))
    vol, lab = d / "phantom-pulp_cbct.nii.gz", d / "phantom-pulp_cbct_labels.nii.gz"
    write_image(ph.raw(), vol)
    write_image(ph.labels, lab)
    write_json(OQ.phantom_record_path(vol), OQ.phantom_record(study_id_from_path(vol).study_id,
                                                              PV.image_digest(read_image(vol)),
                                                              PV.image_digest(sitk.ReadImage(str(lab)))))
    for mode in ("research", "clinical"):
        res = d / f"out_{mode}"
        run("dentalct", "analyze", "--image", str(vol), "--labels", str(lab), "--out", str(res), "--no-figures",
            "--mode", mode)
        record(made, "dental-ct", res / "phantom-pulp_cbct_analysis.json", f"pulp/{mode}/analysis.json",
               f"dentalct analyze --mode {mode} on the phantom with its pulp labelled (PhantomConfig.pulp_labels), "
               "with its record", f"pulp labelled (label schema v2), mode {mode}")


# lens 7 (R7-02, R7-03, RC7-01): states of dental-ct's planes and eruption table as its own code writes them - its
# phantom with teeth left out (PhantomConfig.missing), its record written exactly as `dentalct phantom` writes it,
# analysed by `dentalct analyze --mode research`. {variant: (PhantomConfig's changes, a doctor's age and orientation
# confirmed, what it is)}
LOWER = tuple(q * 10 + p for q in (3, 4) for p in range(1, 9))
ALL_TEETH = tuple(q * 10 + p for q in (1, 2, 3, 4) for p in range(1, 9))
CT_VARIANTS = {
    # 38 erupted (not impacted) without its 37, 28 without its 27: a lower third molar listed with its canal alone (no
    # depth, no angle, class or depth against a second molar), an upper one not listed
    "third_molars": ({"missing": (18, 27, 36, 37, 46, 48), "impacted": None}, False,
                     "third molars apart from their second molars: 38 erupted without 37, 28 without 27"),
    # the lower jaw with 37 and 38 alone: too few teeth for a plane of its own - the upper's borrowed; beside them the
    # implant at 36 (a restoration of the borrowing jaw); the pulp labelled (lens 6's values in it); 26 missing (the
    # upper jaw, with its own plane, left out of the transverse table for another reason) - RC7C-01, RC7C-03. (A crown
    # on 37 instead: its tooth object, its crown apart, lies deep under the borrowed plane - dental-ct's dentition check
    # counts it a germ, and the result is blocked without an age.)
    "borrowed": ({"missing": (18, 26, 28) + tuple(t for t in LOWER if t not in (37, 38)), "dehiscence": None,
                  "pulp_labels": True}, False,
                 "the lower jaw with 37 and 38 alone, 26 missing, the pulp labelled: the lower jaw's plane borrowed from "
                 "the upper jaw's"),
    # 17, 27, 37 and 38 alone: no plane in either jaw. Too few teeth to check the orientation front to back and no age:
    # dental-ct blocks such a result (its orientation rule; rule 3.6 without an age) - so a doctor confirms the
    # orientation and gives an adult's age (29 years: the synthetic adult's of the other modules' fixtures)
    "no_plane": ({"missing": tuple(t for t in ALL_TEETH if t not in (17, 27, 37, 38)), "dehiscence": None,
                  "restored_crown": None, "implant_site": None, "edentulous_site": None}, True,
                 "17, 27, 37, 38 alone: no plane at all; the orientation confirmed and the age given by a doctor"),
}
DOCTOR = "dr-synth"       # the synthetic doctor's ID of a confirmation (dental-ct writes the role and an event alone)


def ct_variants(made: list, work: Path) -> None:
    """The phantom variants of CT_VARIANTS, each analysed by dental-ct's own commands (lens 7)."""
    import SimpleITK as sitk
    from dentalct import provenance as PV
    from dentalct.ids import study_id_from_path
    from dentalct.io import read_image, write_image, write_json
    from dentalct.qa import orientation as OQ
    from dentalct.synthetic import PhantomConfig, make_phantom

    for variant, (changes, doctor, what) in CT_VARIANTS.items():
        stem = variant.replace("_", "")
        d = work / f"ct_{stem}"
        d.mkdir()
        ph = make_phantom(PhantomConfig(**changes))
        vol, lab = d / f"phantom-{stem}_cbct.nii.gz", d / f"phantom-{stem}_cbct_labels.nii.gz"
        write_image(ph.raw(), vol)
        write_image(ph.labels, lab)
        write_json(OQ.phantom_record_path(vol), OQ.phantom_record(study_id_from_path(vol).study_id,
                                                                  PV.image_digest(read_image(vol)),
                                                                  PV.image_digest(sitk.ReadImage(str(lab)))))
        how = f"dentalct analyze --mode research on the phantom with {what.split(':')[0]}, with its record"
        if doctor:
            run("dentalct", "confirm-orientation", str(vol), "--by", DOCTOR, "--age", "29Y")
            how = ("dentalct confirm-orientation --age 29Y (a synthetic doctor); " + how)
        run("dentalct", "analyze", "--image", str(vol), "--labels", str(lab), "--out", str(d / "out"), "--no-figures",
            "--mode", "research")
        record(made, "dental-ct", d / "out" / f"phantom-{stem}_cbct_analysis.json", f"{variant}/analysis.json", how,
               what)


def photo_variants(made: list, work: Path) -> None:
    """The photo module's own pipeline on its own synthetic case with only some of its photos (as the module's
    compact example drops one: packages/dental-photo/scripts/make_examples.py)."""
    if not PHOTO_PY.exists():
        raise SystemExit("dental-photo has no environment: cd packages/dental-photo && uv venv && "
                         "uv pip install -e '.[dev]'")
    for variant, keep in PHOTO_VARIANTS.items():
        out = work / f"photo_{variant}.json"
        proc = subprocess.run([str(PHOTO_PY), "-I", "-c", PHOTO_SCRIPT, ",".join(keep), str(out)],
                              capture_output=True, text=True)
        if proc.returncode != 0:
            raise SystemExit(f"dental-photo run failed:\n{proc.stderr[-2000:]}")
        record(made, "dental-photo", out, f"{variant}.json",
               "photoanalysis run_case on photoanalysis.testing.synthetic_case with the photos " + "+".join(keep),
               variant.replace("_", " "))


made_out: list[Path] = [OUT]


def generate(out: Path, everything: bool = False, photo: bool = True) -> list[dict]:
    """Write the fixtures under `out`; without `everything`, only those kept in git; without `photo`, not the
    dental-photo runs (they need that package's own environment)."""
    made_out[0] = out
    if out.exists():
        shutil.rmtree(out)
    made: list = []
    # the modules' own committed examples, byte for byte
    for p in sorted((ROOT / "packages/dental-seg/tests/data/schema/valid").glob("scan_*.json")):
        record(made, "dental-seg", p, p.name, "copy of the module's valid schema example", "module example")
    for name in ("tmj_findings.synthetic.json", "tmj_flags.synthetic.json"):
        record(made, "dental-tmj-mri", ROOT / "packages/dental-tmj-mri/examples" / name, name,
               "copy of the module's synthetic example", "pending review, sides not confirmed")
    record(made, "dental-photo", ROOT / "packages/dental-photo/schemas/examples/mvp-case-example.json",
           "mvp-case-example.json", "copy of the module's generated example (scripts/make_examples.py)",
           "partial, review pending")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        ct = work / "ct"
        run("dentalct", "phantom", str(ct), "--name", "synth", "--scan")
        vol, lab = ct / "phantom-synth_cbct.nii.gz", ct / "phantom-synth_cbct_labels.nii.gz"
        for mode in ("research", "clinical"):
            res = work / f"ct_{mode}"
            args = ["dentalct", "analyze", "--image", str(vol), "--labels", str(lab), "--scan", str(ct / "scan"),
                    "--out", str(res), "--no-figures"]
            run(*(args + (["--mode", "research"] if mode == "research" else [])))
            how = "dentalct phantom --scan; dentalct analyze --scan" + (" --mode research" if mode == "research"
                                                                       else " (the module's default mode)")
            for src, name in ((res / "phantom-synth_cbct_analysis.json", f"{mode}/analysis.json"),
                              (res / "phantom-synth_cbct_planner.json", f"{mode}/planner.json"),
                              (res / "fusion" / "phantom-synth_cbct_fusion.json", f"{mode}/fusion.json"),
                              (res / "fusion" / "phantom-synth_cbct_planner_scan_frame.json",
                               f"{mode}/planner_scan_frame.json")):
                record(made, "dental-ct", src, name, how, f"mode {mode}, orientation trusted by the phantom record")
        # the same volume without the phantom record: the module trusts no side and blocks numbers and fusion
        bare = work / "ct_norecord"
        bare.mkdir()
        shutil.copyfile(vol, bare / "phantom-norec_cbct.nii.gz")
        shutil.copyfile(lab, bare / "phantom-norec_cbct_labels.nii.gz")
        res = work / "ct_blocked"
        run("dentalct", "analyze", "--image", str(bare / "phantom-norec_cbct.nii.gz"), "--labels",
            str(bare / "phantom-norec_cbct_labels.nii.gz"), "--scan", str(ct / "scan"), "--out", str(res),
            "--no-figures", "--mode", "research")
        for src, name in ((res / "phantom-norec_cbct_analysis.json", "blocked/analysis.json"),
                          (res / "phantom-norec_cbct_planner.json", "blocked/planner.json")):
            record(made, "dental-ct", src, name, "dentalct analyze --scan --mode research on the phantom volume "
                   "without its record", "orientation unconfirmed: no numbers, no sides, no fusion")
        ct_small_field(made, work)
        ct_pulp(made, work)
        ct_variants(made, work)
        if photo:
            photo_variants(made, work)
        seg_from_phantom(made, ct, work)
        ceph = work / "ceph"
        # 29: the age of the photo module's own example patient, so that the synthetic adult is one person
        for variant, extra in (("adult", ["--age", "29"]), ("no_age", []), ("profile_left", ["--age", "29", "--mirrored"])):
            lm = ceph / variant / f"{PATIENT}_ceph_landmarks.json"
            run("dentalceph", "phantom", "--out", str(lm), "--case-id", PATIENT, "--pairs", *extra)
            run("dentalceph", "measure", str(lm), "--out", str(ceph / variant))
            record(made, "dental-ceph", ceph / variant / "ceph" / f"{PATIENT}_ceph.json", f"{variant}/ceph.json",
                   f"dentalceph phantom --pairs {' '.join(extra)}; dentalceph measure", variant)
        face_scans(made, work)
    if not everything:
        for m in [m for m in made if m["file"].startswith(NOT_COMMITTED)]:
            (out / m["file"]).unlink()
            made.remove(m)
        for d in sorted((p for p in out.rglob("*") if p.is_dir()), reverse=True):
            if not any(d.iterdir()):
                d.rmdir()
    (out / "fixtures.json").write_text(json.dumps({"made_by": "packages/dental-case/scripts/make_module_fixtures.py",
                                                    "files": made}, indent=1, ensure_ascii=False) + "\n",
                                       encoding="utf-8")
    return made


def main() -> int:
    made = generate(OUT)
    for m in made:
        print(f"{m['file']:55s} {(OUT / m['file']).stat().st_size:>9d}  {m['variant']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
