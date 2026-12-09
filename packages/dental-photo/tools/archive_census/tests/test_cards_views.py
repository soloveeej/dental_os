"""End-to-end check of cards_views.py on synthetic cards (python-docx + a LibreOffice .doc)."""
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
import test_cards_census as tcc  # noqa: E402
import test_q4_views as tv  # noqa: E402


def io_jpeg(seed):
    import io
    buf = io.BytesIO()
    Image.fromarray(tv.img("io", seed)).save(buf, "JPEG", quality=85)
    buf.seek(0)
    return buf


def card(path, seed):
    import docx
    from docx.shared import Cm
    d = docx.Document()
    d.add_paragraph("Картка")
    for i in range(4):
        d.add_picture(io_jpeg(seed + i), width=Cm(7))
    d.add_picture(tcc.png(60, 40), width=Cm(1))
    d.save(path)


def main():
    tmp = tempfile.mkdtemp()
    try:
        root = os.path.join(tmp, "pacient")
        os.makedirs(root)
        card(os.path.join(root, "Демо Перший.docx"), 1)
        card(os.path.join(tmp, "Зразок.docx"), 20)
        subprocess.run([census_env.soffice(), "--headless", "--convert-to", "doc", "--outdir", root, os.path.join(tmp, "Зразок.docx")],
                       capture_output=True, timeout=180)
        work = os.path.join(tmp, "work")
        os.makedirs(work)
        for f in ("q4_views.py", "q4_faces.py", "cards_census.py", "docx_census.py", "cards_views.py"):
            shutil.copy(os.path.join(HERE, f), work)
        env = dict(os.environ, PYTHONPATH=work)
        r = census_env.run_script(os.path.join(work, "cards_census.py"), [root, "--work", work, "--procs", "2"], env=env)
        assert r.returncode == 0, r.stderr
        r = census_env.run_script(os.path.join(work, "cards_views.py"),
                                  [root, "--work", work, "--procs", "2", "--model", census_env.yunet()], env=env)
        assert r.returncode == 0, r.stderr
        for n in tcc.NAMES + [tmp]:
            assert n not in r.stdout, f"leak: {n}"
        res = json.loads(r.stdout)
        print(json.dumps(res, ensure_ascii=False))
        assert res["cards"] == 2 and res["pictures_by_estimate"] == {"io": 8}, res
        assert res["by_pictures_per_card"]["4"]["io_2plus"] == 2
        print("ok")
    finally:
        shutil.rmtree(tmp)


if __name__ == "__main__":
    main()


def test_cards_views():
    main()
