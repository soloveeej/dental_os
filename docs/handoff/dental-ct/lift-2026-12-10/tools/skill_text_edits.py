#!/usr/bin/env python3
"""The hand edits after prepared-skill-move.sh (its README, «Що лишається зробити руками», points 1 and 2): the two
moved skills and the history README of dental-ct say where the skills lie and where a session reads them from.
Exact replacements; every old text must stand in its file once.  usage: skill_text_edits.py <clone>
"""
import pathlib, sys

clone = pathlib.Path(sys.argv[1])
EDITS = {
 ".claude/skills/ct-module/SKILL.md": [
  ("- Команди — з кореня клону `dental_os`. Скрипти й довідники скіла лежать у репозиторії, `.claude/skills/ct-module/`:\n"
   "  чинна та копія, що в `main` (як звірити з підключеним скілом — `references/new-chat.md`, розд. 4). Інші скіли\n"
   "  `dental-os-*`, названі тут, лежать там само: не підключено — читай `skills/<назва>/SKILL.md` у клоні.\n",
   "- Команди — з кореня клону `dental_os`. Скіл лежить у репозиторії, `.claude/skills/ct-module/`: сесія читає його з\n"
   "  клону, чинна та копія, що в `main` (сесія назвала іншу теку — `references/new-chat.md`, розд. 4). `ct-stage-gate`\n"
   "  лежить поруч, скіли `dental-os-*`, названі тут, — у `skills/<назва>/`: не підключено — читай `SKILL.md` у клоні.\n"),
  ("   git switch -q main && git fetch -q origin main && git merge -q --ff-only origin/main\n"
   "   git push --dry-run origin main                                # чи є право запису\n"
   "   diff -rq -x __pycache__ <тека підключеного скіла> .claude/skills/ct-module   # різняться — `references/new-chat.md`, розд. 4\n",
   "   git switch -q main && git fetch -q origin main\n"
   "   git diff --stat HEAD origin/main -- .claude/skills            # не порожньо — після злиття перечитай скіл (`references/new-chat.md`, розд. 4)\n"
   "   git merge -q --ff-only origin/main && git push --dry-run origin main          # другим — чи є право запису\n"),
 ],
 ".claude/skills/ct-module/references/new-chat.md": [
  ("## 4. Підключений скіл і копія в `main`\n"
   "\n"
   "```bash\n"
   "diff -rq -x __pycache__ <тека підключеного скіла> .claude/skills/ct-module && echo \"однакові\"\n"
   "```\n"
   "\n"
   "`<тека підключеного скіла>` — тека, яку сесія називає, коли вмикає скіл (рядок на зразок «Base directory for this\n"
   "skill: …» перед його текстом). Скіл не підключено й ти читаєш його з клону — звіряти нічого. Так само звіряється\n"
   "кожен інший скіл `dental-os-*`, за яким ідеш далі (гейт, огляд): `diff -rq -x __pycache__ <його тека> skills/<його назва>`.\n"
   "\n"
   "Різняться — працюй за `main` і скажи користувачу, що файл скіла варто зібрати заново\n"
   "(`python3 skills/dental-os-handover/scripts/pack_skill.py .claude/skills/ct-module <тека поза клоном>`). Теки\n"
   "`.claude/skills/ct-module/` у клоні немає (старіший коміт) — бери скрипти й довідники з теки підключеного скіла.\n",
   "## 4. Звідки сесія читає скіл\n"
   "\n"
   "Скіл лежить у репозиторії, `.claude/skills/ct-module/`, і сесія з підключеним репозиторієм читає його з клону: теку\n"
   "називає рядок на зразок «Base directory for this skill: …» перед текстом скіла. Клон міг відстати від `origin/main`.\n"
   "Якщо перше злиття принесло зміни в `.claude/skills/` (їх показує `git diff --stat HEAD origin/main -- .claude/skills`\n"
   "до злиття), прочитаний текст застарів: перечитай `SKILL.md` і довідники, якими користуєшся.\n"
   "\n"
   "Сесія назвала іншу теку — в акаунті підключено файл скіла, зібраний раніше (до 10.12.2026 скіл звався\n"
   "`dental-os-ct-module` і лежав у `skills/`):\n"
   "\n"
   "```bash\n"
   "diff -rq -x __pycache__ <тека, яку назвала сесія> .claude/skills/ct-module && echo \"однакові\"\n"
   "```\n"
   "\n"
   "Різняться — працюй за `main` і скажи користувачу, що підключений файл варто відключити: скіл із репозиторію сесія\n"
   "бере сама (файл для чату без репозиторію збирає\n"
   "`python3 skills/dental-os-handover/scripts/pack_skill.py .claude/skills/ct-module <тека поза клоном>`). Так само з\n"
   "іншими скілами, за якими йдеш далі: `ct-stage-gate` лежить у `.claude/skills/ct-stage-gate/`, скіли `dental-os-*`\n"
   "(огляд, передача чату) — у `skills/<назва>/`. Теки `.claude/skills/ct-module/` у клоні немає (старіший коміт) — бери\n"
   "скрипти й довідники з теки, яку назвала сесія.\n"),
 ],
 ".claude/skills/ct-stage-gate/SKILL.md": [
  ("- Команди — з кореня клону `dental_os`. Скрипти й довідники лежать у репозиторії, `.claude/skills/ct-stage-gate/`:\n"
   "  чинна та копія, що в `main`. Підключений скіл звір з нею до першої зміни —\n"
   "  `diff -rq -x __pycache__ <тека, яку сесія назвала, вмикаючи скіл> .claude/skills/ct-stage-gate`; відрізняється —\n"
   "  працюй за `main` і скажи про це користувачу. Інші скіли `dental-os-*`, названі тут, лежать там само: не\n"
   "  підключено — читай `skills/<назва>/SKILL.md` у клоні.\n",
   "- Команди — з кореня клону `dental_os`. Скіл лежить у репозиторії, `.claude/skills/ct-stage-gate/`: сесія читає його\n"
   "  з клону, чинна та копія, що в `main`. Сесія назвала, вмикаючи скіл, іншу теку — звір до першої зміни:\n"
   "  `diff -rq -x __pycache__ <та тека> .claude/skills/ct-stage-gate`; відрізняється — працюй за `main` і скажи про це\n"
   "  користувачу. `ct-module` лежить поруч, скіли `dental-os-*`, названі тут, — у `skills/<назва>/`: не підключено —\n"
   "  читай їхній `SKILL.md` у клоні.\n"),
 ],
 "packages/dental-ct/docs/history/README.md": [
  ("`dental-os-independent-review` (огляд окремим агентом), `dental-os-handover` (передача чату); їхні вихідники —\n"
   "`skills/` у корені репозиторію. Без скілів:",
   "`dental-os-independent-review` (огляд окремим агентом), `dental-os-handover` (передача чату); вихідники двох\n"
   "перших — `.claude/skills/` у корені репозиторію (перенесено 10.12.2026 зі `skills/dental-os-ct-module` і\n"
   "`skills/dental-os-stage-gate`), двох спільних — `skills/`. Без скілів:"),
 ],
}
for rel, pairs in EDITS.items():
    path = clone / rel
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        assert text.count(old) == 1, (rel, text.count(old), old[:70])
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print("edited", rel, "-", len(pairs), "replacement(s),", len(text.splitlines()), "lines")
