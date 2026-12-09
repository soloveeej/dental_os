"""Checks for q4_faces.py on the synthetic archive of test_q4_views.py (run: python3 test_q4_faces.py)."""
import collections
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile

TESTS = os.path.dirname(os.path.abspath(__file__))
HERE = os.path.dirname(TESTS)          # the scripts lie one level up
sys.path[:0] = [HERE, TESTS]
import census_env  # noqa: E402
import q4_faces as qf  # noqa: E402
import test_q4_views as tv  # noqa: E402


def run(script, args, cwd):
    r = census_env.run_script(os.path.join(cwd, script), args, cwd=cwd)
    assert r.returncode == 0, r.stderr
    return r.stdout


def main():
    t = qf.T3
    f1 = {"red": 0.01, "skin": 0.1, "frontal": 1, "frontal_size": 0.4, "profile": 0, "profile_size": 0.0}
    face = {"n": 1, "score": 0.9, "size": 0.4, "eye_rel": 0.4, "yaw": 0.05, "mouth_ratio": 0.8, "teeth_rel": 0.0}
    assert qf.label3(f1, face, ".jpg", t) == "rest"
    assert qf.label3(f1, {**face, "teeth_rel": 0.2}, ".jpg", t) == "smile"
    assert qf.label3(f1, {**face, "mouth_ratio": 1.1}, ".jpg", t) == "smile"
    assert qf.label3(f1, {**face, "yaw": 0.5}, ".jpg", t) == "three_quarter"
    assert qf.label3(f1, {**face, "yaw": 0.1, "eye_rel": 0.1}, ".jpg", t) == "profile"
    assert qf.label3({**f1, "red": 0.4}, face, ".jpg", t) == "io"                        # retracted IO frontal
    assert qf.label3(f1, {"n": 0}, ".jpg", t) == "other"                                  # Haar alone is not enough
    assert qf.label3({**f1, "profile": 1, "profile_size": 0.3}, {"n": 0}, ".jpg", t) == "profile"
    c = collections.Counter(smile=1, profile=1, io=5)
    assert qf.kind3(c, t) == "smile+profile+io" and qf.kind3(collections.Counter(io=9), t) == "io only"

    tmp = tempfile.mkdtemp()
    try:
        photos, arch = tv.build(tmp)
        work = os.path.join(tmp, "work")
        os.makedirs(work)
        for f in ("q4_views.py", "q4_faces.py"):
            shutil.copy(os.path.join(HERE, f), work)
        out = os.path.join(arch, "_Q4_перевірка_архіву")
        run("q4_views.py", [photos, arch, "--out", out, "--cascades", census_env.cascades(), "--procs", "2",
                            "--budget", "120"], work)
        s = run("q4_faces.py", ["--model", census_env.yunet(), "--out", out, "--procs", "2"], work)
        assert s.strip().endswith("DONE"), s
        for n in tv.NAMES + [tmp]:
            assert n not in s, f"leak: {n}"
        res = json.loads(s.splitlines()[-2])
        assert res["photos_by_estimate"] == {"face?": 12, "other": 11, "io": 17}, res["photos_by_estimate"]
        assert res["patients_by_best_session"] == {"io only": 2, "neither": 1}, res["patients_by_best_session"]
        with open(os.path.join(out, "candidates.csv"), encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh, delimiter=";"))
        assert len(rows) == 4 and rows[0][13] == "анфас + IO ≥ 5 (кандидат для MVP)"
        with open(os.path.join(out, "views_by_photo.csv"), encoding="utf-8-sig") as fh:
            assert len(list(csv.reader(fh, delimiter=";"))) == 41
        lines = sum(1 for _ in open(os.path.join(work, "q4_yunet.jsonl"), encoding="utf-8"))
        assert lines == 40, lines
        print("ok:", res["sessions_by_kind"])
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()


def test_q4_faces():
    main()
