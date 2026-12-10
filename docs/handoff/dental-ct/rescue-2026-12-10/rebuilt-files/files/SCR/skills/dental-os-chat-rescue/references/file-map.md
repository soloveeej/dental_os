# Карта файлів порятунку чату

> Знімок на 09.12.2026, main @ `a2b0697`; правду кажуть файли.

## Тека порятунку (scratchpad сесії, тимчасова)

| Шлях | Що це | Хто пише |
| --- | --- | --- |
| `PROGRESS.md` | стан задачі: що просили, що знайдено, що зроблено, що далі | ти, після кожного кроку |
| `history/raw/turns-*.txt` | сирі сторінки історії | `extract_pages.py` |
| `history/replies.md`, `user-turns.md`, `questions.md`, `condensed.md`, `tools.tsv`, `commits.tsv` | конденсат | `condense.py` |
| `history/writes/`, `history/agents/` | вміст кожного запису файла; промпт кожного агента | `condense.py` |
| `history/bash/t<хід>.sh` | усі команди оболонки ходу | `replay.py` |
| `replay/files/`, `replay/index.tsv` | файли тимчасових тек за викликами запису й правки; повнота кожного | `replay.py` |
| `sandbox*/`, `sandbox*/log.tsv` | відтворення з командами; журнал кожного виклику | `sandbox_replay.py` |
| `inventory/cache_vs_repo.tsv` | кожен файл кешу: розмір, sha256, чи є такий у репозиторії | `cache_inventory.py` |
| `table/notes-*.md` | рядки таблиці кроку 1 частинами | ти |

## Куди це лягає назавжди

| Що | Де |
| --- | --- |
| запис чату | `packages/<пакет>/docs/reviews/<дата>-chat-record.md` |
| інструменти, журнали й нотатки порятунку | `packages/<пакет>/docs/reviews/evidence/<дата>-chat-rescue/` |
| відновлені скрипти збірки документів | поруч із документами: `packages/dental-ct/docs/ct-analysis/build/` |
| вихідники скілів | `skills/dental-os-*/` (коміт `root:`), опис теки — `skills/README.md` |
| стан модуля | файл стану пакета (для `dental-ct` — розділ «Стан» `packages/dental-ct/README.md`) |
| стан коротко і «як продовжити» | нотатка `claude/<тема>.md` |
| карта Проєкту, що лежить поза репозиторієм, відкриті рішення | `claude/index.md` |
| архів сирої історії, пакети `.skill` | у користувача (надіслано файлом); назва й sha256 — у `claude/index.md` |

## Що читати спершу в новому чаті

1. `CLAUDE.md` і `docs/architecture.md` репозиторію.
2. `claude/index.md` — карта й правила нотаток.
3. Нотатка теми й файл стану пакета, які вона називає.
4. Скіл роботи, яку просять: `dental-os-ct-module`, `dental-os-stage-gate`, `dental-os-independent-review`.
