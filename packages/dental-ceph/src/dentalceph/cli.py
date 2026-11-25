"""Command line: ``dentalceph <command>``.  Messages for the clinician are in Ukrainian."""

from __future__ import annotations

import argparse
import json

import yaml
import sys
from pathlib import Path

from . import __version__


def _cfg(args):
    from .config import load_config

    return load_config(args.config)


def cmd_check_config(args) -> int:
    from .config import ConfigError, check_config, load_config

    try:
        cfg = load_config(args.config, check=False)
    except ConfigError as e:
        print(f"[помилка] {e}")
        return 2
    from .devices import DeviceError, load_profiles

    problems = check_config(cfg)
    profiles = []
    try:
        profiles = load_profiles(cfg.root, tuple(cfg.geometry.get("pixel_spacing_to_imager_ratio") or (1.08, 1.16)))
    except DeviceError as e:                # крок 3: профілі апаратів — їх читає лише import, але перевіряє й check-config
        problems += str(e).split("\n  - ")[1:]
    if problems:
        print(f"[помилка] знайдено {len(problems)} невідповідностей у {cfg.root}:")
        for p in problems:
            print(f"  - {p}")
        return 1
    n_verify = sum(1 for d in cfg.landmarks.values() if d.get("verify"))
    print(f"[ok] конфігурація узгоджена: {cfg.root}")
    print(f"     точок {len(cfg.landmarks)} (+ {len(cfg.computed)} обчислюваних; verify — {n_verify}), "
          f"вимірів {len(cfg.measurements)}, у звіті MVP {len(cfg.report_measurements('mvp'))}, "
          f"наборів норм {len(cfg.norm_sets)} (за замовчуванням: {cfg.default_norm_set})")
    print(f"     хеш конфігурації {cfg.hash[:16]}…")
    if profiles:
        print(f"     профілів апаратів {len(profiles)} (звірено {sum(p.confirmed for p in profiles)}): "
              + ", ".join(p.name for p in profiles))
    return 0


def cmd_measure(args) -> int:
    from .device_prior import DeviceGError
    from .device_prior import load as load_device_g
    from .measure import InputError, measure_case, write_case

    cfg = _cfg(args)
    doc = json.loads(Path(args.landmarks).read_text(encoding="utf-8"))
    try:
        dev = load_device_g(args.device_g) if args.device_g else None
        out = measure_case(doc, cfg, report=args.report, norm_set=args.norms, sigma_mm=args.sigma_mm,
                           samples=args.samples, device_g=dev)
    except (InputError, DeviceGError) as e:
        print(f"[помилка] {e}")
        return 2
    p = write_case(out, args.out)
    shown = sum(1 for m in out["measurements"].values() if m["value"] is not None)
    print(f"[ok] {p}: показано {shown} з {len(out['measurements'])} вимірів; "
          f"інтервали — {'так' if out['uncertainty']['estimated'] else 'ні (' + out['uncertainty'].get('reason', '') + ')'}; "
          f"перевірка лікарем — {out['review']['status']}")
    for msg in out["messages_uk"]:
        print(f"  ! {msg}")
    return 0


def cmd_sensitivity(args) -> int:
    from .sensitivity import markdown_table, sensitivity

    cfg = _cfg(args)
    points = None
    if args.landmarks:
        from .measure import InputError, frame_from_input, validate_input
        import numpy as np

        doc = json.loads(Path(args.landmarks).read_text(encoding="utf-8"))
        try:
            validate_input(doc)                  # аудит 17.11, P2-05: the same checks as measure (a point off the image)
            frame, _ = frame_from_input(doc, cfg)
        except InputError as e:                  # аудит 17.11, P1-02: e.g. no side of the profile in the file
            print(f"[помилка] {e}")
            return 2
        points = {c: frame.to_model(np.asarray(d["px"], float)) for c, d in doc["landmarks"].items() if d.get("px")}
    table = markdown_table(cfg, sensitivity(cfg, points), top=args.top)
    if args.out:
        Path(args.out).write_text(
            "# Чутливість вимірів до похибки точок\n\n"
            + ("Типовий фантом (`dentalceph phantom`)." if not args.landmarks else f"Трасування: {args.landmarks}.")
            + " Зміна значення при зсуві точки на 1 мм у найгіршому напрямку (лінійне наближення).\n\n"
            + table + "\n", encoding="utf-8")
        print(f"[ok] {args.out}")
    else:
        print(table)
    return 0


def cmd_phantom(args) -> int:
    from .phantoms import bilateral_pairs, random_tracings, tracing_to_input, typical_tracing

    cfg = _cfg(args)
    out = Path(args.out)
    if args.random:
        out.mkdir(parents=True, exist_ok=True)
        for i, t in enumerate(random_tracings(args.random, args.seed)):
            doc = tracing_to_input(t, case_id=f"RND{i:05d}", spacing_mm=args.spacing, mirrored=args.mirrored)
            (out / f"RND{i:05d}_landmarks.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[ok] {args.random} випадкових трасувань у {out}")
        return 0
    t = typical_tracing()
    pairs = bilateral_pairs(t, cfg.geometry, args.rotation, args.tilt, g=args.g, d_mm=args.source_distance,
                            sex=args.sex) if args.pairs else None
    doc = tracing_to_input(t, case_id=args.case_id, spacing_mm=args.spacing, mirrored=args.mirrored,
                           sex=args.sex, age_years=args.age, fop_variant=args.fop, pairs=pairs,
                           projection_g=args.g if args.pairs else None,
                           source_to_midsagittal_mm=args.source_distance if args.pairs else None)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[ok] {out}")
    return 0


_PE_FORMER = ("geometry.yaml", ["projection_error_deg", "bands"], [[3.0, 1.0], [5.0, 2.0]])
_U = "uncertainty.yaml"
_SG_KEEP = ("geometry.yaml", ["ar_shift", "single_contour_at_significant_rotation"], "keep")
_DET_REJECT = ("geometry.yaml", ["ar_shift", "deterministic_side_weights"], "reject")
_DET_MODEL = ("geometry.yaml", ["ar_shift", "deterministic_side_weights"], "model")
_PRIOR_DATA = ("geometry.yaml", ["ar_shift", "midpoint_prior"], "data")
_PRIOR_DRAWS = ("geometry.yaml", ["ar_shift", "midpoint_prior_applies_to"], "draws")
_PSI_GROUP = {"psi_min_deg": 5.0, "ar_single": True}
_K1_PRIOR = ("geometry.yaml", ["ar_shift", "side_rule_with_prior"], "k1")             # Н5: К1 kept with the prior
_LIFT = ("geometry.yaml", ["ar_shift", "safeguard_with_prior"], "lift")              # Н2
_CHORD = ("geometry.yaml", ["ar_shift", "base_direction_with_prior"], "chord")       # Н3 (а), for the comparison
_MARK_LIFTS = ("geometry.yaml", ["ar_shift", "mark_lifts_safeguard"], True)          # М4 (до П1 а), for the comparison
_K1_MODEL = [("geometry.yaml", ["ar_shift", "single_contour_model"], "reject"),
             ("geometry.yaml", ["ar_shift", "single_contour_at_significant_rotation"], "not_determined")]
COVERAGE_VARIANTS = {      # id: (label, edits of configs/, options of the phantom)
    "1": ("як вирішено (И1 б, И2, И4 г і б, И5; І1–І5; К1–К5; Л1–Л6; М1–М4; Н: до даних — рівномірне апріорне)", [], {}),
    "2": ("1 + колишній доданок похибки проєкції ±1° / ±2° (Ahlqvist, З1) — порівняння для И1",
          [_PE_FORMER], {}),
    "3": ("1 без асиметрії сусідів для премолярів, RP і MT (до И2)",
          [("geometry.yaml", ["asymmetry_sd_like"], None)], {}),
    "4": ("1 без асиметрії невидимого боку одного контуру", [(_U, ["single_contour_asymmetry"], False)], {}),
    "5": ("1 з колишнім Б6 (½ залишку пари вздовж подвоєння)", [(_U, ["pair_midpoint_sigma"], "b6_half_residual")], {}),
    "6": ("1 з рівними вагами розв'язків Δχ² < 4 (колишнє З2) — порівняння для И5",
          [(_U, ["solution_weights"], "equal_plausible")], {}),
    "7": ("1 на фантомі з асиметрією за тими самими SD, що в модулі (узгодженість, не перевірка чисел)", [],
          {"asym_model": "sanders"}),
    "8": ("мало двох контурів (імовірність ½ → 0,15) — як вирішено", [], {"p_two": 0.15}),
    "9": ("8 за колишніми правилами: одна пара — нахил 0 (Ж1), без пар — лише геометрія (Ж3)",
          [(_U, ["single_pair_omega"], "tilt_zero"), (_U, ["without_rotation"], "geometric_only")], {"p_two": 0.15}),
    "10": ("8 без розрізнення «контури збігаються» (до И4)", [], {"p_two": 0.15, "mark_coincident": False}),
    "11": ("1 з масштабом класу C (без тегів калібрування): ротація й інтервали за грубим масштабом (І3)", [],
           {"scale_class": "C"}),
    "12": ("1 на фантомі з прямими контурами гілки й основи (до І2) — порівняння", [], {"curved_ar": False}),
    "13": ("1 з кривизною контурів ×2: основа до 1/30 мм⁻¹, гілка до 0,24·|Ar–RP| (стрес-тест К3)", [],
           {"curve_scale": 2.0}),
    "14": ("1, де один контур RP — іншого боку, ніж видимий контур Ar, і розмітник це вказав (К4)", [],
           {"rp_other_side": True}),
    "15": ("14 без позначки «різні контури» (як до К4: RP — той самий контур, що й Ar)", [],
           {"rp_other_side": True, "mark_rp_other": False}),
    "16": ("лише один контур Ar і RP, |ψ| 5–8° (група ризику К1)", [], {"psi_min_deg": 5.0, "ar_single": True}),
    "17": ("1 без запобіжника К1 (Ar з одним контуром і при значній ротації — з інтервалом)",
           [_SG_KEEP], {}),
    "18": ("16 без запобіжника К1", [_SG_KEEP], {"psi_min_deg": 5.0, "ar_single": True}),
    "19": ("1 без вибору боку Ar у детермінованому виводі (значення — зі знайденого контуру, як у 0.5.0)",
           [("geometry.yaml", ["ar_shift", "deterministic_side_from_limit"], False)], {}),
    "20": ("1 із запобіжником К1 за рівнем ротації загалом, ψ чи φ (як у 0.6.0)",
           [("geometry.yaml", ["ar_shift", "single_contour_at_significant_rotation"], "not_determined")], {}),
    "21": ("модель К1 (0.6.0): вибірки з другим Ar за Ba відкинуто, запобіжник за ротацією загалом — порівняння для Л2",
           _K1_MODEL, {}),
    "22": ("лише один контур Ar і RP, |φ| 5–8° при |ψ| < 5° (група нахилу Л1)", [],
           {"phi_min_deg": 5.0, "psi_max_deg": 5.0, "ar_single": True}),
    "23": ("1, генератор не показує другий контур Ar у 20 % (q = 0,2; модель — ½)", [], {"p_two_ar": 0.8}),
    "24": ("1, генератор не показує другий контур Ar у 80 % (q = 0,8; модель — ½)", [], {"p_two_ar": 0.2}),
    "25": ("1 з q = 1 у моделі: вага ½ на бік — те саме, що буквальне «вага q на бік» з q = ½ (порівняння для Л2)",
           [("geometry.yaml", ["ar_shift", "q_second_contour_missed"], 1.0)], {}),
    "26": ("18 за моделлю К1 (відкидання, без запобіжника) — порівняння для Л2",
           [_SG_KEEP, ("geometry.yaml", ["ar_shift", "single_contour_model"], "reject")],
           {"psi_min_deg": 5.0, "ar_single": True}),
    # огляд Л (S1), М1: the deterministic side by other weights than the rule of К1 (the default since М1) — only for
    # the comparison
    "27": ("1 з детермінованим боком за моделлю Л2 (як у 0.7.0: більша вага за рівномірного апріорного); Монте-Карло "
           "те саме", [_DET_MODEL], {}),
    "28": ("1 з детермінованим боком лише за межею «середина не за Ba» (інакше — знайдений контур)",
           [("geometry.yaml", ["ar_shift", "deterministic_side_weights"], "midpoint_limit_only")], {}),
    "29": ("18 з детермінованим боком за моделлю Л2 (як у 0.7.0)", [_SG_KEEP, _DET_MODEL], dict(_PSI_GROUP)),
    "30": ("18 з q = 1 у моделі, як у генераторі цілеспрямованих груп (там один контур Ar завжди)",
           [_SG_KEEP, ("geometry.yaml", ["ar_shift", "q_second_contour_missed"], 1.0)], dict(_PSI_GROUP)),
    # М4: the mark settles the side, so it lifts the safeguard — the group «|ψ| 5–8°, side marked correctly»; since
    # П1 (а, 06.11) the mark does not lift it by default, so 31, 54, 55 and 57 lift it explicitly (the comparison)
    "31": ("лише один контур Ar і два контури RP, |ψ| 5–8°, бік позначено правильно (Л6) — запобіжник знято "
           "позначкою (М4; з П1 а — лише для порівняння)", [_MARK_LIFTS], {**_PSI_GROUP, "mark_side": True}),
    # М2, Н: the prior of the mid-sagittal Ar from data (Н6: two-dimensional); the phantoms take Ar (and Co) from the
    # same distribution.  With it, as decided: Н3 (в) — the base direction combined; Н4, Н5 — the most probable side,
    # the other side's values when P(other) ≥ 2.5 %; Н2 — the safeguard kept until confirmed (lifted: 42, 43, 48, 51–53)
    "32": ("1 з апріорним положенням Ar з даних; детермінований бік — К1, де К1 бік не вибирає, — найімовірніший "
           "(side_rule_with_prior: k1, Н5); генератор — той самий розподіл", [_PRIOR_DATA, _K1_PRIOR], {"ar_prior_gen": {}}),
    "33": ("1 з апріорним положенням Ar з даних, як вирішено (Н3 в, Н4, Н5: найімовірніший бік, значення іншого при "
           "P ≥ 2,5 %; запобіжник лишився, Н2); генератор — той самий розподіл", [_PRIOR_DATA], {"ar_prior_gen": {}}),
    "34": ("33, генератор: Ar зсунуто на +1 SD апріорного вздовж променя від Ba й ширше ×1,5 (хибне апріорне)",
           [_PRIOR_DATA], {"ar_prior_gen": {"shift_sd": 1.0, "width": 1.5}}),
    "35": ("33, генератор: Ar зсунуто на −1 SD апріорного й ширше ×1,5 (хибне апріорне)", [_PRIOR_DATA],
           {"ar_prior_gen": {"shift_sd": -1.0, "width": 1.5}}),
    "36": ("33, Ar на +2 SD від умовного середнього вздовж променя від Ba (нетипова анатомія)", [_PRIOR_DATA],
           {"ar_prior_gen": {"at_sd": 2.0}}),
    "37": ("33, Ar на −2 SD від умовного середнього (нетипова анатомія)", [_PRIOR_DATA],
           {"ar_prior_gen": {"at_sd": -2.0}}),
    "38": ("36 з рівномірним апріорним і детермінованим боком К1 (як до даних) — порівняння", [],
           {"ar_prior_gen": {"at_sd": 2.0}}),
    "39": ("37 з рівномірним апріорним і детермінованим боком К1 — порівняння", [], {"ar_prior_gen": {"at_sd": -2.0}}),
    "40": ("36 з апріорним на кожну вибірку (applies_to: draws, повний Байєс) — порівняння",
           [_PRIOR_DATA, _PRIOR_DRAWS], {"ar_prior_gen": {"at_sd": 2.0}}),
    "41": ("37 з апріорним на кожну вибірку (draws) — порівняння", [_PRIOR_DATA, _PRIOR_DRAWS],
           {"ar_prior_gen": {"at_sd": -2.0}}),
    "42": ("33 на групі |ψ| 5–8° без запобіжника — знято апріорним (safeguard_with_prior: lift, перевірка Н2)",
           [_PRIOR_DATA, _LIFT], {**_PSI_GROUP, "ar_prior_gen": {}}),
    "43": ("42 з хибним апріорним (генератор +1 SD, ×1,5)", [_PRIOR_DATA, _LIFT],
           {**_PSI_GROUP, "ar_prior_gen": {"shift_sd": 1.0, "width": 1.5}}),
    # огляд М (m6 b): the same generator with the uniform prior and К1 — what the prior itself changes (32, 33 and 42
    # against these; since Н the prior also sets the base direction and the side where К1 does not choose, so 32
    # and 44 differ in their deterministic values too)
    "44": ("32 з рівномірним апріорним і детермінованим боком К1 (як вирішено до даних) — порівняння", [],
           {"ar_prior_gen": {}}),
    "45": ("42 з рівномірним апріорним і детермінованим боком К1 — порівняння", [_SG_KEEP],
           {**_PSI_GROUP, "ar_prior_gen": {}}),
    "46": ("34 з рівномірним апріорним і детермінованим боком К1 — порівняння (той самий зсунутий генератор)", [],
           {"ar_prior_gen": {"shift_sd": 1.0, "width": 1.5}}),
    "47": ("35 з рівномірним апріорним і детермінованим боком К1 — порівняння", [],
           {"ar_prior_gen": {"shift_sd": -1.0, "width": 1.5}}),
    # Н: the checks asked for
    "48": ("42 з хибним апріорним (генератор −1 SD, ×1,5)", [_PRIOR_DATA, _LIFT],
           {**_PSI_GROUP, "ar_prior_gen": {"shift_sd": -1.0, "width": 1.5}}),
    "49": ("33 з апріорним на кожну вибірку (draws), генератор — той самий розподіл (чому повний Байєс дав 83–90 %)",
           [_PRIOR_DATA, _PRIOR_DRAWS], {"ar_prior_gen": {}}),
    "50": ("33 з напрямком основи лише за хордою Ar → Ba (Н3 а) — порівняння для Н3 (в)", [_PRIOR_DATA, _CHORD],
           {"ar_prior_gen": {}}),
    "51": ("33 без запобіжника — знято апріорним (Н2, як було б після підтвердження)", [_PRIOR_DATA, _LIFT],
           {"ar_prior_gen": {}}),
    "52": ("51, генератор +1 SD, ×1,5 (хибне апріорне)", [_PRIOR_DATA, _LIFT],
           {"ar_prior_gen": {"shift_sd": 1.0, "width": 1.5}}),
    "53": ("51, генератор −1 SD, ×1,5 (хибне апріорне)", [_PRIOR_DATA, _LIFT],
           {"ar_prior_gen": {"shift_sd": -1.0, "width": 1.5}}),
    "54": ("31 з апріорним з даних (позначений бік і напрямок основи за Н3 в), генератор — той самий розподіл",
           [_PRIOR_DATA, _MARK_LIFTS], {**_PSI_GROUP, "mark_side": True, "ar_prior_gen": {}}),
    "55": ("54 з рівномірним апріорним (напрямок — хорда) — порівняння для Н3 біля Ba", [_MARK_LIFTS],
           {**_PSI_GROUP, "mark_side": True, "ar_prior_gen": {}}),
    # О3: is the bias of the shift far from Ba the curvature of the contours (the module takes them straight)? The same
    # groups with straight contours; and the marked ones by the same split (the share of draws the module would have
    # had without the mark — the journal's shadow run, О2 а)
    "56": ("42 з прямими контурами гілки й основи (О3: чи зміщення далеко від Ba — від кривизни)", [_PRIOR_DATA, _LIFT],
           {**_PSI_GROUP, "ar_prior_gen": {}, "curved_ar": False}),
    "57": ("54 з прямими контурами гілки й основи (О3: позначені — той самий стандарт)", [_PRIOR_DATA, _MARK_LIFTS],
           {**_PSI_GROUP, "mark_side": True, "ar_prior_gen": {}, "curved_ar": False}),
    # О2 (а): the journal on the whole population with every single contour of Ar marked (its mark is right) — does
    # it find a wrong prior (59, 60), and what it reports when the prior is right (58); as decided (П1 а — the mark
    # does not lift the safeguard; П2 б — the uncertain marks recorded with the side by the sign)
    "58": ("33 з позначеним боком (Л6) на всій сукупності — журнал апріорного (О2 а); генератор — той самий розподіл",
           [_PRIOR_DATA], {"mark_side": True, "ar_prior_gen": {}}),
    "59": ("58, генератор +1 SD, ×1,5 (хибне апріорне: чи помітить журнал)", [_PRIOR_DATA],
           {"mark_side": True, "ar_prior_gen": {"shift_sd": 1.0, "width": 1.5}}),
    "60": ("58, генератор −1 SD, ×1,5 (хибне апріорне)", [_PRIOR_DATA],
           {"mark_side": True, "ar_prior_gen": {"shift_sd": -1.0, "width": 1.5}}),
    # О3: where the bias far from Ba comes from, if not from the curvature — Ar's half-width (the module takes its
    # mean) and the natural asymmetry, each taken away in turn on the straight contours of 56
    "61": ("56, h Ar фантома рівно середнє модуля (без розкиду h) — О3: звідки зміщення далеко від Ba",
           [_PRIOR_DATA, _LIFT], {**_PSI_GROUP, "ar_prior_gen": {}, "curved_ar": False, "ar_h_at_mean": True}),
    "62": ("56 без природної асиметрії (0 мм) — О3", [_PRIOR_DATA, _LIFT],
           {**_PSI_GROUP, "ar_prior_gen": {}, "curved_ar": False, "asym_max_mm": 0.0}),
    "63": ("56 без розкиду h Ar і без асиметрії — О3", [_PRIOR_DATA, _LIFT],
           {**_PSI_GROUP, "ar_prior_gen": {}, "curved_ar": False, "ar_h_at_mean": True, "asym_max_mm": 0.0}),
    # О3: the groups above are by the TRUE |ψ|; the clinic sees the estimated one — the whole population (|ψ| 0–8°),
    # one contour of Ar always, the safeguard lifted by the prior, grouped by the estimated |ψ| (the marked: 58)
    "64": ("вся сукупність, лише один контур Ar, запобіжник знято апріорним — групи за ОЦІНЕНОЮ ψ, як її судить "
           "запобіжник (О3)",
           [_PRIOR_DATA, _LIFT], {"ar_single": True, "ar_prior_gen": {}}),
}
PRIOR_VARIANTS = {k for k, v in COVERAGE_VARIANTS.items() if "ar_prior_gen" in v[2] or _PRIOR_DATA in v[1]}


def _variant_cfg(root: Path, edits, tmp: Path, extra: dict | None = None):
    import shutil

    import yaml

    from .config import follow_register, load_config

    dst = tmp / "configs"
    shutil.copytree(root, dst)
    for rel, src in (extra or {}).items():               # М2: a prior file copied in (part of the hash)
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst / rel)
    for rel, path, value in edits:
        f = dst / rel
        d = yaml.safe_load(f.read_text(encoding="utf-8"))
        cur = d
        for k in path[:-1]:
            cur = cur[k]
        cur[path[-1]] = value
        f.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
        # аудит 17.11, P2-09: a comparison variant changes decided numbers on purpose (the former bands of З1 …) — the
        # register of the copy follows, as a new decision would; the shipped register stays as it is
        follow_register(dst, rel)
    return load_config(dst)


def _prior_meta(path: Path) -> dict:
    from .ar_prior import load_prior

    pr = load_prior(path)
    a_ = pr.spec["ar"]
    return {"file": path.name, **pr.summary(), "r_at_predictor_mean": a_["r_at_predictor_mean"],
            "radial_sd_at_predictor_mean": a_["radial_sd_at_predictor_mean"]}


def cmd_coverage(args) -> int:
    """З1, И1: coverage of the 95 % intervals on noisy 3D phantoms, for the rules in force and their alternatives.
    М2: the variants with the prior from data (PRIOR_VARIANTS) take the file of ar_shift.midpoint_prior_file — or
    ``--prior-file`` (copied into their configs, so that it is part of their hash)."""
    import shutil
    import tempfile

    from .validation import coverage, coverage_doc, markdown

    cfg = _cfg(args)
    if args.from_json:                          # write the doc from a saved run, without running again
        saved = json.loads(Path(args.from_json).read_text(encoding="utf-8"))
        results, labels, meta = saved["results"], saved["labels"], saved["meta"]
    else:
        ids = args.variants or list(COVERAGE_VARIANTS)
        results, labels = {}, {}
        meta = {"n": args.n, "seed": args.seed, "sigma_mm": args.sigma_mm, "samples": args.samples,
                "version": __version__}
        prior_src = None
        if any(v in PRIOR_VARIANTS for v in ids):
            prior_src = Path(args.prior_file) if args.prior_file else \
                Path(cfg.root) / str((cfg.geometry.get("ar_shift") or {}).get("midpoint_prior_file") or "")
            if not prior_src.is_file() and not args.variants:
                # all variants asked for and no prior from data yet: the rest are run (огляд М, m6 c)
                ids = [v for v in ids if v not in PRIOR_VARIANTS]
                print(f"[!] немає {prior_src}: варіанти з апріорним з даних ({', '.join(sorted(PRIOR_VARIANTS, key=int))}) "
                      "пропущено — `dentalceph ar-prior-fit --cl-detection train-gt.json` або --prior-file")
                prior_src = None
            elif not prior_src.is_file():
                print(f"[помилка] варіанти з апріорним з даних ({', '.join(sorted(set(ids) & PRIOR_VARIANTS))}): немає "
                      f"{prior_src} — `dentalceph ar-prior-fit --cl-detection train-gt.json` або --prior-file")
                return 2
            if prior_src is not None:
                try:
                    meta["prior"] = _prior_meta(prior_src)
                except (ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError) as e:
                    # аудит 17.11, P3-05; огляд 25.11, № 16: файл, який не читається, — повідомлення, не traceback
                    print(f"[помилка] апріорне з даних не прочитано ({type(e).__name__}): {e} — створіть файл знову: "
                          "`dentalceph ar-prior-fit --cl-detection train-gt.json`")
                    return 2
        for vid in ids:
            label, edits, ph_kw = COVERAGE_VARIANTS[vid]
            with tempfile.TemporaryDirectory() as td:
                ed = list(edits)
                if vid in PRIOR_VARIANTS and args.prior_file:
                    ed.append(("geometry.yaml", ["ar_shift", "midpoint_prior_file"], "priors/_coverage_prior.yaml"))
                cfg_v = _variant_cfg(Path(cfg.root), ed, Path(td),
                                     extra={"priors/_coverage_prior.yaml": prior_src}
                                     if (vid in PRIOR_VARIANTS and args.prior_file) else None) if ed else cfg
                results[vid] = coverage(cfg_v, n=args.n, seed=args.seed, sigma_mm=args.sigma_mm,
                                        samples=args.samples, workers=args.workers, **ph_kw)
            labels[vid] = label
            print(f"[ok] {vid} ({label}): усі виміри разом — {results[vid]['pooled']:.1%} ({args.n} фантомів)")
        if args.json:
            Path(args.json).write_text(json.dumps({"results": results, "labels": labels, "meta": meta},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    bias = None
    if args.bias_from:                          # И1: a larger run of one variant — bias and width per measure
        b = json.loads(Path(args.bias_from).read_text(encoding="utf-8"))
        vid = next(iter(b["results"]))
        bias = {"result": b["results"][vid], "label": b["labels"][vid], "meta": b["meta"], "id": vid}
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        old = out.read_text(encoding="utf-8") if out.exists() else None
        out.write_text(coverage_doc(cfg, results, labels, meta["n"], meta["seed"], meta["sigma_mm"], meta["samples"],
                                    keep=old, bias=bias, prior_meta=meta.get("prior")), encoding="utf-8")
        print(f"[ok] {args.out}")
    else:
        print(markdown(cfg, results, labels=labels))
    return 0


def cmd_device_g(args) -> int:
    """К5: g of one device from the ceph JSON of its images — the product of their likelihoods of g on one grid
    [0, 1]² (rotation.g_estimate.components), one D for the device (its profile: --source-distance-mm)."""
    from .device_prior import DeviceGError, build
    from .geometry.doubling import combine_g

    cfg = _cfg(args)
    ests, skipped, docs = [], [], []
    for f in args.results:
        doc = json.loads(Path(f).read_text(encoding="utf-8"))
        docs.append(doc)
        ge = (doc.get("rotation") or {}).get("g_estimate") or {}
        # the whole likelihood of every combination of sides (К5), else what an older file has
        est = ge if ge.get("components") else ge.get("unconstrained")
        (ests.append(est) if est else skipped.append(f))
    keys = {(d_.get("image") or {}).get("device_key") for d_ in docs}
    if len(keys) > 1:                   # Л5: «лише одного апарата» — тепер перевіряється за ключем апарата
        print("[помилка] знімки різних апаратів: ключі апарата різні або частина знімків без ключа — device-g лише "
              "для одного апарата")
        return 2
    dd = cfg.geometry["projection"]["source_to_midsagittal_mm"]
    known = args.source_distance_mm is not None
    kw = {"d_range_mm": None if known else dd["unknown_range"],
          "ambiguity": float(cfg.geometry.get("ambiguity_delta_chi2", 4.0)),
          "determined_max_width": float(cfg.geometry["projection"]["g"].get("device_determined_max_width", 0.5))}
    res = combine_g(ests, d_device_mm=args.source_distance_mm if known else float(dd["deterministic"]),
                    d_known=known, **kw)
    res["files"] = len(args.results)
    res["without_estimate"] = skipped
    res["device_key"] = next(iter(keys)) if keys else None
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if keys == {None}:      # огляд кроку 3 (6): растри чи результати до схеми 1.12 — перевірити нічим (після JSON)
        print("[!] у знімків немає ключа апарата (растри чи результати до схеми 1.12): device-g не може перевірити, що "
              "всі вони з одного апарата, — переконайтеся самі; measure --device-g з таким файлом позначить "
              "device_g_prior_device_unverified")
    if args.write and ests and res["value"][0] is not None:
        try:
            dev = build(docs, res["d_device_mm"], known, kw)
        except DeviceGError as e:
            print(f"[помилка] {e}")
            return 2
        Path(args.write).parent.mkdir(parents=True, exist_ok=True)
        Path(args.write).write_text(json.dumps(dev, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"  файл апарата для апріорного g (Л5): {args.write} — знімків {len(dev['entries'])}; "
              "dentalceph measure … --device-g цей файл")
        if dev["summary"]["duplicates_skipped"]:
            print(f"  той самий знімок кілька разів — повторів пропущено: {dev['summary']['duplicates_skipped']}")
        if len(dev["entries"]) != res["n"]:
            print("  у файлі — лише знімки з повною правдоподібністю g (К5, з 0.6.0); його підсумок — за ними")
    if not ests or res["value"][0] is None:
        print("[!] жоден файл не має правдоподібності g (потрібні щонайменше дві пари контурів з відомою h)")
        return 1
    for j, ax in enumerate(("x (стовпці)", "y (рядки)")):
        det = "" if res["determined"][j] else (f" — НЕ визначено (95 % інтервал ширший за "
                                               f"{res['determined_max_width']:g}; для U(0, 1) — 0,95)")
        dtxt = ""
        if res["value_range_d"][j] is not None:
            lo_, hi_ = res["value_range_d"][j]
            dtxt = f"; з невідомим D ({res['d_factor_range'][0]:.3f}…{res['d_factor_range'][1]:.3f}) — {lo_:.3f}…{hi_:.3f}"
        print(f"  g_{ax}: {res['value'][j]:.3f} (середнє {res['mean'][j]:.3f} ± {res['sd'][j]:.3f}, 95 % "
              f"{res['ci95'][j][0]:.3f}…{res['ci95'][j][1]:.3f}{dtxt}), знімків з інформацією {res['n_axis'][j]}{det}")
    print(f"  D апарата: {res['d_device_mm']:g} мм ({'профіль' if known else 'невідоме, за замовчуванням'}). Лише для "
          "знімків одного апарата; значення для configs/geometry.yaml (projection.g) підтверджує лікар.")
    return 0


def cmd_device_aspect(args) -> int:
    """Р14 (в) для апарата: відношення кроків «кульки олив / теги» по знімках одного апарата — середнє з 95 %
    інтервалом; стабільно ≠ 1 (чи ≠ поправці, що вже діє) — рядки для профілю (пише лікар, з підтвердженням)."""
    from .device_aspect import MIN_IMAGES, DeviceAspectError, pool, profile_snippet

    docs, skipped = [], 0
    for f in args.results:
        try:
            d = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            d = None
        if not isinstance(d, dict) or "schema_version" not in d or not isinstance(d.get("scale"), dict):
            skipped += 1                         # not a result of measure (e.g. a saved summary of this command)
            continue
        docs.append(d)
    if skipped:
        print(f"[!] {skipped} файл(ів) — не результати measure (чи не читаються): пропущено")
    try:
        res = pool(docs)
    except DeviceAspectError as e:
        print(f"[помилка] {e}")
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if res["device_key"] is None:
        print("[!] у знімків немає ключа апарата (растри чи результати до схеми 1.12): що всі вони з одного апарата, "
              "перевірити нічим — переконайтеся самі")
    if res["duplicates"]:
        print(f"[!] той самий знімок кілька разів — враховано один раз ({res['duplicates']} повторів пропущено)")
    if res["excluded_not_device_export"]:
        print(f"[!] {res['excluded_not_device_export']} знімків не враховано: плівка, ТРГ з КПКТ чи масштаб, виміряний "
              "на знімку, — відоме відношення там не з тегів апарата")
    if not res["images"]:
        print("[!] жоден знімок не має звірки кульок олив з тегами (потрібні теги відношення кроків і кульки, що його "
              "дають: дві кульки чи одна з відомим однаковим g)")
        return 1
    if res["ci95"] is None:
        print(f"  кульки / теги: {res['ratio']:.4f} — один знімок, інтервалу немає")
        return 0
    lo, hi = res["ci95"]
    print(f"  кульки / теги (без поправки): {res['ratio']:.4f} (95 % {lo:.4f}–{hi:.4f}), знімків {res['images']}, з "
          f"позначкою розбіжності {res['flagged_images']}; розкид між знімками χ²/ст. св. {res['chi2_per_dof']:.2f}")
    checks = res["correction_checks"] or []
    if res["images"] < MIN_IMAGES:
        print(f"  [!] знімків менше {MIN_IMAGES}: за оцінкою лікаря середнє 10–20 знімків відоме до 0,3–0,6 % — "
              "накопичуйте далі; рядків для профілю не друкую")
        return 0
    for c in checks:
        verdict = ("інтервал її містить — поправка підтверджується" if c["consistent"]
                   else "інтервал її не містить — поправка не відповідає знімкам")
        print(f"  поправка профілю {c['value']:.4f} (вісь {c['axis']}) у {c['images']} знімках: {verdict}")
    if checks and all(c["consistent"] for c in checks):
        return 0
    if checks and not res["differs"]:
        print("  95 % інтервал містить 1: теги, схоже, правильні — поправку з профілю, з вашого підтвердження, варто "
              "прибрати (docs/devices.md, Р14)")
    elif checks:
        print("  Нове значення поправки (заміняє чинне, а не множиться на нього) — з вашого підтвердження, у профіль "
              "апарата (docs/devices.md, Р14):")
        print(profile_snippet(res))
    elif res["differs"]:
        print("  Відношення стабільно відрізняється від тегів (95 % інтервал не містить 1) — властивість апарата чи "
              "експорту. З вашого підтвердження його можна записати в профіль апарата (docs/devices.md, Р14):")
        print(profile_snippet(res))
    else:
        print("  95 % інтервал містить 1 — відмінності від тегів не видно; поправка профілю не потрібна")
    return 0


def cmd_prior_journal(args) -> int:
    """О2 (а): the journal of the prior from data — the ``doubling.Ar.prior_check`` records of the case outputs (the
    cases with a Л6 mark) summed up, with the clinician's rule (ar_shift.prior_check)."""
    from .measure import _prior_identity
    from .prior_journal import JournalError, by_prior, read_records, summarize

    cfg = _cfg(args)
    ars = cfg.geometry.get("ar_shift") or {}
    pc_ = ars.get("prior_check") or {}
    n_conf, max_w = int(pc_.get("confident_cases", 100)), int(pc_.get("max_wrong", 5))
    thr = float(ars.get("other_side_min_probability", 0.025))
    try:
        recs = read_records(args.results, ar_code=(ars.get("ramus") or ["Ar"])[0])
    except (FileNotFoundError, JournalError) as e:
        print(f"[помилка] {e}")
        return 2
    timed = sum(1 for r in recs if r.get("recorded_at") or r.get("first_recorded_at"))
    if timed:
        # Р17: outputs of measure before 0.11.0.dev14 carry the date and time of their record
        print(f"[!] {timed} записів журналу — з датою й часом (вихід measure до 0.11.0.dev14): перерахуйте ці випадки "
              "measure — номер запису замість часу, і дати у знеособленій теці не лишиться")
    # огляд О (M3): the rule is for one prior — that of these configs when they use one from data (else the prior of
    # the latest record); records of another prior are left out, and said so
    groups = by_prior(recs)
    cur = _prior_identity(cfg)["file_sha256"] if getattr(cfg, "ar_prior", None) is not None else \
        ((recs[-1].get("prior") or {}).get("file_sha256") if recs else None)
    mine = groups.get(cur, [])
    res = summarize(mine, n_conf, max_w)
    res["prior"] = (mine[-1].get("prior") if mine else None) or {"file_sha256": cur}
    res["other_priors"] = {str(k_): len(v_) for k_, v_ in groups.items() if k_ != cur}
    if args.json:
        Path(args.json).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    pr_ = res["prior"]
    print(f"Апріорне журналу: {pr_.get('file') or '—'} (sha256 {str(pr_.get('file_sha256') or '—')[:12]}…)"
          + ("; СИНТЕТИЧНЕ — лише механіка" if pr_.get("synthetic") else ""))
    if res["other_priors"]:
        print("  [!] записи іншого апріорного не враховано: " + ", ".join(
            f"{k_[:12] if k_ != 'None' else 'невідоме'} — {v_}" for k_, v_ in res["other_priors"].items()))
    r_ = res["rule"]
    print(f"Записів журналу (бік відомий з позначки Л6; з непевною позначкою — за знаком, П2 б): {res['records']}; "
          f"показано б без позначки: "
          f"{res['shown_without_mark']}; бік вибрало апріорне: {res['prior_chose']} (хибно "
          f"{res['prior_chose_wrong']}); впевнених (без позначки — одне значення): {res['confident']} (хибно "
          f"{res['confident_wrong']}).")
    un_ = res["uncertain_marks"]
    if un_["records"] or res["hidden_with_mark"]:
        print(f"  З них з позначкою, якої у виводі не враховано (бік контуру непевний — здебільшого мала ротація; бік "
              f"— за знаком, П2 б): {un_['records']}, впевнених {un_['confident']} (хибно {un_['confident_wrong']}) — "
              f"хибний тут може бути помилкою самої позначки, тож частка — верхня межа; Ar з урахованою позначкою "
              f"приховано запобіжником (П1 а): {res['hidden_with_mark']}.")
    print(f"Правило (О2): перші {n_conf} впевнених, ≥ {max_w + 1} хибних — апріорне не відповідає пацієнтам. "
          f"Оцінено {r_['evaluated']}, хибних {r_['wrong']}"
          + (f" (з непевною позначкою — {r_['wrong_uncertain_marks']})" if r_["wrong_uncertain_marks"] else "") + ".")
    if r_["verdict"] == "failed":
        print(f"  [!] {r_['wrong']} хибних — апріорне не відповідає вашим пацієнтам: (б) — розширити апріорне так, щоб "
              f"частка хибних серед впевнених у журналі стала ≤ {100 * thr:g} %, і перевіряти далі; "
              "other_side_with_prior лишається always.")
    elif r_["verdict"] == "passed":
        print(f"  [ok] Не більше {max_w} хибних зі {n_conf}: можна перейти на правило Н5 (ar_shift.other_side_with_prior:"
              " threshold) — рішення лікаря.")
    else:
        print(f"  Ще збирається: {r_['evaluated']} з {n_conf} впевнених; доти other_side_with_prior: always (О2 в).")
    oc_ = res["operating_characteristics"]
    print(f"  Правило виявить частку хибних 10 % з імовірністю {100 * oc_['0.1']:.0f} %, 5 % — {100 * oc_['0.05']:.0f} %; "
          f"за 2,5 % хибна тривога — {100 * oc_['0.025']:.0f} %. З детектором (етап 3) частка — верхня межа: похибка "
          "апріорного плюс похибка детектора. Порядок — за номером запису (Р17: номери — у межах теки виходів); випадок, "
          "виміряний знову, замінює свій запис і зберігає своє місце.")
    return 0


def cmd_ar_prior_fit(args) -> int:
    """М2: the prior of the mid-sagittal Ar from CL-Detection 2023 (train-gt.json) — or, for the tests and the check
    of the mechanics only, from the anatomy of the phantoms (--synthetic)."""
    from . import ar_prior as A

    numbers = dict(A.CL_DETECTION_NUMBERS)
    for item in args.numbers or []:
        k_, _, v_ = item.partition("=")
        if k_ not in numbers or not v_.isdigit():
            print(f"[помилка] --numbers: {item!r} — очікується, наприклад, Ba=27 (S, N, Ar, Co, Ba)")
            return 2
        numbers[k_] = int(v_)
    if args.cl_detection:
        records, source = A.read_cl_detection(args.cl_detection, numbers)
        synthetic, header = False, A.DATA_HEADER
        default_out = "priors/ar_cl_detection.yaml"
    else:
        records = A.synthetic_records(args.synthetic, args.seed)
        source = {"dataset": f"синтетичні трасування модуля (phantoms.random_tracing), seed {args.seed}",
                  "licence": None, "use": "лише тести й перевірка механіки М2"}
        synthetic, header, numbers = True, A.SYNTHETIC_HEADER, None
        default_out = "priors/ar_synthetic.yaml"
    try:
        spec = A.fit(records, source, synthetic=synthetic, numbers=numbers)
    except ValueError as e:
        print(f"[помилка] {e}")
        return 2
    out = Path(args.out) if args.out else Path(_cfg(args).root) / default_out
    A.write_prior(spec, out, header)
    rm, ar_ = spec["r_marginal"], spec["ar"]
    sel = spec["selection"]
    print(f"[ok] {out}: {spec['source']['n_images']} знімків (виключено {spec['source']['n_excluded']})")
    print(f"  r = |Ar−Ba|/|S−Ba|: {rm['mean']:.3f} ± {rm['sd']:.3f}; двовимірне умовне (Н6) — уздовж променя від Ba "
          f"SD {ar_['radial_sd_at_predictor_mean']:.3f}, залишок у системі S–Ba {ar_['residual_sd_frame'][0]:.3f} / "
          f"{ar_['residual_sd_frame'][1]:.3f}")
    names_uk = {"N_S_Ba_deg": "кут N–S–Ba", "SN_over_SBa": "|S–N|/|S–Ba|"}
    print("  предиктори: " + (", ".join(names_uk[n_] for n_ in sel["chosen"]) or "без предикторів")
          + f" — {sel['rule']}")
    for c_ in sel.get("candidates") or []:
        print(f"    {', '.join(names_uk[n_] for n_ in c_['names']) or 'без предикторів'}: перехресна "
              f"{c_['cv_mean']:.3f} ± {c_['cv_se']:.3f}"
              + (f"; по апаратах {c_['lodo_mean']:.3f} ± {c_['lodo_se']:.3f}" if "lodo_mean" in c_ else ""))
    if sel.get("devices_note_uk"):
        print(f"  {sel['devices_note_uk']}")
    cd = spec["checks"].get("co_direction") or {}
    if cd:
        print(f"  Co від Ar (медіана, частки |S–Ba|): уздовж S→N {cd['co_minus_ar_forward_median']:+.3f}, угору "
              f"{cd['co_minus_ar_up_median']:+.3f}; Co попереду Ar у {100 * cd['share_co_in_front_of_ar']:.0f} %")
    co = spec.get("co_model")
    if co:
        c_ = co["coef"]
        p_ = len(sel["chosen"])
        print(f"  Co з двома контурами: коефіцієнти при Co — x {c_[0][1 + p_]:.2f}, y {c_[1][2 + p_]:.2f}; залишок "
              f"{co['residual_cov'][0][0] ** 0.5:.3f} / {co['residual_cov'][1][1] ** 0.5:.3f} (частки |S–Ba|, n {co['n']})")
    if synthetic:
        print("  СИНТЕТИЧНЕ — лише тести й перевірка механіки; для знімків не годиться")
    else:
        print("  CC BY-NC-ND 4.0 — лише особистий некомерційний конвеєр; числа — verify, використання "
              "(ar_shift.midpoint_prior: data) — рішення лікаря")
    return 0


def cmd_docs(args) -> int:
    from .docs_gen import write_docs

    cfg = _cfg(args)
    for p in write_docs(cfg, args.out):
        print(f"[ok] {p}")
    return 0


def cmd_annotator(args) -> int:
    from .annotator import write_html

    p = write_html(_cfg(args), args.out)
    print(f"[ok] {p.name}: відкрийте в браузері (Chrome, Edge чи Safari) — вид знімка й файл точок відкриваються в ньому; "
          "мережі сторінка не використовує й нічого не зберігає в браузері (docs/annotator.md)")
    return 0


def cmd_device_prior_check(args) -> int:
    """Л5 (етап 2, крок 3): the device prior of g on phantoms — docs/devices.md, «Перевірка на фантомах»."""
    from .validation import device_prior_check

    cfg = _cfg(args)
    try:
        g = tuple(float(x) for x in args.g.split(","))
        assert len(g) == 2 and all(0.0 <= x <= 1.0 for x in g)
    except (ValueError, AssertionError):
        print("[помилка] --g: два числа 0…1 через кому, напр. 0.3,0.8")
        return 2
    if min(args.n_device, args.n_test, args.n_other) < 1 or args.source_distance_mm <= 0 or args.sigma_mm <= 0:
        print("[помилка] --n-device, --n-test, --n-other — щонайменше 1; D і σ — додатні")
        return 2
    res = device_prior_check(cfg, g=g, n_device=args.n_device, n_test=args.n_test, n_other=args.n_other,
                             d_mm=args.source_distance_mm, sigma_mm=args.sigma_mm, samples=args.samples)
    text = json.dumps(res, ensure_ascii=False, indent=1)
    print(text)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    return 0


def cmd_ear_rods_check(args) -> int:
    """Етап 2, крок 4: мітки олив на фантомах — docs/ear_rods.md, «Перевірка на фантомах»."""
    from .validation import ear_rods_check

    cfg = _cfg(args)
    import math as _m
    reals = [args.edge_sd_px, args.ball_mm, args.offset_sd_mm, args.sigma_mm, args.ring_mm, args.tilt_sd_deg]
    if args.tag_error_rel is not None:
        reals.append(args.tag_error_rel)
    if (not all(_m.isfinite(x) for x in reals) or args.n < 1 or args.n_points < 6 or args.edge_sd_px <= 0
            or args.ball_mm <= 0 or args.offset_sd_mm < 0 or args.tilt_sd_deg < 0 or args.samples < 1
            or args.sigma_mm <= 0
            or args.ring_mm <= 0 or (args.shape == "ring_ball" and args.ring_mm <= args.ball_mm)
            or args.tag_error_rel is not None and not (args.tag_error_rel > -1.0 and args.tag_error_rel != 0.0)):
        print("[помилка] числа скінченні; --n ≥ 1, --n-points ≥ 6, --samples ≥ 1, --edge-sd-px, --ball-mm, --ring-mm "
              "і --sigma-mm додатні, --offset-sd-mm і --tilt-sd-deg ≥ 0, --tag-error-rel > −1 і не 0; для ring_ball "
              "кільце більше за кульку")
        return 2
    res = ear_rods_check(cfg, n=args.n, offset_sd_mm=args.offset_sd_mm, shape=args.shape, n_points=args.n_points,
                         edge_sd_px=args.edge_sd_px, ball_mm=args.ball_mm, samples=args.samples,
                         sigma_mm=args.sigma_mm, seed=args.seed, ring_mm=args.ring_mm,
                         tag_error_rel=args.tag_error_rel, tilt_sd_deg=args.tilt_sd_deg)
    text = json.dumps(res, ensure_ascii=False, indent=1)
    print(text)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    return 0


def cmd_ruler_check(args) -> int:
    """Р18: перевірка лінійки на фантомах — docs/annotator.md, «Лінійка: перевірка на фантомах»."""
    from .validation import ruler_check

    cfg = _cfg(args)
    import math as _m
    reals = [args.spacing_mm, args.step_mm] + list(args.click_sd_px)
    if args.level is not None:
        reals.append(args.level)
    if args.click_sigma_px is not None:
        reals.append(args.click_sigma_px)
    if (not all(_m.isfinite(x) for x in reals) or args.n < 1 or args.spacing_mm <= 0 or args.step_mm <= 0
            or any(x < 0 for x in args.click_sd_px) or any(k < 2 or k > 64 for k in args.ticks)
            or args.level is not None and not 0.5 <= args.level < 1
            or args.click_sigma_px is not None and args.click_sigma_px <= 0):
        print("[помилка] числа скінченні; --n ≥ 1, --spacing-mm і --step-mm додатні, --click-sd-px ≥ 0, "
              "--ticks від 2 до 64, --level 0,5…1 (без 1), --click-sigma-px додатне")
        return 2
    res = ruler_check(cfg, n=args.n, seed=args.seed, spacing_mm=args.spacing_mm, click_sd_px=tuple(args.click_sd_px),
                      tick_counts=tuple(args.ticks), step_mm=args.step_mm, level=args.level,
                      click_sigma_px=args.click_sigma_px)
    text = json.dumps(res, ensure_ascii=False, indent=1)
    print(text)
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    return 0


def cmd_single_contour_check(args) -> int:
    """Аудит 17.11, P1-01: виміри з одноконтурними двобічними точками без σ точок — на фантомах (docs/coverage.md)."""
    from .validation import single_contour_check, single_contour_markdown

    cfg = _cfg(args)
    import math as _m
    if (args.n < 1 or not all(_m.isfinite(x) and x >= 0 for x in args.noise_mm) or not 0.0 <= args.p_two <= 1.0
            or not (_m.isfinite(args.rot_max_deg) and 0.0 <= args.rot_max_deg <= 45.0)):
        print("[помилка] --n ≥ 1; --noise-mm — скінченні числа ≥ 0; --p-two від 0 до 1; --rot-max-deg від 0 до 45")
        return 2
    res = single_contour_check(cfg, n=args.n, seed=args.seed, noise_mm=tuple(args.noise_mm), p_two=args.p_two,
                               rot_max_deg=args.rot_max_deg, asym_model=args.asym_model)
    print(single_contour_markdown(res))
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


def cmd_import(args) -> int:
    from .deid import PENDING_DIR, DeidError, import_images
    from .devices import DeviceError, load_profiles

    cfg = _cfg(args)
    band = tuple(cfg.geometry.get("pixel_spacing_to_imager_ratio") or (1.08, 1.16))
    try:
        profiles = load_profiles(cfg.root, band)
        s = import_images(args.src, args.dst, args.ids, private_csv=args.private, pairs_csv=args.pairs,
                          magnification_band=band, dry_run=args.dry_run, profiles=profiles, device=args.device)
    except (DeidError, DeviceError) as e:
        print(f"[помилка] {e}")
        return 2
    except Exception as e:                                  # noqa: BLE001 — its text may hold a path: the type only
        print(f"[помилка] імпорт зупинено: {type(e).__name__} (подробиць не показано — у них бувають назви файлів)")
        return 2
    skips = ", ".join(f"{k} — {v}" for k, v in sorted(s["skips"].items()))
    print(f"{'План — імпортувати' if args.dry_run else 'Імпортовано'}: {s['imported']}; уже імпортовано: {s['already']}; "
          f"рядків маніфесту {'відновити' if args.dry_run else 'відновлено'}: {s['restored']}; "
          f"пропущено: {s['skipped']}{' (' + skips + ')' if skips else ''}; помилок: {s['errors']}.")
    if s["imported"] and not args.dry_run:
        print(f"Копії — у {PENDING_DIR}/ поруч з ids.csv (у клініці): перегляньте кожну й підтвердьте вшитий текст "
              "(dentalceph redact … --no-text або --regions) — лише тоді вони перейдуть до спільної теки. Назви "
              "файлів і справ — у ceph_private.csv (лишається в клініці).")
    return 1 if s["errors"] else 0


def cmd_redact(args) -> int:
    from .deid import DeidError, redact

    doc = None
    try:
        if args.regions:
            try:
                doc = json.loads(Path(args.regions).read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                print("[помилка] файл областей не прочитано (очікується JSON, schema/redaction.schema.json)")
                return 2
        redact(args.dst, args.name, args.ids, regions_doc=doc, no_text=args.no_text, by=args.by)
    except DeidError as e:
        print(f"[помилка] {e}")
        return 2
    except Exception as e:                                  # noqa: BLE001 — its text may hold a path: the type only
        print(f"[помилка] перевірку не завершено: {type(e).__name__} (подробиць не показано — у них бувають назви "
              "файлів)")
        return 2
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="dentalceph", description="Аналіз бокової ТРГ (dental-ceph). "
                                 "Результат — для підтвердження лікарем.")
    ap.add_argument("--version", action="version", version=f"dental-ceph {__version__}")
    ap.add_argument("--config", default=None, help="тека configs/ (за замовчуванням — з пакета)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("check-config", help="перевірити узгодженість configs/")
    p.set_defaults(func=cmd_check_config)

    p = sub.add_parser("measure", help="точки → виміри, норми, інтервали → ceph/<ID>_<знімок>.json")
    p.add_argument("landmarks", help="файл точок (schema/landmarks.schema.json)")
    p.add_argument("--out", default=".", help="тека результату (буде створено ceph/)")
    p.add_argument("--report", default="mvp", help="набір звіту з configs/analyses (mvp)")
    p.add_argument("--norms", default=None, help="набір норм (за замовчуванням — default: true)")
    p.add_argument("--sigma-mm", type=float, default=None,
                   help="похибка всіх точок, мм (для дослідів; інакше — з uncertainty.yaml)")
    p.add_argument("--samples", type=int, default=None, help="кількість вибірок Монте-Карло")
    p.add_argument("--device-g", default=None,
                   help="файл апарата (dentalceph device-g … --write): апостеріорне g решти його знімків — апріорне g "
                        "цього знімка (Л5)")
    p.set_defaults(func=cmd_measure)

    p = sub.add_parser("sensitivity", help="таблиця чутливості вимірів до похибки точок на 1 мм")
    p.add_argument("--landmarks", default=None, help="файл точок (за замовчуванням — типовий фантом)")
    p.add_argument("--top", type=int, default=3)
    p.add_argument("--out", default=None, help="записати Markdown")
    p.set_defaults(func=cmd_sensitivity)

    p = sub.add_parser("phantom", help="синтетичне трасування у форматі файлу точок")
    p.add_argument("--out", required=True, help="файл (або тека для --random)")
    p.add_argument("--case-id", default="PHANTOM1")
    p.add_argument("--spacing", type=float, nargs=2, default=[0.1, 0.1], metavar=("ROW", "COL"),
                   help="крок пікселя, мм: рядки, стовпці")
    p.add_argument("--mirrored", action="store_true", help="профіль ліворуч")
    p.add_argument("--sex", choices=["M", "F"], default=None)
    p.add_argument("--age", type=float, default=None)
    p.add_argument("--fop", choices=["PM1", "PM2"], default="PM1")
    p.add_argument("--pairs", action="store_true", help="два контури двобічних структур")
    p.add_argument("--rotation", type=float, default=0.0, help="поворот голови ψ для --pairs, градуси")
    p.add_argument("--tilt", type=float, default=0.0, help="нахил голови φ для --pairs, градуси")
    p.add_argument("--g", type=float, nargs=2, default=[1.0, 1.0], metavar=("GX", "GY"),
                   help="множники проєкції апарата для --pairs (1 — точкове джерело, 0 — вісь сканування)")
    p.add_argument("--source-distance", type=float, default=1440.0,
                   help="D, джерело → серединна площина, мм, для --pairs")
    p.add_argument("--random", type=int, default=0, help="N випадкових правдоподібних трасувань")
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(func=cmd_phantom)

    # argparse formats every help string with %: a literal % must be %% (otherwise `--help` itself fails)
    p = sub.add_parser("coverage", help="покриття 95 %% інтервалів на зашумлених 3D-фантомах (рішення З1)")
    p.add_argument("--n", type=int, default=1000, help="кількість фантомів")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--sigma-mm", type=float, default=0.5, help="шум точок фантома й σ для Монте-Карло, мм")
    p.add_argument("--samples", type=int, default=1000, help="вибірок Монте-Карло на фантом")
    p.add_argument("--workers", type=int, default=1, help="процесів")
    variants_help = "; ".join(f"{k} — {v[0]}" for k, v in COVERAGE_VARIANTS.items())
    p.add_argument("--variants", nargs="*", default=None, help="варіанти: " + variants_help.replace("%", "%%"))
    p.add_argument("--out", default=None, help="записати Markdown (docs/coverage.md)")
    p.add_argument("--json", default=None, help="записати повний результат JSON")
    p.add_argument("--from-json", default=None, help="не рахувати: Markdown із збереженого --json")
    p.add_argument("--bias-from", default=None,
                   help="JSON більшого прогону одного варіанта (--json): таблиця зміщення й ширини інтервалів (И1)")
    p.add_argument("--prior-file", default=None,
                   help="М2: файл апріорного Ar для варіантів з апріорним з даних (інакше — ar_shift.midpoint_prior_file)")
    p.set_defaults(func=cmd_coverage)

    p = sub.add_parser("ar-prior-fit", help="М2: апріорне положення Ar з CL-Detection 2023 (train-gt.json)")
    grp = p.add_mutually_exclusive_group(required=True)
    grp.add_argument("--cl-detection", default=None, help="train-gt.json набору CL-Detection 2023")
    grp.add_argument("--synthetic", type=int, default=None,
                     help="N синтетичних трасувань модуля — лише для тестів і перевірки механіки")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--numbers", nargs="*", default=None,
                   help="номери точок у наборі, якщо інші: S=1 N=2 Ar=19 Co=25 Ba=27")
    p.add_argument("--out", default=None, help="файл (за замовчуванням — configs/priors/…)")
    p.set_defaults(func=cmd_ar_prior_fit)

    p = sub.add_parser("device-g", help="g апарата з результатів його знімків (К5: добуток правдоподібностей на "
                                        "сітці 0…1, одне D на апарат)")
    p.add_argument("results", nargs="+", help="ceph/<ID>_<знімок>.json знімків одного апарата")
    p.add_argument("--source-distance-mm", type=float, default=None,
                   help="D апарата з його профілю, мм; без нього — 1440 мм, а невизначеність D — один раз на результат")
    p.add_argument("--write", default=None,
                   help="записати файл апарата (schema/device_g.schema.json) — апріорне g його нових знімків: "
                        "dentalceph measure … --device-g (Л5); тримати з результатами, не в git")
    p.set_defaults(func=cmd_device_g)

    p = sub.add_parser("device-aspect", help="Р14: відношення кроків «кульки олив / теги» по знімках одного апарата — "
                                             "середнє з 95 %% інтервалом і, коли воно стабільно ≠ 1, рядки для профілю")
    p.add_argument("results", nargs="+", help="ceph/<ID>_<знімок>.json знімків одного апарата")
    p.add_argument("--json", default=None, help="записати підсумок у файл JSON")
    p.set_defaults(func=cmd_device_aspect)

    p = sub.add_parser("ear-rods-check", help="етап 2, крок 4: мітки олив на фантомах — центральний промінь і "
                                              "відношення кроків з кульок проти Po + зсув і 1 : 1 (docs/ear_rods.md)")
    p.add_argument("--n", type=int, default=100, help="фантомів у кожній частині")
    p.add_argument("--offset-sd-mm", type=float, default=0.0, help="зсув осі олив від центрального променя, SD, мм")
    p.add_argument("--tilt-sd-deg", type=float, default=0.0,
                   help="нахил осі олив навколо її середини по кожній осі знімка, SD, градуси (Р15)")
    p.add_argument("--shape", choices=["ball", "ring", "ring_ball"], default="ball",
                   help="форма міток: дві кульки, два кільця чи кільце й кулька (Р13)")
    p.add_argument("--ring-mm", type=float, default=10.0, help="діаметр кільця фантома для ring_ball, мм")
    p.add_argument("--tag-error-rel", type=float, default=None,
                   help="Р14: ще й частина, де теги дають 1 : 1, а сітка розтягнута на 1 + це (напр. 0.03)")
    p.add_argument("--n-points", type=int, default=8, help="точок контуру на мітку")
    p.add_argument("--edge-sd-px", type=float, default=0.7, help="шум точок контуру, пікселі")
    p.add_argument("--ball-mm", type=float, default=6.0, help="діаметр мітки фантома, мм")
    p.add_argument("--sigma-mm", type=float, default=0.5, help="шум точок фантома й σ для Монте-Карло, мм")
    p.add_argument("--samples", type=int, default=1000, help="вибірок Монте-Карло")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--json", default=None, help="записати результат у файл JSON")
    p.set_defaults(func=cmd_ear_rods_check)

    p = sub.add_parser("ruler-check", help="Р18: лінійка назіон-упора на фантомах — хибні відмови перевірки поділок, "
                                           "пропущена поділка, клік на сусідню міліметрову, покриття σ, клас A "
                                           "(docs/annotator.md)")
    p.add_argument("--n", type=int, default=2000, help="лінійок у кожному рядку")
    p.add_argument("--spacing-mm", type=float, default=0.1, help="крок пікселя фантома (стовпці), мм")
    p.add_argument("--click-sd-px", type=float, nargs="+", default=[1.0, 1.5, 2.0],
                   help="справжній шум кліку фантома, пікселі (кілька значень)")
    p.add_argument("--ticks", type=int, nargs="+", default=[2, 3, 4, 5, 6, 8, 11],
                   help="скільки великих поділок підряд позначено (кілька значень)")
    p.add_argument("--step-mm", type=float, default=10.0, help="відстань між великими поділками, мм")
    p.add_argument("--level", type=float, default=None, help="рівень перевірки замість ruler.residual_check_level")
    p.add_argument("--click-sigma-px", type=float, default=None, help="σ кліку перевірки замість ruler.click_sigma_px")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--json", default=None, help="записати результат у файл JSON")
    p.set_defaults(func=cmd_ruler_check)

    p = sub.add_parser("single-contour-check",
                       help="аудит 17.11, P1-01: виміри з одноконтурними двобічними точками без σ точок на фантомах — "
                            "чи діапазон покриває правду й чи значення одного з боків ближче до неї (docs/coverage.md)")
    p.add_argument("--n", type=int, default=1000, help="фантомів на кожен рівень шуму")
    p.add_argument("--noise-mm", type=float, nargs="+", default=[0.0, 0.5], help="шум точок фантома, мм (кілька значень)")
    p.add_argument("--p-two", type=float, default=0.5, help="імовірність, що двобічну структуру обведено двома контурами")
    p.add_argument("--rot-max-deg", type=float, default=8.0, help="найбільша сумарна ротація фантома, градуси")
    p.add_argument("--asym-model", choices=("uniform", "sanders"), default="uniform",
                   help="природна асиметрія фантома: uniform — 0–3 мм у будь-який бік; sanders — з тими самими SD, що "
                        "припускає модуль")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--json", default=None, help="записати результат у файл JSON")
    p.set_defaults(func=cmd_single_contour_check)

    p = sub.add_parser("device-prior-check", help="Л5: апріорне g апарата на фантомах — покриття, |ψ|, конфлікти, "
                                                  "чужий файл апарата (docs/devices.md)")
    p.add_argument("--g", default="0.3,0.8", help="g апарата: g_x,g_y (0…1)")
    p.add_argument("--n-device", type=int, default=30, help="фантомів апарата для файлу")
    p.add_argument("--n-test", type=int, default=100, help="нових фантомів того самого апарата")
    p.add_argument("--n-other", type=int, default=40, help="фантомів іншого апарата (g дзеркально) з тим самим файлом")
    p.add_argument("--source-distance-mm", type=float, default=1500.0, help="D апарата, мм")
    p.add_argument("--sigma-mm", type=float, default=0.5, help="шум точок фантома й σ для Монте-Карло, мм")
    p.add_argument("--samples", type=int, default=1000, help="вибірок Монте-Карло")
    p.add_argument("--json", default=None, help="записати результат у файл JSON")
    p.set_defaults(func=cmd_device_prior_check)

    p = sub.add_parser("prior-journal", help="О2 (а): журнал апріорного Ar на випадках з позначкою Л6 — підсумок і "
                                             "правило 100 впевнених / ≥ 6 хибних")
    p.add_argument("results", nargs="+", help="ceph/<ID>_<знімок>.json або тека з ними — однієї теки виходів (Р17: "
                                              "номери записів — у межах теки)")
    p.add_argument("--json", default=None, help="записати підсумок у файл")
    p.set_defaults(func=cmd_prior_journal)

    p = sub.add_parser("docs", help="docs/landmarks.md, docs/measurements.md і docs/decisions.md з конфігурації")
    p.add_argument("--out", default="docs")
    p.set_defaults(func=cmd_docs)

    p = sub.add_parser("annotator", help="етап 2, крок 5: анотатор — одна сторінка HTML (точки, контури, мітки олив, "
                                         "лінійка, вшитий текст), відкривається в браузері локально")
    p.add_argument("--out", default="dentalceph_annotator.html",
                   help="файл чи тека (за замовчуванням — dentalceph_annotator.html у поточній теці)")
    p.set_defaults(func=cmd_annotator)

    p = sub.add_parser("import", help="етап 2: знеособити знімки ТРГ (нова копія за білим списком, ID зі спільної "
                                      "таблиці, маніфест) — у ceph_pending/ поруч з ids.csv до перевірки вшитого "
                                      "тексту")
    p.add_argument("src", help="тека з експортом (тека, zip чи файл на справу), zip або файл знімка")
    p.add_argument("dst", help="тека знеособлених копій (її можна ділити; таблиці клініки — поза нею)")
    p.add_argument("--ids", required=True, help="спільна таблиця ID (ids.csv; лишається в клініці)")
    p.add_argument("--private", default=None, help="приватна таблиця (за замовчуванням ceph_private.csv поруч з ids.csv)")
    p.add_argument("--pairs", default=None, help="таблиця пар справ (стовпці ceph_case, case)")
    p.add_argument("--dry-run", action="store_true", help="лише показати, що буде зроблено (нічого не пише)")
    p.add_argument("--device", default=None,
                   help="профіль апарата (configs/devices/<назва>.yaml) для знімків, заголовок яких апарата не називає: "
                        "растр, DICOM без Manufacturer і Model, CR і SC (там заголовок — зчитувача чи сканера); DX з "
                        "заголовком упізнається за Manufacturer і Model сам")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("redact", help="етап 2, Р3: вшитий текст перевірено — «тексту немає» або зафарбувати області; "
                                      "копія переходить з ceph_pending/ до спільної теки")
    p.add_argument("dst", help="тека знеособлених копій (та сама, що в import)")
    p.add_argument("name", help="знімок: <ID>_<знімок>, як у маніфесті (Q7K2M9XA_ceph)")
    p.add_argument("--ids", required=True, help="спільна таблиця ID (ids.csv): ceph_pending/ — поруч з нею")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--no-text", action="store_true", help="лікар переглянув знімок: тексту з даними пацієнта немає")
    g.add_argument("--regions", default=None, help="файл областей (schema/redaction.schema.json; пише анотатор)")
    p.add_argument("--by", default=None, help="код працівника (до 4 латинських великих літер і цифр)")
    p.set_defaults(func=cmd_redact)

    args = ap.parse_args(argv)
    from .config import ConfigError

    try:
        return int(args.func(args) or 0)
    except ConfigError as e:
        print(f"[помилка] {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
