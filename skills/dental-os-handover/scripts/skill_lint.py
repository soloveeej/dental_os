#!/usr/bin/env python3
"""Перевірка теки скіла за правилами користувача (не замінює перевірку пакувальника). Код 1 — є зауваження.

usage: python3 skill_lint.py SKILL_DIR [SKILL_DIR ...]
Перевіряє: SKILL.md є, frontmatter має name (= назва теки, починається з dental-os-) і description (одне речення);
SKILL.md не довший за 200 рядків; у ньому немає того, що старіє (хеші комітів, «N passed», кількість тестів);
кожен файл зі scripts/ і references/, названий у SKILL.md, існує; довідники мають штамп «Знімок на …»
(крім дослівних запитів користувача request-*.md).
"""
import pathlib
import re
import sys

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
    if not d.name.startswith("dental-os-"):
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
                      (r"\b\d+\s+passed\b", "кількість тестів із виводу"), (r"\b\d{3,4}\s+тест", "кількість тестів")):
        hit = [h for h in re.findall(pat, body) if not h.isdigit()] if "хеш" in what else re.findall(pat, body)
        if hit:
            notes.append(f"у SKILL.md {what}: {hit[:3]} — стан має жити у файлах стану")
    for rel in sorted(set(re.findall(r"`((?:scripts|references)/[A-Za-z0-9_.-]+)`", text))):
        if "runN" in rel:                     # назва з номером запуску, який підставляють (як у tests/test_seg_skills.py)
            continue
        if not (d / rel).exists():
            notes.append(f"названо {rel}, а файлу немає")
    for r in sorted((d / "references").glob("*.md")) if (d / "references").is_dir() else []:
        if r.name.startswith("request-"):          # дослівний запит користувача — не знімок стану
            continue
        if "німок на" not in r.read_text(encoding="utf-8")[:900]:
            notes.append(f"{r.relative_to(d)} без штампа «Знімок на …»")
    print(f"{d.name}: {n} рядків; " + ("ок" if not notes else "; ".join(notes)))
    bad += bool(notes)
sys.exit(1 if bad else 0)
