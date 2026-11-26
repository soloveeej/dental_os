"""Reproduce test_with_another_phantoms_record_dental_ct_runs_but_nothing_enters_the_case and print the exception the
orchestrator turns into error=<name>."""
import subprocess, sys, tempfile, traceback
from pathlib import Path
sys.path.insert(0, "/home/claude/wt_land/packages/dental-case/tests")
import test_orchestrate as T
from dentalcase import orchestrate

orig = orchestrate._execute
def wrapped(case_dir, step, env):
    try:
        return orig(case_dir, step, env)
    except Exception:
        traceback.print_exc()
        raise
orchestrate._execute = wrapped
tmp = Path(tempfile.mkdtemp(prefix="orch", dir="/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/orch"))
gen = tmp / "phantoms"; gen.mkdir()
env = orchestrate.default_environment()
print("dentalct tool:", env.tools["dentalct"])
for name, spacing in (("synth", "0.4"), ("other", "0.5")):
    subprocess.run([env.tools["dentalct"][0], "phantom", str(gen / name), "--name", name, "--spacing", spacing],
                   check=True, capture_output=True)
parts = {"volume": (gen / "synth/phantom-synth_cbct.nii.gz").read_bytes(),
         "labels": (gen / "synth/phantom-synth_cbct_labels.nii.gz").read_bytes(),
         "record": (gen / "other/phantom-other_cbct_phantom.json").read_bytes()}
case_dir = T.take_in(tmp / "case", parts, names=T.GZ_NAMES)
doc = orchestrate.run(case_dir, T.CLINICIAN)
step = orchestrate.load_state(case_dir)["steps"][0]
print({k: step.get(k) for k in ("state", "reasons", "codes", "exit_codes")})
