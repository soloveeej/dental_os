#!/usr/bin/env python3
"""Навмисні поломки: кожну застосувати окремо, прогнати тести, записати, чи тести її зловили, і відновити файл.

usage: python3 mutate.py MUTATIONS.json [--cwd DIR] [--timeout SEC] -- <команда тестів...>
       python3 mutate.py --restore [--cwd DIR]        (повернути файли після перерваного прогону)

MUTATIONS.json — список об'єктів {"name": ..., "file": <шлях від кореня репозиторію>, "old": ..., "new": ...};
"old" має траплятися у файлі рівно один раз. Команда тестів — як у терміналі, після `--`, наприклад:
    python3 mutate.py muts.json -- uv run pytest packages/dental-ceph/tests/test_audit_17_11.py \
        -q -p no:cacheprovider -o addopts= --tb=no -x -k "p3_07"

Скрипт ЗМІНЮЄ файли робочого дерева і повертає їх. Спершу команда запускається без поломки: вона має пройти
(код 0), інакше скрипт зупиняється — на червоних тестах «зловлено» нічого не означає. Вивід: CAUGHT — на
поламаному коді впав хоч один тест; MISSED — тести пройшли (потрібен тест або пояснення, чому поломка
рівносильна); PATTERN n — "old" знайдено n разів, поломку не застосовано (виправ шаблон); ERROR — команда
закінчилась інакше, ніж «тести впали» (жодного тесту не вибрано, помилка збирання, час вийшов): це не
«зловлено», розберись. Код 0 — усе зловлено; 1 — є MISSED, PATTERN чи ERROR; 2 — прогін не почався.

Запобіжники:
- оригінали файлів лежать у <.git>/mutate-backup/, доки прогін не закінчився й не звірив вміст. Якщо прогін
  убито (ліміт часу команди, заміна контейнера), наступний запуск або `--restore` спершу повертає їх;
- на SIGTERM і Ctrl-C файли повертаються одразу; довгий список запускай у фоні, щоб його не обірвав ліміт;
- тести йдуть з PYTHONDONTWRITEBYTECODE=1, а поламаний файл дістає час зміни, відмінний від оригіналу: інакше
  заміна тієї самої довжини, зроблена й повернута за одну секунду, лишала б чинним .pyc поламаного коду;
- після прогону файл має той самий вміст і той самий час зміни, що й до нього. Файл поломок тримай поза
  репозиторієм; після прогону глянь `git status --short`.
"""
import hashlib
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import time


def _git(args, cwd):
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=cwd).stdout.strip()


def restore(root: pathlib.Path, backup: pathlib.Path) -> bool:
    """Put back every file the backup holds; True when a backup was there."""
    manifest = backup / "manifest.json"
    if not manifest.is_file():
        return False
    for rel, meta in json.loads(manifest.read_text(encoding="utf-8")).items():
        data = (backup / meta["copy"]).read_bytes()
        (root / rel).write_bytes(data)
        os.utime(root / rel, ns=(meta["atime_ns"], meta["mtime_ns"]))
    shutil.rmtree(backup)
    return True


def main(argv):
    cwd = argv[argv.index("--cwd") + 1] if "--cwd" in argv else None
    root = pathlib.Path(_git(["rev-parse", "--show-toplevel"], cwd) or ".").resolve()
    gitdir = pathlib.Path(_git(["rev-parse", "--absolute-git-dir"], cwd) or root / ".git")
    backup = gitdir / "mutate-backup"
    if "--restore" in argv:
        print("файли повернуто з " + str(backup) if restore(root, backup) else "перерваного прогону немає: повертати нічого")
        return 0
    if "--" not in argv or len(argv) < 3:
        print(__doc__)
        return 2
    cut = argv.index("--")
    opts, cmd = argv[:cut], argv[cut + 1:]
    timeout = float(opts[opts.index("--timeout") + 1]) if "--timeout" in opts else None
    if restore(root, backup):
        print("УВАГА: знайдено оригінали з перерваного прогону — файли спершу повернуто", flush=True)
    muts = json.loads(pathlib.Path(opts[0]).read_text(encoding="utf-8"))
    files = sorted({m["file"] for m in muts})
    missing = [f for f in files if not (root / f).is_file()]
    if missing:
        print("немає файлів (шлях — від кореня репозиторію): " + ", ".join(missing))
        return 2
    raw = {f: (root / f).read_bytes() for f in files}
    orig = {f: raw[f].decode("utf-8") for f in files}
    stat = {f: (root / f).stat() for f in files}
    digest = {f: hashlib.sha256(raw[f]).hexdigest() for f in files}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    tally = {"CAUGHT": 0, "MISSED": 0, "PATTERN": 0, "ERROR": 0}
    base = subprocess.run(cmd, cwd=cwd or root, capture_output=True, text=True, errors="replace", timeout=timeout, env=env)
    if base.returncode != 0:
        print(f"базовий прогін без поломок не пройшов (код {base.returncode}): виправ команду чи тести\n"
              + "\n".join(base.stdout.splitlines()[-5:]))
        return 2
    print("базовий прогін: " + " ".join([l for l in base.stdout.splitlines() if " passed" in l][-1:]), flush=True)

    backup.mkdir(parents=True)
    manifest = {}
    for k, f in enumerate(files):
        (backup / f"{k}.orig").write_bytes(raw[f])
        manifest[f] = {"copy": f"{k}.orig", "atime_ns": stat[f].st_atime_ns, "mtime_ns": stat[f].st_mtime_ns}
    (backup / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    def put_back(f):
        (root / f).write_bytes(raw[f])
        os.utime(root / f, ns=(stat[f].st_atime_ns, stat[f].st_mtime_ns))

    def stop(signum, frame):                         # SIGTERM -> the finally blocks run
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    try:
        for m in muts:
            f = m["file"]
            n = orig[f].count(m["old"])
            if n != 1:
                tally["PATTERN"] += 1
                print(f"{m['name']}: PATTERN {n}", flush=True)
                continue
            (root / f).write_bytes(orig[f].replace(m["old"], m["new"]).encode("utf-8"))
            later = max(time.time_ns(), stat[f].st_mtime_ns + 2_000_000_000)      # never the original's second
            os.utime(root / f, ns=(later, later))
            try:
                r = subprocess.run(cmd, cwd=cwd or root, capture_output=True, text=True, errors="replace",
                                   timeout=timeout, env=env)
                rc, out = r.returncode, r.stdout
            except subprocess.TimeoutExpired:
                rc, out = -1, "timeout"
            finally:
                put_back(f)
            last = [l for l in out.splitlines() if " passed" in l or " failed" in l or " error" in l][-1:]
            failed_tests = any(" failed" in l for l in last)          # pytest: код 1 і «N failed» у підсумку
            verdict = "MISSED" if rc == 0 else "CAUGHT" if (rc == 1 and failed_tests) else "ERROR"
            if verdict == "ERROR":
                last = [f"код {rc}"] + (last or out.splitlines()[-1:])
            tally[verdict] += 1
            print(f"{m['name']}: {verdict} {' '.join(last)}", flush=True)
    except KeyboardInterrupt:
        print("перервано: файли повертаються", flush=True)
    finally:
        for f in files:
            put_back(f)
    same = all(hashlib.sha256((root / f).read_bytes()).hexdigest() == digest[f]
               and (root / f).stat().st_mtime_ns == stat[f].st_mtime_ns for f in files)
    if same:
        shutil.rmtree(backup, ignore_errors=True)
    done = sum(tally.values())
    print(f"разом {len(muts)}" + (f" (перевірено {done})" if done != len(muts) else "")
          + f": зловлено {tally['CAUGHT']}, не зловлено {tally['MISSED']}, шаблон не знайдено "
          f"{tally['PATTERN']}, помилок запуску {tally['ERROR']}; файли відновлено: "
          + ("так" if same else f"НІ — перевір git status; оригінали в {backup}"))
    return 0 if same and tally["CAUGHT"] == len(muts) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
