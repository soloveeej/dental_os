"""Add the experience of the dental-ct chat to the two shared skills of the repository, in place.

Exact insertions after named lines: the script fails loudly when a line it attaches to has changed upstream or when
an insertion is already there, and writes nothing in that case. It replaces no line of another chat.
usage: python3 -I apply_shared_additions.py <repo> <additions dir>
"""
import shutil
import sys
from pathlib import Path

REPO, ADD = Path(sys.argv[1]), Path(sys.argv[2])


def after_line(text: str, starts: str, new: str) -> str:
    lines = text.split("\n")
    hits = [i for i, line in enumerate(lines) if line.startswith(starts)]
    assert len(hits) == 1, (starts[:60], len(hits))
    assert new.strip().split("\n")[0] not in text, "already applied: " + new.strip()[:50]
    return "\n".join(lines[:hits[0] + 1] + new.split("\n") + lines[hits[0] + 1:])


def before_line(text: str, exact: str, new: str) -> str:
    lines = text.split("\n")
    hits = [i for i, line in enumerate(lines) if line == exact]
    assert len(hits) == 1, (exact[:60], len(hits))
    assert new.strip().split("\n")[0] not in text, "already applied: " + new.strip()[:50]
    return "\n".join(lines[:hits[0]] + new.split("\n") + lines[hits[0]:])


# --- dental-os-independent-review
review = REPO / "skills/dental-os-independent-review/SKILL.md"
s = review.read_text(encoding="utf-8")
s = after_line(s, "   - бокова ТРГ — скіл `dental-os-ceph`",
               "   - КПКТ — скіл `dental-os-ct-module`, розд. 2; далі — підрозділ «У dental-ct» наприкінці розд. 3;")
s = before_line(s, "## 4. Правила й заборони", """### У dental-ct — огляд етапу на гілці WIP, мала машина (чат «кт»)

| Що | Як описано вище | КПКТ |
|---|---|---|
| Що оглядають | закомічене в `main` | гілку WIP етапу до посадки: рецензент читає робоче дерево автора й нічого в ньому не змінює |
| Запис огляду | `docs/gates/review-РРРР-ММ-ДД.md` | розділи огляду й кожної повторної перевірки в записі гейту етапу, `packages/dental-ct/docs/reviews/`; докази — `packages/dental-ct/docs/reviews/evidence/` |
| Тести рецензента | власний клон | копія пакета у власній теці; один pytest за раз під замком, спільним з автором: два разом не вміщаються в пам'ять |
| Після виправлень | сценарні скрипти ще раз | повторна перевірка **тим самим** агентом (`SendMessage`), доки не скаже «ready for main»; після останніх дрібних правок — коротка перевірка дельти |
| Поломки | мутаційний набір пакета | списки автора й рецензента: скіл `dental-os-stage-gate`, `skills/dental-os-stage-gate/scripts/mutants_runner.py` |

Завдання на огляд етапу, повторну перевірку й дельту — `references/recheck-templates.md`; увесь шлях зміни до `main` — скіл `dental-os-stage-gate`.
""")
s = after_line(s, "| Усе гальмує, тести не закінчуються |", """| Процеси рецензента й автора знімає система, журнали обриваються | на малій машині два pytest разом не вміщаються в пам'ять | один замок на всіх і по одному файлу тестів: `references/recheck-templates.md`, розд. 1 |
| Рецензент встановив пакети в системний Python, диск заповнено | у завданні не було «нічого не встановлюй» | заборона в завданні; після огляду — `df -h /` |""")
s = after_line(s, "| Записи оглядів dental-ceph |", """| Записи оглядів і докази dental-ct (огляд етапу, повторні перевірки, мутанти рецензентів) | `packages/dental-ct/docs/reviews/`, `packages/dental-ct/docs/reviews/evidence/` |
| Завдання рецензентам, які спрацювали в dental-ct | `packages/dental-ct/docs/history/review-prompts/` |""")
assert len(s.splitlines()) <= 200, len(s.splitlines())

# --- dental-os-handover
handover = REPO / "skills/dental-os-handover/SKILL.md"
h = handover.read_text(encoding="utf-8")
h = after_line(h, "   Текст кожного ходу прочитай сам;", """   Файл, який чат після запису ще правив (`Edit`, дописування), збери з усіма правками: `python3 -I skills/dental-os-handover/scripts/replay_files.py <робоча тека>/turns <робоча тека>/replay`. Довгий чат і доказ, що відновлено саме той файл, — `references/rebuild-from-history.md`. Перш ніж копіювати ходи чи відновлені файли кудись — `python3 -I skills/dental-os-handover/scripts/secret_scan.py <робоча тека>/turns <робоча тека>/replay`.""")
h = after_line(h, "| У підсумку попередньої сесії факт не такий, як у файлі |", """| Підсумок сесії каже, що рання історія недоступна або що чат почався пізніше | підсумок описує лише те, що бачила та сесія | прочитай хід `t0`; `references/rebuild-from-history.md`, розд. 1 |
| Тест пакета падає на дослівних текстах архіву чату | тест читає кожен текст пакета (у dental-ct — правило даних клініки) | тест не змінюй; такі файли — користувачу файлом і рядком у `claude/index.md`; `references/rebuild-from-history.md`, розд. 5 |""")
h = after_line(h, "| Що вже врятовано з чату «ТРГ» і куди |",
               "| Що вже врятовано з чату «кт» і чого в репозиторії немає | `packages/dental-ct/docs/history/README.md` |")
assert len(h.splitlines()) <= 200, len(h.splitlines())

targets = {
    ADD / "review-additions/references/recheck-templates.md": REPO / "skills/dental-os-independent-review/references/recheck-templates.md",
    ADD / "handover-additions/references/rebuild-from-history.md": REPO / "skills/dental-os-handover/references/rebuild-from-history.md",
    ADD / "handover-additions/scripts/replay_files.py": REPO / "skills/dental-os-handover/scripts/replay_files.py",
    ADD / "handover-additions/scripts/secret_scan.py": REPO / "skills/dental-os-handover/scripts/secret_scan.py",
}
for src, dst in targets.items():
    assert src.is_file(), src
    assert not dst.exists(), f"{dst} is already in the repository: another chat's file is not replaced"
review.write_text(s, encoding="utf-8")
handover.write_text(h, encoding="utf-8")
for src, dst in targets.items():
    shutil.copyfile(src, dst)
print("review SKILL.md:", len(s.splitlines()), "lines; handover SKILL.md:", len(h.splitlines()), "lines; files added:", len(targets))
