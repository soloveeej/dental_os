# Карта файлів пакета dental-ceph

Знімок на 10.12.2026, `main` @ `aa95b09`; правду кажуть файли пакета.

Шляхи — від `packages/dental-ceph/`. Опис модуля — перший абзац його docstring (як є, англійською чи українською).

## Код (`src/dentalceph/`)

| Файл | Що в ньому |
| --- | --- |
| `__init__.py` | dental-ceph — lateral cephalogram analysis for Treatment planning OS. |
| `analyses.py` | Measurement engine: evaluates the YAML analyses (configs/analyses/*.yaml) on landmark coordinates. |
| `annotator.py` | Stage 2, step 5: the annotator — one self-contained HTML page that the doctor opens locally in a browser. |
| `ar_prior.py` | М2, Н6: the prior of the position of the mid-sagittal Ar (the midpoint of its two contours), from annotated data. |
| `bilateral.py` | Bilateral structures in one lateral image (decisions of 30.10: B6, Ж1–Ж3, З1–З4, З8). |
| `cli.py` | Command line: ``dentalceph <command>``. Messages for the clinician are in Ukrainian. |
| `config.py` | Loading and consistency checks of the clinical configuration (``configs/``). |
| `deid.py` | Етап 2, крок 2: знеособлення знімків ТРГ і ID — ``dentalceph import`` і ``dentalceph redact`` (рішення 30.10; Р2 і Р3 від 06.11.2026; виправлення нез… |
| `device_aspect.py` | Р14 (в) для апарата: відношення кроків «кульки олив / теги», накопичене по знімках одного апарата. |
| `device_prior.py` | Л5 (етап 2, крок 3): апостеріорне g апарата — апріорне g нового знімка того самого апарата. |
| `devices.py` | Етап 2, крок 3: профілі апаратів ТРГ — ``configs/devices/<name>.yaml`` (``schema/device.schema.json``; рішення А1, Ж2, З3, И5, І1, Л5; docs/devices.m… |
| `docs_gen.py` | Generate docs/landmarks.md, docs/measurements.md and docs/decisions.md from the configuration (so the docs never drift from what the code actually us… |
| `ear_rods.py` | Мітки вушних олив (етап 2, крок 4; рішення Ж2, Ж5, З7). |
| `filetime.py` | Час файлів, які модуль пише в знеособлені теки, — без дати (аудит 17.11, P3-07; огляд 25.11, № 3, № 12–14). |
| `imageio.py` | Етап 2, крок 1: читання знімка ТРГ і блоки ``image`` та ``scale`` файлу точок з його метаданих. |
| `measure.py` | Landmarks input (pixels) -> measurements, norms, uncertainty -> ``ceph/<ID>_ceph.json``. |
| `norms.py` | Norm selection and comparison. Norms come only from configs/norms/*.yaml (one set is default). |
| `phantoms.py` | Synthetic tracings: a typical adult tracing with values known by construction, random plausible tracings (for the second independent implementation a… |
| `prior_journal.py` | О2 (а): the journal of the prior from data on the cases whose side is known. |
| `sensitivity.py` | Sensitivity of each measurement to a 1 mm error of each landmark it uses. |
| `stats.py` | Small statistical helpers the module needs without SciPy (it is not a dependency). |
| `uncertainty.py` | Monte-Carlo propagation of landmark uncertainty to every measurement. |
| `validation.py` | Coverage of the 95 % intervals on noisy 3D phantoms (decision З1: «the check is coverage, not width»). |
| `geometry/` | __init__.py, constructs.py, doubling.py, frame.py, primitives.py |
| `schema/` | ceph.schema.json, device.schema.json, device_g.schema.json, landmarks.schema.json, redaction.schema.json |
| `templates/` | annotator.html |

## Конфігурація (`configs/`)

| Шлях | Що |
| --- | --- |
| `analyses/` | bjork_jarabak.yaml, incisors.yaml, legan_burstone.yaml, mvp.yaml, reference_3d.yaml, ricketts.yaml, service.yaml, steiner.yaml, tweed.yaml, vertical.… |
| `datasets/` | aariz.yaml, isbi2015.yaml |
| `decisions.yaml` | Реєстр рішень лікаря (аудит 17.11, P2-03 і P2-09). Джерело для docs/decisions.md (`dentalceph docs`); у хеш конфігурації не входить (числа не змінює, зерна Монте-Карло — теж), перевіряє його check-config. |
| `devices/` | README.md |
| `geometry.yaml` | Геометрія знімка: перевірки масштабу, проєкція, подвоєння двобічних структур, ротація голови. |
| `landmarks.yaml` | Онтологія точок бокової ТРГ (dental-ceph). |
| `norms/` | classic.yaml, riedel1952_mixed.yaml, ua_drachevska2022.yaml |
| `priors/` | ar_synthetic.yaml |
| `rules/` | interpretation.yaml, planner_limits.yaml |
| `uncertainty.yaml` | Монте-Карло: похибка точок. До валідації моделі — з розкиду експертів ISBI (основне джерело) і Aariz (нижня межа). Поки числа не пораховані на етапі 3, sigma_mm = null → інтервали не рахуються (у JSON позначка uncertainty_not_estimated). Для дослідів CLI має… |

## Документи (`docs/`)

| Файл | Заголовок |
| --- | --- |
| `annotator.md` | Анотатор (етап 2, крок 5) |
| `assumptions.md` | Припущення модуля |
| `audit_17_11.md` | Аудит 17.11.2026: що закрито |
| `coverage.md` | Покриття 95 % інтервалів (рішення З1, И1, І2, І3, К1, К3, К4, Л1–Л3, М1–М4, Н2–Н6, О2–О3, П1–П2) |
| `decisions.md` | Рішення лікаря |
| `devices.md` | Профілі апаратів і апріорне g апарата (етап 2, крок 3) |
| `ear_rods.md` | Мітки вушних олив (етап 2, крок 4) |
| `landmarks.md` | Точки бокової ТРГ |
| `licences.md` | Ліцензії |
| `measurements.md` | Виміри |
| `primitives.md` | Примітиви вимірів і побудов |
| `risks.md` | Реєстр небезпек dental-ceph (аудит 17.11, P2-07) |
| `sensitivity.md` | Чутливість вимірів до похибки точок |
| `stage2.md` | Етап 2 — план (почато 06.11.2026) |
| `reviews/` | покажчик `README.md` і звіти незалежних оглядів дослівно |
| `history/` | архів чату «ТРГ»: ТЗ, рішення дослівно, хроніка, промпти оглядів, скрипти з тимчасової теки |

## Тести (`tests/`) і друга реалізація (`reference/`)

| Група | Файли |
| --- | --- |
| рішення серій (`test_decisions_*`) | test_decisions_i.py, test_decisions_k.py, test_decisions_l.py, test_decisions_m.py, test_decisions_n.py, test_decisions_o.py, test_decisions_y.py |
| огляди (`test_review_*`) | test_review_findings.py, test_review_i.py, test_review_y.py, test_review_z.py, test_review_zh.py |
| аудити (`test_audit_*`) | test_audit_17_11.py, test_audit_30_10.py |
| друга реалізація (`test_reference_*`) | test_reference_agreement.py, test_reference_doubling.py |
| решта тестів | test_annotator.py, test_ar_base.py, test_cli_docs.py, test_config.py, test_coverage.py, test_deid.py, test_device_prior.py, test_devices.py, test_doubling.py, test_ear_rods.py, test_ear_rods_r13_r14.py, test_engine.py, test_imageio.py, test_measure_json.py, test_norms.py, test_primitives.py, test_properties.py, test_scale_zh.py, test_uncertainty.py |
| допоміжні | annotator_driver.py, conftest.py, dicom_synth.py |
| `reference/` | README.md, ref_doubling.py, ref_measures.py, spec, test_ref_doubling_selfcheck.py, test_ref_selfcheck.py; `spec/` — analyses, doubling.md, landmarks.yaml, primitives.md |

## Поза пакетом

- `tests/test_ceph_reference_3d_contract.py` (корінь) — контракт блоку `reference_3d`; опис — `docs/architecture.md`.
- `scripts/guard_private_files.py` (корінь) — сторож приватності; `.pre-commit-config.yaml`.
- `skills/` (корінь) — вихідники скілів `dental-os-*`.
- Проєкт: `claude/ceph-analysis.md`, `claude/index.md`, `claude/audit-dental-ceph-2026-11-17*.md`.
