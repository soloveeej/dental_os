"""Р14 (в) для апарата: відношення кроків «кульки олив / теги», накопичене по знімках одного апарата.

На окремому знімку теги діють (А1), а кульки олив — лише звірка: вони — вимір із шумом 1,3–2 % і можуть мати власний
систематичний зсув, тож ні ховати мм, ні брати відношення з кульок для одного знімка не можна (рішення лікаря, Р14).
Але відношення «кульки / теги», однакове на багатьох знімках того самого апарата, — уже не шум, а властивість апарата
чи експорту (наприклад, у сканувального апарата теги можуть стосуватися не серединної площини, а кульки обабіч неї
міряють саме її). Цей модуль його накопичує:

* кожен знімок, де відношення кроків відоме з тегів і кульки його дають, несе звірку ``scale.ear_rod_aspect_check``
  з відомим, яке діяло (з поправкою профілю, коли її застосовано, ``scale.pixel_aspect_correction``): x = ln(кульки /
  теги) = ln(кульки / відоме) + ln(поправка) з σ кульок — тож знімки з поправкою й без неї накопичуються разом;
* знімок той самий (sha256 знімка чи ID і знімок пацієнта) — один раз; не цифровий експорт апарата (плівка, ТРГ з
  КПКТ) і масштаб, виміряний на знімку (лінійка, об'єкт, FIDUCIAL), — не враховуються: відоме там не з тегів апарата;
* середнє — з вагами 1/σ²; розкид між знімками понад їхні σ (χ² / ступенів свободи > 1) розширює похибку середнього
  в √(χ² / ст. св.) разів, а менший розкид її не звужує (σ кожного знімка вже розширена до t Стьюдента, тож інтервал
  консервативний); 95 % інтервал — t Стьюдента з n − 1 ступенями свободи;
* інтервал не містить 1 — відношення стабільно відрізняється від тегів; поправка, що вже є в результатах, — чи
  інтервал її містить. Тоді лікар, якщо підтверджує, пише значення в профіль апарата (``scale.pixel_aspect_correction``:
  значення й вісь, крок якої виправляти; docs/devices.md); сам модуль профілю не пише.

Лише знімки одного апарата (той самий ключ апарата)."""
from __future__ import annotations

import math

from . import ear_rods as ER

MIN_IMAGES = 10       # оцінка лікаря (Р14): середнє 10–20 знімків відоме приблизно до 0,3–0,6 %
NOT_DEVICE_EXPORT_FLAGS = ("pixel_aspect_correction_not_applied_not_digital",
                           "pixel_aspect_correction_not_applied_scale_on_image")


class DeviceAspectError(ValueError):
    """Знімки не з одного апарата: ``code`` — машинний, повідомлення — українською."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _correction(r: dict):
    c = (r.get("scale") or {}).get("pixel_aspect_correction")
    return None if not c else (c.get("value"), str(c.get("axis")))


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _not_device_export(r: dict) -> bool:
    """Відоме відношення не з тегів цифрового експорту апарата: плівка, ТРГ з КПКТ чи масштаб, виміряний на знімку
    (крок з файлу точок). Лінійка поділками (етап 2, крок 5; у результаті — ``scale.ruler``) — не виняток: відношення
    кроків там — з тегів (з поправкою профілю), і звірка кульок олив — та сама."""
    img, sc = r.get("image") or {}, r.get("scale") or {}
    measured_on_image = sc.get("method") == "manual" or (sc.get("method") == "ruler" and sc.get("ruler") is None)
    return (img.get("acquisition") in ("film_scan", "film_photo", "cbct_synthetic")
            or measured_on_image or sc.get("calibration_type") == "FIDUCIAL"
            or any(f in (r.get("flags") or []) for f in NOT_DEVICE_EXPORT_FLAGS))


def _identity(r: dict):
    img_sha = (r.get("input") or {}).get("image_sha256")
    if img_sha:
        return ("image", img_sha)
    if r.get("case_id") is not None:
        return ("case", r.get("case_id"), r.get("study"))
    return None


def pool(results: list[dict]) -> dict:
    """Підсумок звірок «кульки / теги» по результатах (ceph/<ID>_<знімок>.json) одного апарата."""
    keys = {(r.get("image") or {}).get("device_key") for r in results}
    if len(keys) > 1:
        raise DeviceAspectError("device_keys_differ", "знімки різних апаратів: ключі апарата різні або частина знімків "
                                                      "без ключа — лише для одного апарата")
    rows, seen = [], set()
    without = duplicates = excluded = invalid = flagged = 0
    sources, corrections = set(), {}
    for r in results:
        ident = _identity(r)
        if ident is not None and ident in seen:
            duplicates += 1
            continue
        if ident is not None:
            seen.add(ident)
        sc = r.get("scale") or {}
        chk = sc.get("ear_rod_aspect_check")
        if not chk:
            without += 1
            continue
        if _not_device_export(r):
            excluded += 1
            continue
        a, k, sd = _num(chk.get("ellipse")), _num(chk.get("known")), _num(chk.get("ellipse_sd_rel"))
        corr = _correction(r)
        c = 1.0 if corr is None else _num(corr[0])
        if (None in (a, k, sd, c) or not (a > 0 and k > 0 and sd > 0 and c > 0)
                or not (sd * sd > 0.0 and math.isfinite(1.0 / (sd * sd)))):
            invalid += 1
            continue
        rows.append((math.log(a / k) + math.log(c), sd))
        sources.add(sc.get("pixel_aspect_source"))
        flagged += "ear_rod_aspect_disagrees" in (r.get("flags") or [])
        if corr is not None:
            corrections[(c, corr[1])] = corrections.get((c, corr[1]), 0) + 1
    key = next(iter(keys)) if keys else None
    out = {"device_key": key, "files": len(results), "images": len(rows), "without_check": without,
           "duplicates": duplicates, "excluded_not_device_export": excluded, "invalid": invalid,
           "flagged_images": flagged, "known_aspect_sources": sorted(s for s in sources if s is not None),
           "corrections_in_results": [{"value": v, "axis": ax, "images": n}
                                      for (v, ax), n in sorted(corrections.items())],
           "ratio": None, "ci95": None, "ln_mean": None, "ln_se": None, "chi2_per_dof": None, "differs": None,
           "correction_checks": None}
    if not rows:
        return out
    w = [1.0 / (sd * sd) for _, sd in rows]
    sw = sum(w)
    mean = sum(wi * x for wi, (x, _) in zip(w, rows)) / sw
    se = 1.0 / math.sqrt(sw)
    out.update(ln_mean=mean, ratio=math.exp(mean))
    if len(rows) >= 2:
        dof = len(rows) - 1
        chi2 = sum(wi * (x - mean) ** 2 for wi, (x, _) in zip(w, rows))
        se *= math.sqrt(max(1.0, chi2 / dof))
        half = ER.t975(dof) * se
        lo, hi = math.exp(mean - half), math.exp(mean + half)
        out.update(ln_se=se, chi2_per_dof=chi2 / dof, ci95=[lo, hi], differs=bool(abs(mean) > half),
                   correction_checks=[{"value": v, "axis": ax, "images": n, "consistent": bool(lo <= v <= hi)}
                                      for (v, ax), n in sorted(corrections.items())])
    return out


def profile_snippet(res: dict) -> str:
    """Рядки для профілю апарата (YAML): значення — «кульки / теги» без поправки (воно заміняє чинну поправку, а не
    множиться на неї); вісь — та сама, що в поправці, яка вже діяла в результатах, інакше її вибирає лікар."""
    lo, hi = res["ci95"]
    axes = {c["axis"] for c in res.get("corrections_in_results") or []}
    axis = next(iter(axes)) if len(axes) == 1 else "<rows чи columns>"
    note = f"device-aspect: знімків {res['images']}, кульки / теги {res['ratio']:.4f}, 95 % {lo:.4f}–{hi:.4f}"
    return ("scale:\n"
            "  pixel_aspect_correction:\n"
            f"    value: {res['ratio']:.4f}\n"
            f"    axis: {axis}   # крок якої осі виправляти — з документації апарата\n"
            "sources:\n"
            f"  scale.pixel_aspect_correction: \"{note}\"\n")
