# Числа конфігурації без підтвердження ([ПЕРЕВІРИТИ])

Згенеровано з розділів `unconfirmed` файлів `configs/geometry.yaml` і `configs/uncertainty.yaml` (0.11.0.dev30). `verify` — число не звірене з джерелом чи рішенням; `confirm_by_clinician` — чекає підтвердження лікаря. Кожне таке число, коли бере участь у випадку, потрапляє в блок `assumptions` результату. Пояснення до кожного — коментарі в самих файлах.

## geometry.yaml

| Ключ | Значення зараз | Позначка |
| --- | --- | --- |
| `half_width_prior_mm.Po` | {'any': [52.9, 6.2]} | [ПЕРЕВІРИТИ] `verify` |
| `half_width_prior_mm.Or` | {'any': [33.5, 3.5]} | [ПЕРЕВІРИТИ] `verify` |
| `half_width_prior_mm.L6` | {'any': [28.2, 3.0]} | [ПЕРЕВІРИТИ] `verify` |
| `half_width_prior_mm.RP` | {'interpolate': ['Go', 'Ar'], 'by': 'height', 'sd_mm': 4.1} | [ПЕРЕВІРИТИ] `verify` |
| `half_width_prior_mm.MT` | {'like': 'Go', 'sd_factor': 1.5} | [ПЕРЕВІРИТИ] `verify` |
| `premolar_interpolation` | {'from': 'canine', 'to': {'UPM': 'U6', 'LPM': 'L6'}, 'position': {'PM1': 0.3333, 'PM2': 0.6667}, 'sd_mm': {'LPM': 3.0}} | [ПЕРЕВІРИТИ] `verify` |
| `asymmetry_sd_mm` | {'vertical': {'Or': 0.75, 'Po': 0.88, 'Ar': 1.02, 'Co': 1.02, 'Go': 1.43, 'U6': 0.9, 'L6': 0.88}, 'horizontal': {'Or': 1.48, 'Po': 1.72, 'Ar': 2.01, 'Co': 2.01, 'Go': 1.66, 'U6': 1.0, 'L6': 0.98}} | [ПЕРЕВІРИТИ] `verify` |
| `asymmetry_sd_like` | {'UPM': 'U6', 'LPM': 'L6', 'MT': 'Go', 'RP': {'interpolate': ['Go', 'Ar'], 'by': 'height'}} | [ПЕРЕВІРИТИ] `verify` |
| `u1_length_check.ratio_band` | [0,7, 1,4] | [ПЕРЕВІРИТИ] `verify` |
| `ambiguity_delta_chi2` | 4,0 | [ПЕРЕВІРИТИ] `verify` |
| `ar_shift.min_angle_deg` | 20,0 | [ПЕРЕВІРИТИ] `verify` |
| `ar_shift.second_ar_limit` | Ba | [ПЕРЕВІРИТИ] `verify` |
| `ar_shift.q_second_contour_missed` | 0,5 | [ПЕРЕВІРИТИ] `verify` |
| `ar_shift.continuation_min_fwd_mm` | 0,5 | [ПЕРЕВІРИТИ] `verify` |
| `ar_shift.mark_side_rule` | probability | [ПЕРЕВІРИТИ] `confirm_by_clinician` |
| `ar_shift.midpoint_prior` | uniform | [ПЕРЕВІРИТИ] `verify` |
| `ar_shift.midpoint_prior_applies_to` | side | [ПЕРЕВІРИТИ] `confirm_by_clinician` |
| `ar_shift.side_rule_with_prior` | most_probable | [ПЕРЕВІРИТИ] `verify` |
| `ar_shift.safeguard_with_prior` | keep | [ПЕРЕВІРИТИ] `verify` |
| `pixel_spacing_to_imager_ratio` | [1,08, 1,16] | [ПЕРЕВІРИТИ] `verify` |
| `u1_length_check.expected_mm` | 23,5 | [ПЕРЕВІРИТИ] `verify` |
| `hp_from_sn_deg` | 7,0 | [ПЕРЕВІРИТИ] `verify` |
| `projection.source_to_midsagittal_mm.unknown_range` | [1355,0, 1524,0] | [ПЕРЕВІРИТИ] `verify` |
| `projection.source_to_midsagittal_mm.deterministic` | 1440,0 | [ПЕРЕВІРИТИ] `verify` |
| `projection.g.device_determined_max_width` | 0,5 | [ПЕРЕВІРИТИ] `verify` |
| `central_ray.offset_mm` | [2,3, -10,3] | [ПЕРЕВІРИТИ] `verify` |
| `central_ray.sigma_mm` | [2,3, 2,8] | [ПЕРЕВІРИТИ] `verify` |
| `ear_rods.rho_min_sigma` | 3,0 | [ПЕРЕВІРИТИ] `verify` |
| `half_width_prior_mm.Go` | {'M': [50.7, 3.7], 'F': [46.9, 3.5], 'any': [48.8, 4.1]} | [ПЕРЕВІРИТИ] `verify` |
| `half_width_prior_mm.Ar` | {'M': [54.0, 2.8], 'F': [51.7, 3.0], 'any': [52.9, 3.1]} | [ПЕРЕВІРИТИ] `verify` |
| `half_width_prior_mm.Co` | {'M': [54.0, 2.8], 'F': [51.7, 3.0], 'any': [52.9, 3.1]} | [ПЕРЕВІРИТИ] `verify` |
| `half_width_prior_mm.U6` | {'any': [28.2, 2.2]} | [ПЕРЕВІРИТИ] `verify` |
| `half_width_prior_mm.canine` | {'any': [18.2, 1.5]} | [ПЕРЕВІРИТИ] `verify` |
| `pair_midpoint_tolerance_mm` | 0,5 | [ПЕРЕВІРИТИ] `verify` |

Джерела чисел без позначки (`sources` у geometry.yaml):

- `sn_length_plausible_mm` — decision: А1
- `u1_length_check.min_age_years` — decision: З5
- `gnathion_check.chord_fraction` — decision: Б1
- `projection.g.unknown_range` — decision: Ж2
- `projection.g.deterministic` — decision: З3
- `projection.cbct_synthetic_g` — decision: Ж2
- `asymmetry_test_chi2` — decision: З1
- `rotation_flags_deg` — decision: Б6
- `projection_error_deg` — decision: И1, note_uk: смуг немає (И1 б); колишні смуги Ahlqvist (З1) — лише для порівняння покриття
- `hp_from_sn_deg` — decision: Б2, note_uk: 7° — з рішення; джерела 7° у пакеті немає — тому й verify
- `ar_shift.other_side_min_probability` — decision: Н5
- `ar_shift.prior_check` — decision: О2
- `asymmetry_sd_mm` — cite: Sanders DA, Chandhoke TK, Uribe FA, Rigali PH, Nanda R. Prog Orthod 2014;15:26, pmid: 24935152, doi: 10.1186/s40510-014-0026-0, where: табл. 3 (до осьової площини — вертикаль) і 4 (до корональної — вперед-назад), SD; звірено 25.11.2026
- `central_ray.offset_mm` — cite: Pancherz H, Gökbuget K. Eur J Orthod 1996;18:367–372, pmid: 8921658, doi: 10.1093/ejo/18.4.367, where: None, note_uk: анотація: машинний Po ≈ 9 мм нижче й 2 мм попереду анатомічного (11 і 14 років); 2,3 і −10,3 мм — Choi 2015, у PubMed не знайдено
- `projection.source_to_midsagittal_mm.unknown_range` — cite: Yoon YJ, Kim KS, Hwang MS, Kim HJ, Choi EH, Kim KW. Angle Orthod 2001;71:396–403, pmid: 11605875, doi: 10.1043/0003-3219(2001)071<0396:EOHROL>2.0.CO;2, where: None

## uncertainty.yaml

| Ключ | Значення зараз | Позначка |
| --- | --- | --- |
| `fop_pm2_angle_sigma_deg` | 1,0 | [ПЕРЕВІРИТИ] `confirm_by_clinician` |
| `scale_sigma_rel.B` | 0,01 | [ПЕРЕВІРИТИ] `verify` |
| `ruler.click_sigma_px` | 1,0 | [ПЕРЕВІРИТИ] `verify` |
| `ruler.residual_check_level` | 0,999 | [ПЕРЕВІРИТИ] `verify` |
| `aspect_ratio_unknown_range` | [0,96, 1,04] | [ПЕРЕВІРИТИ] `verify` |
| `rough_scale_for_intervals.u1_rel_sd` | 0,11 | [ПЕРЕВІРИТИ] `verify` |
| `rough_scale_for_intervals.sn_rel_sd` | 0,07 | [ПЕРЕВІРИТИ] `verify` |
| `rough_scale_for_intervals.sn_reference.adult` | {'film_mm': 71.0, 'sd_mm': 3.0, 'magnification': 1.1} | [ПЕРЕВІРИТИ] `verify` |
| `rough_scale_for_intervals.sn_reference.child` | {'age_years': [8.0, 12.0], 'device_mm': [60.0, 64.0], 'magnification': 1.109} | [ПЕРЕВІРИТИ] `verify` |
| `samples` | 1000 | [ПЕРЕВІРИТИ] `verify` |
| `sigma_mm` | {'default': None, 'per_landmark': {}, 'source': None} | [ПЕРЕВІРИТИ] `verify` |

Джерела чисел без позначки (`sources` у uncertainty.yaml):

- `min_samples` — decision: Л4
- `doubling_residual_sigma_factor` — decision: З1
- `rough_scale_for_intervals.disagreement_flag` — decision: З5
- `film_photo.max_aspect_error_rel` — decision: З7
