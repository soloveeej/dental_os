# Перепис архіву клініки: скрипти, якими пораховано фото й картки (31.10–05.11.2026)

Дванадцять скриптів, які рахували архів фото клініки на комп'ютері лікаря, і тести до них. Це не частина
`photoanalysis`: пакет їх не імпортує, образ їх не містить. Вони лежать тут, щоб перепис можна було повторити й
перевірити, звідки взялося кожне число в `docs/knowledge-base.md`, 4.5.

Файли скриптів — ті самі байти, що працювали на Mac клініки (sha256 — у таблиці внизу). Їх не причісували навмисно:
змінений скрипт — уже не той, що дав числа.

## Головне правило

Скрипти запускаються **на комп'ютері клініки**. У стандартний вивід ідуть лише кількості, гістограми й анонімні
шаблони з літер (`IIIIPR` — чотири інтраоральні, профіль, анфас у спокої). Усе, де є назва теки, картки чи шлях, вони
пишуть у файли поруч з архівом (`candidates.csv`, `views_by_photo.csv`, `STL_для_тесту_і_валідації.csv`, кеші
`*.jsonl`) — ці файли з клініки не виходять і в репозиторій не потрапляють. Тести це тримають: назви синтетичних тек
(«канарки») не мають з'явитись у виводі.

Перед запуском на знімках (не лише на заголовках файлів) потрібен дозвіл лікаря: `q4_views.py`, `q4_faces.py` і
`cards_views.py` декодують фото в пам'яті.

**Списки, які заповнює лікар, скрипти переписують наново.** `q4_views.py`, `q4_faces.py` (і з `--labels-only`),
`q4_split.py` і `cards_split.py` відкривають `candidates.csv`, `views_by_photo.csv` і список сканів на запис: повторний
запуск у ту саму теку стирає колонки, які лікар уже заповнив. Тому повторний запуск — лише з `--out` (для
`cards_split.py` — другим аргументом) у нову порожню теку; чинні списки не чіпати.

## Що є що

| Скрипт | Що читає | Що дає | Тест |
| --- | --- | --- | --- |
| `structure.py` | назви тек | будова архіву: кількості й шаблони назв («слова», «слова+дата») | `test_exif_scripts.py` |
| `keywords.py` | назви тек верхнього рівня | класи ключових слів у назвах, без самих назв | те саме |
| `exif_census.py` | заголовки EXIF (пікселі не декодуються) | фото, камери, сеанси (≥ 9 фото за день), теки зі сканами | те саме |
| `flow.py` | EXIF | повні сеанси й нові пацієнти за роками | те саме |
| `extra.py` | EXIF, байти | чи є координати GPS, точні копії між теками | те саме |
| `q4_views.py` | фото сеансів (зменшені, у пам'яті) | оцінка виду за каскадами Haar і часткою кольорів; `candidates.csv`, `views_by_photo.csv` | `test_q4_views.py` |
| `q4_faces.py` | кеш `q4_views.py` і фото | оцінка виду за YuNet: анфас, три чверті, профіль, посмішка чи спокій; переписує обидва CSV | `test_q4_faces.py` |
| `q4_split.py` | кеші попередніх двох | фіксований випадковий порядок кандидатів (seed 20261102). **Список скасовано 05.11** | немає |
| `docx_census.py` | будова `.docx` і заголовки зображень | кількість фото в картках, розміри, поворот і обрізання в Word | `test_docx_census.py` |
| `cards_census.py` | `.docx` і `.doc` (OLE), заголовки зображень | 2 700 карток: фото, формати, роки, збіг назв з теками фото | `test_cards_census.py` |
| `cards_views.py` | фото з карток (у пам'яті) | оцінка виду кожного фото картки (YuNet) | `test_cards_views.py` |
| `cards_split.py` | кеші двох попередніх | чинний список для тесту й валідації: 630 пацієнтів, seed 20261105 | немає |

Чого тести не тримають. `q4_split.py` і `cards_split.py` працювали лише на архіві клініки: їм потрібні фото з
обличчями, які знаходить детектор, а фото облич у репозиторій не потрапляють. `q4_split.py` на порожньому списку
кандидатів падає з діленням на нуль (не виправлено: скрипт збережено таким, яким він був). Оцінки видів не звірено з
ручною розміткою; детектор посмішки занижує (`docs/lessons.md`, п. 9). Скрипти з пулом процесів (`q4_views.py`,
`q4_faces.py`, `cards_census.py`, `cards_views.py`) можуть не повернутись після вичерпання бюджету часу: 09.12 під
навантаженням `q4_views.py` один раз завис — обидва робочі процеси завершились, головний чекав. Зроблене на той
момент уже в кеші, тож повторний запуск продовжує; тому на Mac кожен виклик ішов під `timeout`, а тести зупиняють
і перезапускають скрипт, який не повернувся (`tests/census_env.py`).

## Як це запускалось на Mac клініки

Через зв'язок чату з комп'ютером (застосунок Claude на Mac, теки «5.2», «photos», «pacient» підключено). Там були
Python 3.10, Pillow, numpy і OpenCV 5.0.0 без `CascadeClassifier`, тому решта ставилась у робочу теку, а не в систему:

```bash
W=<робоча тека на комп'ютері клініки>          # кеші з шляхами лежать тут і лишаються в клініці
python3 -m pip install --no-deps --target "$W/cv4"   opencv-python-headless==4.12.0.88
python3 -m pip install --no-deps --target "$W/pylib" olefile==0.47
curl -sSL -o "$W/models/face_detection_yunet_2023mar.onnx" \
  https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
# каскади Haar (чотири XML: frontalface_default, profileface, eye, eye_tree_eyeglasses) — у "$W/cascades";
# вони є в теці cv2/data колеса opencv-python 4 і в репозиторії opencv, data/haarcascades (у колесах OpenCV 5 їх немає)
```

Модель YuNet — OpenCV Zoo, ліцензія MIT, sha256
`8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`. Вона використана для разового підрахунку, у продукт
не входить і в git не лежить.

Порядок і команди (один виклик через зв'язок обмежений ≈ 3 хвилинами, тому довгі скрипти мають `--budget` і
продовжують з кешу — запускати, доки не надрукують `DONE`). **Тека для списків — нова.** 31.10 і 05.11 скрипти
писали в `$ARCHIVE/_Q4_перевірка_архіву` і `$CARDS/_Q4_перевірка_карток`; тепер там списки з позначками лікаря,
і запуск туди їх зітре. Тому нижче `NEW` і `NEWC` — нові теки з датою в назві. До кожної команди додавати
`2> ім'я.err`: повідомлення про помилку цитує шлях до файла пацієнта й не має потрапити на екран.

```bash
cd "$W"
# 1. Теки фото: будова й EXIF (31.10)
python3 structure.py "$PHOTOS" "$ARCHIVE";  python3 keywords.py "$ARCHIVE"
python3 exif_census.py "$PHOTOS" "$ARCHIVE" > census.json
python3 flow.py "$PHOTOS" "$ARCHIVE";  python3 extra.py "$PHOTOS" "$ARCHIVE"
# 2. Види знімків у теках фото (31.10; після дозволу лікаря відкривати знімки)
NEW="$ARCHIVE/_Q4_перевірка_архіву_<дата>"; mkdir -p "$NEW"       # не чинна тека зі списками лікаря
PYTHONPATH=$W/cv4 python3 q4_views.py "$PHOTOS" "$ARCHIVE" --out "$NEW" --cascades "$W/cascades" --budget 120 --procs 4
PYTHONPATH=$W/cv4 python3 q4_views.py "$PHOTOS" "$ARCHIVE" --out "$NEW" --labels-only > views2.out
PYTHONPATH=$W/cv4 python3 q4_faces.py --model "$W/models/face_detection_yunet_2023mar.onnx" --out "$NEW" --budget 140 --procs 4
PYTHONPATH=$W/cv4 python3 q4_faces.py --model "$W/models/face_detection_yunet_2023mar.onnx" --out "$NEW" --labels-only > faces2.out
# 3. Картки Word (05.11)
PYTHONPATH=$W/pylib:$W python3 cards_census.py "$CARDS" --work "$W" --budget 140 --procs 4 --sessions q4_sessions.json > cards.out
PYTHONPATH=$W/cv4:$W/pylib:$W python3 cards_views.py "$CARDS" --work "$W" \
    --model "$W/models/face_detection_yunet_2023mar.onnx" --budget 140 --procs 4 > cviews.out
# 4. Список для тесту й валідації (05.11): порядок фіксується ДО пошуку сканів
NEWC="$CARDS/_Q4_перевірка_карток_<дата>"; mkdir -p "$NEWC"       # не чинна тека зі списком, яким іде лікар
PYTHONPATH=$W/cv4:$W/pylib:$W python3 cards_split.py "$CARDS" "$NEWC" q4_sessions.json > cards_split.out
```

Підсумкові виходи цих прогонів — `docs/evidence/archive-census-2026-11/`. Тексти для лікаря, які лежать поруч зі
списками на Mac, — `instructions/` (без даних пацієнтів).

Де це лежить на Mac клініки (09.12.2026): `Desktop/5.2/_Q4_перевірка_архіву/` — `скрипти/` (ці 12 файлів і модель),
`підсумки_прогонів/`, `кеш_підрахунку/` (кеші з шляхами), `candidates.csv`, `views_by_photo.csv`, скасований список;
`Downloads/pacient/_Q4_перевірка_карток/` — чинний список і тека `STL`.

## Тести

```bash
cd packages/dental-photo/tools/archive_census
uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -r requirements.txt
ARCHIVE_CENSUS_YUNET=/шлях/до/face_detection_yunet_2023mar.onnx .venv/bin/python -m pytest tests -q
```

Потрібні ще LibreOffice (`soffice`: робить із синтетичної `.docx` стару `.doc`) і модель YuNet. Без них відповідні тести
пропускаються й кажуть, чого бракує, — пропущений тест не рахується як пройдений. Тести пакета
(`.venv/bin/python -m pytest` у `packages/dental-photo`) цю теку не збирають.

Тести відновлено з історії чату 09.12.2026 і змінено в трьох місцях: синтетичні назви й роки 2090–2099 замість
правдоподібних прізвищ і дат; заголовок колонки в `test_q4_faces.py` — як в остаточному скрипті; межа циклу відновлення
в `test_q4_views.py` — 45 запусків замість 20 (запуск без бюджету часу обробляє щонайменше одне фото з 40).

## sha256 скриптів (як на Mac клініки, 09.12.2026)

| Файл | sha256 |
| --- | --- |
| `cards_census.py` | `0fdb4367b1b6a9596d8559a1ab3d4374a514496c46ca5c87107aca0498e20a04` |
| `cards_split.py` | `34dd204d854accfab7fdd43744ea829ad31985e4a71c36e3bbd870d6ddc4ec38` |
| `cards_views.py` | `e9744bb6c786cd91379de412d6c80d75a5a977ced16b4e17ba6678dedf63d205` |
| `docx_census.py` | `2f55d7628ba1f917f52cd3fdf1b20b70838c96d18a273dcc6a296e2723feed85` |
| `exif_census.py` | `e05732218898720eb49dc9f92240ad5d3c781cd29e2d29f06907d81b90f43c14` |
| `extra.py` | `d10bc3d99476b802cffea48223905cde16cd0c4db0353cd681330bfbe71013dd` |
| `flow.py` | `dc99f484562076f967170d6e4b06f709458c1a63c0bb0d90f50d400907b4b0ec` |
| `keywords.py` | `cab5c1e268a53a1c430d5121e2fe3fbec6f59bade443f5afa445f6f2796e77e2` |
| `q4_faces.py` | `333921076557de45716856adf8e8b0e9bd5440c5c3bca785b9fbc1761a4b15ec` |
| `q4_split.py` | `856e53dd0469890e7b8ec3186c692cd661a4aeedd5d499dd6e4ad2f128240f57` |
| `q4_views.py` | `ad91cb75a307ec3d1a8963f3eb7ead47210e0f533a334dd0d64ad7523c167476` |
| `structure.py` | `37706ef7c40e06240e252cf73b352a6f20624002044560bc37e92f890056f56e` |
