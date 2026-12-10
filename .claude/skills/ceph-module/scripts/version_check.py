#!/usr/bin/env python3
"""Версія пакета має бути однакова всюди, де її записано. Нічого не змінює. Код 1 — знайдені версії різні.

usage: python3 version_check.py [PACKAGE_DIR]      (за замовчуванням packages/dental-ceph; запускати в клоні dental_os)
Місця: pyproject.toml пакета, src/<імпорт>/__init__.py (якщо там є __version__), запис пакета в uv.lock, рядок
пакета в кореневому README.md (якщо в ньому є версія). Написано для dental-ceph, де версія стоїть у всіх чотирьох;
в іншому пакеті місця, якого немає, просто не порівнюються.
"""
import pathlib
import re
import subprocess
import sys

root = pathlib.Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip())
rel = (sys.argv[1] if len(sys.argv) > 1 else "packages/dental-ceph").rstrip("/")
pkg = root / rel
if not (pkg / "pyproject.toml").exists():
    sys.exit(f"немає {rel}/pyproject.toml (запускай у клоні dental_os)")
text = (pkg / "pyproject.toml").read_text(encoding="utf-8")
name = re.search(r'^name\s*=\s*"([^"]+)"', text, re.M).group(1)
found = {}
m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
found[f"{rel}/pyproject.toml"] = m.group(1) if m else None
for init in sorted(pkg.glob("src/*/__init__.py")):
    m = re.search(r'__version__\s*=\s*"([^"]+)"', init.read_text(encoding="utf-8"))
    found[str(init.relative_to(root))] = m.group(1) if m else None
lock = root / "uv.lock"
m = re.search(r'name = "%s"\nversion = "([^"]+)"' % re.escape(name), lock.read_text(encoding="utf-8")) if lock.exists() else None
found["uv.lock"] = m.group(1) if m else None
row = [l for l in (root / "README.md").read_text(encoding="utf-8").splitlines() if f"`{rel}`" in l]
m = re.search(r"\b(\d+\.\d+\.\d+(?:\.dev\d+)?)\b", row[0]) if row else None
found["README.md (рядок пакета)"] = m.group(1) if m else None
for k, v in found.items():
    print(f"{v or '(немає)':18s} {k}")
values = {v for v in found.values() if v}
if len(values) == 1:
    print(f"однакова: {values.pop()} у {sum(1 for v in found.values() if v)} місцях з {len(found)}")
    sys.exit(0)
print("РОЗХОДЯТЬСЯ: версію піднімають в усіх місцях одразу (uv.lock — командою uv lock)" if values else "версії не знайдено")
sys.exit(1)
