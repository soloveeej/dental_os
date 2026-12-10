"""Fill the mutant section of the stage 4 record (wt_s3)."""
from pathlib import Path

p = Path("/home/claude/wt_s3/packages/dental-ct/docs/reviews/2026-11-18-audit-stage4.md")
s = p.read_text(encoding="utf-8")
OLD_INTRO = """Кожен — одна точна заміна в копії пакета, потім названі тести копії під спільним замком
(`tests/test_audit_17_11_outputs.py`, для M18 — і `test_dentition.py::test_block_leaves_no_tooth_number_anywhere`).
Скрипт — поза репозиторієм (робоча тека сесії)."""
NEW_INTRO = """Кожен — одна точна заміна в копії пакета, потім названі тести копії під спільним замком
(`tests/test_audit_17_11_outputs.py`, для M18 — і `test_dentition.py::test_block_leaves_no_tooth_number_anywhere`).
Скрипти й журнали — `docs/reviews/evidence/2026-11-18-stage4/` (`author-mutants.*` — перший прогін,
`author-mutants-2.*` — мутанти, що вижили, з новими тестами)."""
MUT = """**Мутанти огляду на виправленому коді** — 9 з 12, що вижили (M26, M28, M30 огляд назвав нешкідливими чи
надлишковими): M04, M05, M06 (`require()` і блок валідації), M10 (`numbering_checks` у `qa` планувальника), M18
(повідомлення заблокованого звіту), M19–M21 (класи каналів), M27 (попередня перевірка `meshes`) — усі спіймано.

**Мутанти виправлень** — 11: заповнення каналу в кістці (C1a — без заповнення, C1b — радіус у воксель, C1c — додано
весь канал), `qa` запису при знятті номерів (M1), `qa` у `fusion.json` (M2), перевірки нумерації в заблокованому файлі
(M3), `require()` (M4a — лише значення, без типу; M4b — без зайвих ключів; M4c — не об'єкт), видалення старого STL
каналу (M5a — чужий файл, M5b — тека-посилання). Спіймано 7; вижили C1c, M1, M4c і M5b. Для кожного — тест:
`test_a_canal_outside_the_bone_adds_nothing_to_the_bone_s_mask` (C1c), `test_a_withdrawal_keeps_the_record_s_own_qa`
(M1), у `test_an_export_that_says_more_than_v0_has_is_refused` — блок, що називає всі ключі v0, але не об'єкт (M4c;
ключі без значень раніше відмовляли `[1]` і рядку, а не такому списку),
`test_an_earlier_canal_surface_goes_only_from_the_folder_itself_and_never_as_a_link` (M5b і новий M5c — файл-посилання
замість файлу). Другий прогін з ними: <<R>>. Контрольного в цих прогонах не було."""
assert s.count("<<MUT4>>") == 1 and s.count(OLD_INTRO) == 1
s = s.replace("<<MUT4>>", MUT).replace(OLD_INTRO, NEW_INTRO)
p.write_text(s, encoding="utf-8")
print("ok")
