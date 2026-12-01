"""The orchestrator (PLT-RUN-01…04): explicit step states, idempotent, one failure stops nothing else; dental-ct only
in research mode and never on a study that may be the clinic's; numbering only with the clinician's declarations,
which reach the modules the way they take them.

Most tests stand in for the modules' CLIs with `FakeModules`, which records every command and writes the module's
own fixture output; `ran` runs the real dental-ct and dental-ceph commands once, on their own phantoms."""
from __future__ import annotations

import json
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

from dentalcase import build, case, declare, intake, locks, manifest, orchestrate, page, roles

from conftest import MODULE_FIXTURES

CLINICIAN = roles.Actor("clinician", "clin-01")
ASSISTANT = roles.Actor("assistant", "asst-01")


def _nifti(pad: bytes) -> bytes:
    hdr = bytearray(352)
    hdr[0:4] = struct.pack("<i", 348)
    hdr[344:348] = b"n+1\x00"
    return bytes(hdr) + pad


RECORD = json.dumps({"schema_version": "ct_phantom.v1", "study_id": "phantom:synth_cbct", "volume_sha256": "0" * 64,
                     "labels_sha256": "1" * 64, "derived": []}).encode()
SIDECAR = json.dumps({"schema_version": "ct_volume.v3", "study_id": "SYNTH001_cbct"}).encode()
LANDMARKS = json.dumps({"format": "dentalceph-landmarks", "version": "1.0", "case_id": "SYNTHPT1",
                        "image": {}, "landmarks": {}}).encode()
STL = b"\x00" * 80 + struct.pack("<I", 1) + b"\x00" * 50
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32

# the raw-looking names of the inbox (synthetic year 2090): none may reach the state, the case or a log
NAMES = {"volume": "export_20900101/demo_cbct.nii", "labels": "export_20900101/demo_cbct_labels.nii",
         "record": "export_20900101/demo_cbct_phantom.json", "landmarks": "demo_ceph_20900101.json",
         "scan": "demo_upper_20900101.stl", "photo": "demo_smile_20900101.jpg",
         "tmj": "demo_tmj_findings.json"}
CT = "cbct-a"


def ct_parts(volume=None, labels=None, record=RECORD) -> dict:
    return {"volume": volume or _nifti(b"volume"), "labels": labels or _nifti(b"labels"), "record": record}


def make_inbox(root: Path, parts: dict, names: dict | None = None) -> dict:
    """Write the inbox; return the answers the clinician gives for it (by sha256)."""
    names = {**NAMES, **(names or {})}
    roles_of = {"volume": ("cbct", CT), "labels": ("cbct_labels", CT), "record": ("cbct_record", CT),
                "sidecar": ("cbct_sidecar", CT), "scan": ("intraoral_scan_upper", None), "photo": ("photo", None)}
    answers = {}
    for part, data in parts.items():
        if data is None:
            continue
        name = names.get(part, f"export_20900101/{part}.bin")
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
        if part in roles_of:
            role, study = roles_of[part]
            answers[intake.hashlib.sha256(data).hexdigest()] = {"role": role, **({"study": study} if study else {})}
    return answers


def everything(volume=None, labels=None) -> dict:
    return {**ct_parts(volume, labels), "landmarks": LANDMARKS, "scan": STL, "photo": JPEG,
            "tmj": (MODULE_FIXTURES / "dental-tmj-mri/tmj_findings.synthetic.json").read_bytes()}


def take_in(tmp_path: Path, parts: dict, declare_all=True, name="case", names=None) -> Path:
    inbox, case_dir = tmp_path / f"{name}-inbox", tmp_path / name
    answers = make_inbox(inbox, parts, names)
    intake.intake(inbox, case_dir, {"case_id": "SYNTHPT1", "synthetic": True, "answers": answers}, CLINICIAN)
    if declare_all:
        studies = [k for k, (m, _) in manifest.study_modalities(case_dir).items() if m != "attachment"]
        declare.declare(case_dir, CLINICIAN, dentition_stage={k: "permanent" for k in studies}, sex="female",
                        age_at_study={k: (29, "years") for k in studies})
    return case_dir


def edited_analysis(edit) -> bytes:
    """dental-ct's research phantom analysis (a fixture the module wrote), edited."""
    doc = json.loads((MODULE_FIXTURES / "dental-ct/research/analysis.json").read_text(encoding="utf-8"))
    edit(doc)
    return json.dumps(doc).encode()


class FakeModules:
    """Stands in for the modules' CLIs: records every command it is given and writes the module's own fixture
    output where the command says (`--out`)."""
    OUTPUTS = {"analyze": [("dental-ct/research/analysis.json", "phantom-x_analysis.json"),
                           ("dental-ct/research/planner.json", "phantom-x_planner.json")],
               "measure": [("dental-ceph/adult/ceph.json", "ceph/SYNTHPT1_ceph.json")]}

    def __init__(self, outputs=None, code=0, stderr="ok", fail=(), boom=(), extra=()):
        self.calls: list[list[str]] = []
        self.outputs = self.OUTPUTS if outputs is None else outputs
        self.code, self.stderr, self.fail, self.boom, self.extra = code, stderr, fail, boom, extra

    def __call__(self, argv, cwd, timeout):
        self.calls.append(list(argv))
        sub = argv[1]
        if sub in self.boom:
            raise OSError("the stand-in broke")
        if sub in self.fail:
            return 1, "error"
        out = orchestrate._value(argv, "--out")
        for src, name in self.outputs.get(sub, []):
            dst = Path(cwd) / out / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(MODULE_FIXTURES / src, dst)
        for data, name in self.extra if out else ():
            (Path(cwd) / out / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(cwd) / out / name).write_bytes(data)
        return self.code, self.stderr

    def subcommands(self) -> list[str]:
        return [c[1] for c in self.calls]


def fake_env(fake: FakeModules, **kw) -> orchestrate.Environment:
    return orchestrate.Environment(tools={"dentalct": ["true"], "dentalceph": ["true"], "dentalseg": ["true"]},
                                   runner=fake, **kw)


def states(case_dir: Path) -> dict:
    return {s["step"]: (s["state"], s["reasons"]) for s in orchestrate.load_state(case_dir)["steps"]}


# ------------------------------------------------------------------------------------------------------------------
# with the real modules, once
# ------------------------------------------------------------------------------------------------------------------

GZ_NAMES = {"volume": "export_20900101/demo_cbct.nii.gz", "labels": "export_20900101/demo_cbct_labels.nii.gz"}


@pytest.fixture(scope="session")
def phantoms(tmp_path_factory):
    """Two phantoms of dental-ct (other voxels: another grid) and a cephalogram of dental-ceph, by their commands."""
    gen = tmp_path_factory.mktemp("phantoms")
    env = orchestrate.default_environment()
    for name, spacing in (("synth", "0.4"), ("other", "0.5")):
        subprocess.run([env.tools["dentalct"][0], "phantom", str(gen / name), "--name", name, "--spacing", spacing],
                       check=True, capture_output=True)
    subprocess.run([env.tools["dentalceph"][0], "phantom", "--out", str(gen / "lm.json"), "--case-id", "SYNTHPT1",
                    "--pairs", "--age", "29"], check=True, capture_output=True)
    return gen


@pytest.fixture(scope="session")
def ran(tmp_path_factory, phantoms):
    """A case whose CBCT and cephalogram are the modules' own phantoms, run with their real commands."""
    tmp = tmp_path_factory.mktemp("orchestrate")
    gen = phantoms
    parts = {**everything(volume=(gen / "synth/phantom-synth_cbct.nii.gz").read_bytes(),
                          labels=(gen / "synth/phantom-synth_cbct_labels.nii.gz").read_bytes()),
             "record": (gen / "synth/phantom-synth_cbct_phantom.json").read_bytes(),
             "landmarks": (gen / "lm.json").read_bytes()}
    case_dir = take_in(tmp, parts, names=GZ_NAMES)
    doc = orchestrate.run(case_dir, CLINICIAN)
    return case_dir, doc


def test_with_another_phantoms_record_dental_ct_runs_but_nothing_enters_the_case(phantoms, tmp_path):
    """Review of phase 1b, finding 1, with the real module: a volume with the record of another phantom. dental-ct
    finds the record not holding for these voxels; the platform keeps nothing of the run."""
    parts = {"volume": (phantoms / "synth/phantom-synth_cbct.nii.gz").read_bytes(),
             "labels": (phantoms / "synth/phantom-synth_cbct_labels.nii.gz").read_bytes(),
             "record": (phantoms / "other/phantom-other_cbct_phantom.json").read_bytes()}
    case_dir = take_in(tmp_path, parts, names=GZ_NAMES)
    doc = orchestrate.run(case_dir, CLINICIAN)
    step = orchestrate.load_state(case_dir)["steps"][0]
    assert (step["state"], step["codes"], step["outputs"]) == ("blocked", ["phantom_record_not_held"], [])
    assert not [r for r in doc["module_results"] if r["module"] == "dental-ct"]
    assert not (case_dir / "runs" / CT).exists()


def test_only_dental_ct_s_analysis_gives_its_phantom_verdict():
    """dental-ct's audit of 17.11.2026, stage 4: its planner files and fusion.json carry a `qa` block whose orientation
    is a status, not the analysis' record - the phantom verdict is read from the analysis alone (with those outputs
    every dental-ct step failed with a platform error, the test above)."""
    held = {"schema_version": "ct_analysis.v0.2", "study_kind": "phantom",
            "qa": {"orientation": {"lr": {"source": "header"}, "problems": []}}}
    assert orchestrate.phantom_held(held)
    for fmt in ("planner_export.v1", "planner_scan_frame.v1", "ct_fusion.v0.2"):
        assert not orchestrate.phantom_held({"schema_version": fmt, "study_kind": "phantom",
                                             "qa": {"orientation": "consistent"}})


def test_a_run_runs_what_it_can_and_names_why_not_the_rest(ran):
    case_dir, doc = ran
    assert states(case_dir) == {
        f"{CT}/dental-ct": ("done", []),
        "ceph-1/dental-ceph": ("done", []),
        "photo-1/dental-photo": ("blocked", ["not_implemented_in_this_version"]),
        "scan-1/dental-seg": ("blocked", ["no_registered_model"]),
        # phase 2: dental-ct's fusion with the scan visit waits for the scan's dental-seg document
        f"{CT}/dental-ct/with-scan-1": ("blocked", ["dependency_not_done"])}
    run_results = [r for r in doc["module_results"] if "-run-" in r["path"]]
    assert {r["module"] for r in run_results} == {"dental-ct", "dental-ceph"}
    assert all(r["accepted"] for r in run_results)
    assert any(r["module"] == "dental-tmj-mri" for r in doc["module_results"])      # from the inbox
    assert case.problems(doc) == [] and build.verify(case_dir) == []


def test_a_second_run_runs_nothing_and_gives_the_same_case(ran, tmp_path):
    case_dir = tmp_path / "again"
    shutil.copytree(ran[0], case_dir)
    before = {n: (case_dir / n).read_bytes() for n in ("case.json", "run_state.json", "manifest.json")}
    versions = sorted(p.name for p in (case_dir / "versions").iterdir())
    calls = []
    real = orchestrate.default_environment()
    real.runner = lambda argv, cwd, timeout: calls.append(argv) or (1, "")
    doc = orchestrate.run(case_dir, CLINICIAN, real)
    assert calls == []
    assert {n: (case_dir / n).read_bytes() for n in before} == before
    assert doc["case_version"] == ran[1]["case_version"]
    assert sorted(p.name for p in (case_dir / "versions").iterdir()) == versions       # no new version


def test_every_dental_ct_command_that_takes_a_mode_is_research(ran):
    case_dir, _ = ran
    ct = next(s for s in orchestrate.load_state(case_dir)["steps"] if s["module"] == "dental-ct")
    analyze = next(c for c in ct["commands"] if c[1] == "analyze")
    assert analyze[analyze.index("--mode") + 1] == "research" and analyze.count("--mode") == 1
    out = json.loads((case_dir / ct["outputs"][0]["path"]).read_text(encoding="utf-8"))
    assert out["mode"] == "research"


def test_the_declared_age_reaches_dental_ct_and_names_who_declared_it(ran):
    case_dir, _ = ran
    ct = next(s for s in orchestrate.load_state(case_dir)["steps"] if s["module"] == "dental-ct")
    confirm = next(c for c in ct["commands"] if c[1] == "confirm-age")
    assert orchestrate._value(confirm, "--by") == CLINICIAN.id and orchestrate._value(confirm, "--age") == "29Y"
    analysis = next(json.loads((case_dir / o["path"]).read_text(encoding="utf-8")) for o in ct["outputs"]
                    if "dentition" in json.loads((case_dir / o["path"]).read_text(encoding="utf-8")).get("qa", {}))
    assert analysis["qa"]["dentition"]["age"] == {"value": "029Y", "source": "doctor", "status": "known"}
    assert analysis["qa"]["orientation"]["status"] == "consistent"     # the phantom's record beside the renamed volume


def test_the_state_and_the_logs_hold_no_original_name_and_no_path_of_the_machine(ran):
    case_dir, _ = ran
    texts = [(case_dir / "run_state.json").read_text(encoding="utf-8"),
             (case_dir / "case.json").read_text(encoding="utf-8")]
    texts += [p.read_text(encoding="utf-8") for p in (case_dir / "runs").rglob("messages-*.txt")]
    assert len(texts) > 2
    for text in texts:
        for name in NAMES.values():
            assert Path(name).name not in text and "20900101" not in text
        assert str(case_dir) not in text and "/home/" not in text and "/tmp/" not in text


def test_the_page_shows_the_steps_in_glossary_words(ran):
    case_dir, doc = ran
    state = orchestrate.load_state(case_dir)
    html = page.render(doc, manifest.report(case_dir), "uk", state, manifest.basis(case_dir), actor=CLINICIAN)
    assert page.term("page_steps", "uk") in html and page.term("step_done", "uk") in html
    assert page.term("step_reason_no_registered_model", "uk") in html and page.term("page_col_state", "uk") in html
    assert page.term("page_run_outdated", "uk") not in html
    with pytest.raises(ValueError):                 # a case that still holds the results of an outdated run
        page.render(doc, None, "en", state, "0" * 64, actor=CLINICIAN)
    with pytest.raises(roles.PermissionDenied):
        page.render(doc, None, "uk", state, manifest.basis(case_dir), actor=roles.Actor("patient", "p"))


# ------------------------------------------------------------------------------------------------------------------
# with the modules stood in for
# ------------------------------------------------------------------------------------------------------------------

def test_without_the_declarations_numbering_does_not_run(tmp_path):
    case_dir = take_in(tmp_path, everything(), declare_all=False)
    fake = FakeModules()
    doc = orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    got = states(case_dir)
    assert got[f"{CT}/dental-ct"] == ("awaiting_clinician", ["awaiting_clinician"])
    assert got["scan-1/dental-seg"] == ("blocked", ["no_registered_model", "awaiting_clinician"])
    assert got["ceph-1/dental-ceph"] == ("done", [])           # no numbering there
    assert fake.subcommands() == ["measure"]
    ct = next(s for s in orchestrate.load_state(case_dir)["steps"] if s["module"] == "dental-ct")
    assert ct["codes"] == [f"clinical_input.dentition_stage.{CT}=null", f"clinical_input.age_at_study.{CT}=null"]
    declare.declare(case_dir, CLINICIAN, dentition_stage={CT: "permanent", "scan-1": "permanent"})
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    assert states(case_dir)[f"{CT}/dental-ct"][0] == "awaiting_clinician"      # the age of the study still missing
    assert "analyze" not in fake.subcommands()
    assert all(v is None for v in doc["clinical_input"]["dentition_stage"].values())


def test_the_declared_stage_reaches_dental_seg_with_a_registered_model(tmp_path):
    case_dir = take_in(tmp_path, {"scan": STL})
    model = tmp_path / "seg.pt"
    model.write_bytes(b"synthetic weights")
    registry = tmp_path / "registry.yaml"
    registry.write_text("models:\n  - {id: dental-seg/x, package: dental-seg, sha256: %s}\n"
                        % intake.hashlib.sha256(model.read_bytes()).hexdigest(), encoding="utf-8")
    declare.declare(case_dir, CLINICIAN, dentition_stage={"scan-1": "mixed"})
    fake = FakeModules(fail=("predict",))
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake, models={"dental-seg": str(model)}, registry=str(registry)))
    (predict,) = fake.calls
    assert predict[predict.index("--dentition") + 1] == "mixed"
    assert predict[predict.index("--checkpoint") + 1] == str(model)            # the file only where it runs
    staged = sorted(p.name for p in (case_dir / predict[2]).iterdir())
    assert staged == ["SYNTHPT1_upper.stl"]                    # the scan id dental-seg takes: <pseudonym>_<jaw>
    step = orchestrate.load_state(case_dir)["steps"][0]
    assert step["commands"][0][step["commands"][0].index("--checkpoint") + 1].startswith(orchestrate.MODEL)
    assert (step["state"], step["reasons"]) == ("failed", ["module_exit_nonzero"])
    registry.write_text("models: []\n", encoding="utf-8")                      # a model nobody registered
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake, models={"dental-seg": str(model)}, registry=str(registry)))
    assert states(case_dir)["scan-1/dental-seg"] == ("blocked", ["no_registered_model"])


def test_dental_seg_waits_for_the_stage_even_with_a_registered_model(tmp_path):
    case_dir = take_in(tmp_path, {"scan": STL}, declare_all=False)
    model = tmp_path / "seg.pt"
    model.write_bytes(b"synthetic weights")
    registry = tmp_path / "registry.yaml"
    registry.write_text("models:\n  - {package: dental-seg, sha256: %s}\n"
                        % intake.hashlib.sha256(model.read_bytes()).hexdigest(), encoding="utf-8")
    fake = FakeModules()
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake, models={"dental-seg": str(model)}, registry=str(registry)))
    assert states(case_dir)["scan-1/dental-seg"] == ("awaiting_clinician", ["awaiting_clinician"])
    assert fake.calls == []


def test_a_record_the_module_keeps_beside_its_result_is_not_a_result(tmp_path):
    case_dir = take_in(tmp_path, ct_parts())
    orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules(extra=[(RECORD, "study_phantom.json")])))
    step = orchestrate.load_state(case_dir)["steps"][0]
    assert step["state"] == "done" and len(step["outputs"]) == 2       # the analysis and the planner file only


@pytest.mark.parametrize("variant, codes", [
    ("no_record", ["no_phantom_record"]),
    ("sidecar", ["anonymiser_sidecar_in_case", "anonymiser_sidecar"]),
    ("sidecar_unanswered", ["anonymiser_sidecar_in_case"]),
    ("anonymiser_name", ["anonymiser_name_in_case"]),
    ("identifier_table", ["identifier_table_in_case"]),
    ("dicom", ["dicom_volume"]),
])
def test_a_study_that_may_be_the_clinics_is_blocked_before_any_command(tmp_path, variant, codes):
    parts, names = ct_parts(), None
    if variant == "no_record":
        parts["record"] = None
    elif variant == "sidecar":
        parts["sidecar"] = SIDECAR
    elif variant == "sidecar_unanswered":           # anywhere in the case, answered into no study
        parts["unanswered"] = SIDECAR
    elif variant == "anonymiser_name":              # the export kept the anonymiser's name of a clinic CBCT
        names = {"volume": "export_20900101/ABCD1234_cbct.nii"}
    elif variant == "identifier_table":             # the clinic's ID table came along (it is not taken in)
        parts["ids"], names = b"pseudo,card\nSYNTH001,000000\n", {"ids": "ids.csv"}
    else:
        parts["volume"] = b"\x00" * 128 + b"DICM" + b"\x02\x00" * 20
    case_dir = take_in(tmp_path, parts, names=names)
    fake = FakeModules()
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    step = orchestrate.load_state(case_dir)["steps"][0]
    assert (step["state"], step["reasons"], step["codes"]) == ("blocked", ["clinic_study_without_protocol"], codes)
    assert fake.calls == [] and step["commands"] == []


def test_the_guard_refuses_a_ct_command_out_of_research_mode_or_off_a_phantom(tmp_path):
    step = {"module": "dental-ct", "study_key": "s", "partner": None}
    record = tmp_path / "runs/s/dental-ct/in" / f"{orchestrate.CT_STEM}_phantom.json"
    record.parent.mkdir(parents=True)
    record.write_bytes(RECORD)
    good = orchestrate.ct_command("analyze", "--image", "v", "--labels", "l", "--study-id", "phantom:s", "--out", "o")
    orchestrate._guard(good, step, tmp_path)
    assert orchestrate.ct_command("confirm-age", "v").count("--mode") == 0
    for bad in (good[:-2], good[:-1] + ["clinical"], good + ["--mode", "clinical"], good + ["--mode=clinical"],
                good + ["--mod", "clinical"], good + ["--mo=clinical"], good + ["--m", "clinical"],
                good + ["--renumber-from-scan"], ["dentalct", "run", "v", "--mode", "research"],
                [a.replace("phantom:s", "SYNTH001_cbct") for a in good], ["dentalceph", "measure", "x"]):
        with pytest.raises(orchestrate.RunError):
            orchestrate._guard(bad, step, tmp_path)
    record.unlink()
    with pytest.raises(orchestrate.RunError):
        orchestrate._guard(good, step, tmp_path)


def test_a_failed_modality_does_not_stop_the_others(tmp_path):
    case_dir = take_in(tmp_path, everything())
    fake = FakeModules(fail=("confirm-age",))
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    got = states(case_dir)
    assert got[f"{CT}/dental-ct"] == ("failed", ["module_exit_nonzero"]) and got["ceph-1/dental-ceph"] == ("done", [])
    case_dir = take_in(tmp_path, everything(), name="boom")
    doc = orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules(boom=("measure",))))
    got = states(case_dir)
    assert got["ceph-1/dental-ceph"] == ("failed", ["platform_error"]) and got[f"{CT}/dental-ct"] == ("done", [])
    assert {r["module"] for r in doc["module_results"] if "-run-" in r["path"]} == {"dental-ct"}
    case_dir = take_in(tmp_path, everything(), name="notool")
    env = fake_env(FakeModules())
    del env.tools["dentalceph"]
    orchestrate.run(case_dir, CLINICIAN, env)
    got = states(case_dir)
    assert got["ceph-1/dental-ceph"] == ("failed", ["tool_not_found"]) and got[f"{CT}/dental-ct"] == ("done", [])


def test_a_second_run_runs_nothing_and_a_changed_step_runs_again(tmp_path):
    case_dir = take_in(tmp_path, everything())
    fake = FakeModules()
    first = orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    assert fake.subcommands() == ["confirm-age", "analyze", "meshes", "measure"]
    state = (case_dir / "run_state.json").read_bytes()
    again = orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    assert fake.subcommands() == ["confirm-age", "analyze", "meshes", "measure"]           # nothing ran
    assert (case_dir / "run_state.json").read_bytes() == state and again == first
    declare.declare(case_dir, CLINICIAN, age_at_study={CT: (30, "years")})
    assert not [r for s in manifest.compose(case_dir)["studies"] for r in s["results"] if "-run-" in r["path"]]
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    assert fake.subcommands()[4:] == ["confirm-age", "analyze", "meshes"]         # only the step the age changes
    assert orchestrate._value(fake.calls[4], "--age") == "30Y"


def test_a_kept_step_is_read_again_by_the_platform_as_it_is_now(tmp_path, monkeypatch):
    """Review of phase 1b, re-check N9: a step kept from an earlier run is judged by the platform's adapters as they
    are now (without running the module again), so its state never contradicts the case."""
    case_dir = take_in(tmp_path, {"landmarks": LANDMARKS})
    fake = FakeModules()
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    real = orchestrate.adapters.read_bytes
    monkeypatch.setattr(orchestrate.adapters, "read_bytes", lambda module, raw: orchestrate.adapters.Read(
        module, "0" * 64, False, rejection={"code": "unknown_version"}))
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    assert states(case_dir)["ceph-1/dental-ceph"] == ("failed", ["results_not_accepted"])
    monkeypatch.setattr(orchestrate.adapters, "read_bytes", real)
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    assert states(case_dir)["ceph-1/dental-ceph"] == ("done", []) and fake.subcommands() == ["measure"]


def test_every_visit_of_a_case_gets_its_own_scan_id(tmp_path):
    case_dir = take_in(tmp_path, {"scan": STL})
    later = tmp_path / "later-inbox"
    later.mkdir()
    second = STL[:-50] + b"\x01" * 50          # another scan of the upper jaw: a later visit
    (later / "demo_upper_20960101.stl").write_bytes(second)
    intake.intake(later, case_dir, {"case_id": "SYNTHPT1", "synthetic": True,
                                    "answers": {intake.hashlib.sha256(second).hexdigest(): {"role": "intraoral_scan_upper"}}},
                  CLINICIAN)
    declare.declare(case_dir, CLINICIAN, dentition_stage={"scan-1": "mixed", "scan-2": "permanent"},
                    age_at_study={"scan-1": (8, "years"), "scan-2": (14, "years")})
    model = tmp_path / "seg.pt"
    model.write_bytes(b"synthetic weights")
    registry = tmp_path / "registry.yaml"
    registry.write_text("models:\n  - {package: dental-seg, sha256: %s}\n"
                        % intake.hashlib.sha256(model.read_bytes()).hexdigest(), encoding="utf-8")
    fake = FakeModules(fail=("predict",))
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake, models={"dental-seg": str(model)}, registry=str(registry)))
    staged = {c[c.index("--dentition") + 1]: sorted(p.name for p in (case_dir / c[2]).iterdir()) for c in fake.calls}
    assert staged == {"mixed": ["SYNTHPT1_upper.stl"], "permanent": ["SYNTHPT1_upper2.stl"]}


def test_a_new_version_of_a_module_runs_its_step_again(tmp_path):
    case_dir = take_in(tmp_path, {"landmarks": LANDMARKS})
    fake = FakeModules()
    for version in ("1.0", "1.0", "1.1"):
        orchestrate.run(case_dir, CLINICIAN, fake_env(fake, versions={"dental-ceph": version}))
    assert fake.subcommands() == ["measure", "measure"]
    assert orchestrate.load_state(case_dir)["steps"][0]["module_version"] == "1.1"


def test_an_interrupted_step_runs_again(tmp_path):
    case_dir = take_in(tmp_path, {**ct_parts()})
    fake = FakeModules()
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    state = orchestrate.load_state(case_dir)
    state["steps"][0]["state"] = "running"
    (case_dir / "run_state.json").write_text(json.dumps(state), encoding="utf-8")
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    assert fake.subcommands() == ["confirm-age", "analyze", "meshes"] * 2 \
        and states(case_dir)[f"{CT}/dental-ct"][0] == "done"


def test_the_results_of_a_step_that_no_longer_holds_leave_the_case_and_the_folder(tmp_path):
    case_dir = take_in(tmp_path, {**ct_parts(), "landmarks": LANDMARKS})
    first = orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules()))
    ct = next(s for s in orchestrate.load_state(case_dir)["steps"] if s["module"] == "dental-ct")
    assert all((case_dir / o["path"]).is_file() for o in ct["outputs"]) and (case_dir / f"runs/{CT}").is_dir()
    later = tmp_path / "later-inbox"            # a second intake brings the anonymiser's sidecar, answered or not
    later.mkdir()
    (later / "sidecar.json").write_bytes(SIDECAR)
    intake.intake(later, case_dir, {"case_id": "SYNTHPT1", "synthetic": True}, CLINICIAN)
    held = build.case.load(case_dir / "case.json")
    assert not [r for r in held["module_results"] if "-run-" in r["path"]]       # out until a run stands behind them
    doc = orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules()))
    assert states(case_dir)[f"{CT}/dental-ct"] == ("blocked", ["clinic_study_without_protocol"])
    assert not any((case_dir / o["path"]).exists() for o in ct["outputs"]) and not (case_dir / f"runs/{CT}").exists()
    assert not [r for r in doc["module_results"] if r["module"] == "dental-ct"]
    assert [r for r in doc["module_results"] if r["module"] == "dental-ceph"]       # the other step holds
    assert doc["case_version"] > first["case_version"]


def test_a_module_that_withholds_its_whole_result_is_a_refusal_and_no_result_is_a_failure(tmp_path):
    case_dir = take_in(tmp_path, ct_parts())
    rule36 = edited_analysis(lambda d: d["qa"]["dentition"].update(blocked=True))   # dental-ct's own rule 3.6
    orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules(outputs={}, extra=[(rule36, "phantom-x_analysis.json")])))
    assert states(case_dir)[f"{CT}/dental-ct"] == ("module_refused", ["whole_result_blocked"])
    case_dir = take_in(tmp_path, ct_parts(), name="nothing")
    orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules(outputs={})))
    assert states(case_dir)[f"{CT}/dental-ct"] == ("failed", ["no_module_output"])


def test_a_phantom_record_that_does_not_hold_leaves_nothing_in_the_case(tmp_path):
    """dental-ct alone checks a record against the voxels (inside analyze): when it does not find it holding, the
    study may be the clinic's, and its results and work folder go (review of phase 1b, finding 1)."""
    case_dir = take_in(tmp_path, {**ct_parts(), "landmarks": LANDMARKS})
    not_held = {"analyze": [("dental-ct/blocked/analysis.json", "phantom-x_analysis.json")]}   # no record held
    fake = FakeModules(outputs=not_held)
    doc = orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    step = next(s for s in orchestrate.load_state(case_dir)["steps"] if s["module"] == "dental-ct")
    assert (step["state"], step["reasons"], step["codes"], step["outputs"]) == (
        "blocked", ["phantom_not_confirmed"], ["phantom_record_not_held"], [])
    assert not (case_dir / f"runs/{CT}/dental-ct").exists()
    assert not [r for r in doc["module_results"] if r["module"] == "dental-ct"]
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    assert fake.subcommands().count("analyze") == 1               # the module's verdict stands: not run again


def test_results_the_platform_does_not_accept_fail_the_step_and_stay_with_their_codes(tmp_path):
    case_dir = take_in(tmp_path, ct_parts())
    unknown = edited_analysis(lambda d: d.update(schema_version="ct_analysis.v9"))
    fake = FakeModules(outputs={}, extra=[(unknown, "phantom-x_analysis.json")])
    doc = orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    step = orchestrate.load_state(case_dir)["steps"][0]
    assert (step["state"], step["reasons"], step["codes"]) == ("failed", ["results_not_accepted"], ["unknown_version"])
    (r,) = [r for r in doc["module_results"] if r["module"] == "dental-ct"]
    assert not r["accepted"] and r["rejection"]["code"] == "unknown_version"
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    assert fake.subcommands().count("analyze") == 1


def test_an_input_changed_since_the_intake_fails_its_step(tmp_path):
    case_dir = take_in(tmp_path, {**ct_parts(), "landmarks": LANDMARKS})
    rep = manifest.report(case_dir)
    volume = next(e["path"] for e in rep["files"] if e.get("role") == "cbct")
    (case_dir / volume).write_bytes(_nifti(b"another volume"))
    fake = FakeModules()
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    step = next(s for s in orchestrate.load_state(case_dir)["steps"] if s["module"] == "dental-ct")
    assert (step["state"], step["reasons"], step["codes"]) == ("failed", ["platform_error"], ["error=RunError"])
    assert fake.subcommands() == ["measure"]


def test_the_modules_messages_pass_the_privacy_screen(tmp_path):
    case_dir = take_in(tmp_path, {"landmarks": LANDMARKS})
    orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules(stderr="measured SYNTHPT1 on 2090-01-01")))
    (log,) = (case_dir / "runs").rglob("messages-*.txt")
    assert "2090" not in log.read_text(encoding="utf-8") and "withheld" in log.read_text(encoding="utf-8")
    case_dir = take_in(tmp_path, {"landmarks": LANDMARKS}, name="paths")
    trace = ('Traceback:\n  File "/Users/some one/dental_os/.venv/lib/x.py", line 3\nwrote runs/ceph-1/out/a.json\n'
             "read /Volumes/Clinic Data/Some_Name/export")
    orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules(stderr=trace)))
    (log,) = (case_dir / "runs").rglob("messages-*.txt")
    text = log.read_text(encoding="utf-8")
    assert "/Users/" not in text and "one" not in text and "Some_Name" not in text and "Data" not in text
    assert 'File "<path>", line 3' in text and "runs/ceph-1/out/a.json" in text
    case_dir = take_in(tmp_path, {"landmarks": LANDMARKS}, name="plain")
    orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules(stderr="measured 42 values")))
    (log,) = (case_dir / "runs").rglob("messages-*.txt")
    assert log.read_text(encoding="utf-8") == "measured 42 values\n"


def test_a_profile_without_the_module_runs_nothing_of_it(tmp_path):
    case_dir = take_in(tmp_path, everything())
    fake = FakeModules()
    orchestrate.run(case_dir, CLINICIAN, fake_env(fake), profile="product")
    assert fake.calls == []
    assert {s: v[1] for s, v in states(case_dir).items()} == {s: ["module_not_in_profile"] for s in states(case_dir)}


def test_only_the_roles_that_may_run_and_one_run_at_a_time(tmp_path):
    case_dir = take_in(tmp_path, {"landmarks": LANDMARKS})
    for role in ("patient", "admin", "auditor"):
        with pytest.raises(roles.PermissionDenied):
            orchestrate.run(case_dir, roles.Actor(role, "x"), fake_env(FakeModules()))
    with locks.exclusive(case_dir / orchestrate.LOCK, "a run"):         # another run holds the case
        with pytest.raises(orchestrate.RunError):
            orchestrate.run(case_dir, ASSISTANT, fake_env(FakeModules()))
    (case_dir / orchestrate.LOCK).write_text("left by a run that was killed", encoding="utf-8")
    (case_dir / build.LOCK).write_text("left by a write that was killed", encoding="utf-8")
    orchestrate.run(case_dir, ASSISTANT, fake_env(FakeModules()))            # a lock file alone stops nothing


def test_only_synthetic_cases_run_and_only_after_the_intake(tmp_path):
    with pytest.raises(orchestrate.RunError):
        orchestrate.run(tmp_path, CLINICIAN, fake_env(FakeModules()))
    case_dir = take_in(tmp_path, {"landmarks": LANDMARKS})
    rep = manifest.report(case_dir)
    rep["synthetic"] = False
    (case_dir / manifest.REPORT).write_text(json.dumps(rep), encoding="utf-8")
    with pytest.raises(orchestrate.RunError):
        orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules()))


def test_a_damaged_state_neither_adds_a_result_nor_deletes_a_file(tmp_path):
    case_dir = take_in(tmp_path, {"landmarks": LANDMARKS})
    orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules()))
    outside = tmp_path / "keep-me.txt"
    outside.write_text("not the case's", encoding="utf-8")
    state = json.loads((case_dir / "run_state.json").read_text(encoding="utf-8"))
    state["steps"][0]["outputs"].append({"path": "../keep-me.txt", "sha256": "0" * 64})
    (case_dir / "run_state.json").write_text(json.dumps(state), encoding="utf-8")
    with pytest.raises(orchestrate.RunError):
        orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules()))
    with pytest.raises(manifest.StateError):
        manifest.compose(case_dir)
    assert outside.read_text(encoding="utf-8") == "not the case's"


def test_a_damaged_intake_report_points_no_run_elsewhere(tmp_path):
    case_dir = take_in(tmp_path, {"landmarks": LANDMARKS})
    rep = manifest.report(case_dir)
    entry = next(e for e in rep["files"] if e["fate"] == "input")
    entry["path"] = "inputs/ceph-1/../../../outside.json"
    (case_dir / manifest.REPORT).write_text(json.dumps(rep), encoding="utf-8")
    fake = FakeModules()
    with pytest.raises(orchestrate.RunError):
        orchestrate.run(case_dir, CLINICIAN, fake_env(fake))
    assert fake.calls == []


def test_an_input_changed_after_a_run_takes_the_runs_results_out(tmp_path):
    case_dir = take_in(tmp_path, {**ct_parts(), "landmarks": LANDMARKS})
    orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules()))
    ct = next(s for s in orchestrate.load_state(case_dir)["steps"] if s["module"] == "dental-ct")
    volume = next(i["path"] for i in ct["inputs"] if "/cbct-" in i["path"] and "labels" not in i["path"]
                  and "record" not in i["path"])
    (case_dir / volume).write_bytes(_nifti(b"changed after the run"))
    doc = orchestrate.run(case_dir, CLINICIAN, fake_env(FakeModules()))
    assert states(case_dir)[f"{CT}/dental-ct"] == ("failed", ["platform_error"])
    assert not any((case_dir / o["path"]).exists() for o in ct["outputs"])
    assert not [r for r in doc["module_results"] if r["module"] == "dental-ct"]
