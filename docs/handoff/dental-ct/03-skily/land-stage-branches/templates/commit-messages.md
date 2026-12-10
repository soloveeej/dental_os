# Повідомлення комітів (англійською)

Повні тексти — `05-materialy/commit-messages/` (`git log -1 --format=%B <хеш>`).

## WIP-коміт етапу (лише в WIP-гілку)

```
<scope>: WIP - <stage> <after what>: <fix 1> (<reviewer's ID>); <fix 2> (<ID>); ...; record, mutants and runs
(<what is pending>; not for main)

Co-Authored-By: ...
```

Приклад — `wip-13bb9a4-ct.txt`: «ct: WIP - stage 6 after its second recheck: … (delta check pending; not for main)».

## Коміт посадки пакета

```
<scope>: audit of <DD.MM.YYYY>, stage(s) <N> - <what each stage changed, in a few phrases>

<One paragraph: each stage through its gate (tests, an independent review by a separate agent, fixes, a recheck);
records in packages/<pkg>/docs/reviews/<files>, evidence (mutant lists and logs, the reviewers' reports, run logs) in
docs/reviews/evidence/.>

- Stage <N> (<finding IDs>): <what the code does now, in plain words>.
- ...

Tests: <the full suite on which tree, how: file by file, -m "not slow">: <N files - passed, skipped, deselected,
failed, and why>; <the changed and dependent files again>; <torch tests>; <slow dry run>; <what was not run and why>.

Co-Authored-By: ...
```

Приклади: `460fc74-ct.txt` (етап 1), `c2643df-ct.txt` (етапи 2–6).

## Коміт платформи при зміні контракту

```
case: <module>'s outputs after its audit stages <N> - <contract version and what is in it>, <the adapter>,
<any fix of the platform>, <fixtures remade by the module>

<Why: the <module> commit before this one changes what it writes; tests/test_case_contracts.py holds dental-case to
the module's outputs, so the contract and the fixtures move with it.> <Any platform failure found, how it was caught,
the fix and its test; breakages in the module's evidence of the landing.> <What the platform does not read yet.>

Tests (the landing tree): dental-case <N files, passed>; tests/test_case_contracts.py <passed>.

Co-Authored-By: ...
```

Приклад — `4d76870-case.txt`.

## Коміт кореня

```
root: docs/architecture.md - <module>'s contracts after stages <N> of its audit of <date> (<what changed>), <other
findings: P2-06 ...>

Tests (the landing tree): the repository's tests <N files, passed, skipped>.
```

Приклад — `8cd8ea9-root.txt`.

Кожне повідомлення закінчують рядки атрибуції, які дає середовище сесії: `Co-Authored-By: …` і посилання на сесію.
