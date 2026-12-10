"""Write the pairs (old -> new) for claude/tmj-mri.md after the lift of 10.12.2026.
usage: python3 -I note_pairs.py TMJ_HASH ROOT_HANDOFF_HASH ROOT_SKILLS_HASH ROOT_TESTS_TEXT OUT.json"""
import json, sys
tmj, root1, root2, root_tests, out = sys.argv[1:6]
P = ".claude/skills/tmj-module"
pairs = [
    ("1. Підключити скіл `dental-os-tmj-mri` (файл надіслано 10.12; вихідник — `skills/dental-os-tmj-mri/` у репозиторії) і написати «продовжуй модуль МРТ СНЩС».",
     f"1. Скіл модуля лежить у репозиторії: `{P}/` (назва `tmj-module`; до 10.12 — `skills/dental-os-tmj-mri/`, назва `dental-os-tmj-mri`). У новому чаті вставити стартове повідомлення з кінця `docs/handoff/dental-tmj-mri/MANIFEST.md` або написати «підключи репозиторій soloveeej/dental_os і продовжуй модуль МРТ СНЩС за скілом `{P}/SKILL.md`»."),
    ("`bash skills/dental-os-tmj-mri/scripts/state.sh` → `bash skills/dental-os-tmj-mri/scripts/checks.sh env`, потім `… checks.sh tests`.",
     f"`bash {P}/scripts/state.sh` → `bash {P}/scripts/checks.sh env`, потім `… checks.sh tests`."),
    ("Ці два скіли спільні для всіх модулів: їх уже доповнили чати сегментації й ТРГ.",
     "Ці два скіли спільні для всіх модулів: їх уже доповнили чати сегментації, ТРГ, фото й КПКТ. Вони лишилися в `skills/`: шляхи всередині них називають чужі скіли й кореневі тести, тож перенести їх може лише зведений крок. У них скіл модуля ще названо старою назвою `dental-os-tmj-mri` — це `tmj-module`."),
    ("09–10.12 додано лише документи й докази — `93e0ab0`, `654daf3`, `71a6d3b`; вихідники скілів — тека `skills/` (коміти `root:` `a67450f`, `e9f2e43`, `f1a3ba7`).",
     f"09–10.12 додано лише документи й докази — `93e0ab0`, `654daf3`, `71a6d3b`, `{tmj}`; скіли — коміти `root:` `a67450f`, `e9f2e43`, `f1a3ba7`, `{root2}` (скіл модуля перенесено в `{P}/`); пакет перенесення чату — `{root1}` (`docs/handoff/dental-tmj-mri/`)."),
    ("тести репозиторію — 144 passed, 1 skipped (фото без свого середовища);",
     f"тести репозиторію — {root_tests} (10.12; фото без свого середовища);"),
    ("це час і ліміт моделі.\n\nБез ваших рішень можна зробити: прямі тести для поломок, які ловить лише широкий тест (`skills/dental-os-tmj-mri/scripts/weak_catches.py`).",
     "це час і ліміт моделі.\n"
     "- **Документ «Відповіді на 7 питань» (Claude Docs, ревізія 56)** містить «Уточнення 4–11» у повнішому викладі, ніж повідомлення в чаті, з яких зроблено модуль. Пліч-о-пліч прочитано один розділ із восьми: рішення ті самі. Звіряти решту з модулем чи ні — ваше слово (`open-questions.uk.md`, розділ 6, п. 7).\n"
     "- **Два спільні скіли** (`dental-os-independent-review`, `dental-os-handover`): куди їх перенести й під якою назвою — ваше слово або зведений крок.\n\n"
     f"Без ваших рішень можна зробити: прямі тести для поломок, які ловить лише широкий тест (`{P}/scripts/weak_catches.py`)."),
    ("| Рішення з обґрунтуванням | `docs/adr/` пакета; зведення українською — `skills/dental-os-tmj-mri/references/decisions.md` |",
     f"| Рішення з обґрунтуванням | `docs/adr/` пакета; зведення українською — `{P}/references/decisions.md` |\n"
     f"| Скіли | модуль — `{P}/`; спільні — `skills/dental-os-independent-review/`, `skills/dental-os-handover/` |\n"
     "| Пакет перенесення чату розробки (04.12), розгорнутий у файли | `docs/handoff/dental-tmj-mri/` у корені репозиторію; спершу `MANIFEST.md` |\n"
     "| Документи Claude Docs, експорт 10.12 | `docs/inputs/answers-claude-docs-rev56-2026-12-10.md` пакета; застарілий план — `docs/inputs/plan-claude-docs-rev12-2026-12-10.md` |"),
    ("sha256 — у `claude/index.md`); підключаєте ви.",
     "sha256 — у `claude/index.md`); підключаєте ви. Файл `dental-os-tmj-mri.skill` зібрано до перенесення: якщо ви його підключили, це друга копія скіла `tmj-module` з репозиторію, під старою назвою."),
    ("- **Архіви чату розробки** (`dental-tmj-mri-stage0.zip`, `-stage1.zip`, одинадцять `tmj-patches-*.zip`) і пакет витягу від 04.12 — застаріли: вміст у `main` і в скілах. Не використовувати.",
     "- **Архіви чату розробки** (`dental-tmj-mri-stage0.zip`, `-stage1.zip`, одинадцять `tmj-patches-*.zip`) — застаріли: вміст у `main`. Не використовувати.\n"
     "- **Пакет витягу від 04.12** розгорнуто в `docs/handoff/dental-tmj-mri/`; його zip більше не потрібен. sha256 усіх архівів — у `MANIFEST.md` там само."),
    ("- **«Відповіді на 7 питань»** — ваш документ Claude Docs; дослівна копія — `docs/inputs/answers-2026-11-03.md`.",
     "- **«Відповіді на 7 питань»** — ваш документ Claude Docs; копія станом на 03.11 — `docs/inputs/answers-2026-11-03.md`, експорт ревізії 56 від 10.12 — `docs/inputs/answers-claude-docs-rev56-2026-12-10.md`."),
]
json.dump([{"old": o, "new": n} for o, n in pairs], open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(len(pairs), "pairs ->", out)
