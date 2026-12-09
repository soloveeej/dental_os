"""Audit experiment: wall time of the module's own OCR call (deid.ocr.confirmed_words) per slice,
on synthetic slices without and with burned-in text. Synthetic pixels only."""
import sys, time, statistics
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, "/home/claude/audit/work/packages/dental-tmj-mri/src")
from tmjmri.deid.ocr import confirmed_words  # noqa: E402

rng = np.random.default_rng(7)


def slice_(n: int, text: bool) -> np.ndarray:
    yy, xx = np.mgrid[0:n, 0:n]
    img = 200.0 * np.exp(-(((yy - n / 2) / (n / 4)) ** 2 + ((xx - n / 2) / (n / 3)) ** 2))
    img += 60.0 * np.exp(-(((yy - n / 3) / (n / 12)) ** 2 + ((xx - n / 2.5) / (n / 10)) ** 2))
    img += rng.normal(0, 4, img.shape)
    if text:
        im = Image.fromarray(np.zeros((n, n), dtype=np.uint8))
        ImageDraw.Draw(im).text((n // 20, n // 20), "SYNTHETIC ANNOTATION 2099", fill=255)
        img = np.maximum(img, np.asarray(im, dtype=float) * 1.2)
    return img


for n in (256, 512):
    for text in (False, True):
        times, found = [], 0
        for _ in range(5):
            a = slice_(n, text)
            t0 = time.perf_counter()
            w = confirmed_words(a)
            times.append(time.perf_counter() - t0)
            found += bool(w)
        print(f"{n}x{n} text={text!s:5s} median {statistics.median(times):.2f} s  min {min(times):.2f}  max {max(times):.2f}  slices with words: {found}/5")
