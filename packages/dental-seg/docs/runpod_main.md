# Основна модель: Teeth3DS+ + Poseidon3D (RunPod)

Донавчання моделі `models/teeth3ds_v1.pt` (Teeth3DS+, mIoU 0.885 на офіційному тесті) разом із
Poseidon3D, щоб модель розпізнавала й гіпсові/друковані моделі з цоколем. Teeth3DS+ — за дозволом
Udini від 28.10.2026 ([licenses.md](licenses.md)); Poseidon3D — CC BY 4.0.

## Запуск

Под із GPU (RTX A6000). Завантажте `aligner-seg-runpod.zip` у `/workspace` (JupyterLab) і в терміналі:

```bash
cd /workspace && python3 -m zipfile -e "$(ls -t /workspace/aligner-seg*.zip /aligner-seg*.zip 2>/dev/null | head -1)" /workspace && bash /workspace/aligner-seg/scripts/runpod_main.sh
```

- Якщо на поді лишилися дані попереднього запуску Teeth3DS+ (`/workspace/teeth3ds-data/processed`),
  вони використовуються повторно; інакше скрипт сам скачує Teeth3DS+ з OSF (~9 ГБ, кілька хвилин),
  імпортує й готує (~30 хв). Потрібно ≥ 35 ГБ вільного місця, якщо даних немає.
- Poseidon3D (1 ГБ) скачується із Zenodo з перевіркою md5.
- Навчання: `BUDGET_MIN=150` хв за замовчуванням, старт з `models/teeth3ds_v1.pt`, Poseidon3D у
  навчанні повторюється тричі (`P3_REPEAT=3`).
- Оцінка: тест Teeth3DS+ (~590 сканів, ~45 хв) і тест Poseidon3D. Кожен скан рахується з новим
  кроком перенумерації і без нього (`summary_no_renumber.json`), а що бачив крок нумерації,
  записується в `numbering_features.jsonl` для подальшого налаштування.
- Результат: `/workspace/results_main_<дата>.zip` (модель `model.pt`, звіти). Надішліть його в чат.

Статус: `bash /workspace/aligner-seg/scripts/runpod_main.sh status`; зупинити: `... stop`
(продовжиться з того ж місця); новий запуск з новим кодом: `... restart`.

## Результат запуску 28.10.2026 (`models/main_v1.pt`)

| Тест | Модель | mIoU | Ідентифікація | Межа, мм |
| --- | --- | --- | --- | --- |
| Poseidon3D (34 моделі з цоколем) | модель 2 (лише Poseidon3D) | 0.723 | 0.887 | 0.34 |
| | **main_v1** | **0.788** | **0.917** | **0.24** |
| Teeth3DS+ (591 скан) | teeth3ds_v1 | 0.885 | 0.965 | 0.163 |
| | main_v1 | 0.884 | 0.965 | 0.164 |

На 4 сканах клініки (Primescan) main_v1 трохи гірша за teeth3ds_v1 (дірки в других молярах на
скані з ретейнером, зайвий фрагмент «28»), тож для інтраоральних сканів лишається teeth3ds_v1,
а main_v1 — для гіпсових/друкованих моделей.

Перенумерація за шириною коронок змінила 11 з 591 скану Teeth3DS+ без виграшу (mIoU 0.884 в обох
варіантах), тому за замовчуванням вона лише позначає сумнівну нумерацію (`--renumber-apply`
вмикає зміну номерів). Позначка «numbering uncertain» спрацювала на 5% сканів, 71% з них справді
погані (mIoU < 0.8).
