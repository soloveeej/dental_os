"""Apply the photo chat's additions of 09-10.12.2026 to the current claude/index.md (read from the Project just before).

    python3 make_index2.py SRC DST PHOTO2 ROOT MAIN SKILLS_TSV

SRC - the note as read from the Project; DST - the note to write; PHOTO2, ROOT - this chat's `photo:` commits and
its `root:` commits, each as a ready list with backticks; MAIN - `main` after the push; SKILLS_TSV - lines `name<TAB>bytes<TAB>sha256`
of the .skill files sent to the user. Every replacement must find its anchor exactly once, or the script stops.
"""
import sys

src, dst, photo2, root, main, skills_tsv = sys.argv[1:7]
s = open(src, encoding="utf-8").read()
skills = [line.rstrip("\n").split("\t") for line in open(skills_tsv, encoding="utf-8") if line.strip()]


def sub(a, b):
    global s
    assert s.count(a) == 1, (a[:80], s.count(a))
    s = s.replace(a, b)


# 1. title line: what changed when; the line of `main`
sub("; 09–10.12 — МРТ: кеш чату розробки врятовано, докази в репозиторії, скіли `dental-os-*`, нотатку скорочено)",
    "; 09–10.12 — МРТ: кеш чату розробки врятовано, докази в репозиторії, скіли `dental-os-*`, нотатку скорочено; "
    "09–10.12 — фото: кеш чату розробки врятовано, докази в репозиторії, скіли `dental-os-photo`, `-photo-spec`, "
    "`-clinic-archive`, нотатку скорочено)")
sub("на 10.12 після доказів МРТ і скілів — `71a6d3b`.",
    f"на 10.12 після доказів МРТ і скілів — `71a6d3b`; після порятунку чату «фото» і його скілів — `{main}`.")
# 2. the row of the photo note
sub("| `claude/photo-analysis.md` | фото: специфікація, код (0.3.0 у репозиторії), перепис архіву, рішення, які чекають на лікаря | 25.11 |",
    "| `claude/photo-analysis.md` | фото: коротко — де стан, головні рішення, що чекає на лікаря й юриста, як продовжити "
    "(скіл `dental-os-photo`); подробиці — `packages/dental-photo/docs/`. Історія роботи до 25.11 (довга нотатка) — у "
    "репозиторії: `packages/dental-photo/docs/history/project-note-2026-11-25.md` | 10.12 |")
# 3. a new "what changed" section, before the list of what lies outside
new = f"""## Що змінилося 09–10.12 (фото: кеш чату врятовано, скіли)
- **Фото: усе, що жило лише в чаті розробки «фото» і кеші його сесії, збережено** (`photo:` {photo2}; коду, тестів і контракту пакета не змінено — вони ті самі, що на `015ba80`): `packages/dental-photo/tools/archive_census/` — дванадцять скриптів перепису архіву клініки (ті самі байти, що рахували архів на Mac) з тестами на синтетиці; `docs/history/` — бриф, відповіді на Q1–Q5, усі повідомлення лікаря дослівно, завдання агентам, довга нотатка стану на 25.11; `docs/knowledge-base.md`, `docs/lessons.md`, `docs/open-questions.md`; `docs/spec/` — знімок специфікації (редакція 147); `docs/evidence/` — виходи перепису (лише числа), журнали прогонів, опис чату й кешу з sha256 кожного файла. Не відновлюються: журнали прогонів поломок 18.11 і 25.11, переліки знахідок двох оглядів 30.10, вивід шести скриптів перепису (числа з них лишились у базі знань).
- **Перший прогін усього переліку навмисних поломок фото на дереві 0.3.0** (09.12): 150 зі 152 спіймано, дві надлишкові — як записано в переліку, три комбінації спіймано; журнали — `packages/dental-photo/docs/evidence/breaks-2026-12-09/`.
- **Скіли модуля фото** (`root:` {root}; вихідники — `skills/`): `dental-os-photo` (робота з модулем: зміна, знахідки аудиту, контракт з платформою), `dental-os-photo-spec` (правка специфікації в Claude Docs), `dental-os-clinic-archive` (перепис архіву на комп'ютері клініки: назовні лише числа; список пацієнтів для тесту). До спільних `dental-os-independent-review` і `dental-os-handover` додано по кілька рядків і два файли: огляд документа й фактів із джерел без клонів; відновлення файлів, записаних у чаті через оболонку. Правила трьох скілів тримає `tests/test_photo_skills.py`; сторож тепер відхиляє й файли `.skill`. Скіли двічі читав агент без контексту чату: перше коло — 51 зауваження, друге — 1 блокер (записані команди перепису писали в чинну теку зі списками лікаря), 12 суттєвих і 84 дрібні; блокер і всі суттєві виправлено, третього кола не було. Запис — `packages/dental-photo/docs/evidence/skills-fresh-agent-check-2026-12-10.md`. Підключає скіли користувач.
- **На комп'ютері клініки** (10.12, зв'язок через застосунок Claude): скрипти перепису звірено за sha256 з репозиторієм; тека сканів `Downloads/pacient/_Q4_перевірка_карток/STL` порожня — лікар сканів ще не клав. Повторний запуск скриптів, що пишуть списки (`cards_split.py`, `q4_split.py`, `q4_views.py`, `q4_faces.py`), стирає колонки, які заповнив лікар: запускати лише в нову теку (`packages/dental-photo/tools/archive_census/README.md`).
- Рішень лікаря 09–10.12 не було: п'ять рішень від 18.11 чекають і далі (`packages/dental-photo/docs/open-questions.md`). Нотатку `claude/photo-analysis.md` скорочено.

"""
sub("## Що лежить поза репозиторієм і проєктом\n", new + "## Що лежить поза репозиторієм і проєктом\n")
# 4. what lies outside the repository and the project
skill_lines = ", ".join(f"`{name}` ({size} байтів, sha256 `{sha}`)" for name, size, sha in skills)
sub("- **Цілий файл брифу блоку 3** — вкладення `dental-plan-block3-prompt.md` у чаті від 30.11 (у Проєкті той самий текст лежить двома частинами).\n",
    "- **Цілий файл брифу блоку 3** — вкладення `dental-plan-block3-prompt.md` у чаті від 30.11 (у Проєкті той самий текст лежить двома частинами).\n"
    f"- **Файли скілів** (чат «фото», 10.12): {skill_lines}. Зібрано з `skills/` на `{main}` тим самим `pack_skill.py`; "
    "скіл `dental-os-photo-spec` має лише `SKILL.md` і показаний у чаті «фото» карткою. Файли двох спільних скілів "
    "(`dental-os-independent-review`, `dental-os-handover`) новіші за названі в рядку чату «мрт» вище (ті — з "
    "`71a6d3b`): у них ще рядки чатів сегментації й ТРГ від `d76f6c0` і доповнення чату «фото». Чинна версія "
    "спільного скіла — та, що зібрана з найновішого `main`.\n"
    "- **Фото, комп'ютер клініки (з нього виходять лише числа):** `Desktop/5.2/_Q4_перевірка_архіву/` — скрипти перепису, "
    "`mac_probe.sh`, `names_check.py` і модель YuNet (`face_detection_yunet_2023mar.onnx`, sha256 "
    "`8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`, OpenCV Zoo, MIT), підсумки прогонів, кеші "
    "підрахунку з шляхами, `candidates.csv`, `views_by_photo.csv`, скасований список; "
    "`Downloads/pacient/_Q4_перевірка_карток/` — чинний список пацієнтів для пошуку сканів і тека `STL`. Файли з "
    "назвами тек і карток не копіювались і не копіюються; що можна забирати — "
    "`packages/dental-photo/tools/archive_census/README.md`.\n"
    "- **Фото, пакет передачі 04.12** — `dental-photo-handoff-2026-12-04.zip` (274 095 байтів, sha256 "
    "`ef7151b269aa2ff1cc7c2cd100fb61417827e360ba3af12835b1cd07fdd667dd`), надіслано файлом у чаті «фото» 04.12. Його "
    "зміст з 10.12 — у репозиторії (`packages/dental-photo/docs/`), десять його скілів старого зразка замінено "
    "скілами `dental-os-*`; сам архів більше не потрібен.\n"
    "- **Фото, архів коду 0.1.0** — `photo-analysis-mvp-v0.1.0.zip` (sha256 "
    "`2147df18d9ec44da073aab4cde02fddb0dd41c8f4b5a4ecf51cc29a7a712a365`) лежить у файлах чату «фото»; вміст "
    "імпортовано в репозиторій 17.11 байт у байт (`1dd6801`), архів не потрібен.\n")
# 5. known inaccuracies: the spec line now names the snapshot
sub("- Специфікація фото (Claude Doc, rev 147) відстає від коду: розділи 7–8 (копія контракту — ще схема 1.0.0; у коді з 25.11 — 1.2.0) і 11.1–11.2 (ворота по рядках, без статистики по кейсах) треба оновити.",
    "- Специфікація фото (Claude Doc, rev 147; знімок — `packages/dental-photo/docs/spec/photo-spec-rev147.md`) відстає від коду: розділи 7–8 (копія контракту — ще схема 1.0.0; у коді з 25.11 — 1.2.0) і 11.1–11.2 (ворота по рядках, без статистики по кейсах) треба оновити; повний перелік — `packages/dental-photo/docs/open-questions.md`.\n"
    "- 10.12: кореневий `CLAUDE.md`, п. 1 не називає файла стану `dental-photo` (це розділ «Стан» у `packages/dental-photo/README.md`; так уже каже `docs/architecture.md`). Додати пакет у перелік п. 1 — рішення користувача: `CLAUDE.md` чат «фото» не міняв.")
# 6. open decisions of the user: where the list lives now
sub("(список — `claude/photo-analysis.md`, «Рішення, які чекають на лікаря»)",
    "(список — `packages/dental-photo/docs/open-questions.md`; коротко — `claude/photo-analysis.md`, «Що чекає рішення»)")
open(dst, "w", encoding="utf-8").write(s)
print("ok", len(s.encode()), "bytes")
