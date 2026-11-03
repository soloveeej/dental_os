# dental_os

Монорепозиторій Dental diagnostic and treatment planning OS — модулі аналізу діагностичних даних і,
згодом, планувальник переміщень зубів. Особисте некомерційне використання.

| Пакет | Що робить | Стан |
| --- | --- | --- |
| `packages/dental-seg` | сегментація інтраоральних і лабораторних сканів, нумерація FDI, анатомічна анотація (`alignerseg`, `dentalseg`) | фаза 1, чекає прогону гейту на поді — `packages/dental-seg/docs/STATUS.md` |
| `packages/dental-ct` | знеособлення КПКТ, навчання nnU-Net (ToothFairy3), аналіз, злиття зі сканами, звіт українською (`dentalct`) | 0.1.0, перевірено на фантомах |
| `packages/dental-ceph` | аналіз бокової ТРГ (`dentalceph`) | до імпорту |
| `packages/dental-tmj-mri` | МРТ СНЩС, підтримка рішень (`tmjmri`) | до імпорту |
| `dental-core`, `dental-plan`, `dental-photo`, `apps/` | спільне ядро, планувальник, фото, веб-інструменти | заплановано |

Архітектура, напрям залежностей, контракти між пакетами й правила для даних — `docs/architecture.md`.
Правила роботи для Claude — `CLAUDE.md`.

## Швидкий старт

```bash
uv sync --all-packages          # без torch; torch і nnU-Net — лише через extras `train` на поді
uv run pre-commit install       # один раз на клон: блокує дані, ваги й таблиці ідентифікаторів
uv run pytest tests             # перевірки репозиторію
uv run pytest packages/dental-seg/tests -m "not slow"
uv run pytest packages/dental-ct/tests
```

## Дані й ваги

У git — лише код, конфігурації, документація, схеми й дрібні синтетичні фікстури. Скани, КПКТ,
набори даних, результати прогонів і ваги моделей лежать поза репозиторієм (`$DENTAL_OS_DATA`) або в
ігнорованих теках пакетів (`packages/dental-seg/models/*.pt`). Реєстр ваг — `models/registry.yaml`.
Таблиці ідентифікаторів клініки (`ids.csv`, `*_private.csv`) не залишають клінічний Mac.
