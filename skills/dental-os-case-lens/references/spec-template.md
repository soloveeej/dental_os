# Шаблон специфікації лінзи на одну сторінку

Знімок на 10.12.2026, `main` @ `bc268aa`; правду кажуть файли. Знято зі специфікацій лінз 1–7
(`packages/dental-case/docs/lenses/`); остання, `surgery.md`, — найповніший зразок. Специфікація пишеться
англійською, як решта документів пакета; цитати брифу — українською, дослівно.

## Що має бути на сторінці

```markdown
# Lens specification — <speciality>: the diagnostic inputs of <what the clinician plans>

One page, before code (brief 6; `docs/phase5.md`, section <n>). Recorded as decision Д-<n> under the user's standing
instruction of 2026-11-30; the user may change any line. <Its place in the order: Р-5, Д-256.> Brief 6: «<the
paragraph of this speciality, verbatim>». <Any other rule of the brief that binds it, verbatim.>

The lens gives these as the modules give them: it diagnoses nothing - <what it must not conclude> -, proposes
<nothing it must not propose>, measures nothing and compares nothing with a number of its own. Its draft problem
list holds what `docs/phase5.md`, section 3 allows - today «немає затверджених правил». Its layers of the scene:
<teeth, bone, …>.

| No. | Question (brief 6) | Findings that answer it (module: its keys) | Not assessed when | Norm and its source |
| --- | --- | --- | --- | --- |
| X-1 | <question> | <module>, per <entity>: <the module's own key, what the number is, its sign and unit as the module's code defines them> | <each reason, in the closed list's words> | none / <the user's verified norm with its source> |
| X-n | <a question no module answers> | not in v1: <what is missing, and which module would have to give it (ЗК-<n>)> | always | none |

Everywhere, as the earlier lenses: <the rules that hold for every question - the declarations of the study, the
numbers a module withholds, the mandible state, restorations, what a missing jaw says>.
```

## Правила заповнення

| Місце | Правило |
|---|---|
| Питання | з абзацу спеціальності в брифі, його словами; код — літери лінзи й номер (`S-4`): одна–три великі літери, яких ще не має жодна лінза (`grep -h '  - id: ' packages/dental-case/src/dentalcase/lenses/*.yaml`), — схема кейсу приймає `^[A-Z]{1,3}-[0-9]{1,3}$`; вибір літер і назви файла лінзи (малі латинські літери й `_`) — рішенням |
| «Findings that answer it» | ключ модуля, як він у його файлі; що саме це число — з коду модуля, з назвою файла, а не з назви ключа |
| «Not assessed when» | кожна причина — з закритого списку причин лінз (`REASONS` у `packages/dental-case/src/dentalcase/lenses/__init__.py`); «модуль не дає» й «модуль притримав» — різні причини |
| «Norm and its source» | `none`, доки норму не звірив користувач із джерелом (реєстр норм — фаза 6) |
| «not in v1» | питання лишається в лінзі з причиною; не викидай його, щоб не створити враження повноти |
| Що лінза не робить | назви прямо: не діагностує, не пропонує, не міряє; для хірургії й імплантації — слова брифу про канал |
| Після оглядів | допиши одне речення: які кола були й якими рішеннями змінено специфікацію |

## Перед тим як записати рішенням

1. Кожен ключ модуля в таблиці знайдено у фікстурі або в коді модуля сьогодні.
2. Жодного числа-порога й жодної норми, якої не дав користувач.
3. Для кожного питання ясно, що побачить лікар, коли даних немає.
4. Сторінка — одна: подробиці «як збудовано» йдуть у розділ лінзи документа фази.
