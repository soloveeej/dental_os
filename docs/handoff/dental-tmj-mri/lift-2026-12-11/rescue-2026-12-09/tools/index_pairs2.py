"""Write the pairs «old -> new» for claude/index.md (rescue of 2026-12-09/10, second version).
Usage: python3 -I index_pairs2.py "<tmj commits, comma separated>" "<root commits, comma separated>" <main after the pushes>
                                  <sha256 file of the three .skill files> "<one sentence on the second check>" > index-pairs.json
The sha256 file has lines `<sha256>  <name>.skill  <bytes>`.
"""
import json
import sys

tmj, root, main, skills_sha, round2 = sys.argv[1:6]
tmj = ", ".join(f"`{c.strip()}`" for c in tmj.split(","))
root = ", ".join(f"`{c.strip()}`" for c in root.split(","))
sk = {}
for line in open(skills_sha, encoding="utf-8").read().splitlines():
    if line.strip():
        digest, name, size = line.split()
        sk[name] = (digest, f"{int(size):,}".replace(",", " "))


def skill(name: str) -> str:
    digest, size = sk[name]
    return f"`{name}` ({size} байтів, sha256 `{digest}`)"


pairs = [
 {"old": "; 06.12 — платформа: лінзи 3 і 4 фази 5 у `main`)",
  "new": "; 06.12 — платформа: лінзи 3 і 4 фази 5 у `main`; 09–10.12 — МРТ: кеш чату розробки врятовано, докази в репозиторії, скіли `dental-os-*`, нотатку скорочено)"},
 {"old": "; на 06.12 після лінзи 4 — `52f8445`.",
  "new": f"; на 06.12 після лінзи 4 — `52f8445`; на 10.12 після доказів МРТ і скілів — `{main}`."},
 {"old": "| `claude/tmj-mri.md` | МРТ СНЩС: етапи 0, 1, R; ADR-0008…0024; кроки за аудитом 18.11, незалежний огляд ADR-0012…0024 і його другий прохід; знахідки аудиту поза кроками; розділ 10 аудиту (третій прохід) | 25.11 |",
  "new": "| `claude/tmj-mri.md` | МРТ СНЩС: коротко — як продовжити (скіл `dental-os-tmj-mri`), стан етапів, що чекає користувача, де що лежить. Історія роботи до 25.11 (довга нотатка) — у репозиторії: `packages/dental-tmj-mri/docs/evidence/project-note-2026-11-25.uk.md` | 10.12 |"},
 {"old": "\n## Що лежить поза репозиторієм і проєктом\n",
  "new": ("\n## Що змінилося 09–10.12 (МРТ: кеш чату врятовано, скіли)\n"
          f"- **МРТ: усе, що жило лише в чаті розробки «мрт» і кеші його сесії, збережено** (`tmj:` {tmj}; коду пакета не змінено — він той самий, що на `5bf9c96`): `packages/dental-tmj-mri/docs/evidence/` — докази аудитора (22 із 24 файлів архіву), бриф і промпти рецензентам, відновлені з історії чату, довга нотатка стану на 25.11 дослівно, опис чату й кешу з sha256 кожного файла; `docs/open-questions.uk.md` пакета — усі відкриті питання до лікаря українською (Л-1…Л-7, А-1…А-3, 13 питань огляду, питання юристу, наступні кроки). Чотири вкладення користувача звірено з копіями в `docs/inputs/` — ідентичні. Звіти рецензентів і перелік 13 проблем другої рецензії 01.11 не відновлюються: історія чату зберігає входи викликів, а не результати. Нотатку `claude/tmj-mri.md` скорочено.\n"
          f"- **Скіли `dental-os-*`** (`root:` {root}; вихідники — `skills/` у репозиторії, перелік — кореневий `README.md`, правило — `docs/architecture.md`, «Skills»): `dental-os-tmj-mri` (робота з модулем МРТ СНЩС), `dental-os-independent-review` (незалежний огляд окремими агентами; спільний — чат сегментації додав до нього свої рядки й скрипт, `4cf42a0`), `dental-os-handover` (врятувати кеш сесії й зібрати скіли; скрипти читання історії чату й звірки копій). Файли `.skill` надіслано користувачу в чаті «мрт» 10.12; підключає користувач. Скіли двічі читав агент без контексту чату: перше коло дало 23 суттєві зауваження — виправлено; {round2} Запис — `packages/dental-tmj-mri/docs/evidence/session-2026-12-09/skill-check-2026-12-10.md`.\n"
          "- Рішень лікаря 09–10.12 не було: кроки 2–5 аудиту МРТ і далі чекають Л-1…Л-4. Після коміту, на якому працювали рецензенти огляду 18.11, у пакеті МРТ 12 комітів, яких не бачив ніхто, крім автора (`a96e7d5..5bf9c96`: кроки 7–9 аудиту, виправлення за оглядом, розділ 10 аудиту; нових ADR серед них немає); чи робити їм незалежний огляд — рішення користувача.\n"
          "\n## Що лежить поза репозиторієм і проєктом\n")},
 {"old": "- **Докази аудиту МРТ** — архів `audit-evidence-dental-tmj-mri-2026-11-18.zip` у чаті аудиту МРТ і в чаті розробки «мрт» (18.11): скрипти експериментів і журнали 65 поломок. У репозиторії його немає; поломки аудитора перенесено в `tests/mutation/safeguards.py`.",
  "new": ("- **Докази аудиту МРТ** — архів `audit-evidence-dental-tmj-mri-2026-11-18.zip` (36 730 байтів, sha256 `f0c76ed41498c89a6a4c3effab4d42701fb5c5a5b044cbf2545fbc58beb48313`) у чаті аудиту МРТ і в чаті розробки «мрт» (18.11; 09.12 надіслано користувачу файлом ще раз). З 09.12 його 22 файли з 24 лежать у репозиторії — `packages/dental-tmj-mri/docs/evidence/audit-2026-11-18/`; лише в архіві лишились `scripts/exp_phi_make.py` і `scripts/exp_phi_nested.py` (вигадані імена й дати поза правилом «префікс-слово і роки 2090–2099»). Поломки аудитора — у `tests/mutation/safeguards.py`.\n"
          f"- **Файли скілів** (чат «мрт», 10.12): {skill('dental-os-tmj-mri.skill')}, {skill('dental-os-independent-review.skill')}, {skill('dental-os-handover.skill')}. Це архіви, у git їм не місце; вихідники — `skills/` у репозиторії на `{main}`. Зібрати знову — `python3 skills/dental-os-handover/scripts/pack_skill.py skills/<назва> <тека поза клоном>`: з тих самих файлів виходять ті самі байти.\n"
          "- **Архіви чату розробки «мрт»** (лише в файлах того чату; застаріли, не використовувати): `dental-tmj-mri-stage0.zip`, `dental-tmj-mri-stage1.zip`, одинадцять `tmj-patches-2026-11-*.zip` — їхній вміст у `main` (перевірка 09.12: `packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); `tmj-mri-paket-2026-12-04.zip` (пакет витягу чату) — його зміст перенесено в скіли, `docs/open-questions.uk.md` і нотатку. sha256 кожного — `docs/evidence/session-2026-12-09/cache-files.sha256.txt` пакета.")},
 {"old": "питання А-1…А-3 (25.11, `claude/tmj-mri.md`), 13 питань незалежного огляду (`docs/gates/review-2026-11-18.md` у репозиторії; українською — у `claude/tmj-mri.md`), 43 запропоновані терміни глосарію",
  "new": "питання А-1…А-3 (25.11) і 13 питань незалежного огляду — усі українською в `packages/dental-tmj-mri/docs/open-questions.uk.md` (англійською — `docs/gates/review-2026-11-18.md`), 43 запропоновані терміни глосарію"},
]
json.dump(pairs, sys.stdout, ensure_ascii=False, indent=1)
