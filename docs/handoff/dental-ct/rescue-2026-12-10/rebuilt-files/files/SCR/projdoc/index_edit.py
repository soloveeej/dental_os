import json, sys
from pathlib import Path
src = Path(sys.argv[1]).read_text(encoding="utf-8")
doc = json.loads(src)["content"] if src.lstrip().startswith("{") else src
reps = [
("| `claude/ct-segmentation.md` | КПКТ: модель, под, фаза 5 у репозиторії, рішення про вік і орієнтацію | 13.11 |\n",
 "| `claude/ct-segmentation.md` | КПКТ: стан коротко — правило даних, аудит 17.11 етапами (етап 1 на `main`, етапи 2–6 на гілках `wip/dental-ct-stage*` до гейту), як продовжити | 25.11 |\n"
 "| `claude/ct-segmentation-archive-2026-10.md` | КПКТ: архів нотатки 28.10–13.11 (рішення 28.10, дані й ліцензії, перше тренування, фаза 5, рішення про вік і орієнтацію) | 25.11 |\n"),
("- `claude/ct-segmentation.md` (13.11) містить застарілі рядки про перевірку знімків клініки «в чаті» й старі числа тестів; аудит dental-ct від 17.11 описує це в знахідці P1-10 і розбіжності X11. Аудитор нотатку не змінював — виправляє розробницький чат «кт».\n",
 "- `claude/ct-segmentation.md`: застарілі рядки про перевірку знімків клініки «в чаті» (аудит dental-ct 17.11, P1-10, X11) виправлено 25.11 — нотатку скорочено до стану й правила даних, історію перенесено в `claude/ct-segmentation-archive-2026-10.md` (там ці рядки позначено скасованими).\n"),
]
for a, b in reps:
    assert doc.count(a) == 1, a[:60]
    doc = doc.replace(a, b)
a = "## Що лежить поза репозиторієм і проєктом\n"
b = ("- **КПКТ, аудит 17.11 етапами** (розробницький чат «кт»): етапи 2–6 — на гілках `wip/dental-ct-stage2` … `stage6`, "
     "не в `main`, доки гейт не пройдено (етапи 2–5 чекають повторної перевірки рецензентів, етап 6 — огляду); разом із "
     "ними — коміт `case:` з контрактом виходів dental-ct 0.2.0 для `dental-case`. Нотатку `claude/ct-segmentation.md` "
     "скорочено, історія — в архіві. Деталі — записи гейтів `packages/dental-ct/docs/reviews/`.\n\n" + a)
assert doc.count(a) == 1
doc = doc.replace(a, b)
Path(sys.argv[2]).write_text(doc, encoding="utf-8")
print("ok", len(doc))
