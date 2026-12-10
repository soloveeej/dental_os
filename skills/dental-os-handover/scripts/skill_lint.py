#!/usr/bin/env python3
"""Перевірка теки скіла за правилами користувача (не замінює перевірку пакувальника). Код 1 — є зауваження.

usage: python3 skill_lint.py SKILL_DIR [SKILL_DIR ...]
Перевіряє: SKILL.md є, frontmatter має name (= назва теки; у `skills/` вона починається з dental-os-, у
`.claude/skills/` — це `<тема>-<назва>`, як `ceph-module`) і description (одне речення);
SKILL.md не довший за 200 рядків; у ньому немає того, що старіє (хеші комітів, «N passed», кількість тестів,
версія на кшталт 0.11.0.dev30); кожен названий у SKILL.md файл скіла існує — і як `scripts/…` чи `references/…`,
і повним шляхом `skills/<скіл>/…` (шляхи з місцем для підстановки на кшталт <назва> пропускаються); кожен
довідник (`references/*.md` і `*.txt`, крім дослівних запитів користувача request-*) має в перших шести рядках
штамп «Знімок на ДД.ММ.РРРР, main @ <коміт>; … правду кажуть файли».
Не перевіряє: чи працюють команди (їх запускають), чи правдивий зміст довідників, шляхи до файлів пакетів.
"""
import pathlib
import re
import sys

STAMP = re.compile(r"Знімок на \d{2}\.\d{2}\.\d{4}, `?main`? @ `?[0-9a-f]{7,40}`?[^\n]{0,160}правду кажуть файли")
if len(sys.argv) < 2:
    sys.exit(__doc__)
bad = 0
for d in map(pathlib.Path, sys.argv[1:]):
    notes = []
    f = d / "SKILL.md"
    if not f.exists():
        print(f"{d}: немає SKILL.md"); bad += 1; continue
    text = f.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    front = dict(re.findall(r"^(\w[\w-]*):\s*(.*)$", m.group(1), re.M)) if m else {}
    extra = sorted(set(front) - {"name", "description"})
    if extra:
        notes.append(f"зайві ключі frontmatter: {extra}")
    if front.get("name") != d.name:
        notes.append(f"name у frontmatter ({front.get('name')}) не дорівнює назві теки")
    in_project_skills = d.resolve().parent.name == "skills" and d.resolve().parent.parent.name == ".claude"
    if in_project_skills:
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)+", d.name):
            notes.append("назва в .claude/skills/ має бути <тема>-<назва> малими латинськими літерами")
    elif not d.name.startswith("dental-os-"):
        notes.append("назва не починається з dental-os-")
    desc = front.get("description", "")
    if not desc:
        notes.append("немає description")
    elif re.search(r"[.!?]\s+[А-ЯІЇЄҐA-Z]", desc.strip()):
        notes.append("description — більше одного речення")
    if "<" in desc or ">" in desc or len(desc) > 1024:
        notes.append("description: кутові дужки або понад 1024 знаки")
    n = len(text.splitlines())
    if n > 200:
        notes.append(f"SKILL.md має {n} рядків (межа 200)")
    body = text[m.end():] if m else text
    for pat, what in ((r"\b[0-9a-f]{7,40}\b(?<![0-9]{7})", "схоже на хеш коміту"),
                      (r"\b\d+\s+passed\b", "кількість тестів із виводу"), (r"\b\d{3,4}\s+тест", "кількість тестів"),
                      (r"\b\d+\.\d+\.\d+\.dev\d+\b", "версія на цей день")):
        hit = [h for h in re.findall(pat, body) if not h.isdigit()] if "хеш" in what else re.findall(pat, body)
        if hit:
            notes.append(f"у SKILL.md {what}: {hit[:3]} — стан має жити у файлах стану")
    for rel in sorted(set(re.findall(r"`((?:scripts|references)/[A-Za-z0-9_.-]+)`", text))):
        if "runN" in rel:                     # назва з номером запуску, який підставляють (як у tests/test_seg_skills.py)
            continue
        if not (d / rel).exists():
            notes.append(f"названо {rel}, а файлу немає")
    # повні шляхи skills/<скіл>/... (так названо скрипти в командах): тека skills/ - та, де лежить сам скіл
    # те саме для скілів проєкту: .claude/skills/<тема>-<назва>/... від кореня клону
    top = d.resolve().parent.parent.parent if in_project_skills else d.resolve().parent.parent
    for full in sorted(set(re.findall(r"\.claude/skills/([a-z0-9-]+/[A-Za-z0-9_./-]+)", text))):
        full = full.rstrip(".,;:)/")
        if not re.search(r"\.[a-z]{1,5}$", full):
            continue
        if (top / ".claude/skills" / full.split("/")[0]).is_dir() and not (top / ".claude/skills" / full).exists():
            notes.append(f"названо .claude/skills/{full}, а файлу немає")
    for full in sorted(set(re.findall(r"(?<![./\w-])skills/(dental-os-[a-z0-9-]+/[A-Za-z0-9_./-]+)", text))):
        full = full.rstrip(".,;:)/")
        if "runN" in full or not re.search(r"\.[a-z]{1,5}$", full):
            continue
        if (top / "skills" / full.split("/")[0]).is_dir() and not (top / "skills" / full).exists():
            notes.append(f"названо skills/{full}, а файлу немає")
    refs = sorted(list((d / "references").glob("*.md")) + list((d / "references").glob("*.txt"))) if (d / "references").is_dir() else []
    for r in refs:
        if r.name.startswith("request-"):          # дослівний запит користувача — не знімок стану
            continue
        if not STAMP.search("\n".join(r.read_text(encoding="utf-8").splitlines()[:6])):
            notes.append(f"{r.relative_to(d)} без штампа «Знімок на ДД.ММ.РРРР, main @ <коміт>; … правду кажуть файли»")
    print(f"{d.name}: {n} рядків; " + ("ок" if not notes else "; ".join(notes)))
    bad += bool(notes)
sys.exit(1 if bad else 0)
