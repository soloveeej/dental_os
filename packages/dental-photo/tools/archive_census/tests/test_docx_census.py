"""Checks for docx_census.py on synthetic patient documents (run: python3 test_docx_census.py)."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

import pytest

docx = pytest.importorskip("docx")          # python-docx builds the synthetic cards
from docx.shared import Cm  # noqa: E402
from PIL import Image

TESTS = os.path.dirname(os.path.abspath(__file__))
HERE = os.path.dirname(TESTS)          # the scripts lie one level up
NAMES = ["Демо Перший", "Зразок", "12.03.2090"]


def jpeg(w, h, colour, date=None):
    im = Image.new("RGB", (w, h), colour)
    buf = io.BytesIO()
    if date:
        ex = Image.Exif()
        ex[0x010F] = "NIKON CORPORATION"
        ex.get_ifd(0x8769)[0x9003] = date
        im.save(buf, "JPEG", exif=ex.tobytes())
    else:
        im.save(buf, "JPEG")
    buf.seek(0)
    return buf


def make_doc(path, n_face, n_io, with_exif, text):
    d = docx.Document()
    d.add_paragraph(text)
    for i in range(n_face):
        d.add_picture(jpeg(800, 1200, (200, 150, 120), "2093:05:04 10:00:00" if with_exif else None), width=Cm(6))
    for i in range(n_io):
        d.add_picture(jpeg(1200, 800, (190, 60, 70) if i else (180, 70, 80)), width=Cm(8))
    d.save(path)


def patch_first_io(path):
    """Flip the first intraoral picture and crop the second, the way Word stores it (XML, not pixels)."""
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/document.xml":
                s = data.decode("utf-8")
                parts = s.split("<a:xfrm>")
                # pictures 0-1 are faces; picture 2 = first IO -> flipH; picture 3 -> crop
                parts[3] = parts[3]
                s = "<a:xfrm>".join(parts[:3]) + '<a:xfrm flipH="1">' + "<a:xfrm>".join(parts[3:])
                s = s.replace("<a:stretch>", '<a:srcRect l="5000" r="5000"/><a:stretch>', 4)
                s = s.replace('<a:srcRect l="5000" r="5000"/><a:stretch>', "<a:stretch>", 3)
                data = s.encode("utf-8")
            zout.writestr(item, data)
    os.replace(tmp, path)


def main():
    tmp = tempfile.mkdtemp()
    try:
        root = os.path.join(tmp, "Документи")
        os.makedirs(os.path.join(root, "2093"))
        make_doc(os.path.join(root, "2093", "Демо Перший.docx"), 2, 5, True, "Демо Перший, д.н. 12.03.2090, фото 04.05.2093")
        make_doc(os.path.join(root, "2093", "Зразок.docx"), 2, 5, False, "Зразок")
        patch_first_io(os.path.join(root, "2093", "Демо Перший.docx"))
        open(os.path.join(root, "2093", "старий.doc"), "wb").write(b"\xd0\xcf\x11\xe0")
        open(os.path.join(root, "2093", "~$мо Перший.docx"), "wb").write(b"lock")
        r = subprocess.run([sys.executable, os.path.join(HERE, "docx_census.py"), root], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        for n in NAMES + [tmp, "Документи"]:
            assert n not in r.stdout, f"leak: {n}"
        res = json.loads(r.stdout)
        t = res["totals"]
        assert t["docx"] == 2 and t["doc_legacy"] == 1 and t["word_lock_files"] == 1, t
        assert t["pictures"] == 14 and t["exif_date"] == 2 and t["exif_make"] == 2, t
        assert t["flipH"] == 1 and t["cropped"] == 1, t
        assert t["docs_with_date_in_text"] == 1 and res["latest_date_in_text_by_year"] == {"2093": 1}, res
        assert res["pictures_per_doc"] == {"5-8": 2}, res["pictures_per_doc"]
        assert res["top_layouts_by_displayed_shape"][0] == ["PPLLLLL", 2], res["top_layouts_by_displayed_shape"]
        assert res["picture_megapixels"] == {"0.5-2 MP": 14}, res["picture_megapixels"]
        print("ok:", json.dumps(res, ensure_ascii=False))
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()


def test_docx_census():
    main()
