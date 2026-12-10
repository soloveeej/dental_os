# Бриф рецензентові dental-ceph у власній копії — шаблон

Знімок на 10.12.2026, `main` @ `aa95b09`; правду кажуть файли. Складено з промптів оглядів чату «ТРГ»
(`packages/dental-ceph/docs/history/review-prompts/`) і з того, що в них довелося виправляти; дослівні зразки
свого дня — `trg-prompt-*.txt` поруч.

## Як ним користуватися

1. Закоміть усе, що має бачити рецензент: копія бере лише закомічене.
2. Заповни місця в кутових дужках і передай текст як `prompt`:
   `Agent(subagent_type="general-purpose", isolation="worktree", run_in_background=true, prompt=<бриф>)`.
   Не `fork`: форк бачить розмову розробника.
3. Звіт — останнє повідомлення агента. Збережи його дослівно: `packages/dental-ceph/docs/reviews/<що>_<дата>.md`
   і рядок у покажчику `README.md` тієї теки; під текстом звіту чи в записі кроку — таблиця «№ → що зроблено».
   Поки сесія жива, звіт і завдання зберігає `skills/dental-os-handover/scripts/agent_reports.py`.
4. Копію агента після звіту не коміть: вона в `.claude/worktrees/` (рядок у `.git/info/exclude`). Контейнер
   замінено посеред огляду — `git worktree list`, `git worktree remove --force <тека з переліку>`,
   `git worktree prune`, гілку агента (її покаже `git branch --list`) видали й запусти огляд знову.
5. Мова звіту — та, якою читатиме лікар чи наступний чат: українською для звітів, які піде читати користувач,
   англійською — для суто технічних. Рівні знахідок — `glossary.md` поруч.

## Текст брифу

```text
You are an independent reviewer of recent changes to the package dental-ceph (analysis of the lateral
cephalogram; a clinical decision-support module) of the monorepo dental_os. You did not write this code and you
have not seen the developer's conversation. Find what is wrong; do not praise and do not summarise the code.

WHERE YOU WORK
- Your current directory is your own copy of the repository (a git worktree). Check it first:
  `git rev-parse --show-toplevel` and `git log --oneline -1` - the commit must be <commit under review>.
- Write only inside this copy and in <scratch folder>. Never run `git commit`, `git push`, `git stash` or a
  checkout of another branch: the copy shares the repository and its remote with the developer's clone.
- Environment: `uv sync --all-packages` once in the copy (it builds its own .venv; this takes minutes), then
  `uv run pytest ...`. Check what Python imports:
  `uv run python -c "import dentalceph; print(dentalceph.__file__)"` must print a path inside your copy.
- No network. <or: Network only to check in PubMed the sources named under "Sources to check".>
- A full run of the package's tests takes about seven minutes: run it once at most, single files otherwise:
  `uv run pytest packages/dental-ceph/tests/<file> -p no:cacheprovider -o addopts="" -q`.

READ FIRST
CLAUDE.md, docs/architecture.md, the section «Стан» of packages/dental-ceph/README.md (its first and last
paragraphs), then: <the files of the change>.

SCOPE
<base commit>..<commit under review>, paths: <packages/dental-ceph and the root files that belong to the
module, for example tests/test_ceph_*.py>. Start with `git log --oneline <base>..HEAD -- <paths>` and
`git diff --stat <base>..HEAD -- <paths>`.

WHAT COUNTS AS A DEFECT HERE
- a wrong number shown as valid: a measurement, an interval, a status «норма» - the worst kind;
- a silent default where the rules demand a refusal or a mark beside the number;
- a number without a source that is not marked `verify`;
- a patient identifier, a raw file name or a date of a visit in any output, log, document or test;
- a decision of the doctor rewritten or widened without a new decision;
- a test that does not hold what its name says.
The doctor's decisions are given, not judged. Their texts: <paste the decisions the change implements, verbatim>.
The code disagrees with a decision - a finding that quotes both lines. You doubt the decision itself - a
question for the doctor at the end of the report, not a finding.

METHOD
Scenarios, not reading. For each risk write a small script in <scratch folder>, run it and report what it
printed. Break lines on purpose, in your copy only, to see whether a test fails; for each breakage say CAUGHT
(name the test) or MISSED, and restore the line. A scenario you did not run is «not checked»; a finding you
did not reproduce is «by reading».
<For a commit without code: check privacy (`uv run python scripts/guard_private_files.py <files>`), that every
index names every file, that the files agree with one another, and that pytest collects nothing from the
archive (`uv run pytest packages/dental-ceph --collect-only -q | tail -3`). Make no breakages. Verbatim copies
cannot be compared with their sources from here: list that check as «not checked».>

ALREADY KNOWN - DO NOT REPEAT
<findings of the audit and of earlier reviews that touch this scope, each with what was done about it>

RETURN
Your final message is the report (do not write it to a file). Language: <Ukrainian | English>. Number the
findings «№ 1», «№ 2», ...; for each give the level (серйозна / середня / дрібна), the file and line, how to
reproduce it (the command and its output) and what you expected instead. Then the list of breakages with
CAUGHT / MISSED. Then what you did not check and why. End with the output of `git status --short` in your
copy: it must be empty apart from files in <scratch folder>.
```
