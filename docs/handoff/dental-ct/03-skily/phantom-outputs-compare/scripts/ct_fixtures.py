"""The dental-ct part of packages/dental-case/scripts/make_module_fixtures.py, run on its own: writes the dental-ct
fixtures under OUT (argv[2]) exactly as the script's `generate` does, and, with --update, copies them over the
committed ones of the worktree (argv[1]) and updates their sha256 in fixtures.json (every other entry as it is)."""
import importlib.util, json, os, shutil, sys, tempfile
from pathlib import Path

WT, OUT = Path(sys.argv[1]), Path(sys.argv[2])
GEN = WT / "packages/dental-case/scripts/make_module_fixtures.py"
if not GEN.is_file():          # a worktree without dental-case: the generator of another tree (GENERATOR_WT)
    GEN = Path(os.environ["GENERATOR_WT"]) / "packages/dental-case/scripts/make_module_fixtures.py"
spec = importlib.util.spec_from_file_location("mmf", GEN)
mmf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mmf)
if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir(parents=True)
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
    mmf.ct_small_field(made, work)
for m in made:
    d = json.loads((OUT / m["file"]).read_text(encoding="utf-8"))
    print(m["file"], d.get("schema_version"), d.get("coordinate_system") or d.get("status"), sorted(d))
if "--update" in sys.argv:
    fx = WT / "packages/dental-case/tests/data/modules"
    index = json.loads((fx / "fixtures.json").read_text(encoding="utf-8"))
    by = {m["file"]: m for m in made}
    for e in index["files"]:
        if e["file"] in by:
            shutil.copyfile(OUT / e["file"], fx / e["file"])
            e["sha256"] = by[e["file"]]["sha256"]
    (fx / "fixtures.json").write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("updated", sum(e["file"] in by for e in index["files"]), "committed fixtures")
