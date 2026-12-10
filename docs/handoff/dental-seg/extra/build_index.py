"""Build the updated claude/index.md from the copy read from the Project (never from memory).

  python3 -I build_index.py <current copy> <out> <main hash> <seg commits> <root commits> <sums file of the .skill files>

The sums file has one line per .skill file: "<sha256> <bytes> <name>".
Only the parts of the dental-seg chat ("stl") change: one more entry in the title and in the `main` line, the row of
claude/dental-seg.md, a new "Що змінилося 09–10.12" block, three bullets under "Що лежить поза репозиторієм і
проєктом", one line of "Відомі неточності", one line of "Відкриті рішення користувача". Every other line stays byte
for byte: other chats write this note too.
"""
import sys
from pathlib import Path

src, out, main_hash, seg_commits, root_commits, sums_file = sys.argv[1:7]
text = Path(src).read_text(encoding="utf-8")
before = text.splitlines()
sums = {}
for line in Path(sums_file).read_text(encoding="utf-8").splitlines():
    digest, size, name = line.split()
    sums[name] = (digest, int(size))


def once(old: str, new: str) -> None:
    global text
    assert text.count(old) == 1, f"anchor not found exactly once: {old[:70]!r} ({text.count(old)})"
    text = text.replace(old, new)


# 1. the title: one more entry before its closing parenthesis (other chats append theirs the same way)
lines = text.split("\n")
assert lines[0].startswith("# Карта проєкту") and lines[0].endswith(")"), lines[0][-80:]
assert "сегментація сканів (STL): кеш чату" not in lines[0]
lines[0] = lines[0][:-1] + ("; 09–10.12 — сегментація сканів (STL): кеш чату розробки врятовано, докази в репозиторії, "
                            "скіли `dental-os-seg`, `-pod-run`, `-audit-fix`, нотатку скорочено)")
# 2. the `main` line: one more commit at its end
k = next(n for n, ln in enumerate(lines) if ln.startswith("Читати першим у новому чаті."))
assert lines[k].endswith("`."), lines[k][-60:]
lines[k] = lines[k][:-1] + f"; після збереження чату «stl» (сегментація сканів) і його скілів — `{main_hash}`."
text = "\n".join(lines)
# 3. the table row
once("| `claude/dental-seg.md` | STL: фаза 2, запуски подів 2-1…2-5, виправлення за аудитом | 13.11 |",
     "| `claude/dental-seg.md` | STL: стан коротко — фаза 2, що чекає користувача й людей, чинний архів пода 2-5, "
     "як продовжити (скіли `dental-os-seg`, `dental-os-pod-run`, `dental-os-audit-fix`). Довга нотатка стану на 25.11 — "
     "дослівно в репозиторії, `packages/dental-seg/docs/history/project-note-2026-11-25_uk.md` | 10.12 |")
# 4. the new block
block = f"""## Що змінилося 09–10.12 (сегментація сканів, чат «stl»: кеш чату врятовано, скіли)
- **Усе, що жило лише в чаті розробки «stl» і кеші його сесії, збережено** (`seg:` {seg_commits}; коду продукту не змінено): збирач архіву коду для пода `packages/dental-seg/scripts/build_pod_archive.py` з тестами (до 09.12 жив лише в тимчасовій теці сесії; рішення D-92); 19 одноразових скриптів розборів запусків 2-2…2-4 і перевірок аудиту — `packages/dental-seg/docs/phase2/analysis_scripts/` (чотири запущено ще раз на архіві запуску 2-4 — числа звіту ті самі; решту 15 перевірено лише на синтаксис); тека `packages/dental-seg/docs/history/` — опис чату й кешу (вкладення з sha256, відповіді користувача дослівно, що куди перенесено), довга нотатка стану на 25.11 дослівно, завдання рецензентам фаз 0 і 1, завдання й звіти трьох агентів, що читали скіли. Архів, зібраний новим збирачем, пройшов пробний прогін скрипта запуску 2-5 на синтетиці (12 кроків, код 0); чинний архів для пода 2-5 — той самий, від 18.11.
- **Скіли** (`root:` {root_commits}; вихідники — `skills/` у репозиторії): `dental-os-seg` (робота з модулем сегментації сканів і з роботою клініки), `dental-os-pod-run` (запуск пода й архів, що з нього повернувся), `dental-os-audit-fix` (знахідки аудиту; чат «ТРГ» додав до нього розділ про dental-ceph). До спільного `dental-os-independent-review` додано рядки про dental-seg і скрипт `review_packet.sh`; чим огляд у dental-seg відрізняється — `skills/dental-os-seg/references/review.md`. Правила трьох скілів тримає `tests/test_seg_skills.py`. Скіли тричі читав агент без контексту чату (11 зауважень; 0 blocker, 19 major, 49 minor; 0 blocker, 13 major, 51 minor): усі major виправлено, скрипти прогнано на випадках, де вони помилялись (`packages/dental-seg/docs/phase2/test_run.txt`); четверте читання, після останніх виправлень, не запускалось. Файли `.skill` надіслано користувачу в чаті «stl» 10.12; підключає користувач.
- **Нотатку `claude/dental-seg.md` скорочено** до стану, відкритих рішень і «як продовжити»; попередній довгий текст — у репозиторії (рядок таблиці вище). Рішень користувача 09–10.12 не було; под 2-5 і тест клініки на справжніх сканах не запускались.
- **Знайдено під час пакування:** перший зібраний `dental-os-seg.skill` валідатор скілів сесії відхилив — «Invalid YAML in frontmatter»: в описі скіла стояла двокрапка з пробілом, а пакувальник, `skill_lint.py` і тести читали заголовок за шаблоном і цього не бачили. Опис виправлено, правило додано в `tests/test_seg_skills.py`, рядок-пастку — у `dental-os-handover`; заголовки всіх дванадцяти `SKILL.md` репозиторію YAML читає. Надіслані файли зібрано вже після виправлення.
- **Місце скілів:** чат «stl» поклав свої скіли в `skills/`, як велить завдання від 09.12. У репозиторії є запит користувача до чату «мрт» від 10.12 (`docs/handoff/dental-tmj-mri/request-2026-12-10.md`: скіли — у `.claude/skills/<префікс>-<назва>/`, пакет перенесення — у `docs/handoff/<тема>/`); чат «stl» такого запиту не отримував і нічого за ним не робив.

"""
once("## Що лежить поза репозиторієм і проєктом\n", block + "## Що лежить поза репозиторієм і проєктом\n")
# 5. outside the repository and the project
skill_lines = "; ".join("`%s` (%s байтів, sha256 `%s`)" % (name, f"{size:,}".replace(",", " "), digest)
                        for name, (digest, size) in sorted(sums.items()))
once("- **Ваги й результати подів:** на Mac (Downloads), sha256 — у `models/registry.yaml` репозиторію.\n",
     "- **Ваги й результати подів:** на Mac (Downloads), sha256 — у `models/registry.yaml` репозиторію.\n"
     f"- **Файли скілів** (чат «stl», 10.12; зібрано з `main` @ `{main_hash}` командою `python3 skills/dental-os-handover/scripts/pack_skill.py skills/<назва> <тека поза клоном>`): {skill_lines}. Файли `dental-os-audit-fix.skill` і `dental-os-independent-review.skill` звідси новіші за однойменні з рядків чатів «мрт», «фото» і «ТРГ»: їх зібрано з пізнішого `main`. Це архіви, у git їм не місце.\n"
     "- **Пакет перенесення чату «stl» від 04.12** — `dental-seg-paket.zip` (245 721 байт, sha256 `0802bd20d0fdd69d4cb06a999f50d1bd2140310f56cebdeed8dda30a26d3bd96`) у файлах того чату: 8 блоків, 7 чернеток скілів і 15 копій документів репозиторію. Його замінили скіли від 10.12 і `packages/dental-seg/docs/history/chat-inventory-2026-12-09_uk.md`; нового в ньому немає.\n"
     "- **Файли з ідентифікаторами пацієнтів у чаті «stl»** (у репозиторій і нотатки не копіювалися; користувачу варто їх видалити, K-36): вкладення зі звітом аудиту від 08.11 і завданням на виправлення за ним; старий архів коду `aligner-seg-runpod.zip` (sha256 `1139f07675e9a48635d00d15e78df13cff41ed31d8ee529d528d8bcd932d4f03`; з нього потрібні лише ваги `teeth3ds_v1.pt` і `main_v1.pt`) та архіви коду для подів, зібрані до 13.11. Сама історія того чату містить ідентифікатори у двох ходах (таблиця аудиту й переписування історії git): її не поширювати.\n")
# 6. a known inaccuracy, now fixed
once("STATUS dental-seg оновлено (`dbce3d8`); чи виправлено рядок «What exists», не перевірялось.",
     "STATUS dental-seg оновлено (`dbce3d8`); чи виправлено рядок «What exists», не перевірялось. 09.12: рядок "
     "виправлено (`9f96fc4`) — `2.0.0-draft.5`.")
# 7. open decisions of the user
once("## Відкриті рішення користувача\n",
     "## Відкриті рішення користувача\n"
     "- Сегментація сканів (STL): P2-06 (повтори seed чи примітка), P2-12 (листи-дозволи), P3-04 (видання Wheeler), смуга ширини дуги (30–90 мм у коді, 35–75 мм у брифі), лист організаторам челенджу (K-20), запит платформи ЗК-13; після тесту клініки — X для T-17, прочитання з D-91, другий маршрут, кандидат C; факти гейту фази 0; відповідь юриста (G-06). Чекає людей: результати пода 2-5, калібрувальна партія, 30 тестових сканів (технік, потім лікар), перевірка сторін. Перелік — `claude/dental-seg.md`.\n")

Path(out).write_text(text, encoding="utf-8")
after = text.splitlines()
kept = sum(1 for line in before if line in set(after))
print(f"lines before {len(before)}, after {len(after)}; lines of the old text kept unchanged: {kept}; changed or removed: {len(before) - kept}")
