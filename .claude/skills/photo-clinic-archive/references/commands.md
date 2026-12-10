# Команди перепису архіву з прикладом виводу

> Знімок на 10.12.2026, `main` @ `d76f6c0`; правду кажуть файли. Команди перепису виконувались на комп'ютері клініки
> 31.10–05.11.2026 і 09–10.12 не повторювались; `mac_probe.sh` і `names_check.py` запущено на комп'ютері клініки
> 10.12.2026. Повний порядок — `packages/dental-photo/tools/archive_census/README.md`.

## Зв'язок з комп'ютером клініки

Інструменти з'являються, коли чат відкрито в застосунку Claude на Mac і додано теку.

| Що | Інструмент | Примітка |
| --- | --- | --- |
| які теки підключено | `get_device_info` | поле `connectedFolders` — шляхи тек на самому комп'ютері |
| виконати команду на Mac | `device_bash` | це Linux-оболонка на Mac; підключені теки — `$HOME/mnt/<назва теки>`; ліміт часу одного виклику — поле `timeout_ms` у схемі інструмента (10.12 — 120 с без нього, до 180 с з `timeout_ms: 180000`; буває менше); видалення (`rm`) вимкнено — дозвіл дає лише користувач |
| забрати файл у хмару | `device_stage_files` | шлях на самому комп'ютері (як у `connectedFolders`), а не `$HOME/mnt/…`; лише з підключених тек; файл потрапляє в `/mnt/user-data/uploads/<тека>/…` |
| покласти файл на Mac | `device_commit_files` | файл спершу покласти в `/mnt/user-data/outputs/`; призначення — шлях на самому комп'ютері в підключеній теці; після запису звірити `sha256sum` на Mac: файл, щойно змінений у хмарі, 10.12 першого разу приїхав у старій версії |
| покласти невеликий скрипт на Mac | `device_bash` | `cat > "$HOME/mnt/<тека>/_Q4_…/скрипти/ім'я.py" <<'EOF' … EOF`; спершу `[ -e "<той шлях>" ] && echo EXISTS` — `cat >` мовчки затирає файл з такою назвою |

Домашня тека оболонки (`$HOME` поза `mnt/`) — тимчасова: лікар її не бачить, і файли з неї `device_stage_files` не
забирає. Вона живе, доки живе сесія чату на цьому комп'ютері (з 31.10 до 09.12 пережила), але розраховувати на це
не можна. Усе потрібне одразу копіювати в `$HOME/mnt/<тека>/_Q4_…/`.

**Підключених тек не лістити.** `device_list_dir`, `ls` чи `find` без фільтра на теці архіву друкують назви тек
пацієнтів — це імена. Дивитись можна лише теки `_Q4_…` (скриптом `mac_probe.sh`) і кількості
(`ls "$ARCHIVE" | wc -l`). Опис інструмента `device_bash` радить спершу `device_list_dir` — тут цього не робити.

**Помилки — теж у файл.** Повідомлення Python про помилку зазвичай цитує шлях до файла, на якому впало, тобто
назву теки чи картки пацієнта. Тому кожна команда перепису має `> ім'я.out 2> ім'я.err`, а з файла помилок у чат
іде лише кількість рядків і назви винятків: `wc -l < ім'я.err; grep -oE '^[A-Za-z.]+(Error|Exception)' ім'я.err | sort | uniq -c`.

## Змінні й тека запуску

```bash
PHOTOS="$HOME/mnt/photos"; ARCHIVE="$HOME/mnt/5.2"; CARDS="$HOME/mnt/pacient"     # підключені теки
LIVE="$ARCHIVE/_Q4_перевірка_архіву"            # чинна тека: списки з позначками лікаря — сюди НЕ писати
NEW="$ARCHIVE/_Q4_перевірка_архіву_$(date +%F)"  # нова тека цього підрахунку; для карток — "$CARDS/_Q4_перевірка_карток_$(date +%F)"
[ -e "$NEW" ] && echo "EXISTS: якщо це не тека цього самого підрахунку, взяти іншу назву"; mkdir -p "$NEW"
W="$NEW/робоча"; mkdir -p "$W/cv4" "$W/pylib" "$W/models" "$W/cascades"; cd "$W"  # звідси запускаються всі скрипти
```

`device_bash` не тримає змінних між викликами: ці рядки стоять на початку кожної команди (дату в `NEW` тоді
вписати числом, щоб наступного дня тека лишилась та сама).

Робоча тека `W` — одна тека, де лежать разом скрипти, їхні кеші (`q4_sessions.json`, `q4_features.jsonl`,
`q4_yunet.jsonl`, `cards_cache.jsonl`, `cards_views.jsonl`), бібліотеки (`cv4/`, `pylib/`), модель (`models/`) і
каскади (`cascades/`): `q4_split.py` і `cards_split.py` читають кеші з поточної теки. 31.10–05.11 нею була домашня
тека оболонки; 09.12 скрипти звідти скопійовано в `$LIVE/скрипти/`, кеші — в `$LIVE/кеш_підрахунку/`. Щоб
продовжити підрахунок з кешу, зібрати `W` у новій теці: `cp "$LIVE"/скрипти/*.py "$W"/` і
`cp "$LIVE"/кеш_підрахунку/* "$W"/`, поставити бібліотеки й модель (нижче). `q4_sessions.json` пише `q4_views.py`.

**Перед будь-яким запуском, що пише файли для лікаря:** `q4_views.py`, `q4_faces.py` (і з `--labels-only`),
`q4_split.py`, `cards_split.py` відкривають `candidates.csv`, `views_by_photo.csv` і список сканів на запис і стирають
колонки, які заповнив лікар. Тому `--out` (у `cards_split.py` — другий аргумент) — завжди `$NEW`, ніколи `$LIVE` і
ніколи чинна тека карток. Повторний запуск того самого підрахунку «доки не `DONE`» пише в ту саму `$NEW`: там ще
немає позначок лікаря. Щойно лікар почав заповнювати файл у теці, вона стає чинною — наступний підрахунок іде в
нову.

## Що вже лежить на Mac

```bash
bash "$HOME/mnt/5.2/_Q4_перевірка_архіву/скрипти/mac_probe.sh"      # або вміст скрипта як команда device_bash
sha256sum "$HOME/mnt/5.2/_Q4_перевірка_архіву/скрипти/"{mac_probe.sh,names_check.py} | cut -c1-16
# у клоні: sha256sum .claude/skills/photo-clinic-archive/scripts/* | cut -c1-16 — має збігтися; ні — покласти чинні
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

Скрипт називає лише файли з точного переліку назв, які дала сама ця робота (списки, скрипти, збережені виводи,
кеші); усе інше рахує рядком `N other files (names not shown)`. Теки `_Q4*` він шукає до третього рівня під кожною
підключеною текою, проміжні теки показує як `*`; якщо не знайшов жодної — так і пише. Новий вивід з новою назвою
потрапить у «інші», доки назву не додано в перелік у скрипті.

## Бібліотеки й модель (у робочу теку)

```bash
python3 -m pip install --quiet --no-deps --target "$W/cv4"   opencv-python-headless==4.12.0.88
python3 -m pip install --quiet --no-deps --target "$W/pylib" olefile==0.47
PYTHONPATH=$W/cv4 python3 -c "import cv2; print('cv2', cv2.__version__, hasattr(cv2,'CascadeClassifier'))"
cp "$LIVE/скрипти/face_detection_yunet_2023mar.onnx" "$W/models/"        # модель уже лежить на Mac
sha256sum "$W/models/face_detection_yunet_2023mar.onnx"     # 8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4
```
```text
cv2 4.12.0 True
```

Якщо моделі на Mac немає — `curl -sSL -m 60 -o "$W/models/face_detection_yunet_2023mar.onnx"
https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx` (так
її взято 31.10). Мережа з оболонки на Mac іде через список дозволених адрес: якщо PyPI чи GitHub недоступні —
сказати користувачу, а не шукати обхід. `--no-deps`: numpy і Pillow беруться ті, що вже є на Mac.

## Скрипти: що друкують (усі — з робочої теки `W`; 09–10.12 не запускались)

EXIF (без відкриття знімків):

```bash
timeout 175 python3 exif_census.py "$PHOTOS" "$ARCHIVE" > census.json 2> census.err; echo "exit $?"; wc -l < census.err
```

Вихід — JSON з кількостями: `totals` (фото, дзеркалки, смартфони, з GPS), `sessions_by_size`, `camera_models`,
`units_with_mesh`, кількість фото за місяцями. Жодної назви. Бюджету часу цей скрипт не має: `exit 124` означає, що
вивід обрізано, — такий файл не брати. Усі команди з `timeout 170…175` потребують `timeout_ms: 180000` у виклику.

Види знімків (після дозволу), з продовженням:

```bash
PYTHONPATH=$W/cv4 timeout 170 python3 q4_views.py "$PHOTOS" "$ARCHIVE" --out "$NEW" --cascades "$W/cascades" --budget 120 --procs 4 > views.out 2> views.err; tail -2 views.out; wc -l < views.err
```
```text
{"sessions_ge9": 190, "patients_with_session_ge9": 93, "photos_in_sessions": 2624, "decodable": 2594}
PROGRESS 21/40 - run again to continue
```
(другий рядок — із синтетичного тесту: формат той самий.) Далі знову та сама команда, доки останній рядок не стане `DONE`. Підсумок без перерахунку:

```bash
PYTHONPATH=$W/cv4 python3 q4_views.py "$PHOTOS" "$ARCHIVE" --out "$NEW" --labels-only > views2.out 2> views2.err     # переписує обидва CSV у $NEW
```

Картки Word:

```bash
PYTHONPATH=$W/pylib:$W timeout 170 python3 cards_census.py "$CARDS" --work "$W" --budget 140 --procs 4 --sessions q4_sessions.json > cards.out 2> cards.err; wc -l < cards.err
```
```text
{"files": 2700, "totals": {"files_doc": 2511, "files_docx": 189, "pictures": 14887, …}, "pictures_per_doc": {…}, "docs_by_year_created": {…}, …}
```

Список для тесту (порядок фіксується до пошуку сканів):

```bash
NEWC="$CARDS/_Q4_перевірка_карток_<дата числом>"; [ -e "$NEWC" ] && echo EXISTS; mkdir -p "$NEWC"
PYTHONPATH=$W/cv4:$W/pylib:$W python3 cards_split.py "$CARDS" "$NEWC" q4_sessions.json > cards_split.out 2> cards_split.err; wc -l < cards_split.err
```

Друкує JSON з кількостями (`seed`, `in_list`, `without_exif_date`, …) і назву файла списку; сам список пише в теку
з другого аргументу — наново. 05.11 другим аргументом була тека `$CARDS/_Q4_перевірка_карток`: тепер там список,
який заповнює лікар, тож туди більше не запускати. 05.11 вивід команди не зберегли у файл, і числа лишились тільки
в нотатці — тому `> cards_split.out`.

Решта вісім скриптів (`structure.py`, `keywords.py`, `flow.py`, `extra.py`, `docx_census.py`, `cards_views.py`,
`q4_faces.py`, `q4_split.py`), зерно й страти — `packages/dental-photo/tools/archive_census/README.md`, «Як це
запускалось на Mac клініки»; до кожної команди звідти додавати `> ім'я.out 2> ім'я.err` і теку `$NEW`.

## Перевірка перед тим, як щось забрати

```bash
D="$HOME/mnt/5.2/_Q4_перевірка_архіву"
python3 "$D/скрипти/names_check.py" "$D"/підсумки_прогонів/cards.out "$D"/підсумки_прогонів/views2.out; echo "exit $?"
python3 "$D/скрипти/names_check.py" "$D/candidates.csv"; echo "exit $?"
```
```text
…/cards.out: lines 1, with a path 0, with a name-like pair 0, distinct words 39 (Cyrillic 0, once-only 39) -> counts only, as far as this check sees
…/views2.out: lines 276, with a path 0, with a name-like pair 0, distinct words 57 (Cyrillic 0, once-only 45) -> counts only, as far as this check sees
exit 0
…/candidates.csv: lines 94, with a path 0, with a name-like pair 46, distinct words 166 (Cyrillic 157, once-only 130) -> LOOKS LIKE NAMES - do not copy
exit 1
```

Скрипт друкує лише лічильники й назву файла (без теки; назву не латиницею не показує), не текст. Код виходу: 0 —
усі файли схожі на числа; 1 — хоч один схожий на назви, не є текстом UTF-8 (таблиця з Excel, файл Word) або не
читається; 2 — файла не дано. Звичайний текст (інструкція лікарю) теж дає «LOOKS LIKE NAMES»: перевірка груба, вона
для виходів скриптів. Короткий список однослівних назв, назви великими літерами чи прізвище з ініціалами вона
пропустить — тому забирати можна лише збережений стандартний вивід скриптів перепису (його тримають без назв
тести), а будь-який інший файл із тек `_Q4_…` не читати й не забирати, навіть якщо перевірка його пропускає.
Якщо перевірка хибно зупинила справжній вивід з числами — файл лишається в клініці; потрібні числа друкує окрема
команда на Mac, яка виводить лише ключі й числа (наприклад, `python3 -c` з `json.load`).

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
