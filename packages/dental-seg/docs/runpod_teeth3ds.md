# Модель на Teeth3DS+ (перший запуск)

Teeth3DS+ поширюється за ліцензією **CC BY-NC-ND 4.0**. 28.10.2026 Udini надали власнику проєкту
дозвіл використовувати його для розробки продукту (письмовий дозвіл зберігати з документами
проєкту; посилання на авторів: arXiv:2210.06094, arXiv:2305.18277). Модель із цього запуску
(`models/teeth3ds_v1.pt`) — стартова для основної моделі: [runpod_main.md](runpod_main.md).

## Запуск на RunPod

Той самий под, що й для Poseidon3D (RTX A6000, щонайменше 30 ГБ вільного місця в `/workspace`).

```bash
cd /workspace && python3 -m zipfile -e "$(ls -t /workspace/aligner-seg*.zip /aligner-seg*.zip 2>/dev/null | head -1)" /workspace && bash /workspace/aligner-seg/scripts/runpod_teeth3ds.sh
```

Кроки: середовище → автотести → завантаження Teeth3DS+ з OSF (7 zip-частин `data_part_1..7.zip`
за їхніми короткими OSF-ідентифікаторами, md5) і офіційного розподілу (`Teeth3DS_train_test_split`
з OSF, копія з GitHub як запасний варіант) → імпорт і перевірка → підготовка → навчання (`BUDGET_MIN=240` хв) → оцінка
на 600 тестових сканах → `results_teeth3ds_personal_<дата>.zip`.

Окремі теки: `/workspace/teeth3ds-data`, `/workspace/teeth3ds-run`; запуск Poseidon3D не зачіпає.

- Статус: `bash /workspace/aligner-seg/scripts/runpod_teeth3ds.sh status`
- Зупинити (продовжиться з того ж місця): `... stop`; новий запуск з новим кодом: `... restart`
- Частини лежать не в головному сховищі проєкту OSF `xctdy` (там лише файли розподілу й ліцензія),
  тому скрипт бере їх напряму за ідентифікаторами (ті самі, що в завантажувачі PyG `Teeth3DS`).
- Якщо OSF недоступний: завантажте `data_part_1.zip` … `data_part_7.zip` у `/workspace/teeth3ds-data/zips`
  і запустіть з `OSF=0`.
- Швидше й дешевше: `EVAL_LIMIT=200` (оцінка на частині тесту), `BUDGET_MIN=120`.
