"""The dental-ct part of packages/dental-case/scripts/make_module_fixtures.py, run on its own.

Writes under OUT/dental-ct/ the outputs the platform's fixtures are made of, with the code of the tree WT:
the phantom with its scan analysed in research and clinical mode, the same volume without the phantom's record
(blocked), and then every `ct_*` step the generator defines (small field, pulp, variants ... - found by name, so a
new step of the generator is run too).  With --update the outputs are copied over the committed fixtures of WT and
their sha256 in fixtures.json is updated (every other entry stays as it is).

    python3 ct_fixtures.py <WT> <OUT> [--update]        (<OUT>: a new or empty folder)

Run it through phantom_outputs.sh (lock, PYTHONPATH, DENTALCT_CONFIG).  A tree without packages/dental-case takes
the generator of another tree: GENERATOR_WT=<tree with it> (then --update is refused: there is nothing to update).

The first commands (phantom, the two modes, the blocked run) are a COPY of the generator's own lines in generate();
the copy is compared with those lines at every run.  The script follows the generator only while (a) that copy is
the same and (b) every committed dental-ct fixture is made.  If either fails it says so, exits with 3 and refuses
--update: bring the copy below in line with the generator first.
Exit status: 0 made (and updated, with --update); 1 <OUT> is not empty or a step of the generator failed;
2 wrong arguments or options, no generator, or the generator lacks what this script calls; 3 see above.
"""
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

named = [a for a in sys.argv[1:] if not a.startswith("-")]
options = [a for a in sys.argv[1:] if a.startswith("-")]
if len(named) != 2 or any(o != "--update" for o in options):
    print(("unknown option: " + ", ".join(o for o in options if o != "--update") + "\n\n" if len(named) == 2 else "")
          + __doc__)
    sys.exit(2)
UPDATE = "--update" in options
WT, OUT = Path(named[0]).resolve(), Path(named[1]).resolve()
if OUT.exists() and any(OUT.iterdir()):
    print(f"{OUT} is not empty: name a new folder for the outputs (this script deletes nothing)")
    sys.exit(1)
GEN = WT / "packages/dental-case/scripts/make_module_fixtures.py"
if not GEN.is_file():          # a tree without dental-case: the generator of another tree
    if not os.environ.get("GENERATOR_WT"):
        print(f"no {GEN}: set GENERATOR_WT to a tree that has packages/dental-case")
        sys.exit(2)
    if UPDATE:
        print(f"--update refused before the run: {WT} has no packages/dental-case, so it has no fixtures to update")
        sys.exit(2)
    GEN = Path(os.environ["GENERATOR_WT"]) / "packages/dental-case/scripts/make_module_fixtures.py"
    if not GEN.is_file():
        print(f"no generator at {GEN}")
        sys.exit(2)
spec = importlib.util.spec_from_file_location("mmf", GEN)
mmf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mmf)
lacking = [name for name in ("run", "record", "made_out") if not hasattr(mmf, name)]
if lacking:
    print(f"the generator {GEN} has no {', '.join(lacking)}: it has changed, and this script must follow it")
    sys.exit(2)


def first_commands(text: str, end: str) -> str:
    """The lines from `ct = work / "ct"` up to the line that starts with `end`, without indent, comments, blank lines
    and white space - the generator's first dental-ct commands, or this script's copy of them."""
    kept, on = [], False
    for line in text.splitlines():
        s = line.strip()
        on = on or s.startswith('ct = work / "ct"')
        if on and re.match(end, s):
            break
        if on and s and not s.startswith("#"):
            kept.append(s.replace("mmf.", ""))
    return re.sub(r"\s+", "", "".join(kept))


theirs = first_commands(GEN.read_text(encoding="utf-8"), r"ct_\w+\(made, work\)")
mine = first_commands(Path(__file__).read_text(encoding="utf-8"), r"steps = ")
DRIFT = not theirs or theirs != mine

OUT.mkdir(parents=True, exist_ok=True)
mmf.made_out[0] = OUT
made = []
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    ct = work / "ct"
    mmf.run("dentalct", "phantom", str(ct), "--name", "synth", "--scan")
    vol, lab = ct / "phantom-synth_cbct.nii.gz", ct / "phantom-synth_cbct_labels.nii.gz"
    for mode in ("research", "clinical"):
        res = work / f"ct_{mode}"
        args = ["dentalct", "analyze", "--image", str(vol), "--labels", str(lab), "--scan", str(ct / "scan"),
                "--out", str(res), "--no-figures"]
        mmf.run(*(args + (["--mode", "research"] if mode == "research" else [])))
        how = "dentalct phantom --scan; dentalct analyze --scan" + (" --mode research" if mode == "research"
                                                                   else " (the module's default mode)")
        for src, name in ((res / "phantom-synth_cbct_analysis.json", f"{mode}/analysis.json"),
                          (res / "phantom-synth_cbct_planner.json", f"{mode}/planner.json"),
                          (res / "fusion" / "phantom-synth_cbct_fusion.json", f"{mode}/fusion.json"),
                          (res / "fusion" / "phantom-synth_cbct_planner_scan_frame.json",
                           f"{mode}/planner_scan_frame.json")):
            mmf.record(made, "dental-ct", src, name, how, f"mode {mode}, orientation trusted by the phantom record")
    bare = work / "ct_norecord"
    bare.mkdir()
    shutil.copyfile(vol, bare / "phantom-norec_cbct.nii.gz")
    shutil.copyfile(lab, bare / "phantom-norec_cbct_labels.nii.gz")
    res = work / "ct_blocked"
    mmf.run("dentalct", "analyze", "--image", str(bare / "phantom-norec_cbct.nii.gz"), "--labels",
            str(bare / "phantom-norec_cbct_labels.nii.gz"), "--scan", str(ct / "scan"), "--out", str(res),
            "--no-figures", "--mode", "research")
    for src, name in ((res / "phantom-norec_cbct_analysis.json", "blocked/analysis.json"),
                      (res / "phantom-norec_cbct_planner.json", "blocked/planner.json")):
        mmf.record(made, "dental-ct", src, name, "dentalct analyze --scan --mode research on the phantom volume "
                   "without its record", "orientation unconfirmed: no numbers, no sides, no fusion")
    steps = [n for n, f in vars(mmf).items() if n.startswith("ct_") and callable(f)]
    for name in steps:                                   # the generator's own further dental-ct steps
        getattr(mmf, name)(made, work)
    print("generator steps run:", ", ".join(steps) or "none")
for m in made:
    if not m["file"].endswith(".json"):
        print(m["file"])
        continue
    d = json.loads((OUT / m["file"]).read_text(encoding="utf-8"))
    print(m["file"], d.get("schema_version"), d.get("coordinate_system") or d.get("status"))

index_file = GEN.parents[1] / "tests/data/modules/fixtures.json"
by = {m["file"]: m for m in made}
missed = []
if index_file.is_file():
    index = json.loads(index_file.read_text(encoding="utf-8"))
    missed = [e["file"] for e in index["files"] if e["file"].startswith("dental-ct/") and e["file"] not in by]
    if missed:
        print("NOT MADE: committed dental-ct fixtures this script did not make (the generator has changed):",
              ", ".join(missed))
    else:
        print("every committed dental-ct fixture was made:",
              sum(1 for e in index["files"] if e["file"].startswith("dental-ct/")))
else:
    print(f"no {index_file}: whether every committed dental-ct fixture was made is NOT checked")
if DRIFT:
    print("NOT THE GENERATOR'S COMMANDS: the first dental-ct commands of generate() in", GEN,
          "are not the ones copied into this script (from `ct = work / \"ct\"` to the first ct_* step):",
          "the outputs above may not be what the generator makes - compare the two and bring the copy in line")
if missed or DRIFT:
    if UPDATE:
        print("--update refused: this script no longer follows the generator")
    sys.exit(3)
if UPDATE:
    fx = WT / "packages/dental-case/tests/data/modules"
    index = json.loads((fx / "fixtures.json").read_text(encoding="utf-8"))
    for e in index["files"]:
        if e["file"] in by:
            shutil.copyfile(OUT / e["file"], fx / e["file"])
            e["sha256"] = by[e["file"]]["sha256"]
    (fx / "fixtures.json").write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("updated", sum(e["file"] in by for e in index["files"]), "committed fixtures")
