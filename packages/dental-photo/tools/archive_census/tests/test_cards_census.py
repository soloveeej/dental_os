"""End-to-end check of cards_census.py: python-docx cards, one converted to legacy .doc by LibreOffice."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

import pytest

docx = pytest.importorskip("docx")          # python-docx builds the synthetic cards
from docx.shared import Cm  # noqa: E402
from PIL import Image

TESTS = os.path.dirname(os.path.abspath(__file__))
HERE = os.path.dirname(TESTS)          # the scripts lie one level up
sys.path[:0] = [HERE, TESTS]
import census_env  # noqa: E402
import cards_census as cc  # noqa: E402

NAMES = ["Демо", "Перший", "Зразок", "Вигадка"]


def jpeg(w, h, seed, date="2092:04:05 10:00:00"):
    import random
    rnd = random.Random(seed)
    im = Image.new("RGB", (w, h))
    im.putdata([(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(w * h)])
    buf = io.BytesIO()
    ex = Image.Exif()
    ex[0x010F] = "NIKON CORPORATION"
    ex.get_ifd(0x8769)[0x9003] = date
    im.save(buf, "JPEG", exif=ex.tobytes(), quality=85)
    buf.seek(0)
    return buf


def png(w, h):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (10, 200, 30)).save(buf, "PNG")
    buf.seek(0)
    return buf


def card(path, seed):
    d = docx.Document()
    d.add_paragraph("Картка пацієнта")
    for i in range(3):
        d.add_picture(jpeg(300, 450, seed + i), width=Cm(5))          # face photos, portrait
    for i in range(6):
        d.add_picture(jpeg(450, 300, seed + 10 + i), width=Cm(7))     # intraoral, landscape
    d.add_picture(png(60, 40), width=Cm(1))                            # a logo: dropped as small
    d.save(path)


def main():
    # unit checks of the carver
    a, b = jpeg(320, 200, 1).getvalue(), png(400, 300).getvalue()
    found = cc.carve(b"junk" + a + b"\x00" * 10 + b + a)
    assert [(f["fmt"], f["w"], f["h"]) for f in found] == [("JPEG", 320, 200), ("PNG", 400, 300), ("JPEG", 320, 200)]
    assert found[0]["exif_date"] and found[0]["exif_make"] and found[0]["key"] == found[2]["key"]
    assert cc.tokens("!Blank! Демо Перший.doc") == {"демо", "перший"}

    tmp = tempfile.mkdtemp()
    try:
        root = os.path.join(tmp, "pacient")
        os.makedirs(os.path.join(root, "2091"))
        card(os.path.join(root, "2091", "Демо Перший.docx"), 100)
        card(os.path.join(tmp, "Зразок.docx"), 200)
        r = subprocess.run([census_env.soffice(), "--headless", "--convert-to", "doc", "--outdir", os.path.join(root, "2091"),
                            os.path.join(tmp, "Зразок.docx")], capture_output=True, text=True, timeout=180)
        assert os.path.exists(os.path.join(root, "2091", "Зразок.doc")), r.stdout + r.stderr
        open(os.path.join(root, "2091", "~$азок.doc"), "wb").write(b"lock")
        sessions = {"units": {"5.2|Ортодонтія/Демо Перший": {"unit": "Ортодонтія/Демо Перший"},
                              "5.2|Ортодонтія/Вигадка": {"unit": "Ортодонтія/Вигадка"}}}
        sp = os.path.join(tmp, "q4_sessions.json")
        json.dump(sessions, open(sp, "w", encoding="utf-8"), ensure_ascii=False)
        work = os.path.join(tmp, "work")
        os.makedirs(work)
        out = census_env.run_script(os.path.join(HERE, "cards_census.py"),
                                    [root, "--work", work, "--procs", "2", "--sessions", sp], cwd=HERE)
        assert out.returncode == 0, out.stderr
        for n in NAMES + [tmp]:
            assert n not in out.stdout, f"leak: {n}"
        res = json.loads(out.stdout)
        t = res["totals"]
        print(json.dumps(res, ensure_ascii=False))
        assert res["files"] == 2 and t["files_doc"] == 1 and t["files_docx"] == 1, t
        assert t["pictures"] == 18, t                 # 9 photos per card, the logo dropped
        assert res["docs_with_9plus_pictures"] == 2
        assert res["overlap_with_photo_archive"]["doc_names_matching_a_patient_folder"] == 1
        assert res["overlap_with_photo_archive"]["patient_folders_matched"] == 1
        print("ok")
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()


def test_cards_census():
    main()
