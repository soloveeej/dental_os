# Скани клініки на RunPod

> **Призупинено рішенням G-06 (1.11.2026):** скани клініки лишаються на Mac клініки (попередня розмітка й оцінка тесту — на CPU) і не потрапляють на под та в жодні ваги, зокрема дослідницькі, доки юрист не підтвердить, що згоди покривають знеособлені скани та їх передачу підряднику (RunPod). Скрипт `runpod_clinic.sh` до того часу відмовляється запускатися; кроки нижче про под — на потім.

Донавчання моделі на розмітці техніка, а за потреби — попередня розмітка великого архіву. На под потрапляють лише знеособлені скани (`alignerseg anonymize` у клініці, [data-protocol.md](data-protocol.md)); таблиця ID лишається в клініці. Скрипт сам видаляє з пода таблицю ID, якщо її випадково запакували.

## Донавчання на розмітці техніка

1. У клініці, після прийому розмітки:

   ```bash
   alignerseg collect --returned returned/ --anon anon_share --prelabels prelabels \
       --selection selection/selection.csv --out clinic_labeled --zip
   ```

   Вийде `clinic_labeled.zip`: скани з розміткою техніка й `test_patients.txt` (тестові пацієнти з `select`). Близько 20 МБ на скан, тобто ~5 ГБ на 236 сканів.

2. Под з GPU (RTX A6000 або A100), диск ≥ 60 ГБ (Teeth3DS+ займає ~35 ГБ, якщо його ще немає на поді). Покладіть у `/workspace` архів коду `aligner-seg-runpod.zip` і `clinic_labeled.zip`:
   - невеликі файли — JupyterLab: перетягнути в панель файлів;
   - великі — `rsync` через SSH, він продовжує після обриву: `rsync -avP -e "ssh -p <порт>" clinic_labeled.zip root@<IP>:/workspace/` (порт і IP — у поді: Connect → SSH over exposed TCP);
   - або `runpodctl send clinic_labeled.zip` на Mac і `runpodctl receive <код>` у терміналі пода (на поді runpodctl уже є).

3. У терміналі пода:

   ```bash
   cd /workspace && python3 -m zipfile -e "$(ls -t /workspace/aligner-seg*.zip | head -1)" /workspace && bash /workspace/aligner-seg/scripts/runpod_clinic.sh
   ```

Кроки: середовище → автотести → Teeth3DS+ (повторно з `/workspace/teeth3ds-data`, якщо лишився з попереднього запуску; інакше скачування з OSF і підготовка, ~40 хв) → дані клініки (мітки зі статусом `auto`/`draft` і тег `deferred` пропускаються; тестові пацієнти — з `test_patients.txt`) → спільний розподіл (навчальні скани клініки ×3 + Teeth3DS+) → донавчання з `models/teeth3ds_v1.pt` (`BUDGET_MIN=120` хв) → оцінка → архів.

Оцінка: тест клініки новою моделлю й стартовою `teeth3ds_v1` (видно, що дало донавчання) і тест Teeth3DS+ (модель не має погіршитися; ~45 хв, `EVAL_LIMIT=150` — швидше).

Результат: `/workspace/results_clinic_train_<дата>.zip` — `model.pt`, `eval_clinic/summary.md`, `eval_clinic_start_model/summary.md`, `eval_teeth3ds/summary.md`, `clinic_skipped.csv` (що не пішло в навчання і чому). Завантажте його (JupyterLab: права кнопка → Download), надішліть у чат і зупиніть под.

## Попередня розмітка великого архіву (необов'язково)

Кілька сотень сканів зручніше розмітити в клініці або в чаті (`alignerseg prelabel --workers N`). Для тисяч:

1. У клініці: `anon_share` (теку, яку написав `anonymize`) запакувати в один або кілька `anon_share*.zip` і покласти в `/workspace`.
2. `bash /workspace/aligner-seg/scripts/runpod_clinic.sh prelabel`

Кроки: середовище → автотести → розпакування → попередня розмітка всіх сканів (паралельно, `WORKERS` = половина ядер) → відбір (`TRAIN=200 TEST=36 CALIB=10`) → пакети для техніка (лише JSON: скани вже є в клініці) → архів.

Результат: `/workspace/results_clinic_prelabel_<дата>.zip` — `summary.csv`, `selection/` (`selection.csv`, `selection.md`, `test_patients.txt`), `batches/` (пакети по `BATCH=20`), `previews/` (превʼю відібраних сканів, щоб лікар переглянув тест). Наступний раунд: покладіть попередній `selection.csv` як `/workspace/selection_previous.csv` — тест і вже обрані скани збережуться.

## Керування

`bash /workspace/aligner-seg/scripts/runpod_clinic.sh [prelabel] status | stop | restart`. Зупинений запуск продовжується з того ж кроку; `restart` починає новий (дані лишаються). Перевірка скрипта без GPU: `SMOKE=1 WORKSPACE=/tmp/x bash scripts/runpod_clinic.sh [prelabel] _pipeline`.
