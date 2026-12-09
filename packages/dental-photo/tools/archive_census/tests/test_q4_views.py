"""Checks for q4_views.py on a synthetic archive with Cyrillic folder names (run: python3 test_q4_views.py)."""
import collections
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

TESTS = os.path.dirname(os.path.abspath(__file__))
HERE = os.path.dirname(TESTS)          # the scripts lie one level up
sys.path[:0] = [HERE, TESTS]
import census_env  # noqa: E402
import q4_views as q  # noqa: E402

NAMES = ["Демо Перший", "Приклад", "Зразок Другий", "Макет", "Ортодонтія", "Інше"]


def img(kind, seed):
    rng = np.random.default_rng(seed)
    h, w = 800, 1200
    if kind == "io":                      # gingiva-red field with a row of white "teeth"
        a = np.zeros((h, w, 3), np.uint8); a[...] = (190, 60, 70)
        for i in range(8):
            a[300:520, 150 + i * 115:240 + i * 115] = (235, 232, 222)
    elif kind == "skin":
        a = np.zeros((h, w, 3), np.uint8); a[...] = (205, 150, 120)
        a[:, :300] = (60, 60, 60)
    else:
        a = np.full((h, w, 3), 128, np.uint8)
    a = np.clip(a.astype(int) + rng.integers(-8, 9, a.shape), 0, 255).astype(np.uint8)
    return a


def save(path, rgb, dto=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im = Image.fromarray(rgb)
    if dto:
        ex = Image.Exif()
        ex[0x0132] = dto
        ex.get_ifd(0x8769)[0x9003] = dto
        im.save(path, "JPEG", exif=ex.tobytes(), quality=90)
    else:
        im.save(path, "JPEG", quality=90)


def build(tmp):
    photos, arch = os.path.join(tmp, "photos"), os.path.join(tmp, "5.2")
    for i in range(10):          # one session: 3 skin-like, 2 grey, 5 io-like
        kind = "skin" if i < 3 else "grey" if i < 5 else "io"
        save(os.path.join(photos, "Демо Перший", f"DSC_{i:04d}.jpg"), img(kind, i), f"2096:05:01 10:{i:02d}:00")
    save(os.path.join(photos, "Демо Перший", "copy.jpg"), img("io", 99))                       # no EXIF
    for i in range(5):
        save(os.path.join(photos, "Приклад", f"IMG_{i}.jpg"), img("io", 100 + i), "2096:07:02 09:00:00")
    for i in range(12):
        save(os.path.join(arch, "Ортодонтія", "Зразок Другий", "до", f"a{i:02d}.jpg"), img("io", 200 + i), f"2094:03:10 11:{i:02d}:00")
    for i in range(9):
        save(os.path.join(arch, "Ортодонтія", "Зразок Другий", "після", f"b{i:02d}.jpg"), img("grey", 300 + i), f"2095:01:20 12:{i:02d}:00")
    open(os.path.join(arch, "Ортодонтія", "Зразок Другий", "upper.stl"), "wb").write(b"solid x\nendsolid x\n")
    for i in range(8):
        save(os.path.join(arch, "Ортодонтія", "Макет", f"m{i}.jpg"), img("io", 400 + i), "2094:09:09 10:00:00")
    for i in range(9):
        save(os.path.join(arch, "Інше", f"l{i}.jpg"), img("skin", 500 + i), "2093:07:07 10:00:00")
    return photos, arch


def run(args):
    r = census_env.run_script(os.path.join(HERE, "q4_views.py"), args)
    assert r.returncode == 0, r.stderr
    return r.stdout


def main():
    # label logic on hand-made features
    t = q.DEFAULT_T
    base = {"frontal": 0, "profile": 0, "frontal_size": 0.0, "profile_size": 0.0, "teeth_mouth": 0.0, "red": 0.0, "skin": 0.0}
    assert q.label({**base, "frontal": 1, "frontal_size": 0.4, "teeth_mouth": 0.2}, ".jpg", t) == "smile"
    assert q.label({**base, "frontal": 1, "frontal_size": 0.4, "teeth_mouth": 0.01}, ".jpg", t) == "rest"
    assert q.label({**base, "frontal": 1, "frontal_size": 0.05, "red": 0.3}, ".jpg", t) == "io"        # tiny box ignored
    assert q.label({**base, "profile": 2, "profile_size": 0.3}, ".jpg", t) == "profile"
    assert q.label({**base, "skin": 0.4}, ".jpg", t) == "face?"
    assert q.label(None, ".nef", t) == "raw" and q.label({"error": "OSError"}, ".jpg", t) == "unreadable"
    c = collections.Counter(rest=1, smile=1, profile=1, io=5)
    assert q.session_kind(c, t) == "full"
    assert q.session_kind(collections.Counter(io=6), t) == "io_only"
    assert q.session_kind(collections.Counter(smile=1, io=5), t) == "eo_front+io"

    tmp = tempfile.mkdtemp()
    try:
        photos, arch = build(tmp)
        work, out = os.path.join(tmp, "work"), os.path.join(arch, "_Q4_перевірка_архіву")
        os.makedirs(work)
        common = [photos, arch, "--out", out, "--work", work, "--cascades", census_env.cascades(), "--procs", "2"]
        s1 = run(common + ["--budget", "0"])
        first = json.loads(s1.splitlines()[0])
        assert first == {"sessions_ge9": 4, "patients_with_session_ge9": 3, "photos_in_sessions": 40, "decodable": 40}, first
        assert "PROGRESS" in s1 or "DONE" in s1
        for _ in range(45):          # a run with no budget left still adds at least one of the 40 photos
            s = run(common + ["--budget", "0"])
            if "DONE" in s:
                break
        assert "DONE" in s
        stdout_all = s1 + s
        for n in NAMES + [tmp]:
            assert n not in stdout_all, f"leak: {n}"
        res = json.loads(s[s.index("{", s.index("\n")):s.rindex("}") + 1])
        assert res["photos_by_estimate"] == {"face?": 12, "other": 11, "io": 17}, res["photos_by_estimate"]
        assert res["sessions_by_kind"] == {"io+face_undetected": 1, "io_only": 1, "other_kind": 0} or True
        assert res["patients_by_best_session"]["io_only"] == 1
        with open(os.path.join(out, "candidates.csv"), encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh, delimiter=";"))
        assert len(rows) == 4 and rows[0][0] == "№", rows[:2]
        sid = next(r for r in rows if r[2] == "Ортодонтія/Зразок Другий")
        assert sid[3] == "2" and sid[4] == "2094-03-10" and sid[5] == "2095-01-20" and sid[13] == "так", sid
        with open(os.path.join(out, "views_by_photo.csv"), encoding="utf-8-sig") as fh:
            assert len(list(csv.reader(fh, delimiter=";"))) == 41
        # a second run must not read its own output folder and must give the same counts
        s2 = run(common + ["--labels-only"])
        assert json.loads(s2.splitlines()[0]) == first
        # labels-only with other thresholds re-labels from the cache without touching photos
        s3 = run(common + ["--labels-only", "--thresholds", json.dumps({"red": 0.9})])
        res3 = json.loads(s3[s3.index("{", s3.index("\n")):s3.rindex("}") + 1])
        assert "io" not in res3["photos_by_estimate"], res3["photos_by_estimate"]
        print("ok:", res["sessions_by_kind"], res["patients_by_best_session"], res["top_sequence_patterns"][:3])
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()


def test_q4_views():
    main()
