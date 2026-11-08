"""Л5 (етап 2, крок 3): апостеріорне g апарата — апріорне g нового знімка того самого апарата.

* ``dentalceph device-g … --write ФАЙЛ`` пише файл апарата (``schema/device_g.schema.json``): ключ апарата (солоний
  хеш, Р2), D апарата і для кожного знімка — ID, знімок, sha256 копії знімка і всю правдоподібність g (К5: ``components``,
  ``d_ref_mm`` — без жодного апріорного).  Лише знімки одного апарата: різні ключі чи частина без ключа — помилка.
* ``dentalceph measure … --device-g ФАЙЛ``: апріорне g знімка — добуток правдоподібностей решти знімків файлу, без
  самого знімка (за sha256 копії і за ID зі знімком), з рівномірним апріорним один раз (як device-g).  Лише коли
  ключ апарата знімка — той самий, що у файлі, і D той самий (обидва відомі й розходяться не більше ніж на 2 %, А1,
  або обидва невідомі — тоді обидва 1440 мм); інакше апріорного немає, з позначкою.  Конфлікт (власна правдоподібність
  знімка й апарат не мають спільної 95 % області) перевіряє вже вимірювання (bilateral.analyse, measure_case): тоді
  знімок міряється з рівномірним апріорним і позначкою.
* У Монте-Карло g — з сітки апарата; g як відоме — ні (Л5).  Файл апарата похідний від знімків клініки: ID у ньому —
  псевдоніми, імен і дат немає; тримати поруч з результатами (ceph/), не в git.
"""

from __future__ import annotations

import functools
import hashlib
import json
import math
from pathlib import Path

from . import __version__
from .geometry import doubling as D

FORMAT = "dentalceph-device-g"
VERSION = "1.0"
D_AGREE_REL = 0.02                 # А1: D знімка й апарата — те саме число, якщо розходяться не більше ніж на 2 %


class DeviceGError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@functools.lru_cache(maxsize=1)
def _validator():
    import jsonschema

    schema = json.loads((Path(__file__).parent / "schema" / "device_g.schema.json").read_text(encoding="utf-8"))
    return jsonschema.validators.validator_for(schema)(schema)


def _finite(x) -> bool:
    if isinstance(x, (list, tuple)):
        return all(_finite(v) for v in x)
    return isinstance(x, (int, float)) and math.isfinite(float(x))


def validate(doc: dict) -> None:
    import jsonschema

    err = jsonschema.exceptions.best_match(_validator().iter_errors(doc))
    if err is not None:
        where = "/".join(str(x) for x in err.absolute_path)
        raise DeviceGError("device_g_invalid", f"файл апарата не відповідає schema/device_g.schema.json "
                                               f"({where or 'корінь'}: {err.message})")
    # огляд кроку 3 (5): JSON і схема пропускають NaN та ∞ — а з ними сітка апарата нічого не означає
    if not _finite(doc["d_device_mm"]):
        raise DeviceGError("device_g_invalid", "файл апарата: d_device_mm — не скінченне число")
    for i, e in enumerate(doc["entries"]):
        ge = e["g_estimate"]
        bad = (ge.get("d_ref_mm") is not None and not _finite(ge["d_ref_mm"])) or not all(
            _finite(c[k]) for c in ge["components"] for k in ("H", "b", "chi2_min", "log_weight"))
        if bad:
            raise DeviceGError("device_g_invalid", f"файл апарата: запис {i + 1} — не скінченні числа")


def build(results: list[dict], d_device_mm: float, d_known: bool, combine_kwargs: dict | None = None) -> dict:
    """Файл апарата з виходів measure (ceph/<ID>_<знімок>.json) — лише тих, що мають правдоподібність g; той самий
    знімок (той самий ID і знімок пацієнта чи той самий sha256 копії) — один раз (огляд кроку 3, 6: двічі виміряний
    знімок рахувався б двічі в апріорному решти); підсумок — combine_g саме цих записів (``combine_kwargs`` — як у
    device-g).  У ``summary.duplicates_skipped`` — скільки повторів пропущено."""
    if not results:
        raise DeviceGError("device_g_empty", "немає жодного знімка для файлу апарата")
    keys = {((r.get("image") or {}).get("device_key")) for r in results}
    if len(keys) > 1:
        raise DeviceGError("device_keys_differ",
                           "знімки різних апаратів (різні ключі апарата або частина без ключа) — device-g лише для "
                           "одного апарата")
    entries, seen_id, seen_sha, dup = [], set(), set(), 0
    for r in results:
        ge = (r.get("rotation") or {}).get("g_estimate") or {}
        if not ge.get("components"):
            continue
        cid = (r["case_id"], r.get("study") or "ceph")
        sha = (r.get("input") or {}).get("image_sha256")
        if cid in seen_id or (sha is not None and sha in seen_sha):
            dup += 1
            continue
        seen_id.add(cid)
        if sha is not None:
            seen_sha.add(sha)
        entries.append({"case_id": r["case_id"], "study": r.get("study") or "ceph", "image_sha256": sha,
                        "g_estimate": {"components": ge["components"], "d_ref_mm": ge.get("d_ref_mm")}})
    if not entries:
        raise DeviceGError("device_g_empty", "жоден знімок не має правдоподібності g — файлу апарата немає з чого скласти")
    res = D.combine_g([e["g_estimate"] for e in entries], d_device_mm=float(d_device_mm), d_known=bool(d_known),
                      **(combine_kwargs or {}))
    doc = {"format": FORMAT, "version": VERSION, "module_version": __version__, "device_key": next(iter(keys)),
           "d_device_mm": float(d_device_mm), "d_known": bool(d_known), "entries": entries,
           "summary": {**{k: res.get(k) for k in ("value", "mean", "sd", "ci95", "ci95_width", "determined", "n",
                                                    "n_axis")}, "duplicates_skipped": dup}}
    validate(doc)
    return doc


def load(path) -> dict:
    try:
        data = Path(path).read_bytes()
    except OSError:                           # огляд кроку 3 (5): без шляху в повідомленні й без трасування
        raise DeviceGError("device_g_unreadable", "файл апарата не прочитано (немає чи недоступний)") from None
    try:
        doc = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise DeviceGError("device_g_unreadable", "файл апарата — не JSON") from None
    validate(doc)
    doc["_sha256"] = hashlib.sha256(data).hexdigest()
    return doc


def prior_for_case(dev: dict, doc: dict) -> tuple[dict | None, dict, list[str]]:
    """Апріорне g знімка ``doc`` (файл точок) з файлу апарата ``dev``: (апріорне для bilateral.projection або None,
    звідки воно — для звіту, позначки).  None — коли g знімка й так відоме (вхід чи ТРГ з КПКТ), апарат чи D інші, або
    після виключення самого знімка правдоподібності немає."""
    img, sc = doc.get("image") or {}, doc.get("scale") or {}
    info = {"device_key": dev.get("device_key"), "file_sha256": dev.get("_sha256"),
            "d_device_mm": float(dev["d_device_mm"]), "d_known": bool(dev["d_known"]), "n_images": 0,
            "self_excluded": 0}
    if img.get("acquisition") == "cbct_synthetic" or sc.get("projection_g") is not None:
        return None, {**info, "used": False, "reason": "g_known"}, []
    k_img, k_dev = img.get("device_key"), dev.get("device_key")
    flags = []
    if k_img != k_dev:
        return None, {**info, "used": False, "reason": "other_device"}, ["device_g_prior_other_device"]
    if k_img is None:
        flags.append("device_g_prior_device_unverified")     # ні знімок, ні файл ключа не мають — лікар назвав файл сам
    elif img.get("dicom_iod") == "CR" or img.get("acquisition") in ("film_scan", "film_photo"):
        # огляд кроку 3 (14): у CR виробник і модель — зчитувача пластин, у скані плівки — сканера: ключ називає їх, а
        # не рентгенівський апарат (кілька апаратів з одним зчитувачем — той самий ключ)
        flags.append("device_g_prior_key_of_reader")
    d_img = sc.get("source_to_midsagittal_mm")
    if (d_img is not None) != bool(dev["d_known"]) or (
            d_img is not None and abs(float(d_img) / float(dev["d_device_mm"]) - 1.0) > D_AGREE_REL):
        return None, {**info, "used": False, "reason": "other_d"}, flags + ["device_g_prior_other_d"]
    study = doc.get("study") or "ceph"
    sha = img.get("sha256")
    keep, excluded = [], 0
    for e in dev["entries"]:
        if (sha is not None and e.get("image_sha256") == sha) or (e["case_id"], e.get("study") or "ceph") == \
                (doc.get("case_id"), study):
            excluded += 1                                     # без самого знімка (Л5)
            continue
        keep.append(e["g_estimate"])
    # g знімка — при його власному D: записи перераховано на D знімка (у межах 2 % від D апарата), а не апарата (огляд
    # кроку 3, 15); обидва D невідомі — при D апарата (1440 мм)
    ll, n = D.g_log_likelihood(keep, float(d_img) if d_img is not None else float(dev["d_device_mm"]))
    info.update(n_images=n, self_excluded=excluded)
    if n == 0:
        return None, {**info, "used": False, "reason": "empty"}, flags + ["device_g_prior_empty"]
    return {"log_density": D.grid_log_density(ll), "info": info}, info, flags
