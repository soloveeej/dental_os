# Ліцензії коду, ваг і даних

Правило проєкту: у продукт ідуть лише компоненти з пермісивною ліцензією і на код, і на ваги; AGPL і
некомерційні ваги чи набори даних — ні. Ліцензію визначає файл LICENSE автора, а не тег на Hugging Face чи
дзеркалі. Перед випуском — юридичний аудит і SBOM (специфікація 10.4, 12.7). Цей файл — частина технічного
файлу: для кожного чекпойнта й набору даних тут записуються URL, версія, SHA-256, знімок тексту ліцензії й дата.

## 1. Залежності цього коду (етап 1)

Ліцензії взято з метаданих встановлених пакетів 30.10.2026; версії для продукту — `requirements/lock-2026-10-30.txt`.

| Пакет | Ліцензія | Де потрібен |
| --- | --- | --- |
| numpy | BSD-3-Clause (і вбудовані 0BSD, MIT, Zlib, CC0-1.0) | усюди |
| scipy | BSD-3-Clause | harness (статистика) |
| Pillow | MIT-CMU | декодування, ICC, EXIF |
| opencv-python-headless | Apache-2.0; колесо містить FFmpeg (LGPL-2.1) | маски, контури, QC |
| PyYAML, jsonschema, referencing, pydantic | MIT | конфіги, контракт |
| FastAPI, anyio | MIT | API |
| Uvicorn, Starlette, httpx | BSD-3-Clause | API, тести |
| python-multipart | Apache-2.0 | завантаження файлів |
| cryptography | Apache-2.0 OR BSD-3-Clause | шифрування сховища |
| mediapipe (опційно) | Apache-2.0; модель `face_landmarker.task` — Apache-2.0 за карткою моделі | лицеві точки й поза |
| onnxruntime (опційно) | MIT | інференс власних моделей |
| pillow-heif (опційно) | BSD-3-Clause; бінарні колеса — GPLv2 через x265 | HEIC: лише власна збірка libheif з декодером libde265 |
| pytest | MIT | тести |

Дистрибуція Docker-образів у клініки — це вже розповсюдження: OpenCV без Qt і з повідомленням LGPL для
FFmpeg (або власна збірка без FFmpeg), libheif без x265, файл `THIRD_PARTY_NOTICES` (вимога Apache-2.0).

## 2. Моделі й ваги

| Компонент | Код | Ваги | Рішення |
| --- | --- | --- | --- |
| DINOv2 (стандартні бекбони) | Apache-2.0 | Apache-2.0 | спільний бекбон голів виду, точок, масок; LVD-142M — ризик походження для юриста; XRay-DINO і Cell-DINO — некомерційні, не брати |
| MediaPipe Face Landmarker | Apache-2.0 | Apache-2.0 | старт лицевих точок; картка: «не для життєво критичних рішень» — у реєстрі ризиків |
| SAM 2 / 2.1 | Apache-2.0 | Apache-2.0 | маски, асистент анотації (v1); SA-1B — ризик походження; пакет `sam2` на PyPI — сторонній форк, не ставити |
| RF-DETR (розміри під Apache-2.0) | Apache-2.0 | Apache-2.0 | детектор зубів (v1); розміри під PML-1.0 — ні |
| PyTorch3D | BSD-3-Clause | — | L2 (v2) |
| Ultralytics YOLO | AGPL-3.0 | AGPL | не використовуємо |
| ViTPose, MAE, Mask2Former, HRNet з 300W | різні | некомерційні ваги | лише архітектура або не використовуємо |
| SAM 3, DINOv3 | власні ліцензії Meta з умовами | — | лише оцінка, у продукт — після юриста |

Повна таблиця з обґрунтуваннями — специфікація, розділ 10.4.

## 3. Набори даних

**Можна в продукт (CC BY 4.0):** AlphaDent (Zenodo 16582489), Annotated intraoral image dataset for dental
caries detection (Sci Data 2025), AIRC-LABDEN (Data in Brief 2026), Dental intraoral image dataset of
gingivitis (Data in Brief 2024), Teeth or Dental image dataset (Data in Brief 2024), 3D–2D dental
superimposition dataset (Zenodo 21769404), Poseidon3D (Zenodo 15608906).

**Лише з письмовим дозволом або після юридичної оцінки:** IOP-Compass і Bite2Text (CC BY-NC-SA 4.0, UNIMORE;
дозвіл має називати обидва набори й навчання моделей продукту, Q3), Teeth3DS+ (CC BY-NC-ND 4.0; ваш дозвіл —
зберегти письмово тут), EasyPortrait (share-alike), COde (згода пацієнтів — уточнити), COFW (права на зображення).

**Не для навчання моделей продукту:** 300W, iBUG, AFLW, Menpo, LaPa, CelebAMask-HQ, FFHQ, WFLW, FDTooth.
**Уникати, поки ліцензія неясна:** OMNI, Dentalai, Kaggle «Oral Diseases» та копії, IO150K, Smile.AI.

Ліцензія набору не замінює правової підстави для обробки даних пацієнтів (`docs/data-protocol.md`).

## 4. Реєстр чекпойнтів і наборів (заповнюється при кожному підключенні)

| Що | Версія / коміт | URL | SHA-256 | Ліцензія (файл-знімок) | Дата перевірки | Хто перевірив |
| --- | --- | --- | --- | --- | --- | --- |
| `face_landmarker.task` | — | — | — | Apache-2.0 | — | — |
| `dinov2_vitb14` | — | — | — | Apache-2.0 | — | — |
| Teeth3DS+ (дозвіл) | — | — | — | лист-дозвіл | — | — |

Ваги, яких немає в реєстрі, конвеєр не завантажує: `models/registry.py` перевіряє SHA-256 картки моделі.
