# The mutation set

Every safeguard of the module has one deliberate break here. A safeguard is *held* when at least
one test fails with its break applied. The set exists because of the independent audit of
2026-11-18 (findings P1-05 and P2-03): five safeguards could be removed without a failing test,
and the developer's earlier mutation runs could not be repeated — their scripts lived only in
the development chat.

| File | What it is |
|---|---|
| `safeguards.py` | The set: one entry per break — `id`, `origin`, `what` it protects, the `file`, the text `old` (occurs exactly once) and what it becomes (`new`), the `tests` to try first |
| `run.py` | Applies the breaks one at a time in a copy of the package and writes the journal |
| `journal.jsonl` | The result of the last run of each break: caught and by which test; then one summary line — «caught N of N» |
| `retired.py` | Breaks of earlier runs whose lines no longer exist. **Not run**; they prove nothing about the present code |
| `../test_mutation_set.py` | Part of the ordinary suite (seconds): the set agrees with the source and with the journal |

## Running it

From the repository root, with the interpreter that runs the tests:

```
uv run python packages/dental-tmj-mri/tests/mutation/run.py            # every break
uv run python packages/dental-tmj-mri/tests/mutation/run.py --stale    # only what the journal no longer holds
uv run python packages/dental-tmj-mri/tests/mutation/run.py --only P11 adr22-07
```

The run first checks that the whole suite passes on the untouched copy, then tries for each break
the tests named as hints and, when they pass, the whole suite. The first failing test goes into
the journal. Exit 0 only when every chosen break that is not marked `open` is caught and every
`open` one is still not caught.

The whole set takes about 30 minutes on two cores (406 breaks, 2026-11-18; 611 since the third pass of 2026-11-25); the breaks of one
changed file take minutes.

## Rules

1. **Every safeguard has an entry.** A change that adds a refusal, a gate, a stop, a check or a
   notice that must not disappear adds its break to `safeguards.py` in the same commit, with the
   test that fails. One entry removes or inverts one safeguard and nothing else.
2. **A break must be able to pass.** It compiles and it changes the behaviour: a break that is a
   syntax error or that makes a module fail to import fails every test and proves nothing
   (`run.py` refuses the first; a line of the journal caught by `collection` shows the second).
3. **A changed line changes its entry.** `test_mutation_set.py` fails when the text `old` of an
   entry is gone or occurs twice.
4. **A changed file is run again.** A line of the journal is bound to its break (`key`) and to the
   content of the file it breaks (`source`). After any change of that file the line is stale and
   `test_mutation_set.py` fails until `run.py --stale` has run its breaks again.
5. **`open` is an exception with a reason.** A break that no test catches yet carries
   `"open": "<why, and what closes it>"`. The run expects it not caught and the journal counts it
   apart; when a test starts to catch it the run fails until the mark is removed.
6. **A gate record carries the number.** Before a gate record is written the whole set is run
   (not only `--stale`: a weakened test changes no source file) and the record states «caught N
   of N», the open ones by id, and the command.

## What it does and does not show

It shows that a named test notices the removal of each listed safeguard. It does not show that
the list is complete, that a safeguard is right, or anything about real data. A break caught only
by a comparison with the stored examples is caught, but weakly: when an entry's first failing test
is such a comparison, a test of the rule itself is worth adding.

## Origins of the entries

- a letter and two digits (`P01` … `H66`) — the 65 breaks of the independent audit of 2026-11-18
  (its ids kept).
- `adr11-..` … `adr24-..` — the developer's own breaks of each decision, 2026-11-05 … 2026-11-13.
- `rev2-..`, `rev3-..` — the mutants of the independent reviewers of 2026-11-01 and 2026-11-05.
- `phi-..`, `rf-..` — steps 8 and 9 of the audit of 2026-11-18; `rv-..` — the fixes of the
  independent review of 2026-11-18 (its finding ids in `what` and `origin`); `p302-..` … `p309-..`
  — the audit's findings P3-02 … P3-09.
- `a15-..` — the safeguards no break of the audit touched (its section 10, item 15); `r2-..` — the
  fixes of the second independent review of 2026-11-01 and the gate conditions of the decision of
  that day (section 10, item 5; the table is in `docs/gates/stage-1.md`).
- `also` in an entry: the same break was made in another origin as well.
