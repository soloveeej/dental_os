"""Build the SECOND, final archive for the user (it replaces kt-chat-rescue-2026-12-10.zip, sent earlier the same
night): what the chat's history and the session hold and git does not take.
Every file is scanned first; a file with a string shaped like a key, a password, a phone, a card number with a scan
time or a non-public e-mail is NOT copied - it is listed in EXCLUDED.txt by its name and the kind of the hit.
usage: python3 -I make_archive_2.py <rescue dir> <out dir>"""
import hashlib
import importlib.util
import re
import shutil
import sys
import zipfile
from pathlib import Path

R, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
SCR = R.parent
spec = importlib.util.spec_from_file_location("secret_scan", "/home/claude/dental_os/skills/dental-os-handover/scripts/secret_scan.py")
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)
OK_MAIL = re.compile(r"noreply@anthropic\.com|@example\.(?:com|org)|git@github\.com|@users\.noreply\.github\.com|@unimore\.it$")
HEX = set("0123456789abcdef")


def hits(text: str) -> list[str]:
    found = []
    for kind, rx in scan.RULES.items():
        for m in rx.finditer(text):
            s = m.group(0)
            if kind == "e-mail" and OK_MAIL.search(s):
                continue
            if kind == "password" and s.startswith(('password": re.compile', 'password", re.compile')):
                continue                          # the text of the scan's own rule, quoted in the chat
            if kind == "phone":
                before, after = text[m.start() - 1:m.start()], text[m.end():m.end() + 1]
                if s == "0123456789" or before in HEX or after in HEX or before == "_" or after == "_":
                    continue                      # digits inside a hash or an identifier, not a number
            found.append(kind)
            break
    return found


NAME = "kt-chat-rescue-2026-12-10-v2"
root = OUT / NAME
if OUT.exists() and any(OUT.iterdir()):
    sys.exit(f"{OUT} is not empty: name a new folder")
root.mkdir(parents=True)
PLAN = [
    (R / "turns", "history-turns"),
    (R / "history/raw", "history-pages"),
    (R / "history/replies.md", "history-digest/replies.md"),
    (R / "history/user-turns.md", "history-digest/user-turns.md"),
    (R / "history/questions.md", "history-digest/questions.md"),
    (R / "history/commits.tsv", "history-digest/commits.tsv"),
    (R / "history/tools.tsv", "history-digest/tools.tsv"),
    (R / "history/condensed.md", "history-digest/condensed.md"),
    (R / "history/agents", "history-digest/agent-prompts"),
    (R / "history/writes", "history-digest/written-files"),
    (R / "history/bash", "history-digest/shell-commands"),
    (R / "replay9/files", "rebuilt-files/files"),
    (R / "replay9/index.tsv", "rebuilt-files/index.tsv"),
    (R / "replay9/repository-files.tsv", "rebuilt-files/repository-files.tsv"),
    (R / "replay9/unresolved.tsv", "rebuilt-files/unresolved.tsv"),
    (R / "replay9/unresolved", "rebuilt-files/unresolved"),
    (R / "held-back", "held-back-from-repository"),
    (R / "planbuild", "plan-tables-build-with-every-input"),
    (R / "table", "chat-table-notes"),
    (SCR / "package/dental-ct-audit-17-11-package", "handover-package-2026-12-04"),
    (SCR / "recover", "recovered-on-2026-12-04"),
    (R / "PROGRESS.md", "working-notes/PROGRESS.md"),
    (R / "build", "working-notes/build-scripts"),
    (R / "agent-reports-final", "working-notes/skill-check-agents"),
    (R / "run", "working-notes/run-logs"),
    (R / "final", "working-notes/final-run-logs"),
    (R / "gate-check5/lists", "working-notes/mutant-lists-of-the-checks"),
]
copied, excluded = 0, []
for src, dst in PLAN:
    files = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    for f in files:
        rel = Path(dst) if src.is_file() else Path(dst) / f.relative_to(src)
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            excluded.append((str(rel), "unreadable"))
            continue
        h = hits(text)
        if h:
            excluded.append((str(rel), ", ".join(h)))
            continue
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, root / rel)
        copied += 1
(root / "README.md").write_text("""# Архів порятунку чату «кт» (розробка dental-ct), 10.12.2026, друга редакція

Цей архів замінює `kt-chat-rescue-2026-12-10.zip`, надісланий раніше тієї ж ночі: у ньому те саме і ще 44 файли,
які друга версія скрипта відновлення знайшла в історії (шлях у команді був змінною), виправлений порожній файл,
звіти другого й третього кола перевірки скілів і журнали перевірок 10.12. Перший архів можна видалити.

Тут те, що було в історії чату й у кеші його сесії і чого git не бере. Головне вже лежить у репозиторії:
`packages/dental-ct/docs/history/` (README теки - покажчик) і `packages/dental-ct/docs/ct-analysis/build/`.

| Тека | Що це |
| --- | --- |
| `history-turns/` | кожен хід чату окремим файлом (`NNN-H.txt` - користувач, `NNN-A.txt` - асистент) у форматі скриптів скіла `dental-os-handover`: `tool_calls.py`, `extract_all.py`, `replay_files.py` читають цю теку без інструмента історії та його ліміту |
| `history-pages/` | ті самі ходи сторінками, як їх віддав інструмент історії (із заголовками сторінок) |
| `history-digest/` | витяги: відповіді асистента, ходи користувача, картки питань, коміти, виклики інструментів, завдання агентам, записані файли, команди |
| `rebuilt-files/` | файли робочих тек чату, зібрані з історії (запис плюс пізніші правки й heredoc команд): 431 файл; `index.tsv` каже, де правку не вдалося відтворити; `repository-files.tsv` - файли репозиторію, які чат писав (їх тримає git); `unresolved/` - два тіла heredoc, шлях яких був змінною циклу |
| `held-back-from-repository/` | 12 дослівних файлів архіву і 2 файли збірки таблиць, яких немає в репозиторії: їх не пропускає тест текстів пакета (правило даних клініки), а тест не змінювався; `README.md` теки каже, що з цим можна зробити |
| `plan-tables-build-with-every-input/` | повне дерево збірки таблиць фаз 1-4 з усіма входами (з ним 13 із 13 файлів збираються байт у байт) |
| `chat-table-notes/` | таблиця кроку 1 по ходах (у репозиторії вона зведена в `docs/history/chat-table.md`) |
| `handover-package-2026-12-04/` | пакет передачі чату від 04.12 цілком (блоки, вісім тодішніх скілів, матеріали); застарів: каже, що чат почався 17.11. Чинні скіли - `skills/` у репозиторії |
| `recovered-on-2026-12-04/` | те, що 04.12 відновили з журналу тодішньої сесії: команди, записані файли |
| `working-notes/` | робочі нотатки порятунку, його скрипти, завдання й звіти агентів, що читали скіли (три кола), журнали перевірок скриптів і прогонів 10.12 |

`EXCLUDED.txt` називає файли, яких сюди НЕ взято: у кожному є рядок, схожий на ключ, телефон, адресу пошти чи назву
справжнього експорту (номер картки з часом скану). Це перевірка вигляду, не змісту; ті файли лишаються в самому чаті.
Знімків, сіток і таблиць ідентифікаторів тут немає.
""", encoding="utf-8")
(root / "EXCLUDED.txt").write_text(
    "Files NOT copied into this archive: each holds a string shaped like the thing named (a layout, not a proof).\n"
    "They stay in the chat itself.\n\n" + "\n".join(f"{name}\t{kind}" for name, kind in excluded) + "\n", encoding="utf-8")
print("copied:", copied, "excluded:", len(excluded))
for name, kind in excluded:
    print("  excluded:", name, "|", kind)
zip_path = OUT / (NAME + ".zip")
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for f in sorted(root.rglob("*")):
        if f.is_file():
            z.write(f, f.relative_to(OUT))
print(zip_path, zip_path.stat().st_size, hashlib.sha256(zip_path.read_bytes()).hexdigest())
