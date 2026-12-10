# Перевірка скілів агентом без контексту — промпт і порядок

Знімок на 10.12.2026, `main` @ `a67450f`; правду кажуть файли. Промпт — той, яким перевіряли три скіли `dental-os-*` 09–10.12.2026; замінено лише шляхи й перші повідомлення.

## 1. Порядок

1. Скопіюй теки скілів у `<робоча тека>/agent-check-<N>/skills/`: агент читає нерухому копію й нічого більше.
   ```bash
   python3 -c "import shutil, sys; shutil.copytree('skills', sys.argv[1], ignore=shutil.ignore_patterns('__pycache__'))" <робоча тека>/agent-check-<N>/skills
   ```
2. Запусти агента інструментом сесії для агентів (`Agent`): `subagent_type: general-purpose` (не `fork`: форк бачить розмову), у фоні, `prompt` — текст із розд. 2. Поки він читає, копію не чіпай; вихідники в `skills/` можна правити далі.
3. Перші повідомлення для питань A, B, C бери з описів скілів — тими словами, якими користувач їх викликає; по одному на скіл.
4. Звіт агента:
   - кожне **major** і **blocker** — виправ або запиши, чому лишається;
   - **minor** — виправ дешеві, решту перелічи у звіті користувачу;
   - зауваження про те, чого в копії вже немає (ти правив вихідники після копіювання), перевір за вихідником, а не відкидай.
5. Повтори з **новим** агентом на новій копії (`agent-check-<N+1>`): той самий агент пам'ятає першу версію.
6. Скільки знайдено й виправлено в кожному колі — у запис доказів передачі (`packages/<пакет>/docs/evidence/session-<дата>/`).

## 2. Промпт

```text
You are starting work in a brand-new chat and you have NO other context: you know nothing about the project, its repository or any earlier conversation.

The user has given you <number> skills. Each is a folder with `SKILL.md`, `references/` and `scripts/`:

  <scratch folder>/agent-check-<N>/skills/

Rules for this task:
- Read ONLY the files under that folder. Do not read, list or search anything else on this machine. Do not run the scripts or any other command; reading files is the only thing you do.
- The skills are written in Ukrainian with commands in English. Answer in English.
- Do not praise and do not summarise the skills. Return findings only.

Questions.

A. The user's first message in the new chat is: «<the words that call the first skill>».
  A1. Name the first five actions you would take, in order, with the exact commands or tool calls the skills give you. For each action quote the file and line it comes from.
  A2. Where does the state of the work lie (what is done, what is open, what waits for the user)? List every place the skills name, and say which you would read first and why.
  A3. What do you lack? Anything you would need in order to continue the work that the skills do not tell you: unclear steps, undefined terms, commands whose preconditions are not stated, contradictions between files, references to files, sections or scripts that the skill folders do not contain or that you cannot resolve, places where you would have to guess. Be specific: file and line, and what exactly is missing.

B. Answer A1–A3 again for this first message: «<the words that call the second skill>».

C. Answer A1–A3 again for this first message: «<the words that call the third skill>».

D. Check each of the `SKILL.md` files against these requirements and report every violation with file and line:
  1. at most 200 lines;
  2. says when to use the skill and when not;
  3. first actions in a new chat;
  4. a work cycle, step by step, with exact commands;
  5. rules and prohibitions;
  6. pitfalls written as symptom → cause → what to do;
  7. where the state lies;
  8. how to finish the work;
  9. `SKILL.md` holds NO state of the work: no test counts, no commit hashes, no version numbers of the moment — only a path to a state file or a command that prints the state;
  10. each file under `references/` carries a stamp of the form «знімок на <date>, main @ <commit>; правду кажуть файли» (verbatim copies of the user's requests are exempt);
  11. the description in the front matter is one sentence in Ukrainian that says when to use the skill;
  12. it does not rewrite rules that it says live in `CLAUDE.md`, `docs/architecture.md` or the project notes — it points to them.

E. Read every script under `scripts/` (do not run them). Report anything that would fail or mislead: a path that cannot exist, an option a command does not have as used, an exit code that hides a failure, a script that changes something although its header says it changes nothing.

Format: a numbered list per question. Mark each item of A3, B, C, D and E as **blocker** (I could not continue or would do the wrong thing), **major** (I would have to guess), or **minor** (unclear but harmless). If something is fine, do not list it. Keep the whole report under 250 lines: give every blocker and major in full, and the minors as one line each. End with one line: how many blockers, majors and minors you found.
```

Вимоги розділу D — це вимоги завдання користувача до скілів (`request-2026-12-09.md`, крок 3). Якщо нове завдання ставить інші — заміни їх.

## 3. Чого чекати

- Агент не запускає скрипти: помилку, яку видно лише в роботі, він не знайде. Тому кожен скрипт і кожну команду запускаєш сам (крок 4 завдання).
- Агент сумлінно знаходить «не сказано, яким інструментом»: називай у `SKILL.md` інструмент сесії поруч із дією (`Projects` → `project_read`, `Agent`, `SendUserFile`, `read_conversation`).
- Перше коло 09–10.12.2026 тривало 27 хвилин і дало 0 blocker, 23 major, 54 minor на три скіли. Найвагоміші: скрипт перевірок повертав 0 при червоних тестах; пуш стояв перед повторною перевіркою після ребейзу; дайджест історії мовчки викидав рядки латиницею й у ходах користувача.
- Друге коло (20 хвилин, нова копія й новий агент): 0 blocker, 12 major, 51 minor — уже не про помилки в скриптах, а про випадки, яких скіл не покривав: сесія без інструмента `Projects` чи без агентів, новий чат без історії, інший пакет, клон на іншому диску. Число зауважень не падає до нуля: перевіряльника просять шукати прогалини, і він їх знаходить. Зупиняйся, коли в колі немає blocker, а major — про рідкісні випадки.
- Чат платформи «Цифровий пацієнт», 10.12.2026, три скіли: перше коло — 32 хвилини, 0 blocker, 17 major, 62 minor. Чотири major — у скриптах, знайдені читанням: файл результатів продовжувався лише за назвами записів, тож після виправлення коду старі рядки видавались за нові; звірку копії з комітом не було записано у файл; два виклики зі спільною текою нищили копії один одному; журнал не називав пропущених тестів. Сесія не мала журналу агентів, а інструмент агента відмовив йому в записі файла: звіт прийшов лише останнім повідомленням — його записано у файл уручну, дослівно.
- Звіт агента живе лише в журналі сесії: збережи його (`scripts/agent_reports.py`) і поклади в докази.
