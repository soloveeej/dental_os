"""Update docs/handoff/dental-tmj-mri/report-2026-12-10.md and the manifest template after the comparison of the
answers document with the module. usage: python3 -I report_update.py REPO HASH_A TESTS GUARD_FILES ROOT_TESTS BASE"""
import sys, pathlib
repo, hash_a, tests, guard_files, root_tests, base = sys.argv[1:7]
H = pathlib.Path(repo) / "docs/handoff/dental-tmj-mri"

def apply(path, pairs):
    t = path.read_text(encoding="utf-8")
    for old, new in pairs:
        assert t.count(old) == 1, (path.name, t.count(old), old[:70])
        t = t.replace(old, new)
    path.write_text(t, encoding="utf-8")

apply(H / "report-2026-12-10.md", [
 ("Розділ 5 містить готові рядки для спільних файлів, яких чат не мав права змінювати.\n",
  "Розділ 5 містить готові рядки для спільних файлів, яких чат не мав права змінювати. Розділ 7 додано пізніше того ж дня: документ «Відповіді на 7 питань» звірено з модулем.\n"),
 ("Запис: `packages/dental-tmj-mri/docs/open-questions.uk.md`, розділ 6, п. 7.\n",
  "Запис: `packages/dental-tmj-mri/docs/open-questions.uk.md`, розділ 6, п. 7.\n\n**Оновлення:** того ж дня документ звірено з модулем повністю — розділ 7.\n"),
 ("- Документ «Відповіді на 7 питань» проти модуля — крім одного розділу (вище).\n",
  "- Документ «Відповіді на 7 питань» проти модуля — на час звіту, крім одного розділу (вище). Звірено пізніше того ж дня: розділ 7.\n"),
 ("1. Сказати, чи звіряти «Уточнення 4–11» документа з модулем пункт за пунктом.\n",
  "1. Відповісти на питання А-4…А-17 про різниці між документом і модулем (розділ 7). На час звіту тут стояло: сказати, чи звіряти «Уточнення 4–11» документа з модулем; користувач сказав «так».\n"),
 ("| наступний `root:` | `lift-2026-12-10/`: робочі файли підняття (15 файлів) |\n",
  "| `8766beb` `root:` | `lift-2026-12-10/`: робочі файли підняття (15 файлів) |\n"
  f"| `{hash_a}` `tmj:` | звірка документа «Відповіді на 7 питань» з модулем: запис, питання А-4…А-17, запис у gate (розділ 7) |\n"
  "| наступний `root:` | рядок про звірку в карті файлів скіла `tmj-module`, розділ 7 цього звіту, `MANIFEST.md` |\n"),
 ("Знахідка: «Відповіді на 7 питань», ревізія 56, повніші за повідомлення в чаті, з яких зроблено модуль; з модулем не звірено (`docs/open-questions.uk.md` пакета, розділ 6, п. 7).",
  f"«Відповіді на 7 питань», ревізія 56, повніші за повідомлення в чаті, з яких зроблено модуль; 10.12 їх звірено з модулем (`tmj:` `{hash_a}`): запис — `docs/answers-vs-module-2026-12-10.uk.md` пакета, різниці — питання А-4…А-17 у `docs/open-questions.uk.md` пакета, розділ 2."),
])
p = H / "report-2026-12-10.md"
t = p.read_text(encoding="utf-8")
assert t.endswith("сторож на них пройдено повторно.\n") and "## 7." not in t
t += f"""
## 7. Оновлення 10.12, після звіту: документ звірено з модулем

Користувач відповів «так» на питання, чи звіряти документ «Відповіді на 7 питань» із модулем пункт за пунктом. Звірку зроблено того ж дня, коміт `tmj:` `{hash_a}`:

- запис — `packages/dental-tmj-mri/docs/answers-vs-module-2026-12-10.uk.md`: 135 тверджень «Уточнень 4–11», кожне з вердиктом;
- у 90 твердженнях модуль робить те саме; ще в 10 — те саме, але веде це як власне прочитання; у 30 поведінка інша або правила немає; 5 лежать поза пакетом або стосуються майбутнього;
- різниці — 14 питань до лікаря, А-4…А-17: `packages/dental-tmj-mri/docs/open-questions.uk.md`, розділ 2;
- у коді, правилах і визначеннях нічого не змінено.

Цим закрито п. 1 зі «Що зробити користувачу» і перший пункт «Не перевірено» розділу 1; рядок 6 у розділі 5.1 виправлено. Два спільні скіли й сім згадок старої назви лишаються зведеному кроку, як і було: `README.md`, `docs/architecture.md`, `tests/` і `claude/index.md` чат не змінював.

Перевірки перед комітом звірки, на `main` @ `{base}` з її документами:

```
$ uv run --no-sync pytest packages/dental-tmj-mri/tests -q -p no:cacheprovider -rfEs
{tests}
$ uv run --no-sync tmjmri rules-check ; uv lock --check ; сторож на {guard_files} файлах пакета
exit 0
$ uv run --no-sync pytest tests -q -p no:cacheprovider -rfEs
{root_tests}
```

Мутаційний набір не запускався: код той самий, що в прогоні 09.12. Незалежного огляду звірки не було.
"""
p.write_text(t, encoding="utf-8")

apply(H / "lift-2026-12-10/tools/manifest_template.md", [
 ("З реалізацією цей виклад не звірено (`packages/dental-tmj-mri/docs/open-questions.uk.md`, розділ 6, п. 7).",
  "Того ж дня цей виклад звірено з модулем пункт за пунктом: `packages/dental-tmj-mri/docs/answers-vs-module-2026-12-10.uk.md`; різниці — питання А-4…А-17 у `packages/dental-tmj-mri/docs/open-questions.uk.md`, розділ 2."),
])
print("report and template updated")
