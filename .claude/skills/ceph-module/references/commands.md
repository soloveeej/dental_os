# Команди скіла з прикладом виводу

Знімок на 10.12.2026, `main` @ `aa95b09`; правду кажуть файли пакета. Кожну команду запущено з кореня клону
`dental_os` під час написання скіла; вивід скорочено. `<тека>` — тимчасова тека того запуску, `<порятунок>` —
робоча тека сесії (там лежали файл повідомлення коміту й сторінки історії). Числа у виводі — стан того дня.

## перші дії в новому чаті

```bash
bash .claude/skills/ceph-module/scripts/first_check.sh
```

Код виходу 0, 0.5 с. Вивід:

```text
== репозиторій: /home/claude/dental_os_fresh
## main...origin/main [behind 1]
!! незакомічених чи неслідкованих файлів: 40 (показано до 8) — чужих змін не чіпай, спитай
RM skills/dental-os-ceph/SKILL.md -> .claude/skills/ceph-module/SKILL.md
…
docs/architecture.md
packages/dental-ceph/README.md:8:## Стан: етап 1 з 5 завершено, етап 2 почато (25.11.2026)
packages/dental-ceph/README.md:1115:## Відкриті питання
packages/dental-ceph/README.md:1169:## Як продовжити в новому чаті
packages/dental-ceph/docs/audit_17_11.md:634:## Що лишилося (25.11.2026)
packages/dental-ceph/docs/stage2.md:434:## Питання до лікаря (поки немає
== реєстр рішень (packages/dental-ceph/configs/decisions.yaml):
рішень 69, без номера 5, відкритих питань 48
== далі: нотатка Проєкту claude/ceph-analysis.md і claude/index.md (project_read)
```

## конфігурація

```bash
bash .claude/skills/ceph-module/scripts/run_tests.sh config <тека>/logs
```

Код виходу 0, 2.9 с. Вивід:

```text
Thu Dec 10 08:05:08 EET 2026
[ok] конфігурація узгоджена: /home/claude/dental_os_fresh/packages/dental-ceph/configs
     точок 42 (+ 7 обчислюваних; verify — 39), вимірів 42, у звіті MVP 42, наборів норм 3 (за замовчуванням: classic)
     хеш конфігурації 98cd325ac88c454e…
exit=0
журнал: <тека>/logs/dental_ceph_config.log
```

## один файл тестів

```bash
bash .claude/skills/ceph-module/scripts/run_tests.sh quick packages/dental-ceph/tests/test_cli_docs.py <тека>/logs
```

Код виходу 0, 4.3 с. Вивід:

```text
Thu Dec 10 08:05:12 EET 2026
.........                                                                [100%]
9 passed in 3.28s
exit=0
журнал: <тека>/logs/dental_ceph_quick.log
```

## версія в чотирьох місцях

```bash
python3 .claude/skills/ceph-module/scripts/version_check.py
```

Код виходу 0, 0.0 с. Вивід:

```text
0.11.0.dev30       packages/dental-ceph/pyproject.toml
0.11.0.dev30       packages/dental-ceph/src/dentalceph/__init__.py
0.11.0.dev30       uv.lock
0.11.0.dev30       README.md (рядок пакета)
однакова: 0.11.0.dev30 у 4 місцях з 4
```

## повідомлення коміту

```bash
bash .claude/skills/ceph-module/scripts/commit_check.sh <порятунок>/msg/ceph_history.txt ceph
```

Код виходу 0, 0.0 с. Вивід:

```text
ok: ceph: docs/history - the development chat's archive (brief, decisions verbatim, prompts, scripts)
```

## документи з конфігурації (після правки реєстру рішень); дерево має лишитися без змін

```bash
(cd packages/dental-ceph && uv run dentalceph docs | tail -3) && git status --short -- packages | head -5
```

Код виходу 0, 0.5 с. Вивід:

```text
[ok] docs/measurements.md
[ok] docs/decisions.md
[ok] README.md
 M packages/dental-ceph/README.md
 M packages/dental-ceph/docs/history/README.md
 M packages/dental-ceph/docs/history/rescue-2026-12-09/README.md
 M packages/dental-ceph/docs/history/rescue-2026-12-09/worklog.md
?? packages/dental-ceph/docs/history/rescue-2026-12-09/report-2026-12-10.md
```

## типовий цикл: фантом → вимір

```bash
uv run dentalceph phantom --out <тека>/PHANTOM1_landmarks.json --sex M --age 30 --pairs --rotation 4 --tilt 2 && uv run dentalceph measure <тека>/PHANTOM1_landmarks.json --out <тека>/cases/ | tail -4 && ls <тека>/cases/ceph/
```

Код виходу 0, 0.9 с. Вивід:

```text
[ok] <тека>/PHANTOM1_landmarks.json
[ok] <тека>/cases/ceph/PHANTOM1_ceph.json: показано 42 з 42 вимірів; інтервали — ні (sigma_not_set); перевірка лікарем — auto_unreviewed
  ! Можлива ротація голови: ψ ≈ 4.0° (спільна підгонка за парами контурів Or, Po, Go, Co, U6, L6)
  ! Двобічні точки з одним контуром (LPM, MT, UPM): котрого боку видимий контур, невідомо, а значення вимірів з ними пораховано з нього самого. У 11 вимірах поруч — значе
PHANTOM1_ceph.json
```

## покриття частиною із замороженої копії (тут — 4 фантоми, щоб перевірити скрипт)

```bash
rm -rf <тека>/cov; bash .claude/skills/ceph-module/scripts/coverage_chunk.sh HEAD T 4 0 <тека>/cov 1; rc=$?; git worktree remove --force <тека>/cov/frozen_$(git rev-parse --short HEAD); echo "копій після прибирання: $(git worktree list | wc -l)"; exit $rc
```

Код виходу 0, 2.1 с. Вивід:

```text
- **1** — як вирішено (И1 б, И2, И4 г і б, И5; І1–І5; К1–К5; Л1–Л6; М1–М4; Н: до даних — рівномірне апріорне)
exit=0 seconds=2 commit=bc268aa n=4 seed=0 variants=1
копію коду прибрати після всіх частин: git worktree remove <тека>/cov/frozen_bc268aa
копій після прибирання: 1
```

## та сама частина покриття вдруге - відмова, код 2 (готову частину скрипт не перезаписує)

```bash
bash .claude/skills/ceph-module/scripts/coverage_chunk.sh HEAD T 4 0 <тека>/cov 1
```

Код виходу 2 (так і має бути: 2), 0.0 с. Вивід:

```text
частина T уже є: <тека>/cov/cov_T.json - дай іншу назву або прибери файл сам
```

## сторож приватності на змінених і нових файлах

```bash
bash .claude/skills/ceph-module/scripts/run_tests.sh guard <тека>/logs
```

Код виходу 0, 0.1 с. Вивід:

```text
Thu Dec 10 08:05:16 EET 2026
перевірено файлів: 40
exit=0
журнал: <тека>/logs/dental_ceph_guard.log
```

## тести репозиторію

```bash
bash .claude/skills/ceph-module/scripts/run_tests.sh root <тека>/logs
```

Код виходу 0, 271.1 с. Вивід:

```text
  As an alternative, you can create a new view using np.reshape (with copy=False if needed).
    faces.shape = -1, 3

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
180 passed, 1 skipped, 128 warnings in 270.22s (0:04:30)
exit=0
журнал: <тека>/logs/dental_ceph_root.log
```

## увесь набір пакета (у роботі — у фоні; чекати на рядок exit= у журналі)

```bash
bash .claude/skills/ceph-module/scripts/run_tests.sh package <тека>/logs
```

Код виходу 0, 509.8 с. Вивід:

```text
........................................................................ [ 82%]
........................................................................ [ 88%]
........................................................................ [ 94%]
.........................................................                [100%]
1137 passed in 509.19s (0:08:29)
exit=0
журнал: <тека>/logs/dental_ceph_package.log
```

## чи дійшов пуш

```bash
git fetch -q origin && git log origin/main -1 --format='%h %s' | cut -c1-80
```

Код виходу 0, 0.6 с. Вивід:

```text
8766beb root: docs/handoff/dental-tmj-mri - the working files of the lift, at th
```
