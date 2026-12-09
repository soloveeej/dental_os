#!/usr/bin/env python3
"""Навмисні поломки: кожну застосувати окремо, прогнати тести, записати, чи тести її зловили, і відновити файл.

usage: python3 mutate.py MUTATIONS.json [--cwd DIR] [--timeout SEC] -- <команда тестів...>

MUTATIONS.json — список об'єктів {"name": ..., "file": <шлях від кореня репозиторію>, "old": ..., "new": ...};
"old" має траплятися у файлі рівно один раз. Команда тестів — як у терміналі, після `--`, наприклад:
    python3 mutate.py muts.json -- uv run pytest packages/dental-ceph/tests/test_audit_17_11.py \
        -q -p no:cacheprovider -o addopts= --tb=no -x -k "p3_07"

Спершу команда запускається без поломки: вона має пройти (код 0), інакше скрипт зупиняється — на червоних тестах
«зловлено» нічого не означає. Вивід: CAUGHT — на поламаному коді впав хоч один тест; MISSED — тести пройшли (потрібен
тест або пояснення, чому поломка рівносильна); PATTERN n — "old" знайдено n разів, поломку не застосовано (виправ
шаблон); ERROR — команда закінчилась інакше, ніж «тести впали» (жодного тесту не вибрано, помилка збирання, час
вийшов): це не «зловлено», розберись. Файли відновлюються навіть після збою; наприкінці — перевірка, що вміст той
самий. Файл поломок тримай поза репозиторієм. Код 0 — усе зловлено.
"""
import hashlib
import json
import pathlib
import subprocess
import sys


def main(argv):
    if "--" not in argv or len(argv) < 3:
        print(__doc__)
        return 2
    cut = argv.index("--")
    opts, cmd = argv[:cut], argv[cut + 1:]
    muts = json.loads(pathlib.Path(opts[0]).read_text(encoding="utf-8"))
    cwd = opts[opts.index("--cwd") + 1] if "--cwd" in opts else None
    timeout = float(opts[opts.index("--timeout") + 1]) if "--timeout" in opts else None
    root = pathlib.Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                                       cwd=cwd).stdout.strip() or ".")
    files = sorted({m["file"] for m in muts})
    orig = {f: (root / f).read_text(encoding="utf-8") for f in files}
    digest = {f: hashlib.sha256(orig[f].encode("utf-8")).hexdigest() for f in files}
    tally = {"CAUGHT": 0, "MISSED": 0, "PATTERN": 0, "ERROR": 0}
    base = subprocess.run(cmd, cwd=cwd or root, capture_output=True, text=True, errors="replace", timeout=timeout)
    if base.returncode != 0:
        print(f"базовий прогін без поломок не пройшов (код {base.returncode}): виправ команду чи тести\n"
              + "\n".join(base.stdout.splitlines()[-5:]))
        return 2
    print("базовий прогін: " + " ".join([l for l in base.stdout.splitlines() if " passed" in l][-1:]), flush=True)
    try:
        for m in muts:
            src = orig[m["file"]]
            n = src.count(m["old"])
            if n != 1:
                tally["PATTERN"] += 1
                print(f"{m['name']}: PATTERN {n}", flush=True)
                continue
            (root / m["file"]).write_text(src.replace(m["old"], m["new"]), encoding="utf-8")
            try:
                r = subprocess.run(cmd, cwd=cwd or root, capture_output=True, text=True, errors="replace", timeout=timeout)
                rc, out = r.returncode, r.stdout
            except subprocess.TimeoutExpired:
                rc, out = -1, "timeout"
            finally:
                (root / m["file"]).write_text(src, encoding="utf-8")
            last = [l for l in out.splitlines() if " passed" in l or " failed" in l or " error" in l][-1:]
            failed_tests = any(" failed" in l for l in last)          # pytest: код 1 і «N failed» у підсумку
            verdict = "MISSED" if rc == 0 else "CAUGHT" if (rc == 1 and failed_tests) else "ERROR"
            if verdict == "ERROR":
                last = [f"код {rc}"] + (last or out.splitlines()[-1:])
            tally[verdict] += 1
            print(f"{m['name']}: {verdict} {' '.join(last)}", flush=True)
    finally:
        for f, s in orig.items():
            (root / f).write_text(s, encoding="utf-8")
    same = all(hashlib.sha256((root / f).read_text(encoding="utf-8").encode("utf-8")).hexdigest() == digest[f]
               for f in files)
    print(f"разом {len(muts)}: зловлено {tally['CAUGHT']}, не зловлено {tally['MISSED']}, шаблон не знайдено "
          f"{tally['PATTERN']}, помилок запуску {tally['ERROR']}; файли відновлено: {'так' if same else 'НІ — перевір git status'}")
    return 0 if same and tally["CAUGHT"] == len(muts) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
