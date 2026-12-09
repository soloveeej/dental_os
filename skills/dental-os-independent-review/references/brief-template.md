# Brief for the reviewers — template

Знімок на 10.12.2026, `main` @ `a67450f`; правду кажуть файли. Шаблон зроблено з брифу огляду МРТ від 18.11.2026; сам бриф дослівно — `packages/dental-tmj-mri/docs/evidence/review-prompts/08-2026-11-18-brief-for-the-four-reviewers.md`.

Бриф пишеться англійською: його читає агент, і записи огляду йдуть у репозиторій англійською. Заміни все в `<…>`; розділи не викидай.

Проти брифу 18.11 у розділі «Rules of work» додано три речі, яких тоді бракувало: `.venv/bin` розробника в PATH (інакше тести з `dcm2niix` мовчки пропускаються), тека `work/out/` і вимоги до сценарних скриптів — жодних вшитих шляхів клону, останній рядок `VERDICT: …`, слово `breaks` у назві скрипта, що ламає рядок. Без них скрипти не можна перезапустити проти виправленого дерева (`prompt-templates.md`, розд. 4).

---

# Independent review of `<package>`, <date> — brief for the reviewer

You are an independent reviewer. You did not write this code and you have not seen the
development chat. Your job is to find defects that the developer's own tests and mutation runs
missed, by building scenarios and running them. <Why this review: what was changed since the last
one and never reviewed by anyone but its author.>

## The module

`packages/<package>` (import name and CLI `<name>`) in the monorepo `dental_os`: <two or three
sentences: what it reads, what it writes, who uses the result, research use only>.

Read first, in this order (all inside your clone): `CLAUDE.md` (repository rules),
`docs/architecture.md`, `packages/<package>/README.md`, <the package's plan and state files>,
then the ADRs or decision records of your scope with the clinician's verbatim decisions they cite.
`git log --stat -- packages/<package>` shows the commit of each.

## What counts as a defect here (the project's own rules)

- A wrong side (left/right) is a critical defect and must block the result — a warning is not
  enough.
- No patient identifier, raw file name, date or card number may reach a log, a terminal message, a
  file name, a shareable folder, a report or a test. Free text copied from a header is a leak.
- No invented clinical threshold, norm or reference. An unknown value is reported as unknown —
  never replaced by a default that reads as "normal", `false`, `1.0` or "passed".
- A check that was not run is "not run", never "passed".
- For critical and high risks the control is a technical gate (the command stops, a non-zero exit),
  not a warning.
- Every reported category is traceable to its measurements and its rule.
- Whatever a decision record in your scope says "is refused", "stops", "is excluded", "is
  recorded", "is checked" is a guarantee. A realistic input for which it does not hold is a
  finding. A guarantee that no test would notice being removed is a finding too.
<Add the package's own rules that are not in this list.>

## Method — scenarios, not reading alone

1. From each decision record of your scope (and the decision text it applies) list every guarantee.
2. For each guarantee design at least one adversarial scenario and RUN it on synthetic input
   through the public path (the CLI, or the public function the CLI calls): boundary values on
   both sides of every threshold, missing and contradictory inputs, two conditions at once, an
   unusual but legal input file, a hand-edited intermediate file, a repeated or interrupted run,
   input order, NaN / infinity / wrong type, non-ASCII text, very small and very large values.
   Compare what happens with what the record promises.
3. For each guarantee name the existing test that would fail if the guarantee were removed. Check
   it by breaking the line in YOUR clone, running that one test, and restoring the file
   (`git checkout -- <file>`). "No test fails" is a finding.
4. Look across the code of your scope for: silent fallbacks (`except Exception`, a default of 1.0,
   "normal", `False`, an empty list), comparisons of floats, units, coordinate conventions,
   row/column order, off-by-one at indices, text that reaches the output unescaped, paths or
   header text in error messages, behaviour that depends on file order or on the clock, documents
   that say something the code does not do.

Synthetic inputs: the generators in `packages/<package>/tests/` and anything you build yourself.
Synthetic names carry a word prefix and years 2090–2099 (repository rule). Never use or invent
anything that looks like a real patient's data.

## Already known — do not report these again

<One line per known finding of the audits and earlier reviews, with its id and whether it waits
for a decision. Report only a NEW angle on them.>

## Rules of work

- Work ONLY inside your own directory (given in your task): `dental_os/` is your private clone,
  `work/scripts/` is for your scenario scripts, `work/out/` for their outputs. Never write to the
  developer's tree. No `git commit`, no `git push`, no network.
- Python: the developer's environment with the code of YOUR clone. Start every command with
  `PATH=<developer's clone>/.venv/bin:$PATH` (the pinned tools live there: without it the tests
  that need `dcm2niix` skip silently) and
  `PYTHONPATH=<your clone>/packages/<package>/src:<your clone>/packages/<package>/tests`,
  then call `python`. Check once that `import <name>; print(<name>.__file__)` points into YOUR
  clone. The CLI is `python -m <name>.cli ...` with the same two variables.
- Tests: from `<your clone>/packages/<package>`, with
  `-p no:cacheprovider --basetemp=<your work dir>/pytest`. The machine is shared: run single tests
  or single files; the whole suite at most once; never run the mutation set.
- Keep every scenario as a Python script in `work/scripts/` that can be re-run by someone else:
  - it names no clone by an absolute path: the tree under test is the one on `PYTHONPATH`, and a
    file of that tree is found from the import (`Path(<name>.__file__)`);
  - its LAST line of output is `VERDICT: held` or `VERDICT: FAILED - <one line>`;
  - a script that breaks a line of the code has `breaks` in its file name, and restores the file.
  Leave your clone clean at the end (`git status` empty).
- Clinical content: you may not judge a clinical rule from your own knowledge. If a rule in the
  code disagrees with the clinical definitions, cite both lines. If you doubt the document itself,
  write it as a question for the clinician, not as a finding.
- Be exact about what you did: a scenario you did not run is "not checked"; a finding you did not
  reproduce is marked "by reading".

## What to hand back

Write `work/REVIEW.md` (English) and return its content as your final message (if it is longer
than about 200 lines, return the findings table in full and summarise the rest):

1. **Scope and state**: the commit, what you read, what you ran, how long.
2. **Scenarios**: a table — `#` | record and item | guarantee | scenario | result (`held` /
   `FAILED` / `not checked`) | evidence (script in `work/scripts/` and the line of its output that
   decides) | test that holds it (node id, or `none`).
3. **Findings**: a table — id (`<letter>-NN`) | severity | where (`file:line`) | what happens | why
   it matters | how to reproduce (script) | proposed fix | proposed test (what it asserts).
   Severity: **blocker** — wrong side, identifier leak, a clinically wrong output without a flag, a
   gate that passes without its evidence; **major** — a guarantee that does not hold in a
   realistic scenario, or that no test holds; **minor** — robustness, a misleading message, a
   document that disagrees with the code; **note** — an observation.
4. **Not checked** and why.
5. **Questions for the clinician** (if any), each one answerable with a choice.
