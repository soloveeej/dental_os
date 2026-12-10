# Що модулі дають лінзам: де це читати і які пастки вже відомі

Знімок на 10.12.2026, `main` @ `bc268aa`; правду кажуть файли. Модулі змінюються своїми чатами: перед тим як
спертися на будь-який рядок звідси, відкрий названий файл. Число чи ключ, якого у файлі вже немає, — не факт.

## 1. Де читати, що модуль пише

| Модуль | Його схема чи контракт | Копія, яку тримає платформа | Фікстури, зроблені самим модулем |
|---|---|---|---|
| dental-ct (КПКТ) | схем немає; контракт — `packages/dental-case/src/dentalcase/ct_contract.yaml`; що модуль уміє — `packages/dental-ct/docs/ct-analysis/coverage-map.csv`; пороги й причини — `packages/dental-ct/configs/thresholds.yaml` | — | `packages/dental-case/tests/data/modules/dental-ct/` (варіанти фантома) |
| dental-seg (скан) | `packages/dental-seg/src/dentalseg/schemas` | `packages/dental-case/src/dentalcase/module_schemas/dental-seg/` | `packages/dental-case/tests/data/modules/dental-seg/` |
| dental-ceph (ТРГ) | `packages/dental-ceph/src/dentalceph/schema/ceph.schema.json` | `packages/dental-case/src/dentalcase/module_schemas/dental-ceph/` | `packages/dental-case/tests/data/modules/dental-ceph/` |
| dental-tmj-mri (МРТ СНЩС) | `packages/dental-tmj-mri/src/tmjmri/schemas` | `packages/dental-case/src/dentalcase/module_schemas/dental-tmj-mri/` | `packages/dental-case/tests/data/modules/dental-tmj-mri/` (приклади модуля) |
| dental-photo (фото) | `packages/dental-photo/schemas` | `packages/dental-case/src/dentalcase/module_schemas/dental-photo/` | `packages/dental-case/tests/data/modules/dental-photo/` |
| dental-face (скан обличчя) | у пакеті `packages/dental-face` | `packages/dental-case/src/dentalcase/module_schemas/dental-face/` | `packages/dental-case/tests/data/modules/dental-face/` |

- Чи копії схем іще дорівнюють оригіналам і чи модулі досі пишуть те, що у фікстурах, — тест
  `tests/test_case_contracts.py` (`run_tests.sh contracts` скіла `dental-os-case`).
- З чого й чим зроблено кожну фікстуру — `packages/dental-case/tests/data/modules/fixtures.json`.
- Що з виходу модуля платформа вже бере знахідкою й у які питання — `packages/dental-case/src/dentalcase/findings.yaml`.

Швидкий погляд на вихід модуля без читання всього файла:
```bash
.venv/bin/python - <<'PY'
import json, pathlib
doc = json.loads(pathlib.Path("packages/dental-case/tests/data/modules/dental-ct/research/analysis.json").read_text())
print(sorted(doc)); print(sorted(doc["structures"])); print(sorted(next(iter(doc["teeth"].values()))))
PY
```

## 2. dental-ct: факти, на яких спіткнулись лінзи 5–7

Кожен рядок перевірено за названим файлом 10.12.2026.

| Факт | Де це в dental-ct | Що з цього для лінзи |
|---|---|---|
| Щелепа має власну оклюзійну площину від `min_teeth_plane` зубів (3, стан `pending`); з меншою кількістю бере площину протилежної щелепи | `packages/dental-ct/configs/thresholds.yaml`; `packages/dental-ct/src/dentalct/analysis/frame.py` | усі значення такої щелепи, крім узятих із самої сегментації, залежать від положення нижньої щелепи: показуються лише з КПКТ у звичному змиканні |
| Перевірка прикусу рахує зачатком об'єкт зуба на позиціях до сьомої, чий кінчик коронки лежить глибше від `dentition_germ_depth_mm` під площиною | `packages/dental-ct/src/dentalct/qa/dentition.py`; той самий файл порогів | зуб із коронкою в щелепі з позиченою площиною стає «зачатком», і без заявленого віку результат заблоковано: такого стану на фантомі не виготовити |
| Без жодної площини результат заблоковано, доки лікар не підтвердить орієнтацію й не дасть вік | команда `confirm-orientation` у `packages/dental-ct/src/dentalct/cli.py` | варіант «без площини» робиться з підтвердженням лікаря — так, як у генераторі фікстур |
| Рівень найвужчого перерізу дихальних шляхів міряється від площини верхньої щелепи, а якщо її немає — нижньої; яку взято, модуль не називає | `packages/dental-ct/src/dentalct/analysis/structures.py` (`frames.get("upper") or frames.get("lower")`) | платформа називає площину сама й притримує рівень від нижньої до звичного змикання (Д-269) |
| Обмеження «позичена площина» модуль ставить на значення запису прорізування лише там, де вони не порожні | `limit_borrowed` у `packages/dental-ct/src/dentalct/analysis/pipeline.py` | відсутність позначки не означає власної площини: дивись на площини щелеп у самому файлі |
| Клас Вінтера й знак кута третього моляра | `winter_class` у `packages/dental-ct/src/dentalct/analysis/structures.py` і його пороги | знак, який платформа приписує куту, тримає тест репозиторію проти цих класів |
| Де гребеня кістки не знайдено, відстані коренів рахуються від усього зуба, з коронкою | той самий файл аналізу; у виході поле гребеня тоді порожнє | лінза каже це кодом біля значення, по кожному зубу окремо (Д-265, Д-270; запит ЗК-41) |
| Увімкнений вердикт пишеться як стан і перелік параметрів, без поля причин | фікстури модуля | вердикти в тестах — у тій самій формі |
| Ознаки біля верхівки кореня — лише режим `research` | бриф, розд. 6; фікстура `pulp` | показуються лише з такого результату й позначені як експериментальні |

Номери рішень із подробицями: Д-261…Д-271 у `packages/dental-case/docs/decisions.md`. Запити до чату dental-ct,
які з цього виросли, — у `packages/dental-case/docs/STATUS.md` (шукай `ЗК-`).

## 3. Інші модулі: що треба пам'ятати

| Модуль | Факт | Де перевірити |
|---|---|---|
| dental-ceph | правила тлумачення (клас, тип росту) вимкнені до затвердження лікарем; поради планувальника — вільний текст, який платформа не показує | його схема й фікстура `adult` |
| dental-ceph | кожне значення чекає звичного змикання свого дослідження (Д-174) | `packages/dental-case/src/dentalcase/lenses/orthodontics.yaml` |
| dental-seg | без ваг моделі `predict` не запускається; ширини, контакти, орієнтири здебільшого `null` з причинами модуля | його схема; `packages/dental-case/docs/STATUS.md` |
| dental-seg | сіток коронок платформа не просить, доки користувач не вирішить (Д-194) | журнал рішень |
| dental-tmj-mri | `false` у його прапорцях до перегляду лікарем платформа читає як «не очищено», а не як «немає» (запит ЗК-08); бік суглоба підтверджує лікар | його схеми й приклади |
| dental-photo | параметри мають статус, інтервал і клас надійності; власний псевдонім і власні дні | його схема результату |
| dental-face | зв'язок скану обличчя із зубами — щонайбільше наближений; масштаб має чотири стани (Д-112, Д-113) | `packages/dental-case/docs/phase4.md` |

## 4. Якщо лінзі бракує того, що модуль не дає

1. Питання лишається в лінзі з причиною «не у v1».
2. Запит ЗК із тестом приймання — у файл стану; надсилає користувач.
3. Жодного власного виміру чи похідної величини: це нова вимога з визначенням, джерелом, перенесенням
   невизначеності, тестом і затвердженням користувача (бриф, розд. 6).
