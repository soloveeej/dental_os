"""Етап 2, крок 3: профілі апаратів ТРГ — ``configs/devices/<name>.yaml`` (``schema/device.schema.json``; рішення А1,
Ж2, З3, И5, І1, Л5; docs/devices.md).

* Профіль — факти апарата, яких у тегах знімка немає: збільшення M у серединно-сагітальній площині, до якої площини
  апарат калібрує PixelSpacing з типом GEOMETRY, що означає його PixelSpacing без інших тегів, крок рідного кадру (для
  експорту без тегів кроку), D, SID і g, коли їх задокументовано.  Звідки кожне значення — ``sources``; застосовується
  лише профіль з ``confirmed: true`` (лікар звірив); ``null`` чи ``verify`` — невідомо, не застосовується.
* Впізнається за (0008,0070) Manufacturer і (0008,1090) Manufacturer's Model Name (без регістру й зайвих пробілів), з
  кількох — за рідним кадром; растр (заголовка немає) — лише коли лікар назвав апарат (``dentalceph import --device``).
* Порядок джерел — А1: теги DICOM спершу, профіль доповнює те, чого в них немає.  M з тегів і з профілю (чи
  відношення ImagerPixelSpacing / PixelSpacing і M профілю) розходяться > 2 % — мм приховано (А1); D з тегів і з профілю
  розходяться — позначка, лишається з тегів (це знімок, а не апарат загалом).
* Профілі потрібні лише ``import`` (блоки файлу точок): у хеш конфігурації вони не входять, файл точок і так несе назву
  й sha256 профілю (``scale.device_profile``), а маніфест — назву.
"""

from __future__ import annotations

import functools
import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import yaml

DEVICES_DIR = "devices"
VERIFY = "verify"
SOURCES_DISAGREE_REL = 0.02        # А1 (30.10): джерела масштабу розходяться > 2 % — мм приховано
EQUAL_REL = 1e-3                   # «рівні» кроки — округлення десяткових рядків DICOM (як imageio.EQUAL_REL)
SOURCE_KEYS = ("match.manufacturer", "match.model", "match.frames_px", "scale.magnification",
               "scale.calibration_plane", "scale.pixel_spacing_convention", "scale.native_pixel_spacing_mm",
               "scale.pixel_aspect_correction",
               "geometry.source_to_midsagittal_mm", "geometry.source_to_image_mm", "geometry.projection_g")


class DeviceError(ValueError):
    """Профілі не прочитано чи апарат не знайдено: ``code`` — машинний код, повідомлення — українською."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def norm_text(s) -> str:
    """Рядки заголовка порівнюються без регістру й зайвих пробілів (як ключ апарата в deid)."""
    return " ".join(str(s or "").split()).upper()


def _known(v):
    """None, «verify» і порожній список — невідомо."""
    if v is None or (isinstance(v, str) and v.strip().lower() == VERIFY) or (isinstance(v, list) and not v):
        return None
    return v


@dataclass(frozen=True)
class DeviceProfile:
    name: str
    sha256: str
    data: dict = field(repr=False, compare=False)

    def value(self, dotted: str):
        sec, key = dotted.split(".")
        return _known((self.data.get(sec) or {}).get(key))

    @property
    def confirmed(self) -> bool:
        return bool(self.data.get("confirmed"))

    @property
    def manufacturer(self):
        return self.value("match.manufacturer")

    @property
    def model(self):
        return self.value("match.model")

    @property
    def frames(self) -> list[tuple[int, int]]:
        return [(int(r), int(c)) for r, c in (self.value("match.frames_px") or [])]

    @property
    def magnification(self):
        v = self.value("scale.magnification")
        return None if v is None else float(v)

    @property
    def source_to_midsagittal_mm(self):
        """D з профілю; без нього — SID / M профілю (обидва — значення апарата)."""
        d, sid, m = (self.value("geometry.source_to_midsagittal_mm"), self.value("geometry.source_to_image_mm"),
                     self.magnification)
        if d is not None:
            return float(d)
        return float(sid) / m if (sid is not None and m) else None


@functools.lru_cache(maxsize=1)
def _validator():
    import jsonschema

    schema = json.loads((Path(__file__).parent / "schema" / "device.schema.json").read_text(encoding="utf-8"))
    return jsonschema.validators.validator_for(schema)(schema)


def check_profile(data: dict, stem: str, band) -> list[str]:
    """Помилки одного профілю (схема і зміст), українською; порожньо — гаразд."""
    import jsonschema

    w = f"devices/{stem}.yaml"
    if not isinstance(data, dict):
        return [f"{w}: очікується словник YAML"]
    err = jsonschema.exceptions.best_match(_validator().iter_errors(data))
    if err is not None:
        where = "/".join(str(x) for x in err.absolute_path)
        return [f"{w}: не відповідає schema/device.schema.json ({where or 'корінь'}: {err.message})"]
    out = []
    if data["name"] != stem:
        out.append(f"{w}: name ({data['name']}) має дорівнювати назві файлу")
    if data["confirmed"] and not data.get("confirmed_by"):
        out.append(f"{w}: confirmed: true — потрібен confirmed_by (код працівника, що звірив)")
    p = DeviceProfile(stem, "", data)
    src = data.get("sources") or {}
    for k in SOURCE_KEYS:
        if p.value(k) is not None and not (src.get(k) or "").strip():
            out.append(f"{w}: {k} відомо, а звідки — немає (sources.{k})")
    m = p.magnification
    if m is not None and not (band[0] * (1.0 - 1e-9) <= m <= band[1] * (1.0 + 1e-9)):
        out.append(f"{w}: scale.magnification {m:g} — поза смугою збільшення ТРГ {band[0]:g}–{band[1]:g} (И5); перевірте")
    d, sid = p.value("geometry.source_to_midsagittal_mm"), p.value("geometry.source_to_image_mm")
    if d is not None and sid is not None and float(sid) <= float(d):
        out.append(f"{w}: SID ({sid:g} мм) має бути більшим за D ({d:g} мм)")
    if d is not None and sid is not None and m is not None and abs(float(sid) / float(d) / m - 1.0) > SOURCES_DISAGREE_REL:
        out.append(f"{w}: SID / D = {float(sid) / float(d):.4f} не дорівнює M = {m:g} (розбіжність > 2 %)")
    if p.value("scale.native_pixel_spacing_mm") is not None and not p.frames:
        out.append(f"{w}: native_pixel_spacing_mm — лише з рідним кадром (match.frames_px)")
    if len(set(p.frames)) != len(p.frames):
        out.append(f"{w}: match.frames_px — повтори")
    if p.value("scale.pixel_spacing_convention") == "detector" and m is None:
        out.append(f"{w}: pixel_spacing_convention: detector — без scale.magnification ділити нема на що")
    return out


def load_profiles(config_root, band=(1.08, 1.16)) -> list[DeviceProfile]:
    """Усі профілі ``<configs>/devices/*.yaml``; хоч одна помилка — ``DeviceError`` з усіма (імпорт не почнеться з
    хибним профілем).  Теки немає — профілів немає."""
    d = Path(config_root) / DEVICES_DIR
    if not d.is_dir():
        return []
    out, problems, seen = [], [], {}
    for f in sorted(d.glob("*.yaml")):
        raw = f.read_bytes()
        try:
            data = yaml.safe_load(raw.decode("utf-8"))
        except (yaml.YAMLError, UnicodeDecodeError) as e:
            problems.append(f"devices/{f.name}: YAML не прочитано ({type(e).__name__})")
            continue
        errs = check_profile(data, f.stem, band)
        if errs:
            problems += errs
            continue
        p = DeviceProfile(f.stem, hashlib.sha256(raw).hexdigest(), data)
        key = (norm_text(p.manufacturer), norm_text(p.model), tuple(sorted(p.frames)))
        if p.manufacturer and p.model and key in seen:
            problems.append(f"devices/{f.name}: той самий виробник, модель і кадри, що в {seen[key]} — не розрізнити")
        seen.setdefault(key, f.name)
        out.append(p)
    if problems:
        raise DeviceError("device_profiles_invalid", "профілі апаратів:\n  - " + "\n  - ".join(problems))
    return out


def known_devices(profiles) -> frozenset:
    """Пари (виробник, модель) звірених профілів — копія бере їх як є (Р2), інакше солоний хеш."""
    return frozenset((norm_text(p.manufacturer), norm_text(p.model)) for p in profiles
                     if p.confirmed and p.manufacturer and p.model)


def header_names_device(meta: dict) -> bool:
    """Заголовок називає сам рентгенівський апарат лише в DX з виробником і моделлю: у CR це зчитувач пластин, у SC —
    сканер чи програма (огляд кроку 3, 2 і 14)."""
    return meta.get("iod") == "DX" and bool(meta.get("manufacturer")) and bool(meta.get("model_name"))


def match_profile(profiles, meta: dict, width_px: int, height_px: int, chosen: str | None = None):
    """Профіль знімка: за заголовком чи названий лікарем (``chosen``, ``import --device``).  Повертає (профіль або
    None, позначки).  Названий діє лише на знімки, заголовок яких апарата не називає (растр, DICOM без виробника й
    моделі, CR, SC): DX із заголовком упізнається лише за ним (огляд кроку 3, 2 — інакше ``--device`` для теки з
    растрами дав би DICOM іншого апарата чужий масштаб), а коли названий профіль інший — позначка
    ``device_profile_chosen_not_used``.  Названого немає — ``DeviceError``; що є в заголовку, суперечить названому,
    профіль не звірено чи кілька профілів підходять однаково — None з позначкою."""
    notes = []
    man, mod = meta.get("manufacturer"), meta.get("model_name")
    frame = (int(height_px), int(width_px))
    if chosen:
        p = next((p_ for p_ in profiles if p_.name == chosen), None)
        if p is None:
            raise DeviceError("device_unknown", f"профілю апарата «{chosen}» немає в configs/devices/")
        if header_names_device(meta):
            q, qn = match_profile(profiles, meta, width_px, height_px)
            return q, notes + qn + ([] if q is p else ["device_profile_chosen_not_used"])
        if any(h and pv and norm_text(h) != norm_text(pv) for h, pv in ((man, p.manufacturer), (mod, p.model))):
            notes.append("device_profile_mismatch")          # що є в заголовку, називає інший апарат — не застосовано
            return None, notes
        if not p.confirmed:
            notes.append("device_profile_not_confirmed")
            return None, notes
        notes.append("device_profile_chosen")
        return p, notes
    if not (man and mod):
        return None, notes
    cands = [p for p in profiles if p.manufacturer and p.model
             and (norm_text(p.manufacturer), norm_text(p.model)) == (norm_text(man), norm_text(mod))]
    if len(cands) > 1:
        by_frame = [p for p in cands if frame in p.frames]
        if len(by_frame) == 1:
            cands = by_frame
    if not cands:
        return None, notes
    if len(cands) > 1:
        notes.append("device_profile_ambiguous")
        return None, notes
    p = cands[0]
    if not p.confirmed:
        notes.append("device_profile_not_confirmed")
        return None, notes
    notes.append("device_profile_from_header")
    return p, notes


def _tag_magnifications(meta: dict) -> list[float]:
    """Усі M з тегів знімка — (0018,1114) і SID / SOD, — і ті, що imageio відкинув (теги між собою розходяться чи
    поза смугою И5): А1 звіряє з профілем кожне джерело (огляд кроку 3, 3)."""
    out = []
    m114, sid, sod = meta.get("magnification_0018_1114"), meta.get("sid_mm"), meta.get("sod_mm")
    for v in (m114, (sid / sod) if (sid and sod and sid > 0 and sod > 0) else None):
        if v is not None and math.isfinite(float(v)) and float(v) > 0:
            out.append(float(v))
    return out


def _rel_equal(a, b, tol) -> bool:
    return all(abs(float(x) / float(y) - 1.0) <= tol for x, y in zip(a, b))


def apply_profile(meta: dict, image: dict, scale: dict, notes: list, p: DeviceProfile | None, band) -> None:
    """Доповнити блоки ``image`` і ``scale`` (з тегів, imageio) профілем апарата (А1: теги спершу).  ``scale`` — як
    його склали теги: ``pixel_spacing`` (PixelSpacing як є, клас вирішить measure), ``imager_spacing_magnification``
    (лише ImagerPixelSpacing / NominalScannedPixelSpacing), ``dpi`` чи нічого."""
    if p is None:
        return
    scale["device_profile"], scale["device_profile_sha256"] = p.name, p.sha256
    frame = (int(image["height_px"]), int(image["width_px"]))
    native = (frame in p.frames) if p.frames else None
    if native is False:
        notes.append("frame_not_native")
    mp = p.magnification
    if mp is not None and not (band[0] * (1.0 - 1e-9) <= mp <= band[1] * (1.0 + 1e-9)):
        notes.append("profile_magnification_outside_ceph_range")       # check-config такого не пропускає
        mp = None
    tag_m = scale.get("magnification")
    method = scale.get("method")
    m_divides = method == "imager_spacing_magnification"      # M ділить крок — тут M є джерелом масштабу (А1)
    if method == "pixel_spacing":
        ps = scale["pixel_spacing_mm"]
        ref = scale.get("imager_pixel_spacing_mm") or scale.get("nominal_scanned_pixel_spacing_mm")
        ctype = scale.get("calibration_type")
        if ref is not None:
            ratio = [float(r) / float(s) for r, s in zip(ref, ps)]
            if all(abs(x - 1.0) <= EQUAL_REL for x in ratio):
                # PixelSpacing — крок детектора / плівки: measure ділить на M (И5) — M профілю, коли теги його не дають
                m_divides = True
                if tag_m is None and mp is not None:
                    scale.update(magnification=mp, magnification_source="device_profile")
                    notes.append("magnification_from_profile")
            elif mp is not None:
                # PixelSpacing калібровано: його відношення до кроку детектора — збільшення тієї площини; M профілю —
                # серединної. Згода ≤ 2 % — та сама площина; інакше два джерела розходяться (А1) — мм приховано
                if all(abs(x / mp - 1.0) <= SOURCES_DISAGREE_REL for x in ratio):
                    notes.append("pixel_spacing_ratio_matches_profile")
                else:
                    scale["hidden_reason"] = "scale_sources_disagree"
                    notes.append("pixel_spacing_ratio_profile_disagrees")
        elif ctype is None:
            conv = p.value("scale.pixel_spacing_convention")
            if conv == "midsagittal":
                scale["pixel_spacing_convention_documented"] = True
                notes.append("pixel_spacing_convention_from_profile")
            elif conv == "detector":
                m_use, m_src = (tag_m, scale.get("magnification_source")) if tag_m is not None else (mp, "device_profile")
                if m_use is not None:
                    m_divides = True
                    scale.update(method="imager_spacing_magnification", pixel_spacing_mm=[float(x) / m_use for x in ps],
                                 magnification=m_use, magnification_source=m_src)
                    notes.append("pixel_spacing_is_detector_by_profile")
        if ctype == "GEOMETRY" and p.value("scale.calibration_plane") is not None:
            # з типом калібрування опис (0028,0A04) обов'язковий (PS3.3), а модуль його не читає (вільний текст, лише
            # «є / немає»): площина — з профілю, тобто та, яку пише опис цього апарата за словами лікаря (огляд кроку
            # 3, 4: позначка, що вона не з опису самого знімка)
            scale.update(calibration_plane=p.value("scale.calibration_plane"), calibration_plane_source="device_profile")
            notes.append("calibration_plane_from_profile")
            if "calibration_description_present" in notes:
                notes.append("calibration_plane_from_profile_not_description")
    elif method == "imager_spacing_magnification":
        if tag_m is None and mp is not None:
            ref = scale.get("imager_pixel_spacing_mm") or scale.get("nominal_scanned_pixel_spacing_mm")
            scale.update(pixel_spacing_mm=[float(x) / mp for x in ref], magnification=mp,
                         magnification_source="device_profile")
            notes.append("magnification_from_profile")
    elif method in (None, "none", "dpi") and p.value("scale.native_pixel_spacing_mm") is not None:
        # експорт без тегів кроку (растр, DICOM без них): крок рідного кадру апарата — клас B, коли кадр рідний, інакше
        # C (змінений розмір, З6); щільність DPI — лише відношення кроків
        nat = [float(x) for x in p.value("scale.native_pixel_spacing_mm")]
        if method == "dpi":
            notes.append("scale_from_profile_not_dpi")
        for k in list(scale):           # M і D з тегів (якщо є) — геометрія цього знімка, лишаються (огляд кроку 3, 10)
            if k not in ("device_profile", "device_profile_sha256", "magnification", "magnification_source",
                         "source_to_midsagittal_mm"):
                del scale[k]
        scale.update(method="device_profile", pixel_spacing_mm=nat, plane="midsagittal", frame_matches_native=native)
        asp = nat[0] / nat[1]
        old = image.get("pixel_aspect_y_over_x")
        if old is not None and abs(float(old) / asp - 1.0) > EQUAL_REL:
            image["metadata_conflict"] = True
            notes.append("pixel_aspect_profile_disagrees")
        image.update(pixel_aspect_y_over_x=asp, pixel_aspect_source="device_profile")
    # M з тегів і з профілю — джерела одного числа (А1): кожне M тегів, і відкинуте imageio, звіряється з M профілю;
    # теги між собою розходяться чи котрийсь розходиться з профілем > 2 % — коли M ділить крок, мм приховано (огляд
    # кроку 3, 3: відкинуте M тегу не замінюється тихо M профілю), інакше (M не в масштабі, лише D) — позначка
    tag_ms = _tag_magnifications(meta)
    if tag_ms and mp is not None:
        bad = "magnification_tags_disagree" in notes or any(
            abs(m_ / mp - 1.0) > SOURCES_DISAGREE_REL for m_ in tag_ms)
        if bad and m_divides:
            scale["hidden_reason"] = "scale_sources_disagree"
            notes.append("magnification_profile_disagrees")
        elif bad:
            notes.append("magnification_profile_disagrees_not_in_scale")
        else:
            notes.append("magnification_profile_agrees")
    # D (Ж2): з тегів — знімка; з профілю — коли тегів немає; розходяться > 2 % — позначка, лишається з тегів.  SID
    # знімка без M у тегах: D = SID / M профілю — звіряється з D профілю (огляд кроку 3, 10)
    d_tags, d_p = scale.get("source_to_midsagittal_mm"), p.source_to_midsagittal_mm
    sid = meta.get("sid_mm")
    if d_tags is None and sid and mp is not None:
        d_sid = float(sid) / mp
        if d_p is None:
            d_p = d_sid
        elif abs(d_sid / float(d_p) - 1.0) > SOURCES_DISAGREE_REL:
            notes.append("source_to_image_profile_disagrees")          # SID знімка ≠ D · M профілю: D — профілю
    if d_p is not None:
        if d_tags is None:
            scale["source_to_midsagittal_mm"] = float(d_p)
            notes.append("source_distance_from_profile")
        elif abs(float(d_tags) / float(d_p) - 1.0) > SOURCES_DISAGREE_REL:
            notes.append("source_distance_profile_disagrees")
    g = p.value("geometry.projection_g")
    if g is not None and scale.get("projection_g") is None:
        scale["projection_g"] = [float(x) for x in g]
        notes.append("projection_g_from_profile")
    # Р14 (в) для апарата: відношення «кульки олив / теги», накопичене по його знімках (device-aspect) і записане з
    # підтвердження лікаря, — measure множить на нього крок названої осі (і відношення кроків з тегів)
    corr = p.value("scale.pixel_aspect_correction")
    if corr is not None:
        scale["pixel_aspect_correction"] = {"value": float(corr["value"]), "axis": str(corr["axis"])}
        notes.append("pixel_aspect_correction_from_profile")
