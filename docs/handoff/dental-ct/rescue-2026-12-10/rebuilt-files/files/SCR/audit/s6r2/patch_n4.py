"""Round 2 of stage 6, N4: a resumed session's settings are compared with the ones in force (the last change, else the
first), so a return to the first settings is recorded too; model.json's training record is a function a test reads
without torch.  usage: patch_n4.py <package dir>"""
import sys
from pathlib import Path

PKG = Path(sys.argv[1])


def patch(rel, pairs):
    p = PKG / rel
    s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, (rel, a[:100], s.count(a))
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8")


patch("src/dentalct/nnunet/trainers.py", [(
    '''            # the record keeps the first session's settings and adds a resumed session's where they differ: a budget or
            # a learning rate changed between sessions is part of how the model was trained (review of stage 6 of the
            # dental-ct audit of 17.11.2026, M3 - the first session's overwrote them unseen)
            if self.dentalct_state.get("settings") != now:
                self.dentalct_state.setdefault("settings_on_resume", []).append(
                    {"from_epoch": int(self.current_epoch), **now})''',
    '''            # the record keeps the first session's settings and adds a resumed session's where they differ from the
            # ones in force - the last change, else the first: a budget or a learning rate changed between sessions is
            # part of how the model was trained (review of stage 6 of the dental-ct audit of 17.11.2026, M3 - the first
            # session's overwrote them unseen; its recheck, N4 - a return to the first settings went unrecorded)
            changes = self.dentalct_state.get("settings_on_resume") or []
            in_force = {k: v for k, v in changes[-1].items() if k != "from_epoch"} if changes else \\
                self.dentalct_state.get("settings")
            if in_force != now:
                self.dentalct_state.setdefault("settings_on_resume", []).append(
                    {"from_epoch": int(self.current_epoch), **now})''')])
patch("src/dentalct/nnunet/model.py", [
    ('''def export_model(results_dir, out_zip, folds=None, fp16: bool = True, extra_meta: dict | None = None,''',
     '''def training_record(state: dict) -> dict:
    """What model.json keeps of a fold's ``dentalct_state.json`` (P1-11): the first session's settings, the planned
    epochs and each resumed session's settings where they changed (review of stage 6, M3; its recheck, N4)."""
    return {**(state.get("settings") or {}), "planned_epochs": state.get("planned_epochs"),
            **({"settings_on_resume": state["settings_on_resume"]} if state.get("settings_on_resume") else {})}


def export_model(results_dir, out_zip, folds=None, fp16: bool = True, extra_meta: dict | None = None,'''),
    ('''            if state.is_file():
                st = json.loads(state.read_text(encoding="utf-8"))
                meta.setdefault("training", {})[f] = {**(st.get("settings") or {}),
                                                      "planned_epochs": st.get("planned_epochs"),
                                                      **({"settings_on_resume": st["settings_on_resume"]}
                                                         if st.get("settings_on_resume") else {})}''',
     '''            if state.is_file():
                meta.setdefault("training", {})[f] = training_record(json.loads(state.read_text(encoding="utf-8")))''')])
patch("tests/test_nnunet_axes.py", [
    ('''    """Review of stage 6, M3: the trainer's record of its settings (model.json's ``training``) - a resumed session
    whose settings differ (another budget) adds them, from its epoch on, and never overwrites the first session's;
    a session with the same settings adds nothing."""''',
     '''    """Review of stage 6, M3: the trainer's record of its settings (model.json's ``training``) - a resumed session
    whose settings differ (another budget) adds them, from its epoch on, and never overwrites the first session's;
    a session with the settings in force adds nothing.  Its recheck, N4: a later session back on the first settings
    adds them again (the record suggested the changed ones ran to the end), and model.json keeps the record (M3o1)."""'''),
    ('''    same = trainer(dict(first), 40)
    same._load_state()
    assert "settings_on_resume" not in same.dentalct_state
''', '''    same = trainer(dict(first), 40)
    same._load_state()
    assert "settings_on_resume" not in same.dentalct_state
    (tmp_path / state_file).write_text(json.dumps(t.dentalct_state), encoding="utf-8")
    back = trainer(dict(first), 80)
    back._load_state()
    assert back.dentalct_state["settings_on_resume"] == [{"from_epoch": 40, **later}, {"from_epoch": 80, **first}]
    again = trainer(dict(first), 120)                       # the settings in force are the first again: nothing new
    (tmp_path / state_file).write_text(json.dumps(back.dentalct_state), encoding="utf-8")
    again._load_state()
    assert again.dentalct_state["settings_on_resume"] == back.dentalct_state["settings_on_resume"]
    from dentalct.nnunet.model import training_record

    assert training_record(back.dentalct_state) == {**first, "planned_epochs": 300,
                                                    "settings_on_resume": back.dentalct_state["settings_on_resume"]}
    assert training_record(same.dentalct_state) == {**first, "planned_epochs": 300}
''')])
print("ok")
