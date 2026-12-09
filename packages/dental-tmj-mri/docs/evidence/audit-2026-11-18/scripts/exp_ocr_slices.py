"""Audit experiment: burned-in text on slices the importer's OCR does not sample (it reads the
first, middle and last slice of each written volume). Synthetic NIfTI only."""
import sys, json, tempfile, pathlib, numpy as np
sys.path.insert(0, sys.argv[1])
from PIL import Image, ImageDraw, ImageFont
from test_datasets import _slab, _prov, _write_manifest, _manifest
from tmjmri.datasets.importer import import_dataset
from tmjmri.datasets.imageio import save_nifti, load_nifti

def slab(center, normal, text_slices, text="DOE JANE 1980-01-02", at=(60, 150), n=6):
    shape, aff = _slab(center, normal, fov=160.0, n=n, px=0.5)
    w = shape[0]
    yy, xx = np.mgrid[0:w, 0:w]
    smooth = (30 + 30 * (xx + yy) / (2.0 * w)).astype(np.uint8)
    vol = np.zeros((w, w, n), dtype=np.int16)
    for k in range(n):
        im = Image.fromarray(smooth, mode="L")
        if k in text_slices:
            ImageDraw.Draw(im).text(at, text, fill=255, font=ImageFont.load_default(size=28))
        vol[:, :, k] = np.asarray(im, dtype=np.int16).T
    return vol, aff

def run(name, text_slices):
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="audit_ocr_"))
    src = tmp / "src"
    for side, x, nx in (("R", -50.0, -1.0), ("L", 50.0, 1.0)):
        vol, aff = slab([x, 10.0, -20.0], [nx, 0.2, 0.0], text_slices if side == "L" else ())
        save_nifti(src / "images" / f"A01_{side}.nii.gz", vol, aff)
        save_nifti(src / "masks" / f"A01_{side}.nii.gz", np.zeros(vol.shape, dtype=np.uint8), aff)
    data = _manifest("template_nifti_masks", id="ocr_slices", status="unverified_layout")
    res = import_dataset(_write_manifest(tmp, data), src, tmp / "out", ocr=True, **_prov(tmp, src))
    c = res.card
    kept = [json.loads(x) for x in (res.out_dir / "items.jsonl").read_text().splitlines() if '"excluded": null' in x]
    left = [r for r in kept if r["attributes"]["side"] == "L"]
    text_in_output = None
    if left:
        img, _, _ = load_nifti(res.out_dir / left[0]["outputs"][0])
        text_in_output = [int(k) for k in range(img.shape[2]) if img[:, :, k].max() >= 255]
    print(f"{name}: text on slices {sorted(text_slices)} of 0..5 -> items_kept={c['counts']['items_kept']} exclusions={c['exclusions']} "
          f"phi.leaks={c['phi']['leaks']} phi.ocr={c['phi']['ocr']} gate reasons={c['gate_stage1']['reasons']} | "
          f"left image kept={bool(left)} slices of the written left image that still carry the text={text_in_output}")

run("control (sampled slice 0)", {0})
run("control (sampled slice 3 = middle)", {3})
run("unsampled slice 1", {1})
run("unsampled slices 1,2,4", {1, 2, 4})
