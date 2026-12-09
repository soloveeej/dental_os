# Команди перепису архіву з прикладом виводу

> Знімок на 10.12.2026, `main` @ `6275ae8`; правду кажуть файли. Команди перепису виконувались на комп'ютері клініки
> 31.10–05.11.2026 і 09–10.12 не повторювались; `mac_probe.sh` і `names_check.py` запущено на комп'ютері клініки
> 10.12.2026. Повний порядок — `packages/dental-photo/tools/archive_census/README.md`.

## Зв'язок з комп'ютером клініки

Інструменти з'являються, коли чат відкрито в застосунку Claude на Mac і додано теку.

| Що | Інструмент | Примітка |
| --- | --- | --- |
| які теки підключено | `get_device_info` | поле `connectedFolders` — шляхи тек на самому комп'ютері |
| виконати команду на Mac | `device_bash` | це Linux-оболонка на Mac; підключені теки — `$HOME/mnt/<назва теки>`; ліміт часу одного виклику — поле `timeout_ms` у схемі інструмента (10.12 — до 180 с, буває менше); `rm` заборонено |
| забрати файл у хмару | `device_stage_files` | шлях на самому комп'ютері (як у `connectedFolders`), а не `$HOME/mnt/…`; лише з підключених тек; файл потрапляє в `/mnt/user-data/uploads/<тека>/…` |
| покласти файл на Mac | `device_commit_files` | файл спершу покласти в `/mnt/user-data/outputs/`; призначення — шлях на самому комп'ютері в підключеній теці |
| покласти невеликий скрипт на Mac | `device_bash` | `cat > "$HOME/mnt/<тека>/_Q4_…/скрипти/ім'я.py" <<'EOF' … EOF` |

Домашня тека оболонки (`$HOME` поза `mnt/`) — тимчасова: лікар її не бачить, вона зникає разом із сесією, і файли з
неї `device_stage_files` не забирає. Усе потрібне одразу копіювати в `$HOME/mnt/<тека>/_Q4_…/`.

## Змінні й тека запуску

```bash
PHOTOS="$HOME/mnt/photos"; ARCHIVE="$HOME/mnt/5.2"; CARDS="$HOME/mnt/pacient"     # підключені теки
OUT="$ARCHIVE/_Q4_перевірка_архіву"                                             # файли для лікаря — поруч з архівом
W="<робоча тека>"; cd "$W"                                                       # звідси запускаються всі скрипти
```

Робоча тека `W` — одна тека, де лежать разом скрипти, їхні кеші (`q4_sessions.json`, `q4_features.jsonl`,
`q4_yunet.jsonl`, `cards_cache.jsonl`, `cards_views.jsonl`), бібліотеки (`cv4/`, `pylib/`), модель (`models/`) і
каскади (`cascades/`): `q4_split.py` і `cards_split.py` читають кеші з поточної теки. 31.10–05.11 нею була домашня
тека оболонки; 09.12 скрипти звідти скопійовано в `$OUT/скрипти/`, кеші — в `$OUT/кеш_підрахунку/`. Щоб продовжити
підрахунок з кешу, зібрати `W` у підключеній теці (наприклад, `$OUT/робоча/`): скопіювати туди скрипти й кеші,
поставити бібліотеки й модель (нижче).

**Перед будь-яким запуском, що пише файли для лікаря:** `q4_views.py`, `q4_faces.py` (і з `--labels-only`),
`q4_split.py`, `cards_split.py` відкривають `candidates.csv`, `views_by_photo.csv` і список сканів на запис і стирають
колонки, які заповнив лікар. Запускати лише з `--out` у нову порожню теку; `cards_split.py` — з новою текою другим
аргументом, не з текою чинного списку.

## Що вже лежить на Mac

```bash
bash "$HOME/mnt/5.2/_Q4_перевірка_архіву/скрипти/mac_probe.sh"      # або вміст скрипта як команда device_bash
```
```text
== connected folders
5.2
pacient
photos
--- 5.2/_Q4_перевірка_архіву
(data, not read)       13861  candidates.csv
(data, not read)      336533  views_by_photo.csv
7e49ccdbf28745bb       5302  ПРОЧИТАЙ.txt
(data, not read)     2311790  кеш_підрахунку/cards_cache.jsonl
(data, not read)        1361  підсумки_прогонів/cards.out
0fdb4367b1b6a959      12710  скрипти/cards_census.py
8f2383e4dd3cfbb4     232589  скрипти/face_detection_yunet_2023mar.onnx
…
--- pacient/_Q4_перевірка_карток
(data, not read)       97825  STL_для_тесту_і_валідації.csv
04a8f32b982c0f70       3309  ПРОЧИТАЙ.txt
STL/: 0 folders, 0 files (not listed)
== python: Python 3.10.12; pillow: 12.3.0; cv2: 5.1.0 False
```

Скрипт називає лише файли, яким цю назву дала сама робота; усе інше рахує рядком `N other files (names not shown)`.

## Бібліотеки й модель (у робочу теку)

```bash
python3 -m pip install --quiet --no-deps --target "$W/cv4"   opencv-python-headless==4.12.0.88
python3 -m pip install --quiet --no-deps --target "$W/pylib" olefile==0.47
PYTHONPATH=$W/cv4 python3 -c "import cv2; print('cv2', cv2.__version__, hasattr(cv2,'CascadeClassifier'))"
curl -sSL -m 60 -o "$W/models/face_detection_yunet_2023mar.onnx" \
  https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
sha256sum "$W/models/face_detection_yunet_2023mar.onnx"     # 8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4
```
```text
cv2 4.12.0 True
```

## Скрипти: що друкують (усі — з робочої теки `W`; 09–10.12 не запускались)

EXIF (без відкриття знімків):

```bash
timeout 175 python3 exif_census.py "$HOME/mnt/photos" "$HOME/mnt/5.2" > census.json 2> census.err; echo "exit $?"
```

Вихід — JSON з кількостями: `totals` (фото, дзеркалки, смартфони, з GPS), `sessions_by_size`, `camera_models`,
`units_with_mesh`, кількість фото за місяцями. Жодної назви.

Види знімків (після дозволу), з продовженням:

```bash
PYTHONPATH=$W/cv4 timeout 170 python3 q4_views.py "$PHOTOS" "$ARCHIVE" --out "$OUT" --cascades "$W/cascades" --budget 120 --procs 4
```
```text
{"sessions_ge9": 190, "patients_with_session_ge9": 93, "photos_in_sessions": 2624, "decodable": 2594}
PROGRESS 21/40 - run again to continue
```
(другий рядок — із синтетичного тесту: формат той самий.) Далі знову та сама команда, доки останній рядок не стане `DONE`. Підсумок без перерахунку:

```bash
PYTHONPATH=$W/cv4 python3 q4_views.py "$PHOTOS" "$ARCHIVE" --out "$OUT" --labels-only > views2.out      # переписує обидва CSV у $OUT
```

Картки Word:

```bash
PYTHONPATH=$W/pylib:$W timeout 170 python3 cards_census.py "$CARDS" --work "$W" --budget 140 --procs 4 --sessions q4_sessions.json > cards.out
```
```text
{"files": 2700, "totals": {"files_doc": 2511, "files_docx": 189, "pictures": 14887, …}, "pictures_per_doc": {…}, "docs_by_year_created": {…}, …}
```

Список для тесту (порядок фіксується до пошуку сканів):

```bash
PYTHONPATH=$W/cv4:$W/pylib:$W python3 cards_split.py "$CARDS" "<НОВА порожня тека>" q4_sessions.json > cards_split.out
```

Друкує JSON з кількостями (`seed`, `in_list`, `without_exif_date`, …) і назву файла списку; сам список пише в теку
з другого аргументу — наново. 05.11 другим аргументом була тека `$CARDS/_Q4_перевірка_карток`: тепер там список,
який заповнює лікар, тож туди більше не запускати. 05.11 вивід команди не зберегли у файл, і числа лишились тільки
в нотатці — тому `> cards_split.out`.

## Перевірка перед тим, як щось забрати

```bash
D="$HOME/mnt/5.2/_Q4_перевірка_архіву"
python3 "$D/скрипти/names_check.py" "$D"/підсумки_прогонів/cards.out "$D"/підсумки_прогонів/views2.out
python3 "$D/скрипти/names_check.py" "$D/candidates.csv"; echo "exit $?"
```
```text
…/cards.out: lines 1, with a path 0, with a name-like pair 0, distinct words 39 (Cyrillic 0, once-only 39) -> counts only, as far as this check sees
…/views2.out: lines 276, with a path 0, with a name-like pair 0, distinct words 57 (Cyrillic 0, once-only 45) -> counts only, as far as this check sees
…/candidates.csv: lines 94, with a path 0, with a name-like pair 46, distinct words 166 (Cyrillic 157, once-only 130) -> LOOKS LIKE NAMES - do not copy
exit 1
```

Скрипт друкує лише лічильники, не текст файла. Звичайний текст (інструкція лікарю) теж дає «LOOKS LIKE NAMES»:
перевірка груба, вона для виходів скриптів. Короткий список однослівних назв вона пропустить — тому забирати можна
лише збережений стандартний вивід скриптів перепису (його тримають без назв тести), а будь-який інший файл із тек
`_Q4_…` не читати й не забирати, навіть якщо перевірка його пропускає.

## Тести скриптів (у хмарі, на синтетичних даних)

```bash
cd packages/dental-photo/tools/archive_census
uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -r requirements.txt
ARCHIVE_CENSUS_YUNET=/шлях/face_detection_yunet_2023mar.onnx .venv/bin/python -m pytest tests -q
```
```text
......                                                                   [100%]
```

Без моделі чи LibreOffice частина тестів пропускається з поясненням — це «не запускалось», не «пройшло».
