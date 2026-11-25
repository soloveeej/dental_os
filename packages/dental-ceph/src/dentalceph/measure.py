"""Landmarks input (pixels) -> measurements, norms, uncertainty -> ``ceph/<ID>_ceph.json``.

Input format: schema/landmarks.schema.json (written by the annotator, by the model, by ``phantom``).
Output format: schema/ceph.schema.json.  The output is deterministic: no timestamps, Monte-Carlo
seed derived from the input and the configuration.

Rules applied here (decisions of 30.10 unless noted):
* millimetres are shown only with a trusted absolute scale; otherwise every coordinate is given in
  relative units (``xy_relative``) and every mm measure is hidden;
* how the scale is checked depends on where it comes from (Ж4): S–N when S and N are there; without
  them a physical calibration is shown with a flag, a single metadata source is checked by the length
  of U1, and with no check possible the mm are hidden;
* a landmark with status ``uncertain`` hides everything built from it: measures (also through
  computed points and sums), the FOP frame and incisor axes for the planner, the rotation estimate;
* a value measured from a fallback point is never judged against a norm; no z at all for a photo of a
  film without perspective correction or with contradicting metadata (Ж5);
* bilateral structures, rotation and the single-contour mixture: bilateral.py (Ж1–Ж3);
* the review status is derived from the per-landmark confirmations, never taken on trust.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import DISCLAIMER_UK, SCHEMA_VERSION, __version__
from . import bilateral as B
from . import ear_rods as ER
from . import norms as N
from . import uncertainty as U
from .analyses import evaluate
from .config import _MISSING, Config, config_path
from .geometry import primitives as P
from .geometry.constructs import build_computed, gnathion_check, gonion_check
from .geometry.frame import PixelFrame
from .stats import chi2_quantile

INPUT_FORMAT = "dentalceph-landmarks"
HIDDEN = ("hidden_no_scale", "hidden_uncertain_landmark", "hidden_not_determined", "hidden_profile_side")
PROFILE_SIDES = ("right", "left")
# Аудит 17.11, P1-02: the points contradict the stated side of the profile when the lines that always run forward
# (geometry.yaml expected_directions.forward) are reversed in the majority — «≥ 3 з 5» of the audit; with fewer lines
# on the image: more than half of those checked and two at least (one reversed line is as likely two swapped points —
# my reading for an incomplete tracing, verify)
PROFILE_CHECK_MIN_REVERSED = 2


SINGLE_MAX_POINTS = 4       # аудит 17.11, P1-01, technical: the values of a measure for every combination of the sides
                            # of its one-contour points — up to 2⁴ = 16 of them; beyond that the flags and the range
# P1-01: the range of the mixture alone is given when the doubling of every one-contour point of the measure is in the
# mixture — with the values of the sides, or without them only because there are too many points to list
SINGLE_RANGE_REASONS = (None, "too_many_single_contours")


class InputError(ValueError):
    pass


def profile_side(doc: dict) -> str:
    """Аудит 17.11, P1-02 (РЛ-3 а — відмова): the side the profile faces is never assumed.  A file of points that
    does not say it is not measured: ``right`` used to be taken silently, and a profile facing left then changed the
    sign of every signed measure with no flag at all.  (The stub of ``import`` for an image without Patient
    Orientation has no ``image.profile`` — it is a file still to be annotated; the annotator does not save one.)"""
    side = (doc.get("image") or {}).get("profile") if isinstance(doc, dict) else None
    if side not in PROFILE_SIDES:
        raise InputError("у файлі точок не вказано бік профілю (image.profile: right — профіль дивиться праворуч, "
                         "left — ліворуч): такий файл не рахується, бо бік за замовчуванням не береться (РЛ-3) — "
                         "вкажіть бік профілю в анотаторі (вкладка «Знімок») і збережіть файл")
    return side


def canonical_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _seed_json(doc: dict) -> str:
    """The input for the Monte-Carlo seed: the two contours of a pair in a fixed order (which is which side is
    unknown anyway, so their order in the file must not move the intervals)."""
    d = json.loads(canonical_json(doc))
    for lm in (d.get("landmarks") or {}).values():
        if isinstance(lm, dict) and isinstance(lm.get("pair_px"), list):
            lm["pair_px"] = sorted(lm["pair_px"])
    return canonical_json(d)


_INPUT_VALIDATOR = None


def _input_validator():
    """The schema is checked once per process, not on every file (the check itself is the slow part)."""
    global _INPUT_VALIDATOR
    if _INPUT_VALIDATOR is None:
        import jsonschema

        schema = json.loads((Path(__file__).parent / "schema" / "landmarks.schema.json").read_text(encoding="utf-8"))
        cls = jsonschema.validators.validator_for(schema)
        cls.check_schema(schema)
        _INPUT_VALIDATOR = cls(schema)
    return _INPUT_VALIDATOR


def validate_input(doc: dict) -> None:
    """Schema + what a schema cannot say: finite coordinates, valid covariance matrices."""
    import jsonschema

    rv_ = doc.get("review") if isinstance(doc, dict) else None
    log_ = rv_.get("log") if isinstance(rv_, dict) else None
    if isinstance(doc, dict) and doc.get("version") == "1.2" and isinstance(log_, list) \
            and any(isinstance(e, dict) and "at" in e for e in log_):
        # Р17 (13.11): say what to do, not only that the schema refuses it
        raise InputError("журнал перевірки: у форматі 1.2 часу дії (at) немає — лише номер seq (жодних дат у "
                         "знеособленій теці); відкрийте файл в анотаторі й збережіть: старі записи він пронумерує за "
                         "часом, а час прибере")
    try:
        err = jsonschema.exceptions.best_match(_input_validator().iter_errors(doc))
        if err is not None:
            raise err
    except jsonschema.ValidationError as e:
        path = "/".join(str(p) for p in e.absolute_path)
        raise InputError(f"файл точок не відповідає схемі ({path or 'корінь'}): {e.message}") from None
    if doc.get("central_ray_px") is not None and not all(math.isfinite(float(x)) for x in doc["central_ray_px"]):
        raise InputError("central_ray_px: координати мають бути скінченними числами")
    for k_, m_ in enumerate((doc.get("ear_rods") or {}).get("marks") or []):
        if not all(math.isfinite(float(x)) for pt in m_.get("outline_px") or [] for x in pt):
            raise InputError(f"ear_rods: точки контуру мітки {k_ + 1} мають бути скінченними числами")
    for code, d in doc["landmarks"].items():
        coords = [d.get("px"), d.get("contour_tangent_px")] + list(d.get("pair_px") or [])
        if any(c is not None and not all(math.isfinite(float(x)) for x in c) for c in coords):
            raise InputError(f"{code}: координати мають бути скінченними числами")
        if d.get("cov_px") is not None:
            c = np.asarray(d["cov_px"], float)
            scale = max(1.0, float(np.max(np.abs(c)))) if np.all(np.isfinite(c)) else 1.0
            if not np.all(np.isfinite(c)):
                raise InputError(f"{code}: cov_px має містити скінченні числа")
            if abs(c[0, 1] - c[1, 0]) > 1e-9 * scale:
                raise InputError(f"{code}: cov_px має бути симетричною матрицею")
            if float(np.min(np.linalg.eigvalsh(c))) < -1e-12 * scale:
                raise InputError(f"{code}: cov_px має бути невід'ємно визначеною (коваріація)")
    # аудит 17.11, P2-05: a point outside the image is not on it — an error of the file or of the detector (the audit's
    # (−500; 99 999) on a 1886 × 1950 image was taken, the lip to the E-line −7.46 mm, ok).  Refused, as a file without
    # the side of the profile (РЛ-3).  The frame is [0, width] × [0, height] pixels (it mirrors at x → width − x).
    w_, h_ = float(doc["image"]["width_px"]), float(doc["image"]["height_px"])

    def off_(c):
        return c is not None and not (0.0 <= float(c[0]) <= w_ and 0.0 <= float(c[1]) <= h_)

    outside = [f"{code} ({float(c[0]):g}; {float(c[1]):g})" for code, d in doc["landmarks"].items()
               for c in [d.get("px")] + list(d.get("pair_px") or []) if off_(c)]
    ray_ = doc.get("central_ray_px")             # огляд P2-05: the central ray of the file is a point on the image too
    if outside or off_(ray_):
        raise InputError(f"точки поза кадром знімка ({w_:g} × {h_:g} пікселів): "
                         + ", ".join(outside + ([f"central_ray_px ({float(ray_[0]):g}; {float(ray_[1]):g})"]
                                                if off_(ray_) else []))
                         + " — на знімку їх немає, тож це помилка файлу точок чи детектора; такий файл не рахується "
                           "(аудит 17.11, P2-05)"
                         + (": в анотаторі виберіть точку в списку й поставте її на знімку (Shift + клац) чи вилучіть, "
                            "і збережіть файл" if outside else "")
                         + ("; центральний промінь файлу (central_ray_px) виправте чи приберіть" if off_(ray_) else ""))


EAR_ROD_MESSAGES = {
    "ear_rod_mark_not_fitted": "Мітка олив: еліпс через точки контуру не підігнано (замало точок чи вони не "
                               "лежать на еліпсі) — мітку не враховано",
    "ear_rod_single_mark": "Видно одну мітку олив: центральний промінь — через її центр (апарат тримає вісь олив на "
                           "промені, Ж2)",
    "ear_rod_aspect_needs_both_balls": "Відношення кроків з однієї кульки не взято: поза серединною площиною "
                                       "сканувальний апарат витягує її ще й проєкцією — потрібні обидві кульки "
                                       "(чи відоме однакове g по осях)",
    "ear_rod_ellipse_rotated": "Еліпс мітки олив повернутий відносно осей знімка — це не розтяг сітки пікселів: "
                               "для відношення кроків його не взято",
    "ear_rod_aspect_disagrees": "Відношення кроків з кульок олив розходиться з відомим (теги знімка чи корекція фото "
                                "плівки) понад 2 % і понад похибку еліпса: діє відоме, а інтервали Монте-Карло "
                                "охоплюють обидва значення (Р14) — перевірте розмір кадру й точки контуру міток",
    "ear_rods_ray_undetermined": "Центральний промінь з міток олив не визначити",
    "ear_rods_shapes_differ_no_size_ratio": "Мітки олив — кільце й кулька: їхні розміри не порівняти, тож промінь — "
                                            "середина центрів (апарат тримає вісь олив на промені, Ж2)",
    "ear_rods_shape_unknown_no_size_ratio": "Форму мітки олив не вказано: розміри двох міток не порівняти (може бути "
                                            "кільце й кулька) — промінь — середина центрів (Ж2); вкажіть форму "
                                            "кожної мітки",
    "ear_rods_centres_apart_middle_widened": "Центри міток олив розійшлися понад шум уздовж осі знімка, а розміри не "
                                             "кажуть, де промінь (кільце й кулька чи мітки без різниці розмірів уздовж "
                                             "цієї осі): промінь — середина центрів, її невизначеність уздовж такої "
                                             "осі розширено на половину розходження (Р15; скільки — у блоці ear_rods) "
                                             "— нахил осі олив і зсув однієї оливи це покриває, паралельного зсуву осі "
                                             "мітки не показують",
    "ear_rods_ball_outside_ring": "Центр кульки олив на знімку поза кільцем: за критерієм, описаним у патенті Trophy "
                                  "(US 10,537,298), тримач голови не вирівняний з джерелом (вісь олив не на "
                                  "центральному промені чи не перпендикулярна до детектора) — варто перевірити "
                                  "юстування цефалостата; промінь — середина центрів з σ, розширеною на половину "
                                  "розходження (Р15)",
    "ear_rods_sizes_inconsistent": "Розміри міток олив суперечать проєкції: дальня мітка по одній осі помітно менша "
                                   "(мітки різного розміру чи помилка точок контуру)",
    "ear_rods_no_divergence_x": "По осі x знімка розміри міток олив не розходяться: промінь по ній — середина двох "
                                "центрів, за умови, що апарат тримає вісь олив на промені (Ж2)",
    "ear_rods_no_divergence_y": "По осі y знімка розміри міток олив не розходяться: промінь по ній — середина двох "
                                "центрів, за умови, що апарат тримає вісь олив на промені (Ж2)",
    "ear_rods_size_ratio_unbounded_x": "По осі x знімка розміри міток олив різняться, але замало, щоб обмежити 95 % "
                                       "інтервал центру подібності (Філлер; буває лише з ear_rods.rho_min_sigma "
                                       "меншим за 1,96): промінь по ній — середина двох центрів, як без різниці "
                                       "розмірів (Ж2)",
    "ear_rods_size_ratio_unbounded_y": "По осі y знімка розміри міток олив різняться, але замало, щоб обмежити 95 % "
                                       "інтервал центру подібності (Філлер; буває лише з ear_rods.rho_min_sigma "
                                       "меншим за 1,96): промінь по ній — середина двох центрів, як без різниці "
                                       "розмірів (Ж2)",
    "ear_rod_not_ball_no_aspect": "Відношення кроків пікселя з міток олив береться лише з кульок, а кульки серед міток "
                                  "немає (кільце чи форма не вказана)",
    "central_ray_px_ignored_ear_rods": "Центральний промінь — з міток олив, а не з поля central_ray_px",
    "pixel_aspect_from_ear_rods": "Відношення кроків пікселя — з кульок олив (теги знімка його не дають); його похибка "
                                  "— в інтервалах",
    "pixel_aspect_input_from_ear_rods_recomputed": "Відношення кроків «з еліпса олив» у файлі точок замінено "
                                                   "обчисленим із самих міток",
    "pixel_aspect_corrected_by_device_profile": "Відношення кроків виправлено на підтверджене відношення «кульки олив / "
                                                "теги» цього апарата (профіль, Р14)",
    "pixel_aspect_correction_not_applied_not_digital": "Поправку відношення кроків апарата (профіль, Р14) не "
                                                        "застосовано: знімок — не цифровий експорт апарата (плівка "
                                                        "чи ТРГ з КПКТ)",
    "pixel_aspect_correction_not_applied_scale_on_image": "Поправку відношення кроків апарата (профіль, Р14) не "
                                                           "застосовано: масштаб виміряно на знімку (лінійка, об'єкт "
                                                           "чи калібрування FIDUCIAL) — його рахують з відношенням, "
                                                           "яке вважають правильним",
    "pixel_aspect_correction_not_applied_no_tag_aspect": "Поправку відношення кроків апарата (профіль, Р14) не "
                                                          "застосовано: ні кроку пікселя, ні відношення кроків з "
                                                          "тегів немає — виправляти нічого",
    "pixel_aspect_correction_without_profile": "Поправку відношення кроків у файлі точок не застосовано: вона діє лише "
                                               "з підтвердженого профілю апарата (scale.device_profile), а його не "
                                               "названо",
    "ear_rod_aspect_disagrees_tags_only": "Відношення кроків з кульок олив розходиться з відомим (теги знімка чи "
                                          "корекція фото плівки) понад 2 % і понад похибку еліпса: діє відоме, "
                                          "інтервали — з ним самим (інтервалу між відомим і кульками немає: "
                                          "Монте-Карло не рахувався чи так налаштовано) — перевірте розмір кадру й "
                                          "точки контуру міток",
}
RAY_FALLBACK_UK = {"input": "узято поле central_ray_px", "offset": "узято робочий Po + зсув (Ж2)",
                   None: "запасного променя теж немає (Po немає чи вона невпевнена)"}


def _ear_rods_block(doc: dict, cfg, scale: dict, proj, flags: list, messages: list,
                    aspect_between_used: bool = False) -> dict | None:
    """Етап 2, крок 4: блок ``ear_rods`` виходу — підгонки міток, ρ, центральний промінь і відношення кроків, що з
    них узято; позначки й повідомлення (розбіжність кульок з тегами — з інтервалом між ними, коли Монте-Карло його
    брав, Р14)."""
    er = ER.analyse(doc, cfg)
    out = ER.report(er)
    if out is None:
        return None
    out["aspect_used"] = bool(scale.get("pixel_aspect_source") == "ear_rod_ellipse"
                              and scale.get("pixel_aspect_sd_rel") is not None)
    out["aspect_check"] = scale.get("ear_rod_aspect_check")
    out["central_ray_used"] = er.get("central_ray_px") is not None and proj.center_source == er["central_ray_source"]
    notes = list(er["notes"])
    if out["central_ray_used"] and doc.get("central_ray_px") is not None:
        notes.append("central_ray_px_ignored_ear_rods")
    out["notes"] = notes
    # the aspect is known (the tags, А1, or the correction of a film photo with its own error, З7) — why the balls
    # gave none is not news: in the block only
    img = doc.get("image") or {}
    film_own = img.get("acquisition") == "film_photo" and img.get("aspect_error_rel") is not None
    aspect_known = (not scale.get("pixel_aspect_assumed") or film_own) and not out["aspect_used"]
    for n_ in notes:
        if aspect_known and n_ in ("ear_rod_aspect_needs_both_balls", "ear_rod_ellipse_rotated",
                                   "ear_rod_not_ball_no_aspect"):
            continue
        if n_ not in flags:
            flags.append(n_)
        if n_ == "ear_rods_ray_undetermined":
            src = proj.center_source
            key = None if src is None else ("offset" if src.endswith("_offset") else "input")
            msg = EAR_ROD_MESSAGES[n_] + ": " + RAY_FALLBACK_UK[key]
        else:
            msg = EAR_ROD_MESSAGES.get(n_)
        if msg and msg not in messages:
            messages.append(msg)
    for f_ in ("pixel_aspect_from_ear_rods", "pixel_aspect_input_from_ear_rods_recomputed", "ear_rod_aspect_disagrees"):
        key_ = f_ if f_ != "ear_rod_aspect_disagrees" or aspect_between_used else "ear_rod_aspect_disagrees_tags_only"
        if f_ in flags and EAR_ROD_MESSAGES[key_] not in messages:
            messages.append(EAR_ROD_MESSAGES[key_])
    return out


def _ear_rod_aspect_check(info: dict, er: dict, known: float) -> None:
    """Етап 2, крок 4: відношення кроків відоме з тегів (А1 — вони й діють), еліпс кульок олив — звірка: розходяться
    понад 2 % (поріг А1) — позначка й повідомлення, мм не ховаються (моє прочитання: еліпс — вимір з шумом ≈ 1–2 %,
    verify)."""
    rel = float(er["aspect_y_over_x"]) / float(known) - 1.0
    sd = float(er["aspect_sd_rel"])
    info["ear_rod_aspect_check"] = {"ellipse": float(er["aspect_y_over_x"]), "ellipse_sd_rel": sd,
                                    "known": float(known), "rel_difference": rel}
    if abs(rel) > ER.ASPECT_DISAGREE_REL and abs(rel) > ER.Z975 * sd:      # понад поріг А1 і понад шум еліпса
        info["flags"].append("ear_rod_aspect_disagrees")


def frame_from_input(doc: dict, cfg: Config | None = None) -> tuple[PixelFrame, dict]:
    """Pixel frame and the scale block.  Source class (З6, И5): A — independent physical calibration, B — one
    metadata source (mm only after a check), C — no mm (angles only; a rough scale only for the σ of points)."""
    img = doc["image"]
    sc = doc.get("scale") or {}
    mirrored = profile_side(doc) == "left"            # P1-02: never a default side — no profile, no frame
    method = sc.get("method", "none")
    info = {"method": method, "plane": sc.get("plane"), "magnification": sc.get("magnification"),
            "calibration_type": sc.get("calibration_type"), "sources_agreeing": sc.get("sources_agreeing"),
            "frame_matches_native": sc.get("frame_matches_native"),
            "device_profile": sc.get("device_profile"),
            "source_class": None, "status": "absolute", "hidden_reason": None, "checks": {}, "flags": [],
            "sigma_rel": None, "class_rule": None, "imager_ratio": None}
    band = ((cfg.geometry if cfg is not None else {}).get("pixel_spacing_to_imager_ratio")
            or DEFAULT_IMAGER_RATIO_BAND)
    cl = _scale_class(method, sc, img, band)
    cls, why_c, spacing = cl["cls"], cl["why_c"], cl["spacing"]
    info.update(source_class=cls, class_rule=cl["rule"], imager_ratio=cl["ratio"])
    if why_c:
        info["flags"].append(f"scale_class_c:{why_c}")
    if why_c == "imager_spacing_without_magnification":       # Ж4: ImagerPixelSpacing without M — no scale
        info["flags"].append("imager_spacing_without_magnification")
    if cl["flag"]:
        info["flags"].append(cl["flag"])
    if cl["conflict"]:
        info["flags"].append(f"scale_metadata_conflict:{cl['conflict']}")
    if cl["extra_flag"]:
        info["flags"].append(cl["extra_flag"])
    info["ratio_reference"] = cl["ratio_reference"]
    er = ER.analyse(doc, cfg)                    # етап 2, крок 4: мітки олив — відношення кроків з кульок (Ж5)
    er_aspect = None if er is None else er.get("aspect_y_over_x")
    in_aspect, in_src = img.get("pixel_aspect_y_over_x"), img.get("pixel_aspect_source")
    if in_aspect is not None and in_src == "ear_rod_ellipse" and er is not None:
        # the file carries an aspect «from the ear-rod ellipse» and the marks themselves: the module takes it from the
        # marks (with its σ, А1 as for any other source), not the number someone once computed from them
        in_aspect = None
        info["flags"].append("pixel_aspect_input_from_ear_rods_recomputed")
    corr = sc.get("pixel_aspect_correction")
    if corr:
        # Р14 (в) для апарата: відношення «кульки олив / теги», накопичене по знімках апарата (device-aspect) і записане
        # в профіль з підтвердження лікаря, — крок названої осі (і відношення кроків з тегів) множиться на нього.  Лише
        # для цифрового експорту апарата з кроком з тегів чи профілю: плівку оцифровує інший пристрій, ТРГ з КПКТ —
        # сітка вокселів, а масштаб, виміряний на знімку (лінійка, об'єкт), рахують уже з відношенням, яке вважають
        # правильним, — друга поправка зіпсувала б його
        cv_, axis_ = float(corr["value"]), str(corr["axis"])
        tag_aspect = in_aspect is not None and in_src != "ear_rod_ellipse"
        if not sc.get("device_profile"):
            # the correction belongs to a confirmed device profile — a file that carries it without one (edited by
            # hand) does not get it
            info["flags"].append("pixel_aspect_correction_without_profile")
        elif img.get("acquisition") in ("film_scan", "film_photo", "cbct_synthetic"):
            info["flags"].append("pixel_aspect_correction_not_applied_not_digital")
        elif method in ("ruler", "manual") or sc.get("calibration_type") == "FIDUCIAL":
            info["flags"].append("pixel_aspect_correction_not_applied_scale_on_image")
        elif spacing is None and not tag_aspect:
            # no step and no aspect from the tags (the aspect from the balls or assumed 1 : 1) — nothing the
            # correction applies to
            info["flags"].append("pixel_aspect_correction_not_applied_no_tag_aspect")
        else:
            if spacing is not None:
                spacing = ([float(spacing[0]) * cv_, float(spacing[1])] if axis_ == "rows"
                           else [float(spacing[0]), float(spacing[1]) / cv_])
            if tag_aspect:
                in_aspect = float(in_aspect) * cv_
            info["pixel_aspect_correction"] = {"value": cv_, "axis": axis_}
            info["flags"].append("pixel_aspect_corrected_by_device_profile")
    # З7: a corrected film photo with its own aspect error — the correction is the source (1 ± e), the balls a check
    film_own = img.get("acquisition") == "film_photo" and img.get("aspect_error_rel") is not None
    if sc.get("ruler"):
        res = _ruler_frame(img, sc, info, cls, why_c, spacing, in_aspect, in_src, er, er_aspect, film_own, mirrored,
                           ruler_settings(cfg))
        if res is not None:
            return res
        # Р18: the ticks failed their check — the ruler is not used (its block stays, with each tick's residual)
    if cls == "C" and why_c != "sources_disagree" or spacing is None:
        from_balls = False
        if spacing is not None:                  # Ж5: the pixel grid is still known (rows / columns)
            aspect, assumed, src = float(spacing[0]) / float(spacing[1]), False, "pixel_spacing"
        elif in_aspect is not None:
            aspect, assumed, src = float(in_aspect), False, in_src
        elif er_aspect is not None and not film_own:
            # А1: теги спершу — еліпс кульок лише тоді, коли відношення нізвідки не відоме; σ — з підгонки контурів
            aspect, assumed, src, from_balls = float(er_aspect), False, "ear_rod_ellipse", True
            info["pixel_aspect_sd_rel"] = float(er["aspect_sd_rel"])
            info["flags"].append("pixel_aspect_from_ear_rods")
        else:
            aspect, assumed, src = 1.0, True, None
        info.update(status="none", spacing_mm=None, pixel_aspect_assumed=assumed, pixel_aspect_source=src,
                    pixel_aspect_y_over_x=aspect, source_class="C")
        if assumed:
            info["flags"].append("pixel_aspect_assumed_square")
        if er_aspect is not None and not from_balls and (not assumed or film_own):
            _ear_rod_aspect_check(info, er, aspect)
        return PixelFrame(img["width_px"], img["height_px"], mirrored=mirrored, aspect_y_over_x=aspect), info
    if sc.get("plane", "midsagittal") != "midsagittal":
        raise InputError("масштаб має бути приведений до серединно-сагітальної площини (scale.plane: midsagittal)")
    fr = PixelFrame.from_dicom_pixel_spacing(img["width_px"], img["height_px"], spacing, mirrored)
    info.update(spacing_mm={"x": fr.spacing_x_mm, "y": fr.spacing_y_mm}, pixel_aspect_assumed=False,
                pixel_aspect_source="pixel_spacing", pixel_aspect_y_over_x=fr.spacing_y_mm / fr.spacing_x_mm)
    if er_aspect is not None:
        _ear_rod_aspect_check(info, er, fr.spacing_y_mm / fr.spacing_x_mm)
    if cls == "B":
        info["flags"].append("scale_single_source")
    if why_c == "sources_disagree":                 # З6: sources disagree > 2 % → class C, mm hidden
        info["status"], info["hidden_reason"] = "hidden", "scale_sources_disagree"
    return fr, info


RULER_MIN_SPAN_PX = 10.0          # technical: ticks closer than this along the ruler give no step worth the name
RULER_SOURCES_DISAGREE_REL = 0.02  # А1 (30.10): sources of the scale disagree > 2 % — mm hidden (as imageio, devices)
# Р18 (13.11): the defaults of uncertainty.yaml (ruler: — technical values, verify) when no configuration is given
RULER_CLICK_SIGMA_PX = 1.0         # σ of a click on a tick, image pixels, per coordinate
RULER_CHECK_LEVEL = 0.999          # the χ² check of the ticks' residuals
RULER_CLASS_A_MIN_TICKS = 3        # Р18: «клас A — щонайменше три поділки» (a skipped tick shows only from three)
SCALE_SIGMA_B_DEFAULT = 0.01       # uncertainty.yaml scale_sigma_rel.B (технічне значення, verify)


class RulerError(InputError):
    """The ticks of the ruler give no step (fewer than two, one place, one value)."""


def ruler_settings(cfg: Config | None) -> dict:
    """Р18: what the ruler's check and class take from the configuration (uncertainty.yaml) — σ of a click, the
    level of the χ² check, σ of class B (the ruler is class A only when it is not less precise than that)."""
    u = (cfg.uncertainty if cfg is not None else None) or {}
    r = u.get("ruler") if isinstance(u.get("ruler"), dict) else {}
    sb = (u.get("scale_sigma_rel") or {}).get("B")
    return {"click_sigma_px": float(r.get("click_sigma_px", RULER_CLICK_SIGMA_PX)),
            "level": float(r.get("residual_check_level", RULER_CHECK_LEVEL)),
            "sigma_b": float(sb) if sb is not None else SCALE_SIGMA_B_DEFAULT}


def ruler_fit(ticks: list, aspect: float, click_sigma_px: float = RULER_CLICK_SIGMA_PX,
              level: float = RULER_CHECK_LEVEL) -> dict:
    """Етап 2, крок 5; Р18: the nasion-relator ruler from its ticks — the points the clinician put on its divisions,
    each with its value in mm (``scale.ruler.ticks``).  In «column pixels» (rows × a, a = step of rows / step of
    columns) the ruler is a straight line: the ticks are projected on its principal direction (u, column pixels along
    it) and u = α + β·mm is fitted by least squares — the clicks carry the error, the values are exact; the step of the
    columns is s = 1/|β| (mm per column pixel), the step of the rows a·s.  The ruler stands in the mid-sagittal plane
    (on the nasion relator), so the step is that plane's.  A ruler measures the step only along itself: across it the
    step follows from a (``direction_px`` — its unit direction in pixels, towards larger values; the Monte-Carlo
    spreads an uncertain a across it, not along it).

    Р18: each tick's residual — the value its place gives minus the value written on it (``residuals_mm``; along the
    ruler in column pixels — ``residuals_px``).  From three ticks: the check χ² = Σ residual² / σ² of a click along
    the ruler, n − 2 degrees of freedom, at ``level`` — a skipped tick (a value 10 mm off) gives residuals tens of
    times a click; failed — the ruler is not used.  σ(s)/s never 0: the estimate from the residuals widened to
    Student's t (n − 2), as the σ of the ear-rod marks, and never below what the click alone gives
    (σ_click / √Σ(u − ū)², √2·σ_click / L for two ticks L apart) — two ticks have only the latter."""
    if not ticks or len(ticks) < 2:
        raise RulerError("лінійка: потрібні щонайменше дві поділки")
    p = np.asarray([t["px"] for t in ticks], float)
    mm = np.asarray([t["mm"] for t in ticks], float)
    if not (np.all(np.isfinite(p)) and np.all(np.isfinite(mm))):
        raise RulerError("лінійка: координати й значення поділок мають бути скінченними числами")
    a = float(aspect)
    q = np.column_stack([p[:, 0], p[:, 1] * a])
    qc = q - q.mean(axis=0)
    _, _, vt = np.linalg.svd(qc, full_matrices=False)
    v = vt[0]
    u = qc @ v
    if float(np.ptp(u)) < RULER_MIN_SPAN_PX:
        raise RulerError(f"лінійка: поділки ближчі одна до одної, ніж {RULER_MIN_SPAN_PX:g} пікселів, — кроку не визначити")
    if float(np.ptp(mm)) <= 0.0:
        raise RulerError("лінійка: усі поділки мають те саме значення в мм — кроку не визначити")
    mc = mm - mm.mean()
    smm = float(mc @ mc)
    beta = float(mc @ u) / smm                   # column pixels per mm along the ruler (u is centred)
    if not abs(beta) > 0.0:
        raise RulerError("лінійка: значення поділок не змінюються вздовж лінійки — кроку не визначити")
    s = 1.0 / abs(beta)
    e = u - beta * mc                            # residuals along the ruler, column pixels
    n = len(mm)
    root = abs(beta) * math.sqrt(smm)            # ≈ √Σ(u − ū)²
    # a click's error (σ per image coordinate) along the ruler in column pixels: (εx, a·εy)·v
    sig_along = float(click_sigma_px) * math.sqrt(float(v[0]) ** 2 + (a * float(v[1])) ** 2)
    sigma_click = sig_along / root
    dof = n - 2
    if dof >= 1:
        rss = float(e @ e)
        sigma_fit = math.sqrt(rss / dof) / root
        sigma_fit_t = ER.t975(dof) / ER.Z975 * sigma_fit
        chi2 = rss / sig_along ** 2
        threshold = chi2_quantile(float(level), dof)
        check = {"status": "passed" if chi2 <= threshold else "failed", "chi2": chi2, "dof": dof,
                 "threshold": threshold, "level": float(level), "click_sigma_px": float(click_sigma_px)}
        sigma_rel = max(sigma_fit_t, sigma_click)
    else:
        sigma_fit = sigma_fit_t = None
        check = {"status": "not_possible", "chi2": None, "dof": 0, "threshold": None, "level": float(level),
                 "click_sigma_px": float(click_sigma_px)}
        sigma_rel = sigma_click
    d = np.array([v[0], v[1] / a]) * (1.0 if beta > 0 else -1.0)      # q → pixels, towards larger mm
    d = d / float(np.linalg.norm(d))
    r_mm = e / beta
    return {"spacing_mm": [a * s, s], "sigma_rel": float(sigma_rel), "sigma_rel_fit": sigma_fit,
            "sigma_rel_fit_t": sigma_fit_t, "sigma_rel_click": float(sigma_click), "n_ticks": n,
            "residuals_mm": [float(x) for x in r_mm], "residuals_px": [float(x) for x in e],
            "residual_rms_mm": float(math.sqrt(float(r_mm @ r_mm) / n)), "span_mm": float(np.ptp(mm)),
            "span_px": float(np.ptp(u)), "aspect_y_over_x": a, "direction_px": [float(d[0]), float(d[1])],
            "check": check}


def _grid_aspect(spacing, in_aspect, in_src, er, er_aspect, film_own):
    """The aspect of the pixel grid the ruler is fitted with: the tags' step or aspect (with the device profile's
    correction when it applies, Р14), else the balls of the ear rods, else 1 : 1 assumed (Ж5).
    Returns (aspect, assumed, source, from_balls)."""
    if spacing is not None:                      # the pixel grid of the tags (rows / columns), whatever its plane
        return float(spacing[0]) / float(spacing[1]), False, "pixel_spacing", False
    if in_aspect is not None:
        return float(in_aspect), False, in_src, False
    if er_aspect is not None and not film_own:
        return float(er_aspect), False, "ear_rod_ellipse", True
    return 1.0, True, None, False


def _ruler_frame(img, sc, info, cls, why_c, spacing, in_aspect, in_src, er, er_aspect, film_own, mirrored, rs):
    """Етап 2, крок 5; Р18 (13.11): the scale from the ruler the clinician marked (``scale.ruler``).  The pixel grid's
    aspect is the one the image has otherwise (``_grid_aspect``), so the step from the ruler already carries it and
    nothing corrects it again.

    Р18: the ticks' residuals failed the χ² check — the ruler is not used (None returned; ``info["ruler"]`` keeps the
    fit with each tick's residual, flag ``scale_ruler_rejected``): the scale is then the tags', as without a ruler.
    Class A — three ticks or more, the check passed and σ of the ruler ≤ σ of class B (``scale_sigma_rel.B``: else the
    ruler is not more precise than the tags); otherwise — two ticks or σ above — class B with σ = max(its own, σ_B).
    The tags' own mid-sagittal step (classes A and B) is a second source: > 2 % apart — class C, the mm hidden (А1,
    З6); within — two sources agree: class A (also for a ruler of class B), σ still the ruler's as above.  Tags that
    are no scale (class C, also when they disagree among themselves) are not compared — the ruler alone.  The fit takes
    the tags' aspect, so the two can differ only along the ruler: one relative difference, the same on both axes.
    A photo of a film (З7: mm only with its ruler) takes the mm only from a scale of class A — nothing else checks
    the ruler there (Р18, 4)."""
    aspect, assumed, src, from_balls = _grid_aspect(spacing, in_aspect, in_src, er, er_aspect, film_own)
    fit = ruler_fit(sc["ruler"].get("ticks") or [], aspect, rs["click_sigma_px"], rs["level"])
    if fit["check"]["status"] == "failed":
        info["ruler"] = {**fit, "used": False, "class": None, "class_reason": "residuals_failed",
                         "sigma_rel_used": None, "sigma_class_b": float(rs["sigma_b"]), "tags": None}
        info["flags"].append("scale_ruler_rejected")
        return None
    if from_balls:
        info["pixel_aspect_sd_rel"] = float(er["aspect_sd_rel"])
        info["flags"].append("pixel_aspect_from_ear_rods")
    if assumed:
        info["flags"].append("pixel_aspect_assumed_square")
    fr = PixelFrame.from_dicom_pixel_spacing(img["width_px"], img["height_px"], fit["spacing_mm"], mirrored)
    sigma_b = float(rs["sigma_b"])
    if fit["n_ticks"] < RULER_CLASS_A_MIN_TICKS:
        r_cls, r_why = "B", "two_ticks"
    elif fit["sigma_rel"] > sigma_b:
        r_cls, r_why = "B", "sigma_above_class_b"
    else:
        r_cls, r_why = "A", None
    sigma_used = fit["sigma_rel"] if r_cls == "A" else max(fit["sigma_rel"], sigma_b)
    tags = None
    if cls in ("A", "B") and spacing is not None and why_c is None:
        rel = [fit["spacing_mm"][k] / float(spacing[k]) - 1.0 for k in (0, 1)]
        agree = max(abs(r) for r in rel) <= RULER_SOURCES_DISAGREE_REL
        tags = {"source_class": cls, "rule": info.get("class_rule"), "spacing_mm": [float(x) for x in spacing],
                "rel_difference": rel, "agree": bool(agree)}
    info.update(method="ruler", source_class=r_cls, class_rule="ruler_ticks" if r_cls == "A" else "ruler_class_b",
                spacing_mm={"x": fr.spacing_x_mm, "y": fr.spacing_y_mm}, pixel_aspect_assumed=assumed,
                pixel_aspect_source=src, pixel_aspect_y_over_x=fr.spacing_y_mm / fr.spacing_x_mm, plane="midsagittal",
                ruler={**fit, "used": True, "class": r_cls, "class_reason": r_why, "sigma_rel_used": sigma_used,
                       "sigma_class_b": sigma_b, "tags": tags})
    if r_cls == "B":
        info["flags"] += ["scale_ruler_class_b", "scale_ruler_two_ticks" if r_why == "two_ticks"
                          else "scale_ruler_sigma_above_class_b"]
    if tags is not None:
        if tags["agree"]:
            # the ruler and the tags (themselves maybe already ≥ 2 sources agreeing): one more source — class A (З6)
            info["sources_agreeing"] = max(2, int(sc.get("sources_agreeing") or 1) + 1)
            info["flags"].append("scale_ruler_agrees_with_tags")
            if r_cls == "B":
                info["source_class"], info["class_rule"] = "A", "ruler_and_tags_agree"
        else:
            info["status"], info["hidden_reason"] = "hidden", "scale_sources_disagree"
            info["source_class"], info["class_rule"], info["sources_agreeing"] = "C", "sources_disagree", 1
            info["flags"].append("scale_ruler_disagrees_with_tags")
    if img.get("acquisition") == "film_photo" and info["source_class"] == "B":
        info["status"], info["hidden_reason"] = "hidden", "film_ruler_not_class_a"
        info["flags"].append("film_photo_ruler_not_class_a")
    if er_aspect is not None and not from_balls and (not assumed or film_own):
        _ear_rod_aspect_check(info, er, aspect)
    return fr, info



# И5: ImagerPixelSpacing / PixelSpacing of the cited cephalostats (1.08–1.16); geometry.yaml overrides it
DEFAULT_IMAGER_RATIO_BAND = (1.08, 1.16)
EQUAL_SPACING_REL = 1e-3         # PixelSpacing «=» ImagerPixelSpacing: DICOM decimal strings, rounding only (technical)


def _scale_class(method: str, sc: dict, img: dict, band=DEFAULT_IMAGER_RATIO_BAND) -> dict:
    """Class of the scale source (З6, refined by И5).

    A — the nasion-relator ruler (method ruler, or manual / FIDUCIAL on that ruler); ≥ 2 sources agreeing ≤ 2 %;
        PixelSpacing of type GEOMETRY whose description (0028,0A04) or device profile names the mid-sagittal plane
        or the ear-rod axis; a ceph synthesised from CBCT (voxels are a physical calibration, the projection is
        orthogonal — with a flag).
    B — ImagerPixelSpacing + M; device profile when the frame matches the native matrix; PixelSpacing equal to
        ImagerPixelSpacing (the detector step) with M from (0018,1114) or the profile — the module divides by M;
        PixelSpacing ≠ ImagerPixelSpacing with the ratio within the ceph magnification (``band``), with a flag;
        GEOMETRY without the plane named; FIDUCIAL / manual on another object; no ImagerPixelSpacing, but the device
        profile documents the PixelSpacing convention.
    C — no scale; DPI tags; ImagerPixelSpacing without M; resized image; sources disagree > 2 %; a photo or scan of a
        film without a ruler (З7); PixelSpacing = ImagerPixelSpacing without M; ratio outside ``band``; no
        ImagerPixelSpacing and no calibration type, nothing documented.

    Returns {cls, why_c, rule, spacing (the mid-sagittal spacing to use), ratio, flag, reading}."""
    acq = img.get("acquisition")
    spacing = sc.get("pixel_spacing_mm")
    res = {"cls": "B", "why_c": None, "rule": None, "spacing": spacing, "ratio": None, "flag": None, "reading": None,
           "conflict": None, "extra_flag": None, "ratio_reference": None}

    def c_(why):
        res.update(cls="C", why_c=why, rule=why)
        return res

    def a_(rule):
        res.update(cls="A", rule=rule)
        return res

    def b_(rule, flag=None):
        res.update(cls="B", rule=rule, flag=flag)
        return res

    if sc.get("hidden_reason") == "scale_sources_disagree":
        return c_("sources_disagree")
    if method == "none" or spacing is None:
        return c_("no_scale")
    if method == "dpi":
        return c_("dpi_tags")
    if method == "imager_spacing_magnification" and sc.get("magnification") is None:
        return c_("imager_spacing_without_magnification")
    if sc.get("frame_matches_native") is False:
        return c_("resized_image")
    on_ruler = method == "ruler" or (sc.get("calibration_object") == "nasion_relator_ruler"
                                     and (method == "manual" or sc.get("calibration_type") == "FIDUCIAL"))
    # З7: mm from a film only with its ruler — unless a digitised film carries its NominalScannedPixelSpacing (І1:
    # «PixelSpacing equal to it → M or a ruler; the ratio within 1.08–1.16 → B with a flag»)
    scanned = acq == "film_scan" and method == "pixel_spacing" and sc.get("nominal_scanned_pixel_spacing_mm") is not None
    if acq in ("film_photo", "film_scan") and not on_ruler and not scanned:
        return c_("film_without_ruler")
    if method == "ruler":
        return a_("ruler")
    if int(sc.get("sources_agreeing") or 1) >= 2:
        return a_("sources_agreeing")
    if acq == "cbct_synthetic":                  # И5: voxels — a physical calibration, the projection orthogonal
        res["flag"] = "scale_class_a:cbct_synthetic"
        return a_("cbct_synthetic")
    if method == "manual":                       # the operator measured an object (И5)
        if sc.get("calibration_object") == "nasion_relator_ruler":
            return a_("manual_nasion_relator_ruler")
        return b_("manual_other_object", "scale_object_not_nasion_ruler")
    if method != "pixel_spacing":
        return b_(method)                        # imager_spacing_magnification with M, device_profile
    # ---- DICOM PixelSpacing as is (И5, І1). Three tags tell what it is (PS3.3 §10.7.1.1): the calibration type
    # (0028,0A02), ImagerPixelSpacing (0018,1164) — the step on the detector — and NominalScannedPixelSpacing
    # (0018,2010) — the step on a digitised film, i.e. in film mm with its magnification; «cannot be determined» only
    # when all three are absent
    ps = np.asarray(spacing, float)
    ctype = sc.get("calibration_type")
    refs = [(name, np.asarray(sc[key], float)) for name, key in
            (("imager", "imager_pixel_spacing_mm"), ("nominal_scanned", "nominal_scanned_pixel_spacing_mm"))
            if sc.get(key) is not None]
    if img.get("dicom_iod") == "DX" and sc.get("imager_pixel_spacing_mm") is None:
        # І1: in DX ImagerPixelSpacing is type 1 — without it the export is truncated, whatever else is there
        res["extra_flag"] = "scale_dx_export_without_imager_pixel_spacing"
    if refs:
        res["ratio"] = [float(x) for x in refs[0][1] / ps]
        res["ratio_reference"] = refs[0][0]
        lo, hi = float(band[0]) * (1.0 - 1e-9), float(band[1]) * (1.0 + 1e-9)      # bounds included (rounding)
        for name, ref in refs:
            ratio = ref / ps
            if np.all(np.abs(ratio - 1.0) <= EQUAL_SPACING_REL):
                # the step on the detector / on the film, uncalibrated — needs M ((0018,1114) or the profile) or a
                # ruler; a calibration type beside it contradicts that — flagged, the conservative reading kept
                if ctype is not None:
                    res["conflict"] = "calibration_type_with_detector_spacing"
                m = sc.get("magnification")
                rule = "pixel_spacing_is_detector_spacing" if name == "imager" else "pixel_spacing_is_film_spacing"
                if m is None:
                    return c_(f"{rule}_without_magnification")
                res["spacing"] = [float(x) / float(m) for x in ps]
                return b_(rule, "pixel_spacing_divided_by_magnification")
            if not np.all((ratio >= lo) & (ratio <= hi)):
                return c_("pixel_spacing_ratio_outside_ceph_range")
    elif ctype is None:
        if sc.get("pixel_spacing_convention_documented"):
            return b_("pixel_spacing_convention_from_profile", "pixel_spacing_convention_from_profile")
        return c_("calibration_tags_absent")                         # none of the three
    if ctype == "GEOMETRY":                      # «an undefined depth in the patient»; the description is then required
        plane = sc.get("calibration_plane")
        if plane in ("midsagittal", "ear_rod_axis"):
            # И5: named by the description (0028,0A04) or the device profile — a plane without its source is not that
            if sc.get("calibration_plane_source") in ("dicom_0028_0A04", "device_profile"):
                return a_(f"geometry_{plane}")
            return b_("geometry_plane_source_not_given", "scale_calibration_plane_source_not_given")
        return b_("geometry_plane_not_named", "scale_geometry_plane_not_named")
    if ctype == "FIDUCIAL":
        if sc.get("calibration_object") == "nasion_relator_ruler":
            return a_("fiducial_nasion_relator_ruler")
        return b_("fiducial_other_object", "scale_object_not_nasion_ruler")
    return b_("pixel_spacing_ratio_in_ceph_range", "pixel_spacing_calibration_plane_unknown")


def _scale_class_messages(scale: dict, cfg: Config) -> list:
    """Why the mm are hidden by the class rules of И5, or how the module turned PixelSpacing into mm."""
    rule, r = scale.get("class_rule"), scale.get("imager_ratio")
    ref_name = "NominalScannedPixelSpacing" if scale.get("ratio_reference") == "nominal_scanned" else "ImagerPixelSpacing"
    lo, hi = cfg.geometry.get("pixel_spacing_to_imager_ratio") or DEFAULT_IMAGER_RATIO_BAND
    rr = "–".join(f"{x:.3f}".replace(".", ",") for x in sorted(set(round(v, 3) for v in r))) if r else ""
    band = f"{lo:g}–{hi:g}".replace(".", ",")
    text = {
        "pixel_spacing_is_detector_spacing_without_magnification":
            "PixelSpacing дорівнює ImagerPixelSpacing — за стандартом це некалібрований крок на детекторі, а "
            "збільшення M ((0018,1114) чи профіль апарата) немає: мм приховано (клас C)",
        "pixel_spacing_ratio_outside_ceph_range":
            f"{ref_name} / PixelSpacing = {rr} — поза збільшенням ТРГ {band}: калібрування не до серединної "
            "площини, мм приховано (клас C)",
        "calibration_tags_absent":
            "Немає ні типу калібрування, ні ImagerPixelSpacing, ні NominalScannedPixelSpacing — за стандартом не "
            "визначити, чи PixelSpacing калібровано, а профіль апарата конвенції не документує: мм приховано (клас C)",
        "pixel_spacing_is_film_spacing_without_magnification":
            "PixelSpacing дорівнює NominalScannedPixelSpacing — це крок на оцифрованій плівці (мм плівки зі "
            "збільшенням), а збільшення M чи лінійки немає: мм приховано (клас C)",
        "pixel_spacing_is_film_spacing":
            f"PixelSpacing дорівнює NominalScannedPixelSpacing (крок на плівці): поділено на M = "
            f"{scale.get('magnification')} (клас B, мм — лише після перевірки)",
        "pixel_spacing_is_detector_spacing":
            f"PixelSpacing дорівнює ImagerPixelSpacing (крок на детекторі): поділено на M = {scale.get('magnification')} "
            "(клас B, мм — лише після перевірки)",
        "geometry_plane_source_not_given":
            "Калібрування GEOMETRY: площину названо, але не сказано, звідки (опис (0028,0A04) чи профіль апарата) — "
            "клас B, мм лише після перевірки",
    }.get(rule)
    out = [text] if text else []
    ru = scale.get("ruler")
    pct = lambda x_: f"{x_ * 100.0:.2f}".replace(".", ",") + " %"       # noqa: E731
    if ru is not None and not ru.get("used", True):            # Р18: the ticks failed their check
        ck = ru["check"]
        worst = max(abs(r) for r in ru["residuals_mm"])
        out.append(f"Лінійку не взято: залишки поділок не сумісні з точністю кліку (χ² = {ck['chi2']:.1f} більше за "
                   f"{ck['threshold']:.1f} — поріг рівня {ck['level']:g} для {ck['dof']} ступенів свободи; найбільший "
                   f"залишок {worst:.1f} мм)".replace(".", ",")
                   + ". Перевірте, чи не пропущено поділку, чи не поставлено поділку на сусідню міліметрову і чи "
                     "правильні значення; залишок кожної поділки показує анотатор. Масштаб — як без лінійки")
    elif ru is not None:                          # етап 2, крок 5: the ruler the clinician marked
        step_ = f"{ru['spacing_mm'][1]:.4f}".replace(".", ",")
        out.append(f"Масштаб з лінійки назіон-упора: поділок {ru['n_ticks']}, крок {step_} мм на піксель по стовпцях, "
                   f"σ {pct(ru['sigma_rel'])}; сама лінійка — клас {ru['class']}")
        if ru.get("class_reason") == "two_ticks":
            out.append("На лінійці лише дві поділки: пропущеної поділки з двох не видно — лінійка клас B, σ масштабу "
                       + pct(ru["sigma_rel_used"]) + " (не менше σ класу B); позначте всі великі поділки вздовж "
                       "лінійки, щонайменше три")
        elif ru.get("class_reason") == "sigma_above_class_b":
            out.append("σ масштабу з лінійки " + pct(ru["sigma_rel"]) + " більша за σ класу B " + pct(
                ru["sigma_class_b"]) + ": така лінійка не точніша за масштаб класу B — клас B; позначте більше "
                "поділок, зокрема крайні (точність дає довжина позначеного відрізка)")
        tg = ru.get("tags")
        if tg is not None and tg["agree"]:
            out.append("Крок з тегів знімка згоден з лінійкою в межах 2 % (А1)"
                       + (": два джерела — клас A" if ru.get("class") == "B" else ""))
        elif tg is None and any(f.startswith("scale_class_c:") for f in scale.get("flags", [])):
            out.append("Теги знімка масштабом не є (клас C): лінійку ні з чим звірити — масштаб з одного джерела")
        elif tg is not None:
            worst = max(abs(r) for r in tg["rel_difference"])
            out.append(f"Лінійка й теги знімка дають крок, що розходиться на {worst * 100.0:.1f} %".replace(".", ",")
                       + " (понад 2 %, А1): мм приховано (клас C) — перевірте поділки лінійки (значення й місця) і "
                         "теги")
        if scale.get("hidden_reason") == "film_ruler_not_class_a":
            out.append("Фото плівки: мм — лише з лінійкою класу A (З7, Р18): тут лінійку більше ніщо не перевіряє, а "
                       "вона клас B — мм приховано; позначте всі великі поділки вздовж лінійки, зокрема крайні")
    if "scale_dx_export_without_imager_pixel_spacing" in scale.get("flags", []):
        out.append("DX без ImagerPixelSpacing (у DX він обов'язковий) — експорт обрізаний; клас — за рештою тегів")
    if any(f.startswith("scale_metadata_conflict:") for f in scale.get("flags", [])):
        out.append("Метадані масштабу суперечать одне одному: є тип калібрування, а PixelSpacing дорівнює "
                   "ImagerPixelSpacing (за стандартом — некалібрований крок на детекторі); узято обережніше прочитання")
    return out


def _u1_usable(cfg, pts, uncertain, patient) -> str | None:
    """None when U1 (incisal edge → apex) can serve as an anatomical ruler, otherwise the reason (Ж4, З5):
    natural tooth, closed apex, from 11 years, never with a mixed dentition."""
    u1_status, age, dent = patient.get("u1_status"), patient.get("age_years"), patient.get("dentition")
    if u1_status not in (None, "natural"):
        return f"u1_{u1_status}"
    if dent == "mixed":
        return "mixed_dentition"
    min_age = float(cfg.geometry["u1_length_check"].get("min_age_years", 11))
    if age is not None and age < min_age:
        return "u1_root_not_formed_age"
    if "U1T" not in pts or "U1A" not in pts:
        return "u1_absent"
    if {"U1T", "U1A"} & uncertain:
        return "u1_uncertain"
    if float(P.dist(pts["U1T"], pts["U1A"])) < 1e-9:
        return "u1_degenerate"
    return None


def _sn_reference_mm(cfg, age):
    """З5: expected S–N in true mid-sagittal mm for the rough scale: adults 71 mm on film (Jarabak, ÷ M of the film);
    8–12 years 60–64 mm (Colombia, M 1.109), linearly by age; 12–18 — linearly between the two (my reading);
    under 8 years — none.  Unknown age → adult (assumed)."""
    ref = (cfg.uncertainty.get("rough_scale_for_intervals") or {}).get("sn_reference") or {}
    ad, ch = ref.get("adult") or {}, ref.get("child") or {}
    adult = float(ad["film_mm"]) / float(ad["magnification"])
    if age is None or age >= 18.0:
        return adult, ("adult" if age is not None else "adult_assumed")
    lo_a, hi_a = ch["age_years"]
    lo_mm, hi_mm = ch["device_mm"]
    m = float(ch["magnification"])
    if age < lo_a:
        return None, "under_reference_age"
    if age <= hi_a:
        return (lo_mm + (age - lo_a) / (hi_a - lo_a) * (hi_mm - lo_mm)) / m, "child"
    child12 = hi_mm / m
    return child12 + (age - hi_a) / (18.0 - hi_a) * (adult - child12), "adolescent_interpolated"


def _rough_scale(cfg, pts, uncertain, patient):
    """Ж5, З5: rough anatomical scale (working units per mm) — only to put σ (mm) into the Monte-Carlo.
    U1 and S–N are combined with weights 1/σ²; disagreement > 30 % → flag, S–N alone (when S and N are certain).
    Returns (k, info) or (None, None)."""
    rs = cfg.uncertainty.get("rough_scale_for_intervals") or {}
    est = {}
    # (review 31.10) a zero length — two points on one pixel — gives no estimate, not a scale of 0
    if rs.get("use_u1", True) and _u1_usable(cfg, pts, uncertain, patient) is None:
        ku = float(P.dist(pts["U1T"], pts["U1A"])) / float(cfg.geometry["u1_length_check"]["expected_mm"])
        if ku > 1e-9:
            est["U1"] = (ku, float(rs.get("u1_rel_sd", 0.11)))
    sn_ref, sn_src = _sn_reference_mm(cfg, patient.get("age_years"))
    if sn_ref and "S" in pts and "N" in pts and not ({"S", "N"} & uncertain):
        kn = float(P.dist(pts["S"], pts["N"])) / sn_ref
        if kn > 1e-9:
            est["S-N"] = (kn, float(rs.get("sn_rel_sd", 0.07)))
    if not est:
        return None, None
    info = {"sources": sorted(est), "sn_reference": sn_src if "S-N" in est else None, "flags": []}
    if len(est) == 2:
        ku, kn = est["U1"][0], est["S-N"][0]
        if abs(ku / kn - 1.0) > float(rs.get("disagreement_flag", 0.30)):
            info["flags"].append("rough_scale_sources_disagree")
            info["sources"] = ["S-N"]
            info["sigma_rel"] = est["S-N"][1]
            return kn, info
        w = {s_: 1.0 / (k_ * sd) ** 2 for s_, (k_, sd) in est.items()}
        info["sigma_rel"] = 1.0 / math.sqrt(sum(1.0 / sd ** 2 for _, sd in est.values()))      # І3
        return sum(w[s_] * est[s_][0] for s_ in est) / sum(w.values()), info
    info["sigma_rel"] = next(iter(est.values()))[1]
    return next(iter(est.values()))[0], info


_AT_RE = re.compile(r"^(20\d{2})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?(Z|[+-]\d{2}:\d{2})?$")


def _time_key(at) -> tuple:
    """Sort key of a time of the journal (formats 1.0 / 1.1; the schema's pattern): (0, milliseconds since the epoch in
    UTC) — a time without an offset taken as UTC, fractions of a millisecond dropped —, or (1, the text) for a time that
    is no real moment (a 30th of February, 24:00, a second 60, an offset past 23:59), after the real ones.  The page
    (``logWithoutTime``) parses the same way, so both put a journal in the same order."""
    s = str(at)
    m = _AT_RE.match(s)
    if m:
        y, mo, d, h, mi, sec, frac, tz = m.groups()
        off = 0
        if tz and tz != "Z":
            oh, om = int(tz[1:3]), int(tz[4:6])
            off = (1 if tz[0] == "+" else -1) * (oh * 60 + om) if oh <= 23 and om <= 59 else None
        try:
            t_ = datetime(int(y), int(mo), int(d), int(h), int(mi), int(sec or 0), tzinfo=timezone.utc)
        except ValueError:
            t_ = None
        if t_ is not None and off is not None:
            ms = int((frac or "0")[:3].ljust(3, "0"))
            return (0, int(t_.timestamp()) * 1000 + ms - off * 60000)
    return (1, s)


def log_without_time(log: list) -> list:
    """Р17 (13.11): the journal of the review without the time of the actions — no dates in the de-identified folder
    (CLAUDE.md, rule 4).  Entries with a time (formats 1.0 and 1.1, ``at``) come first, numbered in the order of their
    times (equal times — in the order of the file), the time dropped; then the entries with a number (``seq``, format
    1.2) in the order of their numbers; all numbered 1, 2 … anew.  A journal without times is returned as it is.  The
    annotator does the same when it saves a file."""
    if not any(isinstance(e, dict) and e.get("at") is not None for e in log):
        return [dict(e) for e in log]
    timed = sorted(((i, e) for i, e in enumerate(log) if e.get("at") is not None),
                   key=lambda ie: (_time_key(ie[1]["at"]), ie[0]))
    numbered = sorted(((i, e) for i, e in enumerate(log) if e.get("at") is None),
                      key=lambda ie: (ie[1].get("seq") is None, ie[1].get("seq") or 0, ie[0]))
    out = []
    for k, (_, e) in enumerate(timed + numbered, start=1):
        e2 = {key: v for key, v in e.items() if key not in ("at", "seq")}
        out.append({"seq": k, **e2})
    return out


def _cov_px_to_mm(cov_px, frame: PixelFrame) -> np.ndarray:
    sx, sy = frame._sx_sy()
    j = np.diag([-sx if frame.mirrored else sx, -sy])
    return j @ np.asarray(cov_px, float) @ j.T


def _xy(v) -> list:
    return [float(v[0]), float(v[1])]


def measure_case(doc: dict, cfg: Config, *, report: str = "mvp", norm_set: str | None = None,
                 sigma_mm: float | None = None, samples: int | None = None, _shadow: bool = False,
                 device_g: dict | None = None) -> dict:
    """``_shadow`` — the run of the prior's journal (О2 а) on the same case without its Л6 mark: no journal of its own.
    ``device_g`` (Л5) — the device file of ``dentalceph device-g --write`` (device_prior.load): the posterior of g from
    the device's other images is the prior of g of this image (device_prior.prior_for_case; a conflict — the uniform
    prior again, flagged)."""
    validate_input(doc)
    doc_in = doc
    doc = copy.deepcopy(doc)
    norm_set = norm_set or cfg.default_norm_set
    if norm_set not in cfg.norm_sets:
        raise InputError(f"немає набору норм «{norm_set}»")
    g, u = cfg.geometry, cfg.uncertainty
    frame, scale = frame_from_input(doc, cfg)
    flags: list[str] = list(scale["flags"])
    messages: list[str] = []
    for f_ in ("pixel_aspect_corrected_by_device_profile", "pixel_aspect_correction_not_applied_not_digital",
               "pixel_aspect_correction_not_applied_scale_on_image", "pixel_aspect_correction_not_applied_no_tag_aspect",
               "pixel_aspect_correction_without_profile"):
        if f_ in flags:
            messages.append(EAR_ROD_MESSAGES[f_])
    patient = doc.get("patient") or {}
    sex, age = patient.get("sex"), patient.get("age_years")
    dentition = patient.get("dentition")
    img = doc["image"]
    acquisition = img.get("acquisition")
    no_z_reason = None                                  # Ж5, З7: no z for any measure
    aspect_range = u.get("aspect_ratio_unknown_range") if scale.get("pixel_aspect_assumed") else None
    aspect_unknown_used = aspect_range is not None      # P2-04: the configured range (not the film photo's) in the MC
    aspect_sd = scale.get("pixel_aspect_sd_rel")       # етап 2, крок 4: відношення кроків з кульок олив — N(1, σ)
    er_chk = scale.get("ear_rod_aspect_check")
    aspect_between = None
    er_conf = (cfg.geometry.get("ear_rods") or {}) if cfg is not None else {}
    if (er_chk is not None and "ear_rod_aspect_disagrees" in flags
            and er_conf.get("aspect_disagreement_interval", "between") == "between"):
        # Р14 (а) з чесним інтервалом: діє відоме (А1), а в Монте-Карло відношення — між ним і кульками з їхньою σ
        aspect_between = (math.log(float(er_chk["ellipse"]) / float(er_chk["known"])), float(er_chk["ellipse_sd_rel"]))
    # етап 2, крок 5 (огляд, 9): the ruler fixes the step along itself, so an uncertain aspect of the pixel grid spreads
    # the step across it, not along it — the ruler's direction in the working frame (only its squares matter)
    aspect_axis = None
    ru_ = scale.get("ruler")
    if ru_ is not None and ru_.get("used") and ru_.get("direction_px") is not None:
        v_ = np.array([float(ru_["direction_px"][0]) * frame.spacing_x_mm, float(ru_["direction_px"][1]) * frame.spacing_y_mm])
        aspect_axis = [float(x) for x in v_ / float(np.linalg.norm(v_))]
    if img.get("metadata_conflict"):
        no_z_reason = "metadata_conflict"
        flags.append("metadata_conflict")
        messages.append("Метадані геометрії знімка суперечать одне одному: z не показано")
    if acquisition == "film_photo":                     # З7: always preliminary
        flags += ["film_photo", "preliminary"]
        e = img.get("aspect_error_rel")
        e_ball = e is None and aspect_sd is not None
        if e_ball:          # З7: відношення сторін — з кульок олив; похибка — половина їхнього 95 % інтервалу
            e = ER.Z975 * float(aspect_sd)
        e_max = float((u.get("film_photo") or {}).get("max_aspect_error_rel", 0.04))
        if not img.get("perspective_corrected"):
            no_z_reason = "film_photo_uncorrected"
            flags.append("film_photo_uncorrected")
            messages.append("Фото плівки без корекції перспективи: спотворені навіть кути — результат попередній, "
                            "z не показано")
        elif e is None or e > e_max:
            no_z_reason = "film_photo_aspect_uncertain"
            flags.append("film_photo_aspect_uncertain")
            messages.append("Фото плівки: похибка відношення сторін після корекції "
                            + ("невідома" if e is None else f"{e:.0%}") + f" (> {e_max:.0%}) — результат попередній, z не показано")
        elif e_ball:
            messages.append(f"Фото плівки з корекцією перспективи: результат попередній; відношення сторін — з кульок "
                            f"олив, z — з його невизначеністю (±{e:.1%})")
        else:
            aspect_range, aspect_sd = [1.0 - float(e), 1.0 + float(e)], None
            aspect_unknown_used = False
            messages.append(f"Фото плівки з корекцією перспективи: результат попередній; z — з невизначеністю "
                            f"відношення сторін ±{e:.0%}")
        if img.get("correction_sigma_px") is None and img.get("perspective_corrected"):
            flags.append("film_correction_sigma_not_given")
    if scale.get("pixel_aspect_assumed"):
        messages.append("Відношення кроків пікселя невідоме: прийнято 1 : 1, кути й співвідношення — з позначкою; "
                        "в інтервалах Монте-Карло враховано відношення "
                        + "–".join(f"{x:g}" for x in u.get("aspect_ratio_unknown_range") or []))
    if "imager_spacing_without_magnification" in flags:
        messages.append("ImagerPixelSpacing без збільшення M масштабом не є: масштаб — з лінійки, відношення кроків — з "
                        "кроку пікселя" if (scale.get("ruler") or {}).get("used") else
                        "ImagerPixelSpacing без збільшення M: масштабу немає (мм приховано), відношення кроків — "
                        "з кроку пікселя")
    messages += _scale_class_messages(scale, cfg)
    fop_variant = doc.get("fop_variant", "PM1")
    fop_teeth = doc.get("fop_teeth")
    if dentition == "mixed":
        flags.append("mixed_dentition")
        messages.append("Змінний прикус: зубні показники показано без інтерпретації")
    elif dentition is None:
        flags.append("dentition_not_stated")
    if fop_variant != "PM1":
        flags.append(f"fop_variant_{fop_variant}")

    # ------------------------------------------------------------------ landmarks (module frame)
    lm_in = doc["landmarks"]
    computed_given = sorted(set(lm_in) & set(cfg.computed))
    if computed_given:
        raise InputError("обчислювані точки не задаються у файлі точок (їх будує модуль): " + ", ".join(computed_given))
    unknown = sorted(set(lm_in) - set(cfg.landmarks))
    if unknown:
        raise InputError("невідомі коди точок: " + ", ".join(unknown))
    bad_log = sorted({e["landmark"] for e in (doc.get("review") or {}).get("log") or []
                      if e.get("landmark") is not None and e["landmark"] not in cfg.landmarks})
    if bad_log:
        raise InputError("журнал перевірки: невідомі коди точок: " + ", ".join(bad_log))
    own_h = doc.get("half_width_mm") or {}
    bad_h = sorted(c for c in own_h if not (cfg.landmarks.get(c) or {}).get("bilateral"))
    if bad_h:
        raise InputError("half_width_mm: лише двобічні точки — " + ", ".join(bad_h))
    pts, pairs, uncertain, supplied_cov, px_used, tangents = {}, {}, set(), {}, {}, {}
    coincident = set()
    for code in cfg.landmarks:
        d = lm_in.get(code)
        if d is None:
            continue
        px = d.get("px")
        if d.get("contours") is not None and (d.get("pair_px") is not None or not cfg.landmarks[code].get("bilateral")):
            raise InputError(f"{code}: contours — лише для двобічної точки без pair_px")
        if d.get("contours") == "coincident":          # И4: the two contours coincide — a pair with d = 0
            if px is None:
                raise InputError(f"{code}: contours = coincident — потрібна px (одна точка на спільному контурі)")
            q = frame.to_model(np.asarray(px, float))
            pairs[code] = [q, q.copy()]
            coincident.add(code)
        if d.get("pair_px") is not None:
            pairs[code] = [frame.to_model(np.asarray(q, float)) for q in d["pair_px"]]
            if px is None:                       # bilateral point given only as its two contours
                px = list((np.asarray(d["pair_px"][0], float) + np.asarray(d["pair_px"][1], float)) / 2.0)
                flags.append(f"px_from_pair:{code}")
        if px is None:
            continue
        px_used[code] = [float(px[0]), float(px[1])]
        pts[code] = frame.to_model(np.asarray(px, float))
        if d.get("contour_tangent_px") is not None:      # direction of a contour through the point (Ar, Ж3)
            tangents[code] = frame.to_model(np.asarray(px, float) + np.asarray(d["contour_tangent_px"], float)) \
                - pts[code]
        if d.get("status", "ok") == "uncertain":
            uncertain.add(code)
        if d.get("cov_px") is not None:
            supplied_cov[code] = _cov_px_to_mm(d["cov_px"], frame)
    absent = [c for c in cfg.landmarks if c not in pts]
    # К4: «Ar і RP — різні контури» — on the single contour of RP: false says it is the other side's contour, not the
    # visible contour of Ar (default true: the visible posterior border is one line from the condyle to the angle)
    ar_rp = (g.get("ar_shift") or {}).get("ramus") or ["Ar", "RP"]
    bad_same = sorted(c for c, d in lm_in.items() if d.get("same_contour_as_ar") is not None and c != ar_rp[1])
    if bad_same:
        raise InputError("same_contour_as_ar — лише для " + ar_rp[1] + ": " + ", ".join(bad_same))
    rp_other_side = (lm_in.get(ar_rp[1]) or {}).get("same_contour_as_ar") is False
    if rp_other_side and not all(c in pts and c not in pairs and c not in uncertain for c in ar_rp):
        flags.append("same_contour_as_ar_not_applicable")      # it speaks of two single contours only
        rp_other_side = False
    # Л6: «the contour of Ar runs into the posterior / anterior contour of RP (or Go)» — on the single contour of Ar,
    # pointing at a point with two contours: the side of Ar is then that contour's (the reviewer — or a detector that
    # traces the contour — resolves what the limit of Ba only weighs)
    allowed_into = list((g.get("ar_shift") or {}).get("continuation_points") or ["RP", "Go"])
    bad_into = sorted(c for c, d in lm_in.items() if d.get("contour_continues_into") is not None and c != ar_rp[0])
    if bad_into:
        raise InputError("contour_continues_into — лише для " + ar_rp[0] + ": " + ", ".join(bad_into))
    ar_side_mark = (lm_in.get(ar_rp[0]) or {}).get("contour_continues_into")
    if ar_side_mark is not None:
        if ar_side_mark.get("point") not in allowed_into:
            raise InputError(f"contour_continues_into.point — одна з {', '.join(allowed_into)}")
        pc_ = ar_side_mark["point"]
        if not (ar_rp[0] in pts and ar_rp[0] not in pairs and ar_rp[0] not in uncertain
                and pc_ in pairs and pc_ not in coincident and pc_ not in uncertain):
            flags.append("contour_continues_into_not_applicable")   # one contour of Ar into a point with two
            # огляд Л (m8): say why, not only the flag
            why_na = (f"{ar_rp[0]} не з одним контуром" if not (ar_rp[0] in pts and ar_rp[0] not in pairs) else
                      f"{ar_rp[0]} невпевнений" if ar_rp[0] in uncertain else
                      f"у {pc_} немає двох контурів" if pc_ not in pairs or pc_ in coincident else
                      f"{pc_} невпевнений")
            messages.append(f"Позначку «контур {ar_rp[0]} переходить у контур {pc_}» не враховано ({why_na}): вона "
                            f"стосується лише {ar_rp[0]} з одним контуром і {pc_} з двома (Л6)")
            ar_side_mark = None
    # И4: a single contour of a bilateral point should say «coincide» or «the other is not visible»; unsaid → single
    contours_unstated = sorted(c for c in pts if cfg.landmarks[c].get("bilateral") and c not in pairs
                               and c not in uncertain and lm_in[c].get("contours") is None)

    # ------------------------------------------------------------------ scale checks (A1, Ж4)
    u1_check_used = False
    if acquisition == "cbct_synthetic":
        lost = [c for c in ("S", "N", "Po", "Or") if c not in pts]
        if lost:
            flags.append("partial_analysis")
            messages.append("ТРГ з КПКТ: поле зору не охоплює " + ", ".join(lost) + " — частковий аналіз")
    if frame.absolute and scale["status"] == "absolute":            # classes A and B (З6)
        lo, hi = g["sn_length_plausible_mm"]
        if "S" in pts and "N" in pts and not ({"S", "N"} & uncertain):
            sn = float(P.dist(pts["S"], pts["N"]))
            scale["sn_length_mm"] = sn
            ok = lo <= sn <= hi
            scale["checks"]["sn"] = {"status": "ok" if ok else "failed", "length_mm": sn, "range_mm": [lo, hi]}
            if not ok:
                scale["status"], scale["hidden_reason"] = "rejected", "sn_length_out_of_range"
                messages.append(f"S–N = {sn:.1f} мм поза {lo:g}–{hi:g} мм: масштаб відкинуто, мм приховано")
        else:
            flags.append("sn_check_not_possible")
            why = "S або N невпевнена" if {"S", "N"} & uncertain and "S" in pts and "N" in pts else "немає S або N"
            scale["checks"]["sn"] = {"status": "not_possible", "reason": why}
            head = f"Перевірити масштаб за довжиною S–N неможливо ({why})"
            c1 = g["u1_length_check"]
            why_u1 = _u1_usable(cfg, pts, uncertain, patient)
            if why_u1 is not None:
                scale["checks"]["u1"] = {"status": "not_possible", "reason": why_u1}
                if scale["source_class"] == "A":
                    flags.append("scale_check_not_possible")
                    messages.append(head + f", за U1 теж ({why_u1}): мм показано — клас A, незалежне фізичне "
                                    "калібрування")
                else:
                    scale["status"], scale["hidden_reason"] = "hidden", "no_scale_check"
                    what_ = ("масштаб з лінійки класу B (дві поділки чи σ понад σ класу B)"
                             if (scale.get("ruler") or {}).get("used") else "масштаб з одного джерела метаданих (клас B)")
                    messages.append(head + f"; {what_} нема чим перевірити ({why_u1}): мм приховано")
            else:
                u1_check_used = True
                length = float(P.dist(pts["U1T"], pts["U1A"]))
                k = length / float(c1["expected_mm"])
                blo, bhi = c1["ratio_band"]
                ok = blo <= k <= bhi
                scale["checks"]["u1"] = {"status": "ok" if ok else "failed", "length_mm": length, "ratio": k,
                                         "expected_mm": c1["expected_mm"], "ratio_band": [blo, bhi]}
                if ok:
                    flags.append("scale_checked_by_u1")
                    messages.append(head + f"; масштаб (клас {scale['source_class']}) перевірено за U1: {length:.1f} мм "
                                    f"(k = {k:.2f}, смуга {blo:g}–{bhi:g})")
                else:
                    scale["status"], scale["hidden_reason"] = "rejected", "u1_length_out_of_range"
                    messages.append(head + f"; довжина U1 = {length:.1f} мм (k = {k:.2f}) поза {blo:g}–{bhi:g}: "
                                    "масштаб відкинуто, мм приховано")
                if patient.get("u1_status") is None:
                    flags.append("u1_status_not_stated")
    if scale["status"] == "absolute" and frame.absolute:       # З6: σ of the scale in the Monte-Carlo
        sig_in = (doc.get("scale") or {}).get("sigma_rel")
        ru_s = scale.get("ruler")
        if ru_s is not None and ru_s.get("used"):
            # етап 2, крок 5; Р18: the ruler's own σ — from the fit of its ticks (З6), never 0: t-widened, not below the
            # click's; a ruler of class B (two ticks, or σ above class B) — not below σ of class B
            scale["sigma_rel"] = float(ru_s["sigma_rel_used"])
            fit_t = ru_s.get("sigma_rel_fit_t")
            scale["sigma_rel_source"] = (
                "ruler_class_b" if ru_s["sigma_rel_used"] > ru_s["sigma_rel"] else       # σ_B: not below class B
                "ruler_click" if fit_t is None or ru_s["sigma_rel_click"] >= fit_t else  # the click's floor
                "ruler_fit")                                                              # the residuals, t-widened
        elif sig_in is not None:
            scale["sigma_rel"], scale["sigma_rel_source"] = float(sig_in), "input"
        elif scale["source_class"] == "B":
            scale["sigma_rel"], scale["sigma_rel_source"] = float((u.get("scale_sigma_rel") or {}).get("B") or 0.0), "config"
        else:
            scale["sigma_rel"], scale["sigma_rel_source"] = 0.0, "not_given"      # flag — only if the MC runs
    mm_ok = frame.absolute and scale["status"] == "absolute"
    units = "mm" if mm_ok else "relative"
    if not mm_ok:
        flags.append("mm_hidden" if frame.absolute else "scale_none")

    def coords(v) -> dict:
        """mm when the scale is trusted, otherwise relative units under their own key."""
        ok = v is not None and bool(np.all(np.isfinite(v)))
        if mm_ok:
            return {"mm": _xy(v) if ok else None}
        return {"mm": None, "xy_relative": _xy(v) if ok else None}

    lm_out = {}
    tol = float(g.get("pair_midpoint_tolerance_mm", 0.5))
    for code in cfg.landmarks:
        if code not in pts:
            continue
        d = lm_in[code]
        entry = {"px": px_used[code], **coords(pts[code]), "source": d.get("source", "unknown"),
                 "status": d.get("status", "ok"), "confidence": d.get("confidence"),
                 "confirmed_by_clinician": bool(d.get("confirmed", False)),
                 "definition_verify": bool(cfg.landmarks[code].get("verify", False))}
        if cfg.landmarks[code].get("bilateral"):             # И4: what the annotator said about the contours
            entry["contours"] = "two" if d.get("pair_px") is not None else d.get("contours")
        if code in pairs:
            a, b = pairs[code]
            entry["pair"] = [coords(a), coords(b)]
            gap = float(np.linalg.norm((a + b) / 2.0 - pts[code]))
            if mm_ok and gap > tol:
                messages.append(f"{code}: робоча точка не посередині двох контурів ({gap:.1f} мм)")
                flags.append(f"pair_midpoint_mismatch:{code}")
        lm_out[code] = entry

    # аудит 17.11, P2-05: different points at one spot — a copy or a slip of the file or of the detector (the audit's
    # A = B was taken silently).  On the image they can coincide too (U1T and L1T in an edge-to-edge bite), so it is a
    # warning: the measures are what the points give.  Exactly the same coordinates, as written in the file.
    at_ = {}
    for code in cfg.landmarks:
        px_ = (lm_in.get(code) or {}).get("px")
        if px_ is not None:
            at_.setdefault((float(px_[0]), float(px_[1])), []).append(code)
    for (x_, y_), codes_ in at_.items():
        if len(codes_) > 1:
            flags.append("landmarks_same_position:" + ",".join(codes_))
            messages.append(f"Точки {', '.join(codes_[:-1])} і {codes_[-1]} мають однакові координати ({x_:g}; {y_:g} "
                            "пікселів): так буває, лише коли й на знімку вони в одному місці (як U1T і L1T при прямому "
                            "прикусі); інакше одну з них поставлено хибно — перевірте розмітку. Виміри пораховано з "
                            "точками як є (аудит 17.11, P2-05)")
    confirmed_set = {c for c, e in lm_out.items() if e["confirmed_by_clinician"] and e["status"] != "uncertain"}

    # ------------------------------------------------------------------ computed points & checks
    allpts = build_computed(pts, cfg.computed)
    computed_out = {}
    for code in cfg.computed:
        if code in allpts:
            v = allpts[code]
            ok = bool(np.all(np.isfinite(v)))
            computed_out[code] = {**coords(v), "px": _xy(frame.to_pixels(v)) if ok else None,
                                  "status": "ok" if ok else "degenerate",
                                  "definition_verify": bool(cfg.computed[code].get("verify", False))}
    checks = {}
    lo_g, hi_g = (g.get("gnathion_check") or {}).get("chord_fraction", [0.25, 0.75])
    if all(c in pts for c in ("Pog", "Me", "Gn")):
        chk = gnathion_check(pts["Pog"], pts["Me"], pts["Gn"], lo_g, hi_g)
        if not mm_ok:
            chk["side_mm"] = None
        chk["uncertain_points"] = sorted({"Pog", "Me", "Gn"} & uncertain)
        checks["gnathion"] = chk                 # said below, once the side of the profile is known to hold
    if all(c in pts for c in ("Ar", "RP", "Me", "MT", "Go")):
        chk = gonion_check(pts["Ar"], pts["RP"], pts["Me"], pts["MT"], pts["Go"])
        if not mm_ok:
            chk["tGo"], chk["inside_mm"] = None, None
        chk["uncertain_points"] = sorted({"Ar", "RP", "Me", "MT", "Go"} & uncertain)
        checks["gonion"] = chk
    bad_dirs, fwd_checked, fwd_reversed, dir_msgs = [], [], [], []
    side_in_file = profile_side(doc)
    for want, lines in (g.get("expected_directions") or {}).items():
        for a, b in lines:
            if a in allpts and b in allpts:
                uu = P.unit(allpts[b] - allpts[a])
                if not np.all(np.isfinite(uu)):
                    continue
                if want == "forward":
                    fwd_checked.append(f"{a}→{b}")
                if (want == "forward" and uu[0] <= 0) or (want == "down" and uu[1] >= 0):
                    bad_dirs.append(f"{a}→{b}")
                    if want == "forward":
                        fwd_reversed.append(f"{a}→{b}")
                    dir_msgs.append((want, f"Лінія {a} → {b} спрямована не {'вперед' if want == 'forward' else 'вниз'}: "
                                           f"перевірте точки {a} і {b} (можливо, переплутані)"
                                           + (f" і бік профілю (у файлі — {side_in_file})" if want == "forward"
                                              else "")))
    # Аудит 17.11, P1-02: the lines that always run forward are reversed in the majority — the profile faces the other
    # way than the file says (or the points are scrambled): with x reversed every signed measure changes its sign and
    # the frame for the 3D planner is flipped, so nothing is shown at all
    profile_contradicted = (len(fwd_reversed) >= PROFILE_CHECK_MIN_REVERSED
                            and 2 * len(fwd_reversed) > len(fwd_checked))
    checks["line_directions"] = {"unexpected": bad_dirs, "forward_checked": fwd_checked,
                                 "forward_reversed": fwd_reversed,
                                 "profile_side": "contradicted" if profile_contradicted else
                                                 "consistent" if fwd_checked and not fwd_reversed else
                                                 "not_checked" if not fwd_checked else "not_decided"}
    if bad_dirs:
        flags.append("line_direction_unexpected")
    if profile_contradicted:
        # the first message of the result; the reversed lines are named in it, not one by one
        flags.append("profile_side_contradicted")
        messages.insert(0, f"Точки суперечать вказаному боку профілю (image.profile: {side_in_file}): "
                           f"{len(fwd_reversed)} з {len(fwd_checked)} перевірених напрямків «уперед» перевернуто ("
                           + ", ".join(fwd_reversed) + ") — схоже, профіль дивиться в інший бік, ніж вказано у "
                           "файлі (або точки переплутано). Усі виміри й систему координат для 3D-планувальника "
                           "приховано, а ротацію й подвоєння пораховано в цій перевернутій системі — їх не брати: "
                           "перевірте бік профілю в анотаторі (вкладка «Знімок») і точки")
    messages += [m_ for want_, m_ in dir_msgs if not (profile_contradicted and want_ == "forward")]
    gn_ = checks.get("gnathion")
    if gn_ is not None and not gn_["ok"]:
        if profile_contradicted:
            # огляд P1-02: «on the convex side» is read in the frame the stated side gives — flipped here, so a right
            # Gn fails it; the check is not reported
            gn_.update(ok=None, reason="profile_side_contradicted")
        else:
            messages.append(f"Gn поза перевіркою (проєкція на хорду Pog–Me поза {lo_g:.0%}–{hi_g:.0%} "
                            "або не на опуклому боці)")
            flags.append("gnathion_check_failed")

    # ------------------------------------------------------------------ point estimates
    ids = cfg.report_measurements(report)
    values = evaluate(cfg, allpts, ids)
    wanted = [m for m in cfg.measurements if m in values]          # report ids + their dependencies, in order

    resolved, fallback_used = {}, {}
    for mid in wanted:
        m, v = cfg.measurements[mid], values[mid]
        if m.deps:
            resolved[mid] = set().union(*(resolved[d] for d in m.deps))
            fallback_used[mid] = any(fallback_used[d] for d in m.deps)
        else:
            direct = cfg.measurement_points(mid, with_fallback=False) - set(v.substitutions)
            resolved[mid] = cfg.computed_closure(direct | set(v.substitutions.values()))
            fallback_used[mid] = bool(v.substitutions)

    # ------------------------------------------------------------------ working units for σ (Ж5)
    if mm_ok:
        unit_per_mm, rough = 1.0, None
    else:
        k, kinfo = _rough_scale(cfg, pts, uncertain, patient)
        unit_per_mm = k
        rough = None if k is None else {"sources": kinfo["sources"], "sn_reference": kinfo["sn_reference"],
                                         "units_per_mm": k, "sigma_rel": kinfo["sigma_rel"], "flags": kinfo["flags"],
                                         "note_uk": "груба анатомічна оцінка — для інтервалів і ротації (І3: у градусах "
                                                    "±σ; у кожній вибірці Монте-Карло — свій масштаб)"}
    covs, cov_src, no_sigma, from_point = {}, set(), set(), set()
    for code in pts:
        c, src = U.base_covariance(cfg, code, sigma_mm, supplied_cov)
        if src == "landmark":
            from_point.add(code)
        if c is not None and src != "landmark":            # σ in mm → working units
            c = None if unit_per_mm is None else c * unit_per_mm ** 2
        if c is None:
            no_sigma.add(code)
            continue
        cov_src.add(src)
        covs[code] = c
    if img.get("correction_sigma_px") is not None and acquisition == "film_photo":   # З7: error of the correction
        sx, sy = frame._sx_sy()
        extra = np.diag([(float(img["correction_sigma_px"]) * sx) ** 2, (float(img["correction_sigma_px"]) * sy) ** 2])
        covs = {c_: v_ + extra for c_, v_ in covs.items()}

    # ------------------------------------------------------------------ bilateral structures (B6, Ж1–Ж3, З1–З8)
    seed = int(hashlib.sha256((_seed_json(doc) + cfg.hash).encode()).hexdigest()[:12], 16)
    g_prior, g_prior_info = None, None
    if device_g is not None:                     # Л5: the device's posterior of g from its other images
        from .device_prior import prior_for_case

        g_prior, g_prior_info, g_flags = prior_for_case(device_g, doc)
        flags += g_flags
        if g_prior is None and g_prior_info.get("reason") in ("other_device", "other_d", "empty"):
            messages.append({
                "other_device": "Файл апарата для апріорного g — від іншого апарата (ключ апарата інший чи його "
                                "немає): апріорне g не використано, g — рівномірно 0…1",
                "other_d": "Файл апарата для апріорного g зведено при іншому D (або D відоме лише в одного з двох): "
                           "апріорне g не використано; зведіть device-g з тим самим D (--source-distance-mm)",
                "empty": "У файлі апарата, крім самого знімка, правдоподібності g немає: апріорне g не використано",
            }[g_prior_info["reason"]])
    proj = B.projection(cfg, doc, pts, uncertain, frame, unit_per_mm,
                        rough_rel_sd=float(rough["sigma_rel"]) if rough else 0.0, g_prior=g_prior)
    hw = {c: B.half_width(cfg, c, sex, fop_variant, fop_teeth, own_h, pts, proj.alpha_deg) for c in pts
          if cfg.landmarks[c].get("bilateral")}
    bil = B.analyse(cfg, proj, pts, pairs, uncertain, mm_ok, unit_per_mm, covs, hw, tangents, coords,
                    coincident=coincident,
                    supplied_cov=from_point, seed=seed, rp_other_side=rp_other_side, ar_side_mark=ar_side_mark)
    if g_prior is not None and (bil["rotation"].get("g_prior") or {}).get("conflict"):
        # Л5: the image's own g and the device's have no 95 % region in common — another device or set-up: this
        # image is measured with the uniform prior, flagged
        first = bil["rotation"]["g_prior"]
        proj = B.projection(cfg, doc, pts, uncertain, frame, unit_per_mm,
                            rough_rel_sd=float(rough["sigma_rel"]) if rough else 0.0)
        bil = B.analyse(cfg, proj, pts, pairs, uncertain, mm_ok, unit_per_mm, covs, hw, tangents, coords,
                        coincident=coincident,
                        supplied_cov=from_point, seed=seed, rp_other_side=rp_other_side, ar_side_mark=ar_side_mark)
        bil["rotation"]["g_prior"] = {**first, "used": False, "reason": "conflict"}
        flags.append("device_g_prior_conflict")
        messages.append("g цього знімка не узгоджується з g апарата (95 % області власної правдоподібності й апарата "
                        "не перетинаються): апріорне апарата не використано, g — рівномірно 0…1. Перевірте, чи це "
                        "той самий апарат і та сама його конфігурація")
    elif g_prior is None and g_prior_info is not None and g_prior_info.get("reason") != "g_known":
        bil["rotation"]["g_prior"] = g_prior_info
    doubling, rotation = bil["doubling"], bil["rotation"]
    # етап 2, крок 5 (Л6): both positions of a single-contour Ar's midpoint in the image's pixels — for the annotator's
    # «середина — розрахунок» marker (a calculation, not a landmark: it is never written to the landmarks file)
    for c_, ent_ in doubling.items():
        for side_ in (((ent_ or {}).get("sides") or {}).values() if isinstance(ent_, dict) else ()):
            w_ = side_.pop("_midpoint_shift_w", None)
            if w_ is not None and c_ in pts and not profile_contradicted:      # P1-02: no marker from a flipped frame
                v_ = pts[c_] + np.asarray(w_, float)
                side_["midpoint_px"] = _xy(frame.to_pixels(v_)) if bool(np.all(np.isfinite(v_))) else None
    undetermined = bil["undetermined"]
    flags += bil["flags"]
    messages += bil["messages"]
    if bil["det_shift"]:
        # К1: one side of Ar is impossible at the point estimates — the deterministic output takes the midpoint of
        # the possible side (Ar, and RP of the same visible contour); the landmarks stay as the annotator put them,
        # the Monte-Carlo starts from them too (its draws shift them by the mixture)
        pts_det = {c_: (pts[c_] + bil["det_shift"][c_] if c_ in bil["det_shift"] else pts[c_]) for c_ in pts}
        allpts = build_computed(pts_det, cfg.computed)
        values = evaluate(cfg, allpts, ids)
        for code in cfg.computed:
            if code in allpts:
                v = allpts[code]
                ok = bool(np.all(np.isfinite(v)))
                computed_out[code] = {**coords(v), "px": _xy(frame.to_pixels(v)) if ok else None,
                                      "status": "ok" if ok else "degenerate",
                                      "definition_verify": bool(cfg.computed[code].get("verify", False))}
        for c_, sh_ in bil["det_shift"].items():
            if isinstance(doubling.get(c_), dict):
                doubling[c_]["midpoint_estimate"] = {**coords(pts_det[c_]), "px": _xy(frame.to_pixels(pts_det[c_]))}
    values_alt = None
    if bil.get("det_shift_alt"):
        # М1: the rule of the deterministic side (К1) and the model (Л2) disagree — the values of the other side, for the
        # flag and the message (the reported values follow the rule)
        pts_alt = {c_: (pts[c_] + bil["det_shift_alt"][c_] if c_ in bil["det_shift_alt"] else pts[c_]) for c_ in pts}
        values_alt = evaluate(cfg, build_computed(pts_alt, cfg.computed), ids)
    rot_no_z = bool((rotation.get("projection_error_deg") or {}).get("no_z"))
    rough_rot = rotation.get("status") == "ok" and rotation.get("scale") == "rough"      # І3: the rotation used it
    # ------------------------------------------------------------------ Monte-Carlo
    n_samples = int(samples or u.get("samples", 1000))
    min_samples = int(u.get("min_samples", 500))
    min_valid = min_samples              # Л4: on the effective number of weighted draws (500 — the MC precision)
    for code, cov in bil["pair_cov"].items():          # З1: σ of the midpoint of two contours
        if code in covs:
            covs[code] = cov
    fop_jitter = float(u.get("fop_pm2_angle_sigma_deg") or 0.0) if fop_variant != "PM1" else 0.0
    mixture = bil["mixture"]
    scale_sigma = float(scale.get("sigma_rel") or 0.0) if mm_ok else 0.0
    pe_spec = bil["projection_error"]
    unc_info = {"method": "monte_carlo", "samples": n_samples, "seed": seed, "estimated": False,
                "units": units, "rough_scale": rough,
                "sigma_sources": sorted(cov_src), "fop_pm2_angle_sigma_deg": fop_jitter or None,
                "aspect_ratio_range": list(aspect_range) if aspect_range else None,
                "aspect_ratio_sd_rel": float(aspect_sd) if aspect_sd else None,
                "aspect_ratio_between": None if aspect_between is None else {
                    "known": float(er_chk["known"]), "ear_rods": float(er_chk["ellipse"]),
                    "ear_rods_sd_rel": aspect_between[1]},
                "aspect_ratio_fixed_along": (aspect_axis if (aspect_range or aspect_sd or aspect_between is not None)
                                             else None),
                "scale_sigma_rel": scale_sigma or None,
                "pair_midpoint_sigma": u.get("pair_midpoint_sigma", "contour_over_sqrt2"),
                "single_contour_mixture": None, "projection_error": None,
                "correlations": "independent_landmarks", "landmarks_without_sigma": sorted(no_sigma)}
    run_reason = None
    if profile_contradicted:                # P1-02: nothing is shown — no intervals to estimate in a flipped frame
        run_reason = "profile_side_contradicted"
    elif not mm_ok and unit_per_mm is None:
        run_reason = "no_absolute_scale"
    elif not covs:
        run_reason = "sigma_not_set"
    elif n_samples < min_samples:
        run_reason = "too_few_samples"
    mc = None
    mc_info = {}
    if run_reason is None:
        mc = U.run(cfg, {c: pts[c] for c in pts}, covs, n_samples, seed, ids, fop_jitter, mixture=mixture,
                   aspect_range=aspect_range, aspect_sd_rel=aspect_sd, aspect_between=aspect_between, aspect_axis=aspect_axis, omega=bil["omega"], projection_error=pe_spec, scale_sigma_rel=scale_sigma,
                   proj=proj, sigma_in_pixels=from_point, info=mc_info)
    if mc is not None and mixture is not None and any(lim_["ess"] < min_valid
                                                      for lim_ in (mc_info.get("limited") or {}).values()):
        # review of К, Л4: the effective number of the weighted draws stays below min_samples — Ar «not determined»,
        # and the run is repeated without it, so that SNA, overjet and the rest keep their intervals
        for c_, lim_ in mc_info["limited"].items():
            if lim_["ess"] < min_valid:
                undetermined[c_] = "too_few_possible_draws"
                flags.append(f"ar_not_determined:too_few_possible_draws")
                messages.append(f"{c_} з одним контуром не визначено: за {lim_['rounds']} раундів ефективна кількість "
                                f"вибірок лише {lim_['ess']:.0f} (середина за Ba чи майже паралельні гілка й основа) — "
                                f"перевірте точки {c_}, Ba і RP; виміри з {c_} приховано")
                if isinstance(doubling.get(c_), dict):
                    doubling[c_].update(status="not_determined", reason="ar_too_few_possible_draws")
                # огляд Н (m6): what bilateral said about the side of the shown Ar no longer holds
                gone_ = {"ar_safeguard_lifted_by_prior", "ar_safeguard_lifted_by_mark",
                         "ar_safeguard_lifted_as_unmarked", "ar_side_from_prior", "ar_side_from_limit",
                         "ar_side_marked", "ar_side_ambiguous", "ar_side_prior_not_validated"}
                flags[:] = [f_ for f_ in flags if f_ not in gone_]
                messages[:] = [m_ for m_ in messages if not (m_.startswith(f"{c_} з одним контуром: ") or
                                                            m_.startswith(f"{c_} з одним контуром при значній "
                                                                          "ротації показано") or
                                                            m_.startswith(f"Бік {c_} неоднозначний"))]
                if isinstance(doubling.get(c_), dict):
                    for k_ in ("side_ambiguous", "side_ambiguous_candidate", "side_probability", "other_side_shown",
                               "visible_contour", "side_source", "midpoint_shift_mm", "midpoint_estimate"):
                        doubling[c_].pop(k_, None)
                values_alt = None
        kept = {c_: sp_ for c_, sp_ in mixture.points.items() if c_ not in undetermined}
        mixture = B.Mixture(kept, proj, unit_per_mm, {**mixture.meta, "points": sorted(kept)}) if kept else None
        mc_info = {}
        mc = U.run(cfg, {c: pts[c] for c in pts}, covs, n_samples, seed, ids, fop_jitter, mixture=mixture,
                   aspect_range=aspect_range, aspect_sd_rel=aspect_sd, aspect_between=aspect_between, aspect_axis=aspect_axis, omega=bil["omega"], projection_error=pe_spec, scale_sigma_rel=scale_sigma,
                   proj=proj, sigma_in_pixels=from_point, info=mc_info)
    mc_weights = mc_info.get("weights") if mc is not None else None
    if mc is None:
        unc_info["aspect_ratio_between"] = None          # Р14: no Monte-Carlo — no interval between the two either
    for c_, lim_ in (mc_info.get("limited") or {}).items():
        # Л2: the draws weighed by the likelihood of one contour of Ar (weight-0 ones dropped, the rounds go on to
        # the effective number n); the weights say which contour is seen — reported with an estimated rotation only
        # (without it the doubling, and so the side, is not known: the single-contour intervals are withheld anyway)
        if isinstance(doubling.get(c_), dict) and bil["omega"].estimated:
            doubling[c_].update(beyond_limit_share=lim_["beyond_limit_share"],
                                midpoint_beyond_share=lim_["midpoint_beyond_share"],
                                p_visible_posterior=lim_["p_visible_posterior"],
                                ill_conditioned_share=lim_["ill_conditioned_share"])
            if lim_.get("prior") is not None and isinstance(doubling[c_].get("prior"), dict):
                doubling[c_]["prior"]["monte_carlo"] = lim_["prior"]      # М2: the side shares with / without it
        unc_info.setdefault("weighted_draws", {})[c_] = {k_: lim_.get(k_) for k_ in (
            "draws", "kept", "ess", "rounds", "zero_weight_share", "beyond_limit_share", "midpoint_beyond_share",
            "ill_conditioned_share", "replenished", "prior")}
        if not lim_["replenished"]:
            flags.append(f"mc_draws_not_replenished:{c_}")
            messages.append(f"{c_}: за {lim_['rounds']} раундів ефективна кількість вибірок лише {lim_['ess']:.0f} з "
                            f"{n_samples} (середина за Ba чи майже паралельні гілка й основа) — перевірте точки")
    # Н4, Н5: with the prior from data the side is the most probable one; the other side's values go with it (and the
    # flag «бік Ar неоднозначний») whenever its probability is ≥ other_side_min_probability (2.5 %: below it the other
    # side lies outside the 95 % interval, so one value does not contradict the interval) — the probability of the
    # Monte-Carlo when it ran (the interval the threshold is about), else that of the point estimates
    ar_c = ((g.get("ar_shift") or {}).get("ramus") or ["Ar"])[0]
    ent_ar = doubling.get(ar_c) if isinstance(doubling.get(ar_c), dict) else None
    cand = ent_ar.pop("side_ambiguous_candidate", None) if ent_ar is not None else None
    if cand is not None:
        vis_ = ent_ar.get("visible_contour")
        mc_p = ((ent_ar.get("prior") or {}).get("monte_carlo") or {}).get("p_visible_posterior")
        if cand.get("rule") == "marked":
            # огляд О2 (N2): a marked Ar — the Monte-Carlo's weighted share of the visible contour's being the posterior
            # one (its draws take the mark's side with the mark's probability, and their own rotation, g and h)
            mc_p = ent_ar.get("p_visible_posterior") if mc is not None else None
        if mc_p is not None and vis_ in ("posterior", "anterior") and ar_c not in undetermined:
            p_other, p_src = (1.0 - mc_p) if vis_ == "posterior" else mc_p, "monte_carlo"
        else:
            p_other, p_src = cand.get("p_other_point_estimates"), "point_estimates"
        if p_other is not None and ar_c not in undetermined:
            ent_ar["side_probability"] = {"chosen": 1.0 - p_other, "other": p_other, "source": p_src,
                                          "threshold_other": cand["threshold"],
                                          "other_possible_at_point_estimates": cand["other_possible"]}
        # О2 (в): until the journal has checked the prior on the clinic's own patients (О2 а) — the other side's values
        # whenever the PRIOR chose the side (both sides possible at the point estimates), whatever P(other), with the
        # note «бік вибрало анатомічне апріорне, на ваших пацієнтах ще не перевірене»; where the geometry chose (the
        # other side impossible at the point estimates) or the mark (Л6) — as before: the rule of Н5
        # (``other_side_with_prior: threshold`` — that rule everywhere, once the journal has passed)
        prior_chose = ent_ar.get("side_source") == "likelihood_prior" and bool(cand.get("other_possible"))
        always = prior_chose and (g.get("ar_shift") or {}).get("other_side_with_prior", "always") == "always"
        by_thr = p_other is not None and p_other >= cand["threshold"]
        if p_other is not None and (by_thr or always) and ar_c not in undetermined:
            # огляд Н (M2): whenever P(other) reaches the threshold — also when the other side is impossible at the
            # point estimates (its midpoint beyond Ba there) but the Monte-Carlo gives it that much: its values go
            # with a note.  (M3): model_side — the side the model takes (the larger probability), other_side — the
            # side not shown
            mdl = cand["other_side"] if p_other > 0.5 else cand["chosen_side"]
            info_ = {
                **{k_: v_ for k_, v_ in cand.items() if k_ not in ("p_other_point_estimates", "chosen_side",
                                                                 "chosen_visible_contour")},
                "model_side": mdl, "model_visible_contour": (cand["other_visible_contour"] if p_other > 0.5
                                                               else cand["chosen_visible_contour"]),
                "p_other": p_other, "p_source": p_src}
            ent_ar["other_side_shown"] = {**info_, "because": ("threshold" if by_thr else "prior_not_validated"),
                                          "prior_not_validated": bool(always)}
            if by_thr:
                flags.append("ar_side_ambiguous")
                ent_ar["side_ambiguous"] = info_
            if always:
                flags.append("ar_side_prior_not_validated")
        else:
            values_alt = None
    withheld = set()
    if mc is not None and mixture is not None and not bil["omega"].estimated \
            and u.get("without_rotation", "withhold_intervals") == "withhold_intervals":
        withheld = set(mixture.points)     # И4 (б): no rotation for single contours — their measures without intervals
        flags.append("intervals_withheld:rotation_not_estimated")
        unc_info["intervals_withheld"] = sorted(withheld)
    # И4: «coincide» / «not visible» unsaid — read as one contour; it matters wherever the result rests on it
    contours_said = contours_unstated if (mm_ok or mc is not None) else []
    if contours_said:
        flags.append("contours_not_stated")
        if withheld & set(contours_said):
            messages.append("Для " + ", ".join(contours_said) + " не вказано, чи два контури збігаються, чи другого не "
                            "видно, — прийнято «другого не видно», тож виміри з ними без інтервалу. Якщо контури "
                            "збігаються, позначте це (contours: coincident): це пара з d ≈ 0 (для Po, Co чи Or з "
                            "довіреним масштабом — ще й оцінка ротації)")
    if mc is not None:                  # what the Monte-Carlo alone rested on counts only when it ran
        # … and only if something it gave was reported: with every single contour withheld, the mixture shaped nothing
        use = B.merge_use(bil["used"], bil["used_mc"]) if not withheld else bil["used"]
        if not withheld:
            flags += bil["flags_mc"]
        if mm_ok and scale.get("sigma_rel_source") == "not_given":
            flags.append("scale_sigma_not_given")
        unmodelled = bil["mc_unmodelled"]
        if unmodelled:            # review 30.10: no σ of the doubling for these single contours — no intervals
            flags += [f"single_contour_doubling_not_modelled:{c_}:{r_}" for c_, r_ in sorted(unmodelled.items())]
            why_uk = {"no_central_ray": "немає Po для центрального променя", "half_width_not_set": "h невідома"}
            by_why = {}
            for c_, r_ in sorted(unmodelled.items()):
                by_why.setdefault(r_, []).append(c_)
            messages.append("Подвоєння точок з одним контуром не оцінено ("
                            + "; ".join(f"{why_uk.get(r_, r_)}: {', '.join(cs_)}" for r_, cs_ in by_why.items())
                            + "): виміри з ними — без інтервалів")
        if rough:
            flags += rough["flags"]
        if mixture is not None and not withheld:
            unc_info["single_contour_mixture"] = {"points": mixture.meta["points"],
                                                  "rotation_included": mixture.meta["rotation_included"],
                                                  "rotation_solutions": len(bil["omega"].solutions),
                                                  "asymmetry_included": sorted(c_ for c_, sp in mixture.points.items()
                                                                               if sp.get("asym_sd") is not None)}
        if pe_spec and bil["omega"].estimated:
            unc_info["projection_error"] = {"bands_deg": pe_spec["bands"], "per": "angle_measure_independent"}
    else:
        use = bil["used"]
        unc_info["rough_scale"] = rough if rough_rot else None
        if rough and rough_rot:
            flags += rough["flags"]

    # К4: one contour of RP taken as the visible contour of Ar (the same side) without the annotator saying so —
    # it shaped the output when the deterministic side of Ar moved RP too, or the Monte-Carlo's draws were reported
    rp_shared = mixture is not None and any((sp.get("ar") or {}).get("rp_code") for sp in mixture.points.values())
    rp_same_assumed = (rp_shared and (lm_in.get(ar_rp[1]) or {}).get("same_contour_as_ar") is None
                       and (ar_rp[1] in bil["det_shift"] or (mc is not None and not withheld)))
    # ------------------------------------------------------------------ one contour of a bilateral point (P1-01)
    # аудит 17.11, P1-01 (РЛ-2 а): a measure resting on a one-contour bilateral point came out with the value of the
    # visible contour, status ok and no flag, whenever σ of the points was not set (no Monte-Carlo) — though the module
    # itself predicted the doubling.  Now, whatever σ: the flag at the measure, its value for both sides, and — when
    # the Monte-Carlo of the points did not run — the 95 % range of the same two-point mixture alone (side, rotation,
    # g, D, central ray, h, natural asymmetry; no landmark noise)
    single_pts = {c_ for c_ in pts if cfg.landmarks[c_].get("bilateral") and c_ not in pairs and c_ not in uncertain}
    rot_est = bool(bil["omega"].estimated)

    def why_no_sides(code_):
        if not mm_ok and unit_per_mm is None:
            return "no_scale"
        if code_ in bil["mc_unmodelled"]:
            return "single_contour_doubling_not_modelled"
        return "rotation_not_estimated" if not rot_est else "doubling_not_predicted"

    sc_tied = {t_: o_ for o_, inf_ in bil["side_shifts"].items() for t_ in inf_["tied"]}      # RP goes with Ar
    sc_blocks = {} if profile_contradicted else _single_contours(
        cfg, pts, wanted, resolved, values, {c_: i_ for c_, i_ in bil["side_shifts"].items() if c_ not in undetermined},
        single_pts, why_no_sides)
    geo, geo_w, geo_short = None, None, set()
    if (mc is None and run_reason == "sigma_not_set" and mixture is not None and rot_est
            and n_samples >= min_samples and any(b_["reason"] in SINGLE_RANGE_REASONS for b_ in sc_blocks.values())):
        geo_info, geo_mix = {}, mixture
        geo = U.run(cfg, {c: pts[c] for c in pts}, {}, n_samples, seed, ids, 0.0, mixture=geo_mix, omega=bil["omega"],
                    proj=proj, info=geo_info)
        geo_short = {c_ for c_, lim_ in (geo_info.get("limited") or {}).items() if lim_["ess"] < min_valid}
        if geo_short:
            # огляд P1-01: the effective number of the weighted draws stays below min_samples (as in the Monte-Carlo
            # of the points, review of К, Л4) — nothing is hidden here (no new rule for Ar): the measures resting on
            # that point get no range, with the reason, and the rest of the mixture is run again without it
            kept_ = {c_: sp_ for c_, sp_ in mixture.points.items() if c_ not in geo_short}
            geo, geo_info, geo_mix = None, {}, None
            if kept_:
                geo_mix = B.Mixture(kept_, proj, unit_per_mm, {**mixture.meta, "points": sorted(kept_)})
                geo = U.run(cfg, {c: pts[c] for c in pts}, {}, n_samples, seed, ids, 0.0, mixture=geo_mix,
                            omega=bil["omega"], proj=proj, info=geo_info)
        geo_w = geo_info.get("weights")
        unc_info["single_contour_range"] = {"method": "monte_carlo_mixture_only", "samples": n_samples, "seed": seed,
                                            "points": list(geo_mix.meta["points"]) if geo_mix is not None else [],
                                            "too_few_possible_draws": sorted(geo_short)}
    if mc is None and (geo is not None or any(b_["values"] is not None for b_ in sc_blocks.values())):
        # огляд P1-01 × P2-04: the values for both sides and the range rest on what the Monte-Carlo would — h of the
        # table, the SDs of the asymmetry, the rules of Ar, the contours read as one — so these count as in use
        use = B.merge_use(use, bil["used_mc"])
        if geo is not None:
            flags += bil["flags_mc"]
        if contours_unstated and not contours_said:
            contours_said = list(contours_unstated)
            flags.append("contours_not_stated")
    # ------------------------------------------------------------------ measurement blocks
    zcfg = cfg.interpretation.get("z_status") or {}
    thr = zcfg.get("normal_within")
    # огляд P2-03 / P2-11, № 3: the threshold is confirmed only by the doctor's decision in the register (the
    # configuration alone, loaded without its check, does not confirm it)
    from .config import z_threshold_confirmed

    thr_confirmed = z_threshold_confirmed(cfg)
    policy = cfg.norm_sets[norm_set].get("policy") or {}
    fop_moved = (g.get("fop_line") or [None, None])[1]
    status_of: dict[str, str] = {}
    blocks = {}
    for mid in wanted:
        m, v = cfg.measurements[mid], values[mid]
        mflags = list(v.flags)
        if scale.get("pixel_aspect_assumed") and m.unit != "mm":
            mflags.append("pixel_aspect_assumed_square")
        if fop_variant != "PM1" and fop_moved in cfg.point_dependencies(cfg.measurement_points(mid)):
            mflags.append("fop_pm2" if fop_variant == "PM2" else "fop_variant_other")
        block = {
            "name_uk": m.name_uk, "analysis": m.analysis, "group": m.group, "unit": m.unit, "kind": m.kind,
            "value": None, "status": "ok", "missing_points": [], "hidden_reason": None,
            "flags": sorted(set(mflags)), "substitutions": dict(v.substitutions), "points_used": sorted(resolved[mid]),
            "definition_verify": bool(m.spec.get("verify", False)), "open_question": m.spec.get("open_question"),
            "unconfirmed_points": sorted(p for p in resolved[mid] if p not in confirmed_set),
            "uncertainty": None, "norm": None, "sign_uk": m.spec.get("sign_uk"), "note_uk": m.spec.get("note_uk"),
        }
        dep_states = [status_of[d] for d in m.deps]
        hidden_dep = next((d for d in m.deps if status_of[d] in HIDDEN), None)
        if profile_contradicted:            # P1-02: the points contradict the stated side of the profile
            block["status"], block["hidden_reason"] = "hidden_profile_side", "profile_side_contradicted"
        elif hidden_dep is not None:
            block["status"], block["hidden_reason"] = status_of[hidden_dep], f"depends_on:{hidden_dep}"
        elif v.value is None:
            lost = cfg.computed_closure(v.missing) - set(pts) if v.missing else set()
            if any(s == "degenerate" for s in dep_states) or (v.status == "missing" and not lost):
                block["status"] = "degenerate"
            else:
                block["status"], block["missing_points"] = "missing", sorted(lost)
        elif not np.isfinite(float(v.value)):
            block["status"] = "degenerate"
        elif m.unit == "mm" and not mm_ok:
            block["status"], block["hidden_reason"] = "hidden_no_scale", scale.get("hidden_reason") or "scale_none"
        elif resolved[mid] & uncertain:
            block["status"], block["hidden_reason"] = "hidden_uncertain_landmark", ",".join(sorted(resolved[mid] & uncertain))
        elif resolved[mid] & set(undetermined):
            block["status"] = "hidden_not_determined"
            block["hidden_reason"] = ",".join(f"{c_}:{undetermined[c_]}" for c_ in sorted(resolved[mid] & set(undetermined)))
        else:
            val = float(v.value)
            block["value"] = val
            missing_sigma = sorted(resolved[mid] & no_sigma)
            unmod = sorted(resolved[mid] & set(bil["mc_unmodelled"]))
            no_rot = sorted(resolved[mid] & withheld)
            if mc is None:
                block["uncertainty"] = {"status": "not_estimated", "reason": run_reason}
            elif no_rot:
                block["uncertainty"] = {"status": "not_estimated", "reason": "rotation_not_estimated",
                                        "landmarks": no_rot}
            elif unmod:
                block["uncertainty"] = {"status": "not_estimated", "reason": "single_contour_doubling_not_modelled",
                                        "landmarks": unmod}
            elif missing_sigma:
                block["uncertainty"] = {"status": "not_estimated", "reason": "sigma_missing",
                                        "landmarks_without_sigma": missing_sigma}
            elif mc.get(mid) is not None:
                # Л2: the draws weighed by the likelihood of one contour of Ar (weighted percentiles and SD)
                block["uncertainty"] = U.summarize(val, mc[mid], m.kind, min_valid, weights=mc_weights)
                if block["uncertainty"].get("status") == "unstable":
                    mflags.append("uncertainty_unstable")
                    block["flags"] = sorted(set(mflags))
            sc = sc_blocks.get(mid)
            if sc is not None:                       # P1-01: one contour of a bilateral point — said at the number
                # огляд P1-01: why there is no range, whenever there is none
                if not rot_est:
                    sc["range95_reason"] = "rotation_not_estimated"
                elif mc is not None:
                    sc["range95_reason"] = "sigma_set"           # the interval of the measure carries the sides
                elif sc["reason"] not in SINGLE_RANGE_REASONS:
                    sc["range95_reason"] = "no_values"
                elif {sc_tied.get(c_, c_) for c_ in sc["points"]} & geo_short:
                    sc["range95_reason"] = "too_few_possible_draws"
                elif geo is None or geo.get(mid) is None:
                    sc["range95_reason"] = "not_run"
                else:
                    rng95 = U.summarize(val, geo[mid], m.kind, min_valid, weights=geo_w)
                    if rng95.get("status") == "ok":
                        sc["range95"] = rng95["ci95"]
                    else:
                        sc["range95_reason"] = "too_few_valid_draws"
                block["single_contour"] = sc
                mflags += [f"single_contour_side_{sc['side'][c_]}:{c_}" for c_ in sc["points"]]
                block["flags"] = sorted(set(mflags))
        status_of[mid] = block["status"]
        unc = block["uncertainty"] or {}
        choice = N.select(cfg, norm_set, mid, sex, age)
        no_interp = no_z_reason or ("head_rotation_over_10_deg" if rot_no_z and m.unit == "deg" else None) \
            or ("mixed_dentition" if dentition == "mixed" and m.group == "dental" else None)
        sc = block.get("single_contour") or {}
        sides_v = [e_["value"] for e_ in sc.get("values") or []] + list(sc.get("range95") or [])
        nb = N.compare(block["value"], m.unit, choice, policy, thr, fallback_used[mid],
                       unc.get("ci95") if unc.get("status") == "ok" else None, no_interpretation=no_interp,
                       sides=sides_v or None)
        nb["threshold_confirmed"] = thr_confirmed
        block["norm"] = nb
        blocks[mid] = block
    meas_out = {mid: blocks[mid] for mid in ids}
    # аудит 17.11, P1-03 (РЛ-1 а): the norms of the set are those of another age (or the age is not stated) — the
    # norm, the deviation and z stay, the status «норма / ↑ / ↓» does not; said once for the case, and at every
    # measure in norm.population
    pop_by = {}
    for mid, b in meas_out.items():
        pop_ = b["norm"].get("population") or {}
        if b["value"] is not None and pop_.get("patient") in N.POPULATION_REASONS:
            pop_by.setdefault(pop_["patient"], []).append((mid, pop_["age_years"]))
    for kind_, rows_ in pop_by.items():
        flags.append(N.POPULATION_REASONS[kind_])
        lo_, hi_ = rows_[0][1]
        band_uk = (f"від {lo_:g} до {hi_:g} років" if lo_ is not None and hi_ is not None else
                   f"від {lo_:g} років" if lo_ is not None else f"до {hi_:g} років")
        set_uk = cfg.norm_sets[norm_set].get("name_uk") or norm_set
        if kind_ == "outside":
            messages.append(f"Пацієнтові {age:g} р., а норми набору «{set_uk}» — для віку {band_uk}: норма іншого "
                            f"віку — лише для довідки, без статусу «норма / ↑ / ↓» (відхилення й z показано; "
                            f"стосується {len(rows_)} вимірів; РЛ-1)")
        else:
            messages.append(f"Вік пацієнта не вказано, а норми набору «{set_uk}» — для віку {band_uk}: норму "
                            f"показано лише для довідки, без статусу «норма / ↑ / ↓» (відхилення й z показано; "
                            f"стосується {len(rows_)} вимірів); вкажіть вік в анотаторі (вкладка «Знімок») — для "
                            "пацієнта цього віку статус буде")
    if values_alt is not None:
        _side_ambiguity_message(cfg, meas_out, values_alt, doubling, messages, (g.get("ar_shift") or {}).get("ramus",
                                                                                                         ["Ar"])[0])
    for mid, b in meas_out.items():
        flags += [f"{f}:{mid}" for f in b["flags"] if f not in ("pixel_aspect_assumed_square", "fop_pm2")
                  and not f.startswith("single_contour_side_")]
    # P1-01: said once for the case too — per point, not per measure
    sc_shown = [b["single_contour"] for b in meas_out.values() if b.get("single_contour")]
    sc_side = {}
    for sc_ in sc_shown:
        sc_side.update(sc_["side"])
    flags += [f"single_contour_side_{st_}:{c_}" for c_, st_ in sorted(sc_side.items())]
    unknown_ = sorted(c_ for c_, st_ in sc_side.items() if st_ == "unknown")
    if unknown_:
        with_v = sum(1 for sc_ in sc_shown if sc_["values"] is not None and "unknown" in sc_["side"].values())
        no_v = sorted({sc_["reason"] for sc_ in sc_shown if sc_["values"] is None and sc_["reason"]})
        why_uk = {"rotation_not_estimated": "ротацію не оцінено", "no_scale": "масштабу немає",
                  "single_contour_doubling_not_modelled": "подвоєння точки не оцінено",
                  "doubling_not_predicted": "подвоєння точки не передбачено",
                  "too_many_single_contours": f"у вимірі понад {SINGLE_MAX_POINTS} такі точки",
                  "degenerate_for_both_sides": "вимір вироджується для обох боків"}
        with_r = any(sc_["range95"] is not None for sc_ in sc_shown)
        if any(sc_["reason"] == "too_many_single_contours" and sc_["range95"] is not None for sc_ in sc_shown):
            why_uk["too_many_single_contours"] += " (там — лише діапазон)"
        sides_uk = "Значень для обох боків немає"
        if with_v:
            sides_uk = (f"У {with_v} вимірах поруч — значення для обох боків (середина — на половину передбаченого "
                        "подвоєння в один чи другий бік від видимого контуру"
                        + ("; 95 % діапазон — лише від боку й геометрії знімка, без похибки точок" if with_r else "")
                        + "; single_contour)")
        messages.append(
            "Двобічні точки з одним контуром (" + ", ".join(unknown_) + "): котрого боку видимий контур, невідомо, а "
            "значення вимірів з ними пораховано з нього самого. " + sides_uk
            + ("; без них — де " + ", ".join(why_uk.get(r_, r_) for r_ in no_v) if no_v else "")
            + ". Якщо другий контур видно — позначте обидва; якщо контури збігаються — «контури збігаються» (РЛ-2)")
    estimated = any((b["uncertainty"] or {}).get("status") in ("ok", "unstable") for b in meas_out.values())
    unc_info["estimated"] = estimated
    if not estimated:
        if run_reason is None:
            run_reason = "sigma_missing" if any((b["uncertainty"] or {}).get("reason") == "sigma_missing"
                                                for b in meas_out.values()) else "no_estimable_measure"
        unc_info["reason"] = run_reason
        flags.append("uncertainty_not_estimated")
    elif any((b["uncertainty"] or {}).get("status") == "not_estimated" for b in meas_out.values()):
        flags.append("uncertainty_partial")

    # ------------------------------------------------------------------ reference frame for 3D
    ref3d = _reference_3d(cfg, allpts, meas_out, fop_variant, fop_teeth, fop_jitter, mm_ok, uncertain,
                          profile_contradicted=profile_contradicted)

    # ------------------------------------------------------------------ review (derived, never on trust)
    rv = doc.get("review") or {}
    confirmed = sorted(c for c, e in lm_out.items() if e["confirmed_by_clinician"] and e["status"] != "uncertain")
    for c, e in lm_out.items():
        if e["confirmed_by_clinician"] and e["status"] == "uncertain":
            flags.append(f"confirmed_but_uncertain:{c}")
    derived = ("confirmed" if lm_out and len(confirmed) == len(lm_out)
               else "partially_confirmed" if confirmed else "auto_unreviewed")
    declared = rv.get("status")
    if declared is not None and declared != derived:
        flags.append("review_status_inconsistent")
        messages.append(f"Статус перевірки у файлі «{declared}» не відповідає позначкам точок — "
                        f"узято «{derived}» ({len(confirmed)} з {len(lm_out)} точок підтверджено)")
    if derived == "auto_unreviewed":
        flags.append("review_auto_unreviewed")
    if any(isinstance(e, dict) and e.get("at") is not None for e in rv.get("log") or []):
        # Р17: the output keeps no time (log_without_time); the landmarks file does until it is saved again
        flags.append("review_log_time_dropped")
        messages.append("У журналі перевірки файлу точок є час дій (формат 1.0 / 1.1): у вихід він не йде (Р17); щоб "
                        "прибрати його й з файлу точок — відкрийте файл в анотаторі й збережіть")

    er_out = _ear_rods_block(doc, cfg, scale, proj, flags, messages,
                             aspect_between_used=mc is not None and aspect_between is not None)

    orientation = {"profile_in_file": side_in_file, "mirrored": frame.mirrored,
                   "profile_side_check": checks["line_directions"]["profile_side"],
                   "reference_horizontal": None if proj.horizontal == "image" else proj.horizontal,
                   "horizontal_inclination_deg": proj.alpha_deg}
    if proj.horizontal == "FH":
        orientation["fh_inclination_deg"] = proj.alpha_deg

    # аудит 17.11, P2-04: did the numbers of the audit's section 8 take part — the doubling geometry (D, central ray,
    # head horizontal), the rough scale (U1, S–N and their references)
    # огляд P2-04: the flags bilateral sets where the doubling geometry took part (deterministic, or in the
    # Monte-Carlo / the mixture-only run that was shown) — also without trusted mm (the rough rotation), never for a
    # ceph from CBCT (g = 0: no geometric doubling)
    geo_flags = set(bil["flags"]) | (set(bil["flags_mc"]) if (mc is not None and not withheld) or geo is not None
                                     else set())
    rough_used = rough is not None and (mc is not None or rough_rot)
    rough_src, rough_ref = (rough or {}).get("sources") or [], (rough or {}).get("sn_reference")
    out = {
        "schema_version": SCHEMA_VERSION,
        "module": {"name": "dental-ceph", "version": __version__},
        "case_id": doc["case_id"],
        "study": doc.get("study") or "ceph",
        "config": {"hash": cfg.hash, "report": report, "norm_set": norm_set},
        "input": {"sha256": hashlib.sha256(canonical_json(doc).encode()).hexdigest(),
                  "image_sha256": doc["image"].get("sha256")},
        "image": {"width_px": img["width_px"], "height_px": img["height_px"], "acquisition": acquisition,
                  "perspective_corrected": img.get("perspective_corrected"),
                  "metadata_conflict": bool(img.get("metadata_conflict", False)),
                  "device_key": img.get("device_key")},
        "scale": scale,
        "coordinates": {"units": units, "frame_uk": "серединно-сагітальна площина: x вперед, y вгору",
                        "note_uk": None if mm_ok else "Масштабу немає або він відкинутий: координати у відносних "
                                                      "одиницях (xy_relative), мм приховано"},
        "orientation": orientation,
        "patient": {"sex": sex, "age_years": age, "dentition": dentition},
        "fop_variant": fop_variant,
        "fop_teeth": fop_teeth,
        "versions": _versions(cfg, doc, report, norm_set),
        "landmarks": lm_out,
        "landmarks_absent": absent,
        "computed_landmarks": computed_out,
        "checks": checks,
        "doubling": doubling,
        "rotation": rotation,
        "ear_rods": er_out,
        "measurements": meas_out,
        "report_sections": [{"title_uk": s["title_uk"], "measurements": list(s["measurements"])}
                            for s in cfg.report(report)["sections"]],
        "reference_3d": ref3d,
        "interpretation": _interpretation(cfg, meas_out, thr, thr_confirmed),
        "planner_limits": _planner_limits(cfg),
        "uncertainty": unc_info,
        "assumptions": _assumptions(cfg, thr, thr_confirmed, scale, dentition, {
            "half_width_prior_mm.Po": "Po" in use["priors"],
            "half_width_prior_mm.Or": "Or" in use["priors"],
            "half_width_prior_mm.L6": "L6" in use["priors"],
            "half_width_prior_mm.RP": "RP" in use["priors"],
            "half_width_prior_mm.MT": "MT" in use["priors"],
            "premolar_interpolation": use["premolar_interp"],
            # аудит 17.11, P2-08: Sanders' sample was selected as symmetric («no dental or skeletal asymmetries on
            # clinical exam»), so its SDs are verify for every age — not only for adults
            "asymmetry_sd_mm": bool(use["asym"]),
            "asymmetry_sd_like": bool(use["asym_like"]),
            "u1_length_check.ratio_band": u1_check_used,
            "ambiguity_delta_chi2": use["ambiguity"],
            "ar_shift.min_angle_deg": use["ar_shift"],
            "ar_shift.second_ar_limit": use["ar_limit"],
            "ar_shift.q_second_contour_missed": use["ar_q"],
            "ar_shift.continuation_min_fwd_mm": use["ar_mark"],
            "ar_shift.mark_side_rule": use["ar_mark_side"],                     # огляд О
            "ar_shift.midpoint_prior": use["ar_limit"] or use["ar_prior"] or use["ar_prior_direction"],   # Л3, М2, Н3
            "ar_shift.midpoint_prior_applies_to": use["ar_prior"],
            "ar_shift.side_rule_with_prior": use["ar_prior_side_rule"],         # Н4, Н5
            "ar_shift.safeguard_with_prior": use["ar_prior_safeguard"],         # Н2 (only when lifted)
            # Р18: σ of class B also decides the class of a ruler that is used (and floors the σ of a class-B ruler)
            "scale_sigma_rel.B": (mc is not None and scale.get("sigma_rel_source") == "config")
                                 or bool((scale.get("ruler") or {}).get("used")),
            "ruler.click_sigma_px": scale.get("ruler") is not None,
            "ruler.residual_check_level": (scale.get("ruler") or {}).get("check", {}).get("status") in ("passed",
                                                                                                        "failed"),
            "single_contour_asymmetry": use["single_asym"],
            "fop_pm2_angle_sigma_deg": bool(fop_jitter) and mc is not None,
            # the threshold took part where a status was derived from z (with the norm of another age z is shown
            # without one — аудит 17.11, P1-03)
            "z_status.normal_within": any((b["norm"]["z"] is not None or b["norm"]["z_range"] is not None)
                                          and b["norm"]["status"] in ("normal", "high", "low", "borderline")
                                          for b in meas_out.values()),
            # аудит 17.11, P2-04 (розділ 8): the numbers that acted without a mark
            # И5: the ratio compared with the band (not when the two spacings are equal), or M of the tags / profile
            "pixel_spacing_to_imager_ratio": (scale.get("imager_ratio") is not None
                                              and not all(abs(float(r_) - 1.0) <= EQUAL_SPACING_REL
                                                          for r_ in scale["imager_ratio"]))
                                             or scale.get("magnification") is not None,
            "u1_length_check.expected_mm": u1_check_used or (rough_used and "U1" in rough_src),
            "hp_from_sn_deg": "horizontal_from_SN" in geo_flags,
            "projection.source_to_midsagittal_mm.unknown_range": "source_distance_unknown" in geo_flags,
            "projection.source_to_midsagittal_mm.deterministic": "source_distance_unknown" in geo_flags,
            "projection.g.device_determined_max_width": False,              # dentalceph device-g only
            "central_ray.offset_mm": "central_ray_from_Po_offset" in geo_flags,
            "central_ray.sigma_mm": "central_ray_from_Po_offset" in geo_flags,
            "ear_rods.rho_min_sigma": er_out is not None and er_out.get("rho") is not None,
            "half_width_prior_mm.Go": "Go" in use["priors"],
            "half_width_prior_mm.Ar": "Ar" in use["priors"],
            "half_width_prior_mm.Co": "Co" in use["priors"],
            "half_width_prior_mm.U6": "U6" in use["priors"],
            "half_width_prior_mm.canine": "canine" in use["priors"],
            "pair_midpoint_tolerance_mm": mm_ok and bool(pairs),
            "aspect_ratio_unknown_range": mc is not None and aspect_unknown_used,
            # аудит 17.11, P2-03: σ of the points written into the configuration took part (not --sigma-mm, not the
            # covariance of a point)
            "sigma_mm": "config" in cov_src,
            # аудит 17.11, P2-09 (огляд P2-03, № 7): the number of draws of the configuration (technical: ТЗ-7 asks
            # for ≥ 500, not for 1000) took part — the Monte-Carlo ran and no other number was asked for
            "samples": mc is not None and not samples,
            "rough_scale_for_intervals.u1_rel_sd": rough_used and "U1" in rough_src,
            "rough_scale_for_intervals.sn_rel_sd": rough_used and "S-N" in rough_src,
            "rough_scale_for_intervals.sn_reference.adult": rough_used and "S-N" in rough_src and rough_ref in (
                "adult", "adult_assumed", "adolescent_interpolated"),
            "rough_scale_for_intervals.sn_reference.child": rough_used and "S-N" in rough_src and rough_ref in (
                "child", "adolescent_interpolated"),
        }, extra=_extra_assumptions(use, scale, patient,
                                    u1_check_used or ((mc is not None or rough_rot)
                                                      and "U1" in (rough or {}).get("sources", [])),
                                    mixture if (mc is not None and not withheld) else None, rotation, acquisition,
                                    rough if (mc is not None or rough_rot) else None,
                                    mc is not None and bool(unc_info.get("projection_error")), img,
                                    mc_ran=mc is not None, contours_unstated=contours_said,
                                    rp_same_assumed=rp_same_assumed, profile_rule_decided=bool(fwd_reversed))),
        "review": {"status": derived, "declared_status": declared, "confirmed_landmarks": confirmed,
                   "log": log_without_time(rv.get("log") or [])},
        "flags": sorted(set(flags)),
        "messages_uk": messages,
        "disclaimer_uk": DISCLAIMER_UK,
    }
    if not _shadow:
        _prior_check(doc_in, cfg, out, report=report, norm_set=norm_set, sigma_mm=sigma_mm, samples=samples,
                     device_g=device_g)
    return _clean(out)


def _single_contours(cfg, pts: dict, wanted: list, resolved: dict, values: dict, side_shifts: dict,
                     single_pts: set, why_no_sides) -> dict:
    """Аудит 17.11, P1-01 (РЛ-2 а): what every measure that rests on a one-contour bilateral point must carry beside
    its number — the points, whether the side of each is chosen or unknown, and the value of the measure for every
    combination of their sides (the midpoint moved from the visible contour by half the predicted doubling one way or
    the other — bilateral ``side_shifts``; RP on the visible contour of Ar goes with the side of Ar).

    measure id → {"points", "side": {point: chosen | unknown}, "chosen": {point: sign}, "values": [{"sides": {owner:
    + | −}, "value"}] | None, "range95": None (filled by the caller), "reason": why there are no values}.  The truth
    is expected near ONE of the values, not between them — so no range is made of the values themselves (it would
    end exactly where the truth lies); the range is the caller's, from the mixture.  ``why_no_sides(code)`` — for a
    point whose doubling is not predicted (no estimated rotation, no central ray, h unknown, no scale)."""
    tied = {t_: o_ for o_, inf_ in side_shifts.items() for t_ in inf_["tied"]}
    owners = {c_: inf_ for c_, inf_ in side_shifts.items() if c_ not in tied}
    out, groups = {}, {}
    for mid in wanted:
        v = values[mid].value
        if v is None or not np.isfinite(float(v)):
            continue
        sp = sorted(resolved[mid] & single_pts)
        if not sp:
            continue
        own = sorted({tied.get(c_, c_) for c_ in sp})
        missing = [c_ for c_ in own if c_ not in owners]
        chosen = {c_: owners[tied.get(c_, c_)]["chosen"] for c_ in sp
                  if tied.get(c_, c_) in owners and owners[tied.get(c_, c_)]["chosen"] is not None}
        blk = {"points": sp, "side": {c_: ("chosen" if c_ in chosen else "unknown") for c_ in sp},
               "chosen": chosen or None, "values": None, "range95": None, "range95_reason": None, "reason": None}
        if missing:
            blk["reason"] = why_no_sides(missing[0])
        elif len(own) > SINGLE_MAX_POINTS:
            blk["reason"] = "too_many_single_contours"
        else:
            groups.setdefault(tuple(own), []).append(mid)
        out[mid] = blk
    for own, mids in groups.items():
        combos = [{}]
        for o_ in own:
            combos = [{**c_, o_: sg_} for c_ in combos for sg_ in owners[o_]["possible"]]
        got = {mid: [] for mid in mids}
        for combo in combos:
            moved = dict(pts)
            for o_, sg_ in combo.items():
                for c_, sh_ in owners[o_]["shifts"][sg_].items():
                    if c_ in moved:
                        moved[c_] = pts[c_] + np.asarray(sh_, float)
            vals = evaluate(cfg, build_computed(moved, cfg.computed), mids)
            for mid in mids:
                vv = vals[mid].value
                if vv is not None and np.isfinite(float(vv)):
                    vv = float(vv)
                    if cfg.measurements[mid].kind == "line_angle":      # the same turn as the reported value
                        vv = float(values[mid].value) + float(P.norm180(vv - float(values[mid].value)))
                    got[mid].append({"sides": dict(combo), "value": vv})
        for mid in mids:
            if not got[mid]:
                out[mid]["reason"] = "degenerate_for_both_sides"
                continue
            out[mid]["values"] = got[mid]
    return out


def _prior_check(doc: dict, cfg: Config, out: dict, **kw) -> None:
    """О2 (а): the journal of the prior from data on the cases whose side is known — a usable Л6 mark (from stage 3
    also the contour traced by the detector).  The same case is measured once more without the mark (the safeguard
    lifted for that run only, so that the prior's choice is there at a significant rotation too) and the record says
    which side the prior would have chosen, how sure it was (the probability the rule of Н5 takes: the Monte-Carlo's
    when it ran) and whether that is the marked side.  «Confident» — the cases where without the mark the module would
    have shown one value: Ar shown under the configuration as it is, the side chosen by the prior (both sides possible
    at the point estimates) and P(other side) below other_side_min_probability.  No personal data: the record is
    in the case's own output (its case_id is the pseudonymous one); ``dentalceph prior-journal`` sums them up.
    П2 (б): a mark not used because the side of its contour is not known (a small rotation) is recorded too, its side
    by the sign of the offset along the predicted doubling (``known_side.source: marked_sign``) — the mark's errors then
    count as the prior's; where such a case shows Ar, the case itself is the measurement without the mark and its own
    values make the record (огляд П, m3).  No record where the prior took no part (огляд П, m4)."""
    ars = cfg.geometry.get("ar_shift") or {}
    if ars.get("midpoint_prior", "uniform") != "data" or getattr(cfg, "ar_prior", None) is None:
        return
    ar_c = (ars.get("ramus") or ["Ar"])[0]
    ent = (out.get("doubling") or {}).get(ar_c)
    if not isinstance(ent, dict):
        return
    nu_ = ent.get("side_marked_not_used") or {}
    sm_ = ent.get("side_marked") or {}
    # П1 (а, рішення лікаря 06.11): a marked Ar the safeguard hides at a significant rotation — its side is known all the
    # same (the journal is on every case with a mark, О2 а), named as it would have been had Ar been shown
    hidden_marked = ent.get("status") == "not_determined" and \
        ent.get("reason") == "ar_single_contour_significant_rotation" and bool(sm_)
    if ent.get("side_source") == "marked" or hidden_marked:
        if sm_.get("p_other") is None:
            return                      # огляд О: how sure the side of the marked contour is was not judged (no
            #                             spread of its separation) — the side is not «known» enough for the journal
        known = ent.get("visible_contour") if not hidden_marked else sm_.get("visible_contour")
        known_src = "marked"
    elif nu_.get("reason") == "side_uncertain":
        # П2 (б, рішення лікаря 06.11): a mark whose side the doubling cannot tell (a small rotation) is not used in
        # the output, but the journal records it with the side by the sign of its offset, as before 0.10.0: at a small
        # rotation the prior chooses the side nearly alone, and the journal must see those cases too.  The mark's own
        # errors then count as the prior's — the share the journal measures is an upper bound (the clinician's О2 а)
        known, known_src = nu_.get("visible_contour_by_sign"), "marked_sign"
    else:
        return                          # no mark, or one not taken for another reason (conflict with Ba, М4; the two
        #                                 contours of RP too close along FH, Л6)
    if known not in ("posterior", "anterior"):
        return
    # what the case itself shows (with its mark): Ar shown, hidden by the safeguard (П1 а) or not determined otherwise
    with_mark = ("shown" if ent.get("status") != "not_determined" or ent.get("reason") == "no_scale" else
                 "hidden_by_safeguard" if ent.get("reason") == "ar_single_contour_significant_rotation" else
                 str(ent.get("reason") or "not_determined"))
    if known_src == "marked_sign" and with_mark == "shown":
        # огляд П (m3): the mark was not used, so the case itself IS the measurement without it — its own values, as
        # the clinician saw them, make the record (a shadow run would draw another Monte-Carlo: the mark is part of the
        # seed).  Where the safeguard hid the case, only the shadow (the safeguard lifted) has the prior's choice
        sh = out
    else:
        d2 = copy.deepcopy(doc)
        (d2["landmarks"].get(ar_c) or {}).pop("contour_continues_into", None)
        cfg2 = copy.copy(cfg)
        cfg2.geometry = {**cfg.geometry, "ar_shift": {**ars, "safeguard_with_prior": "lift"}}
        sh = measure_case(d2, cfg2, _shadow=True, **kw)
    sh_flags = set(sh.get("flags") or [])
    if "ar_prior_unavailable" in sh_flags:
        return                          # огляд О (m1): the prior could not take part (S, N or Ba uncertain) — no record
    e2 = (sh.get("doubling") or {}).get(ar_c)
    e2 = e2 if isinstance(e2, dict) else {}
    if not isinstance(e2.get("prior"), dict):
        return                          # огляд П (m4): nor where it took no part for another reason (Ba uncertain: no
        #                                 limit, hence no ar_prior_unavailable either; no estimated rotation)
    hidden = e2.get("status") == "not_determined"
    lifted = "ar_safeguard_lifted_by_prior" in sh_flags
    shown = (not hidden) and not (lifted and ars.get("safeguard_with_prior", "keep") != "lift")
    vis2 = e2.get("visible_contour") if not hidden else None
    sp = e2.get("side_probability") or {}
    thr = float(ars.get("other_side_min_probability", 0.025))
    p_other = sp.get("other")
    prior_chose = bool(e2.get("side_source") == "likelihood_prior" and sp.get("other_possible_at_point_estimates"))
    hidden_safeguard = (lifted and not shown and not hidden) or \
        (hidden and e2.get("reason") == "ar_single_contour_significant_rotation")
    ent["prior_check"] = {
        # огляд О (M3): the order of the record (of «the first 100»; a case measured again replaces its record) and
        # which prior made it (the journal sums up one prior: a widened one (б) or the synthetic one is another).  Р17
        # (13.11): a number, not a time — no dates in the de-identified folder (CLAUDE.md, rule 4): write_case numbers
        # the record (1 + the largest number among the outputs of the folder) and keeps the first number of a case
        # measured again (огляд О2, N3); an output not written to a folder has none
        "record_no": None,
        "first_record_no": None,
        "prior": _prior_identity(cfg), "config_hash": cfg.hash,
        "known_side": ({"source": "marked", "visible_contour": known} if known_src == "marked" else
                       {"source": "marked_sign", "visible_contour": known, "mark_side_uncertain": True,
                        "mark_p_other": nu_.get("p_other")}),
        "with_mark": with_mark,
        "without_mark": {
            "status": ("hidden_by_safeguard" if hidden_safeguard else
                       "shown" if not hidden else str(e2.get("reason") or "not_determined")),
            "visible_contour": vis2, "side_source": e2.get("side_source") if not hidden else None,
            "p_other": p_other, "p_source": sp.get("source"),
            "other_possible": sp.get("other_possible_at_point_estimates"),
            "beyond_limit_share": e2.get("beyond_limit_share")},
        "agrees": (vis2 == known) if vis2 in ("posterior", "anterior") else None,
        "prior_chose": prior_chose, "shown_without_mark": bool(shown),
        "confident": bool(shown and prior_chose and p_other is not None and p_other < thr),
        "threshold": thr}
    out["flags"] = sorted(set(out["flags"]) | {"ar_prior_check_recorded"})


def _prior_identity(cfg: Config) -> dict:
    """огляд О (M3): which prior of Ar a journal record was made with — its file under configs/ and that file's sha256
    (part of the config hash), synthetic or from data, the dataset and the sha256 of its source."""
    ars = cfg.geometry.get("ar_shift") or {}
    rel = Path(str(ars.get("midpoint_prior_file") or "")).as_posix()
    sha = (cfg.files or {}).get(rel)
    if sha is None:                                   # the key is the resolved relative path; match by the file name
        sha = next((v for k, v in (cfg.files or {}).items() if Path(k).name == Path(rel).name), None)
    summ = cfg.ar_prior.summary() if getattr(cfg, "ar_prior", None) is not None else {}
    return {"file": rel, "file_sha256": sha, "synthetic": bool(summ.get("synthetic")), "dataset": summ.get("dataset"),
            "source_sha256": summ.get("sha256")}


PRIOR_NOT_VALIDATED_UK = "бік вибрало анатомічне апріорне, на ваших пацієнтах ще не перевірене"     # О2 (в), лікар


def _p_uk(p: float) -> str:
    """A probability for a message: two decimals, or «менше 0.01» / «понад 0.99» rather than a rounded 0 or 1."""
    p = float(p)
    return "менше 0.01" if p < 0.005 else "понад 0.99" if p > 0.995 else f"{p:.2f}"


def _side_ambiguity_message(cfg, meas_out, values_alt, doubling, messages, ar_code: str) -> None:
    """М1: «бік Ar неоднозначний: значення за правилом К1; якщо видимий контур передній — …°» — each measure shown whose
    value the other side changes gets ``value_if_other_side``; the doubling entry of Ar lists them too."""
    changed = {}
    for mid, b in meas_out.items():
        va = values_alt[mid].value
        if b["value"] is None or va is None or not np.isfinite(float(va)):
            continue
        if abs(float(va) - float(b["value"])) > 1e-9:
            b["value_if_other_side"] = float(va)
            changed[mid] = float(va)
    ent = doubling.get(ar_code) if isinstance(doubling.get(ar_code), dict) else None
    if ent is None or not changed:
        return
    amb = ent.get("other_side_shown") or ent.get("side_ambiguous") or {}
    ent["values_if_other_side"] = changed
    uk = {"posterior": "задній", "anterior": "передній"}
    chosen = uk.get(ent.get("visible_contour"))
    other = uk.get(amb.get("other_visible_contour"), "інший")
    unit_uk = {"deg": "°", "mm": " мм"}
    vals = ", ".join(f"{cfg.measurements[mid].name_uk.split(' (')[0]} {v:.1f}{unit_uk.get(cfg.measurements[mid].unit, '')}"
                     for mid, v in changed.items())
    prior_uk = ("з апріорним положенням Ar з даних, М2" if amb.get("model_prior") == "data"
                else "за рівномірного апріорного")
    # огляд О (S1): what the interval says about the other side — only where the measures have one (the Monte-Carlo
    # ran with Ar); below the threshold it is the shown side's interval, and the other side may lie outside it
    has_ci = any(((meas_out[mid].get("uncertainty") or {}).get("ci95") is not None) for mid in changed)
    both_uk = "; інтервал Монте-Карло охоплює обидва боки" if has_ci else ""
    if amb.get("p_other") is not None:
        # Н4, Н5 (the prior from data): the side shown — the most probable one by the model with the prior at the point
        # estimates (or by К1, side_rule_with_prior: k1); the other side whenever P(other) ≥ the threshold; that
        # probability — the Monte-Carlo's when it ran (огляд Н, m4: it may disagree with the point estimates)
        p_o = amb["p_other"]
        src_uk = {"monte_carlo": "за Монте-Карло", "point_estimates": "за точкових оцінок"}.get(amb.get("p_source"), "")
        how = ("для найімовірнішого боку за моделлю з апріорним за точкових оцінок"
               if ent.get("side_source") == "likelihood_prior" else
               "за позначкою Л6" if ent.get("side_source") == "marked" else "за правилом К1")
        thr_uk = f"{100.0 * float(amb.get('threshold', 0.025)):g} %"
        if ent.get("side_source") == "marked":
            # огляд О3 (T2): a marked Ar — its side is the mark's (its own probability in side_marked); what reaches the
            # threshold is the share of the Monte-Carlo's draws with the midpoint on the other side of the found
            # contour along the base, not the probability that the other contour is the visible one
            p_mk = ((ent.get("side_marked") or {}).get("p_other"))
            messages.append(f"Бік {ar_code} неоднозначний: значення — за позначкою Л6 (видно {chosen} контур"
                            + (f"; імовірність іншого боку позначки {_p_uk(p_mk)}" if p_mk is not None else "")
                            + f"), але при малій ротації вибірки Монте-Карло — кожна зі своєю ротацією, g і h — "
                            f"кладуть середину {ar_code} по інший бік знайденого контуру в частці {_p_uk(p_o)}; тоді "
                            f"(другий кандидат) — {vals} (Н5: значення другого кандидата показано, бо ця частка не "
                            f"менша за {thr_uk}{both_uk})")
            return
        if amb.get("because") == "prior_not_validated":
            # О2 (в): the prior chose the side and P(other) is below the threshold — its values shown all the same
            messages.append(f"Бік {ar_code}: {PRIOR_NOT_VALIDATED_UK} — значення {how} (видно {chosen} контур, "
                            f"імовірність {_p_uk(1.0 - p_o)} {src_uk}); якщо видимий контур {other} (імовірність "
                            f"{_p_uk(p_o)}) — {vals} (О2 в: значення іншого боку показано, доки журнал позначених "
                            "випадків не перевірить апріорне на ваших пацієнтах; за правилом Н5 — лише від "
                            f"{thr_uk}"
                            + ("; 95 % інтервал — за показаним боком, тож значення іншого боку можуть лежати поза "
                               "ним" if has_ci else "") + ")")
            return
        messages.append(f"Бік {ar_code} неоднозначний: значення — {how} (видно {chosen} контур, імовірність "
                        f"{1.0 - p_o:.2f} {src_uk}); якщо видимий контур {other} (імовірність {p_o:.2f}) — {vals}"
                        + (f", хоча за точкових оцінок середина {ar_code} цього боку лягла б за Ba"
                           if amb.get("other_possible") is False else "")
                        + ("; цей бік бере модель з апріорним" if (p_o > 0.5 and ent.get("side_source")
                                                                    not in ("likelihood_prior", "marked")) else "")
                        + f" (Н5: інший бік показано, бо його імовірність не менша за {thr_uk}{both_uk})"
                        + (f"; {PRIOR_NOT_VALIDATED_UK} (О2)" if amb.get("prior_not_validated") else ""))
        return
    messages.append(f"Бік {ar_code} неоднозначний: значення "
                    + (f"за правилом К1 (видно {chosen} контур)" if chosen else "зі знайденого контуру")
                    + f"; якщо видимий контур {other} — {vals} (цей бік бере модель Л2 {prior_uk}{both_uk})"
                    + (f"; імовірність іншого боку {amb['p_other']:.2f}" if amb.get("p_other") is not None else ""))


def _reference_3d(cfg, allpts, meas_out, fop_variant, fop_teeth, fop_jitter, mm_ok, uncertain,
                  profile_contradicted: bool = False):
    g = cfg.geometry
    o_code, q_code = g["fop_line"]
    ref_ids = [m for m in meas_out if cfg.measurements[m].group == "reference_3d"]
    block = {"fop": {"definition_uk": f"Функціональна оклюзійна площина {o_code} → {q_code} (Jacobson 1976)",
                     "variant": fop_variant, "teeth": fop_teeth, "extra_angle_sigma_deg": fop_jitter or None},
             "angles": {m: {"value": meas_out[m]["value"], "uncertainty": meas_out[m]["uncertainty"],
                            "status": meas_out[m]["status"]} for m in ref_ids},
             "frame": None, "status": "ok", "reason": None, "units": "mm" if mm_ok else "relative",
             "points_fop": {}, "hidden_points": [], "incisor_axes": {}}
    frame_pts = cfg.computed_closure([o_code, q_code])
    if profile_contradicted:
        # аудит 17.11, P1-02: the points contradict the stated side of the profile — the FOP frame would be flipped
        # (x backward, the incisor axes mirrored): the planner gets none
        block["status"], block["reason"] = "hidden_profile_side", "profile_side_contradicted"
        return block
    if not (o_code in allpts and q_code in allpts):
        block["status"], block["reason"] = "missing", "fop_points_absent"
        return block
    if frame_pts & uncertain:
        block["status"], block["reason"] = "hidden_uncertain_landmark", ",".join(sorted(frame_pts & uncertain))
        return block
    o, q = allpts[o_code], allpts[q_code]
    u, n = P.line_frame(o, q)
    if not np.all(np.isfinite(u)):
        block["status"], block["reason"] = "degenerate", "fop_degenerate"
        return block
    block["frame"] = {"origin": o_code, "x_axis_uk": f"уздовж FOP вперед ({o_code} → {q_code})",
                      "y_axis_uk": "перпендикуляр до FOP угору"}
    for code in g.get("planner_points") or []:
        if code not in allpts:
            continue
        if cfg.computed_closure([code]) & uncertain:
            block["hidden_points"].append(code)
            continue
        d = allpts[code] - o
        block["points_fop"][code] = [float(P.dot(d, u)), float(P.dot(d, n))]
    for name, tip, apex in (("U1", "U1T", "U1A"), ("L1", "L1T", "L1A")):
        if tip in allpts and apex in allpts:
            if {tip, apex} & uncertain:
                block["incisor_axes"][name] = {"status": "hidden_uncertain_landmark",
                                               "reason": ",".join(sorted({tip, apex} & uncertain))}
                continue
            d = allpts[apex] - allpts[tip]
            if not np.all(np.isfinite(P.unit(d))):                 # tip and apex coincide
                block["incisor_axes"][name] = {"status": "degenerate", "reason": "zero_length_axis"}
                continue
            block["incisor_axes"][name] = {"status": "ok", "from": tip, "to": apex, "direction": "tip_to_apex",
                                           "unit_vector_fop": [float(P.dot(P.unit(d), u)), float(P.dot(P.unit(d), n))]}
    return block


def _versions(cfg, doc, report, norm_set) -> dict:
    """Versions of everything that shaped the result (TZ §8): code, formats, every config file used."""
    return {
        "code": __version__,
        "output_schema": SCHEMA_VERSION,
        "input_format": doc.get("version"),
        "landmarks": cfg.versions.get("landmarks"),
        "analyses": dict(cfg.versions.get("analyses") or {}),
        "report": (cfg.reports.get(report) or {}).get("version"),
        "norms": {norm_set: (cfg.norm_sets.get(norm_set) or {}).get("version")},
        "rules": dict(cfg.versions.get("rules") or {}),
        "geometry": cfg.geometry.get("version"),
        "uncertainty": cfg.uncertainty.get("version"),
        "model": None,                     # landmark model: stage 3
        "config_hash": cfg.hash,
    }


def _interpretation(cfg, meas_out, thr, thr_confirmed):
    from .config import class_rule_decided

    rules = cfg.interpretation
    out = {"z_threshold": thr, "z_threshold_confirmed": thr_confirmed, "rules": {}}
    for name in ("sagittal_class", "vertical_type", "incisors"):
        r = rules.get(name) or {}
        res = {"enabled": bool(r.get("enabled")), "result": None}
        if not r.get("enabled"):
            res["note_uk"] = "Правило вимкнене до затвердження лікарем"
        elif name == "sagittal_class" and not class_rule_decided(cfg):
            # огляд P2-03 / P2-11, № 11: switched on without the doctor's decision in the register (a configuration
            # loaded without its check) — not evaluated
            res["enabled"] = False
            res["note_uk"] = "Правило ввімкнене без рішення лікаря в реєстрі — не рахується"
        elif name == "sagittal_class":
            res["result"] = _sagittal_class(r, meas_out)
        out["rules"][name] = res
    return out


def _sagittal_class(r, meas_out):
    st = {m: ((meas_out.get(m) or {}).get("norm") or {}).get("status") for m in r.get("uses") or []}
    for cls in ("class_I", "class_II", "class_III"):
        cond = (r.get(cls) or {}).get("all") or {}
        if cond and all(st.get(m) == want for m, want in cond.items()):
            return cls
    return r.get("otherwise", "conflict")


def _planner_limits(cfg):
    rules = (cfg.planner_limits.get("rules") or {})
    return {"rules": {k: {"enabled": bool(v.get("enabled")), "advice_uk": v.get("advice_uk"),
                          "triggered": None} for k, v in rules.items()},
            "note_uk": "Межі вимкнені, доки лікар не затвердить числа; з неперевіреного результату — лише підказка"}


def _assumptions(cfg, thr, thr_confirmed, scale, dentition, in_use: dict, extra: list | None = None) -> list:
    """Unconfirmed parameters that actually took part in this case — for the report and the planner.
    A parameter the code does not know how to track (``in_use`` has no entry) is always listed."""
    out = []
    for src, d in (("geometry.yaml", cfg.geometry), ("uncertainty.yaml", cfg.uncertainty)):
        for k, status in (d.get("unconfirmed") or {}).items():
            if in_use.get(k, True):
                v = config_path(d, k)
                out.append({"parameter": k, "value": None if v is _MISSING else v, "status": status, "config": src})
    if not thr_confirmed and in_use.get("z_status.normal_within", True):
        out.append({"parameter": "z_status.normal_within", "value": thr, "status": "confirm_by_clinician",
                    "config": "rules/interpretation.yaml"})
    if scale.get("pixel_aspect_assumed"):
        out.append({"parameter": "pixel_aspect_y_over_x", "value": 1.0, "status": "assumed", "config": None})
    if dentition is None:                 # TZ §2: the module is for the permanent dentition
        out.append({"parameter": "dentition", "value": "permanent", "status": "assumed", "config": None})
    return out + list(extra or [])


def _extra_assumptions(use, scale, patient, u1_used: bool, mixture, rotation=None, acquisition=None, rough=None,
                       pe_applied: bool = False, img=None, mc_ran: bool = False, contours_unstated=(),
                       rp_same_assumed: bool = False, profile_rule_decided: bool = False) -> list:
    """Readings of the decisions made in code (not config values) that shaped this case."""
    out = []

    def add(parameter, value, status="confirm_by_clinician"):
        out.append({"parameter": parameter, "value": value, "status": status, "config": None})

    if (rotation or {}).get("ambiguous"):
        add("rotation_ambiguous_level", "larger_of_plausible_range")
    gp = (rotation or {}).get("g_prior") or {}
    if gp.get("used") or gp.get("reason") == "conflict":
        # Л5 (огляд кроку 3, 8): мої прочитання правил апріорного g апарата, що вирішили цей випадок
        add("device_g_prior.conflict_rule", "own_and_device_95_regions_disjoint", "verify")
        add("device_g_prior.same_d_within_rel", 0.02, "assumed")
        if gp.get("device_key") is None:
            add("device_g_prior.keyless_file_accepted", True)
    if scale.get("sigma_rel_source") == "not_given" and mc_ran:
        add("scale.sigma_rel", 0.0, "assumed")
    if scale.get("method") == "device_profile" and scale.get("frame_matches_native") is None \
            and scale.get("source_class") == "B":
        add("scale.frame_matches_native", True, "assumed")
    for s_ in sorted(use["ar_assumed"]):
        add("ar_shift_direction", s_, "assumed")
    if u1_used and patient.get("u1_status") is None:
        add("u1_status", "natural_closed_apex", "assumed")
    if u1_used and patient.get("age_years") is None:
        add("age_years", "adult", "assumed")
    if rough and rough.get("sn_reference") == "adult_assumed":
        add("rough_scale.sn_reference", "adult", "assumed")
    if pe_applied:
        add("projection_error_per_angle", "independent_uniform")
    if contours_unstated:                                     # И4: «coincide» / «not visible» not said
        add("contours", "unstated_as_single:" + ",".join(contours_unstated), "assumed")
    if rp_same_assumed:                                       # К4: «Ar і RP — різні контури» not said
        add("same_contour_as_ar", True, "assumed")
    if profile_rule_decided:
        # аудит 17.11, P1-02: a line that always runs forward is reversed — the rule that decided whether the points
        # contradict the stated side of the profile («≥ 3 з 5» of the audit; fewer lines checked — my reading)
        add("profile_side_check.rule", f"majority_of_forward_lines_min_{PROFILE_CHECK_MIN_REVERSED}", "verify")
    if acquisition == "film_photo" and (img or {}).get("perspective_corrected") \
            and (img or {}).get("correction_sigma_px") is None:
        add("image.correction_sigma_px", 0.0, "assumed")
    return out


def _clean(o):
    """NaN/inf -> None, numpy scalars -> Python (JSON-safe, deterministic)."""
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return f if math.isfinite(f) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    return o


def _prior_records(doc) -> list:
    """The ``prior_check`` records of one output (doubling.*.prior_check)."""
    d_ = doc.get("doubling") if isinstance(doc, dict) else None
    ents = d_.values() if isinstance(d_, dict) else ()
    return [e["prior_check"] for e in ents if isinstance(e, dict) and isinstance(e.get("prior_check"), dict)]


def _record_no(v) -> int | None:
    """A record number (an integer ≥ 1) or None."""
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 1 else None


def write_case(out: dict, out_dir: str | Path) -> Path:
    """ceph/<ID>_<study>.json under out_dir (study: ceph, ceph2 … — етап 2, dentalceph import).

    The records of the prior's journal (О2 а, ``prior_check``) get their number here — Р17 (13.11): a counter, not a
    time — 1 + the largest number among the outputs of the folder (one folder, one counter: ``prior-journal`` takes
    one folder); огляд О2 (N3): a case measured again keeps its place among «the first 100» — the first number of its
    record (``first_record_no``) is carried over from the output it replaces, under the same prior only (огляд О3,
    T3: under another its journal starts anew); the content is the new one."""
    p = Path(out_dir) / "ceph" / f"{out['case_id']}_{out.get('study') or 'ceph'}.json"
    made_ceph = not p.parent.exists()                    # огляд 25.11, № 13: тоді змінився й час теки --out
    p.parent.mkdir(parents=True, exist_ok=True)
    recs = _prior_records(out)
    if recs:
        top, old = 0, None
        for f in sorted(p.parent.glob("*.json")):
            try:
                doc = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for r in _prior_records(doc):
                top = max(top, _record_no(r.get("record_no")) or 0)
            if f.resolve() == p.resolve():
                old = doc
        for rec in recs:
            rec["record_no"] = rec["first_record_no"] = top + 1
            for r_old in _prior_records(old):
                first_old = _record_no(r_old.get("first_record_no")) or _record_no(r_old.get("record_no"))
                sha_old = (r_old.get("prior") or {}).get("file_sha256")
                same_prior = sha_old == (rec.get("prior") or {}).get("file_sha256")
                if first_old is not None and same_prior and first_old < rec["first_record_no"]:
                    rec["first_record_no"] = first_old
    from . import filetime as FT

    prev = FT.mtime_or_none(p)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    FT.stamp(p, prev)                                    # аудит 17.11, P3-07: час — лічильник, не день вимірювання
    FT.fix_times(p.parent, *([Path(out_dir)] if made_ceph else []))
    return p
