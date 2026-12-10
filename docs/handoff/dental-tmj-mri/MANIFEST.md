# Пакет перенесення модуля МРТ СНЩС — маніфест

Ця тека — пакет перенесення розробницького чату модуля `packages/dental-tmj-mri`, розгорнутий із zip у текстові файли. Zip із чату більше не потрібен: кожен його файл або лежить тут, або вже був у репозиторії. Де саме — каже таблиця «Файли пакета».

## Звідки

| | |
|---|---|
| Чат | «мрт», розробницький чат модуля: `https://claude.ai/chat/9c1349d1-f23a-4c85-8eec-2edfd6450003` |
| Пакет | `tmj-mri-paket-2026-12-04.zip`: 154 521 байт, sha256 `812682914db1c34413b102c79ba1b4d936eb9caebf4781b965800803db622b68`, 37 файлів. Зібрано 04.12.2026 за запитом на вісім блоків (дослівно — `skills/dental-os-handover/references/request-2026-12-04.md`) |
| `main` на момент збирання | останній коміт модуля — `5bf9c96` (25.11.2026): так записано в пакеті (`00-zmist.md`). Вершини `main` пакет не записав; за датами комітів це `5eccc41` (02.12.2026) |
| Піднято | 10.12.2026 за запитом `request-2026-12-10.md` (у цій теці). Вміст порівняно з `main` @ `31125f8`; уранці 10.12 звірено ще раз із `main` @ `bc268aa` |
| Звіт | `report-2026-12-10.md` у цій теці: що не піднято й не перевірено, коміти, готові рядки для спільних файлів |

## Спершу прочитайте: що змінилося після 04.12

Блоки збережено як є, тому частина їхніх слів застаріла. Правду кажуть файли пакета `packages/dental-tmj-mri`: `docs/plan.md`, `docs/gates/`, `docs/open-questions.uk.md`.

1. **Скіли.** `03-skily/` — одинадцять скілів у вигляді від 04.12. Це запис, а не живі скіли: 09.12 їх зведено в три, і ці три двічі читав агент без контексту чату (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/skill-check-2026-12-10.md`). Чинні скіли й відповідність — розділ «Скіли» нижче.
2. **Стартове повідомлення.** `08-startove-povidomlennia.md` велить прикласти zip. Чинний текст — у кінці цього файла.
3. **Два файли рішень.** Копії `decisions-2026-11-05b.md` і `decisions-2026-11-08d.md` у пакеті мали ті самі слова в іншій розкладці. 10.12 файли репозиторію відновлено за історією чату (коміт `71a6d3b`); правильні — вони.
4. **Документи Claude Docs.** `00-zmist.md`, п. 3 каже, що їх не відкривали. 10.12 обидва відкрито й експортовано — таблиця «Поза пакетом». Знахідка: документ відповідей містить «Уточнення 4–11» у повнішому викладі, ніж повідомлення в чаті, з яких зроблено модуль. Того ж дня цей виклад звірено з модулем пункт за пунктом: `packages/dental-tmj-mri/docs/answers-vs-module-2026-12-10.uk.md`; різниці — питання А-4…А-17 у `packages/dental-tmj-mri/docs/open-questions.uk.md`, розділ 2.
5. **Стан.** Хеші `main`, версії й стан нотаток у блоках — на 04.12. Код модуля з того часу не змінювався; додано лише документи, докази й скіли.

## Файли пакета

Стан:
- **піднято** — файл лежить у цій теці з тим самим sha256;
- **вже був** — у репозиторії вже лежав файл із тим самим вмістом (порівняно `git hash-object` із `git ls-tree -r`); копію не піднято;
- **відрізняється** — копія документа репозиторію, яка відрізняється від нього; копію не піднято, чинний — файл репозиторію (п. 3 вище).

| Файл пакета | sha256 | Стан | Де в репозиторії |
|---|---|---|---|
| `00-zmist.md` | `21923fbf415ad894a724ecd9866ca594b7bf0cafe280eefec98bf92bd673672e` | піднято | `docs/handoff/dental-tmj-mri/00-zmist.md` |
| `01-pasport.md` | `1042d81c0fb64e9273fb0f44fa0b7523a2e14d942fd40c5cce47b15ca984dd97` | піднято | `docs/handoff/dental-tmj-mri/01-pasport.md` |
| `02-instruktsii-proiektu.md` | `618b278c6301d4f48b4dac50edbf5afade4a3630977029d842a8f461017a1974` | піднято | `docs/handoff/dental-tmj-mri/02-instruktsii-proiektu.md` |
| `03-skily/README.md` | `f0f4b29c399ebdbd19b29c45ba3b094283914af398cbba5a94b98213bac4cbcb` | піднято | `docs/handoff/dental-tmj-mri/03-skily/README.md` |
| `03-skily/chat-extraction-package/SKILL.md` | `4d09b618726f6ce295807b90b5397e8c01e71eda383a7c421c0680698565ba70` | піднято | `docs/handoff/dental-tmj-mri/03-skily/chat-extraction-package/SKILL.md` |
| `03-skily/tmj-audit-followup/SKILL.md` | `0dd6254896e3a3eebdd600534729c17a1b0a0bddcdce8d4576a50495bc0588cd` | піднято | `docs/handoff/dental-tmj-mri/03-skily/tmj-audit-followup/SKILL.md` |
| `03-skily/tmj-clinician-decisions/SKILL.md` | `1f8cd87369186804d6def25b71e17d0170f61e3ba50a6f61bfea3f92e286daa6` | піднято | `docs/handoff/dental-tmj-mri/03-skily/tmj-clinician-decisions/SKILL.md` |
| `03-skily/tmj-cohort-import/SKILL.md` | `837a19952f208d8f37689487b81376eced289bd27aa36e0609fa873e47882108` | піднято | `docs/handoff/dental-tmj-mri/03-skily/tmj-cohort-import/SKILL.md` |
| `03-skily/tmj-independent-review/SKILL.md` | `e48f95068f1f1ae1ffd30875a63d32c87d90b8b4094c5f46661ce761cce7e49b` | піднято | `docs/handoff/dental-tmj-mri/03-skily/tmj-independent-review/SKILL.md` |
| `03-skily/tmj-literature-check/SKILL.md` | `8d3625833f932a90899c1927c130b2e0aaa197aeaa6e131e25b02e841b2b37e4` | піднято | `docs/handoff/dental-tmj-mri/03-skily/tmj-literature-check/SKILL.md` |
| `03-skily/tmj-mutation-safeguards/SKILL.md` | `93d8ac8dbed8bbc2fc933017c524e71ddd9d19df8a47ecb8308e3c6d1abff988` | піднято | `docs/handoff/dental-tmj-mri/03-skily/tmj-mutation-safeguards/SKILL.md` |
| `03-skily/tmj-project-note-update/SKILL.md` | `ac72c7ddc2ea1aacc460dc466c475d999f6410408aee137713a57ca1d94d161d` | піднято | `docs/handoff/dental-tmj-mri/03-skily/tmj-project-note-update/SKILL.md` |
| `03-skily/tmj-questions-to-clinician/SKILL.md` | `e20ebc61301c3a1dac18c201e8dfbce47b5b4058fb2055c8074c0d1d436f6469` | піднято | `docs/handoff/dental-tmj-mri/03-skily/tmj-questions-to-clinician/SKILL.md` |
| `03-skily/tmj-repo-session/SKILL.md` | `53b915fc2171b69874abacfe13d89cf562a2ed1132efd382aefe289df76998ad` | піднято | `docs/handoff/dental-tmj-mri/03-skily/tmj-repo-session/SKILL.md` |
| `03-skily/tmj-result-vs-request-check/SKILL.md` | `fbb53dbb75dd35d1e688fbe25ec2fe376598f49e60a326aaad03b935f907c9be` | піднято | `docs/handoff/dental-tmj-mri/03-skily/tmj-result-vs-request-check/SKILL.md` |
| `04-baza-znan.md` | `5dc9b751c1146cf3ee9ad04676887290139268e89d6553386bc887f43b0dda29` | піднято | `docs/handoff/dental-tmj-mri/04-baza-znan.md` |
| `05-gotovi-materialy.md` | `55276ae7b6d7075b2898e53759bd41a6febbc19d0139429cccace2ea415f47f8` | піднято | `docs/handoff/dental-tmj-mri/05-gotovi-materialy.md` |
| `06-uroky.md` | `506bebd9e4916f62fc8d68ba1807602f9a4cdcd38af0f45794421222605b5552` | піднято | `docs/handoff/dental-tmj-mri/06-uroky.md` |
| `07-vidkryti-pytannia.md` | `167e2533e3ee37132c5249b9970498eca456245c9d04f19683b22891d5b7b427` | піднято | `docs/handoff/dental-tmj-mri/07-vidkryti-pytannia.md` |
| `08-startove-povidomlennia.md` | `d8bd42bfc97aba38904ee5cab4bf1e5a3fbb2939d46fa2688a25467cecedb9c9` | піднято | `docs/handoff/dental-tmj-mri/08-startove-povidomlennia.md` |
| `dodatky/README.md` | `12714d3b8e12aa5d153999b4cb40fef755ff89982ebfd3be80e1db4695c0278c` | піднято | `docs/handoff/dental-tmj-mri/dodatky/README.md` |
| `dodatky/answers-2026-11-03.md` | `7b2895097614f0fe8c80602c1bd7d7ded6768364b1b2faea2badbc1a4969b36b` | вже був | `packages/dental-tmj-mri/docs/inputs/answers-2026-11-03.md` |
| `dodatky/claude-tmj-mri-2026-11-25.md` | `e682cde6d3ee6202302bf60f014b853fba4e311ba5e2155150efb2d937fc7c8c` | вже був | `packages/dental-tmj-mri/docs/evidence/project-note-2026-11-25.uk.md` |
| `dodatky/istoriia-rishen/README.md` | `7cdb80dfc6e0926376d9bc950c56c0ad8520c12c4e5491c6b3b58fc637f61c04` | піднято | `docs/handoff/dental-tmj-mri/dodatky/istoriia-rishen/README.md` |
| `dodatky/istoriia-rishen/decisions-2026-10-31.md` | `60d0164dae371cf30af5334a37578f54e60378ccc03c2c36107a841fc906996e` | вже був | `packages/dental-tmj-mri/docs/inputs/decisions-2026-10-31.md` |
| `dodatky/istoriia-rishen/decisions-2026-11-01.md` | `fac2dae504fa68567e72bebba5ce1af799eaf740625c4b6faa3669503a37dc83` | вже був | `packages/dental-tmj-mri/docs/inputs/decisions-2026-11-01.md` |
| `dodatky/istoriia-rishen/decisions-2026-11-05.md` | `57f28bec7d71d4889bfa6cc14488707b5a445c0ed271483a84fb0a4450dc19e6` | вже був | `packages/dental-tmj-mri/docs/inputs/decisions-2026-11-05.md` |
| `dodatky/istoriia-rishen/decisions-2026-11-05b.md` | `84c8eb0fa6e6b8b0bd8bad5234767e26eb2c88548c7f7a1c5ddc692a32ec3474` | відрізняється | `packages/dental-tmj-mri/docs/inputs/decisions-2026-11-05b.md` — чинний файл; копію з пакета не піднято |
| `dodatky/istoriia-rishen/decisions-2026-11-06.md` | `b026ef5e969360cdb451a4d8bbdb92489818e3304ac83def146cd341c726ba1c` | вже був | `packages/dental-tmj-mri/docs/inputs/decisions-2026-11-06.md` |
| `dodatky/istoriia-rishen/decisions-2026-11-08.md` | `82acabaa7474cb78b5e577ae8b3989c0eef5b227ad85ab3de2b43459baff30c6` | вже був | `packages/dental-tmj-mri/docs/inputs/decisions-2026-11-08.md` |
| `dodatky/istoriia-rishen/decisions-2026-11-08b.md` | `593d25ac5a0aa2048a3a39696f502eb2ed27ef6844e77bedb8b2183a45403046` | вже був | `packages/dental-tmj-mri/docs/inputs/decisions-2026-11-08b.md` |
| `dodatky/istoriia-rishen/decisions-2026-11-08c.md` | `743f05754135a4117a2689738befb3205f979fe75dcd939c5611a59ef867bb77` | вже був | `packages/dental-tmj-mri/docs/inputs/decisions-2026-11-08c.md` |
| `dodatky/istoriia-rishen/decisions-2026-11-08d.md` | `97aa7be2207f3acdfb32b67f5bdce13c8a4ea78cb3c298d6c3b55b7896608427` | відрізняється | `packages/dental-tmj-mri/docs/inputs/decisions-2026-11-08d.md` — чинний файл; копію з пакета не піднято |
| `dodatky/istoriia-rishen/decisions-2026-11-09.md` | `bb4fddb571e669828896d9bbc7ec97229112689a4139ef50c759b537d4d80e53` | вже був | `packages/dental-tmj-mri/docs/inputs/decisions-2026-11-09.md` |
| `dodatky/istoriia-rishen/decisions-2026-11-10.md` | `4e1c466fd20daaf92332493022bea2f81bf6b48ada16de47bc285665d9624770` | вже був | `packages/dental-tmj-mri/docs/inputs/decisions-2026-11-10.md` |
| `dodatky/istoriia-rishen/decisions-2026-11-12.md` | `03bda8d4a90ead1368ad173daff47dfcfe18ae46e8deaa114a41f36a863dc2d6` | вже був | `packages/dental-tmj-mri/docs/inputs/decisions-2026-11-12.md` |
| `dodatky/prompt-v1.md` | `5bd005f4e86d9465028a2d34c1ae3048cf45f2cbcfe656539d085b857b8a1a20` | вже був | `packages/dental-tmj-mri/docs/inputs/prompt-v1.md` |

Разом 37: піднято 22, вже було 13, відрізняються 2.

Перевірити таблиці цього файла проти коміту — з кореня клону:

```bash
git fetch origin main && python3 docs/handoff/dental-tmj-mri/verify_manifest.py . origin/main
```

## Поза пакетом: що ще піднято 10.12.2026

Це зробив той самий чат, а в `main` цього не було.

| Файл | sha256 | Що це |
|---|---|---|
| `docs/handoff/dental-tmj-mri/extra/notes_fix.py` | `fcf825242d632a6407d8d5f7d8e336547659418bc67ad99a24ffb4c807b1da10` | одноразовий скрипт чату: точкове виправлення трьох нотаток Проєкту після кроків аудиту 18.11. Уже застосований; повторно не запускати |
| `docs/handoff/dental-tmj-mri/extra/q13.py` | `f91ae45f9c776b076502bee984b6fd54418f90dc9a9672c00d9c93ab9d5dc775` | одноразовий скрипт чату: уставив у нотатку `claude/tmj-mri.md` 13 питань огляду 18.11 українською. Уже застосований; повторно не запускати |
| `docs/handoff/dental-tmj-mri/request-2026-12-10.md` | `62e91fc03db80f7d6dc84aa9c5423dff59b367156ce62c11654479b2aee97a0c` | запит користувача від 10.12.2026 дослівно, під рядком-заголовком: правила, за якими складено цю теку |
| `docs/handoff/dental-tmj-mri/verify_manifest.py` | `6386cd92c8363b0e534b820af6e7c353ced944b99f5feb60a7bafbaa32943696` | перевірка цього маніфесту проти коміту; написана 10.12.2026 для звірки після пушу |
| `docs/handoff/dental-tmj-mri/report-2026-12-10.md` | `332c66b5948c14d243995e9aae5a29b25d166677418f4b6401f60ce79d372fa3` | звіт про підняття в порядку, який задає запит, і готові рядки для спільних файлів — для зведеного кроку |
| `packages/dental-tmj-mri/docs/inputs/answers-claude-docs-rev56-2026-12-10.md` | `bd5897a45769b50254ebd7b8ea86619a107b64548cedb3a29a36083e128477e4` | Claude Docs «Відповіді на 7 питань — модуль МРТ СНЩС», ревізія 56, експорт у Markdown 10.12.2026, під заголовком-коментарем |
| `packages/dental-tmj-mri/docs/inputs/plan-claude-docs-rev12-2026-12-10.md` | `5d8bdc0619283d9b473bd17f286ebef8cc8b86718f79deee572399924e304d77` | Claude Docs «МРТ СНЩС — план розробки системи аналізу (DC/TMD)», ревізія 12, експорт 10.12.2026. План від 29.10, застарів 31.10; чинний — `docs/plan.md` пакета |
| `packages/dental-tmj-mri/docs/evidence/session-2026-12-09/mutation-run-2026-12-09.txt` | `5a0944cb241df1f3911df2b5f9e84a6e646d17810e3a66635f8ae32555789801` | вивід повного мутаційного набору 09.12.2026: зловлено 610 із 611, відкрита одна — P12 |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/README.md` | `aee009336722b38af4fbd7e51b3ebf4ee4302efe7b474c19e00f644f17c41801` | опис теки робочих файлів підняття |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/logs/checks-main-08a6ec4.txt` | `6128d37fad60f673f187ee1ce7ab1199709c2ecc47a77a2dc3f6801b679a4f98` | перший прогін: тести пакета й gate; кореневі тести зупинено (exit 143), бо дерево ще мінялося |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/logs/checks-main-31125f8.txt` | `411e105da505c3ea61ced487df7d58146a64ae79b18b755786353eab4bf20423` | прогін, на який спираються три нічні коміти: тести пакета, gate, кореневі тести |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/logs/env.txt` | `a801146e7802964b8050507096e85fa9856b0ecc990bf11502bf8a96455172eb` | збирання середовища свіжого клону |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/logs/root-tests-main-08a6ec4-tree-in-flux.txt` | `e9e68f95bc51dd7fd11d5eee3d03d95d1f72fdd3e5a44a899c49989907e77741` | кореневі тести, під час яких дерево мінялося; на це число ніщо не спирається |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/logs/root-tests-main-bc268aa.txt` | `651cecec686f10acfba7577781b6b7c78bd429a509324e90e466b5d4f6a41532` | кореневі тести вранці, перед комітом звіту |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/note/note-pairs-2.json` | `ebf1eb628a8ff31391843fac1559d14bb94b5246b3922089a716d0caa57eb46f` | пара заміни в нотатці: ніч, знахідка про запас коробки |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/note/note-pairs-3.json` | `36e4c8290755e4aa5c1d60612e1ded1c5699ec47c6f16a54d765a78b901935b6` | пари замін у нотатці: ранок |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/note/note-pairs.json` | `f6da709298c0f1585b7201c955f3f3cccbf42c9d7f39ee91019203f61d95aec5` | пари замін у нотатці: ніч, перший запис |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/tools/last_export.py` | `323418fc9c3c4c5a9eeef6cd8a832a63b9aa41abbd3740b454c0776ab181fbfa` | дістає експорт Claude Docs із запису сесії, не передруковуючи base64 |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/tools/make_inputs.py` | `097c281ff205966ba6327405626bcd2c068d3b5c664d90e8c972b4a53dbefd14` | записує експорти Claude Docs під заголовком у `docs/inputs/` пакета |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/tools/make_manifest.py` | `41d1a69dee904ef49925750901158b148224294860ae37e887e425d7e01e5fab` | програма, що склала цей маніфест |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/tools/manifest_template.md` | `45863e94cbeff7d162b8a6301f89dad513b025d3642820378bd14272ed3b3a41` | шаблон цього маніфесту |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/tools/note_pairs.py` | `2b67b143c52dd75c925a265e2fac8e1958da4dd701d430db79eb439a230f5287` | складає пари замін для нотатки `claude/tmj-mri.md` |
| `docs/handoff/dental-tmj-mri/lift-2026-12-10/tools/outside.tsv` | `808933509a2a118647c8c4152642560c253566024de573ac122f317668f2ba24` | перелік архівів поза git із шляхами в кеші сесії — вхід програми |

Тека `lift-2026-12-10/` — робочі файли самого підняття: програми, що склали цей маніфест і записали експорти, пари замін для нотатки Проєкту, журнали прогонів. Це запис, а не інструменти для повторного запуску; опис — у її `README.md`.

Незапушених комітів, гілок і stash у клоні сесії не було.

## Скіли

У цій теці скілів немає, крім запису `03-skily/`. Чинні на 10.12.2026:

| Скіл | Де | Для чого |
|---|---|---|
| `tmj-module` | `.claude/skills/tmj-module/` | робота з модулем: стан, перевірки, рішення лікаря, питання, кроки аудиту, нотатка. До 10.12 — `skills/dental-os-tmj-mri/` |
| `dental-os-independent-review` | `skills/dental-os-independent-review/` | незалежний огляд окремими агентами. Спільний для всіх модулів |
| `dental-os-handover` | `skills/dental-os-handover/` | опис чату й кешу, збереження в репозиторій, скіли. Спільний для всіх модулів |

Два спільні скіли лишилися в `skills/`: їх доповнили чати сегментації, ТРГ, фото й КПКТ, а шляхи всередині них називають чужі скіли й кореневі тести. У них скіл модуля ще названо старою назвою `dental-os-tmj-mri` (сім згадок): ці файли правлять інші чати, тому заміну лишено зведеному кроку. Таку саму згадку в `skills/dental-os-audit-fix/` чат сегментації виправив сам (`b3dd1bc`).

Куди ввійшов кожен скіл пакета:

| Скіл пакета (04.12) | Чинне місце |
|---|---|
| `tmj-repo-session` | `.claude/skills/tmj-module/SKILL.md` |
| `tmj-mutation-safeguards` | `.claude/skills/tmj-module/SKILL.md`; `scripts/checks.sh`, `scripts/weak_catches.py` |
| `tmj-project-note-update` | `.claude/skills/tmj-module/SKILL.md`; `scripts/note_edit.py` |
| `tmj-clinician-decisions` | `.claude/skills/tmj-module/references/workflows.md`, розд. 1 |
| `tmj-questions-to-clinician` | той самий файл, розд. 2 |
| `tmj-audit-followup` | той самий файл, розд. 3 |
| `tmj-literature-check` | той самий файл, розд. 4 |
| `tmj-result-vs-request-check` | той самий файл, розд. 5 |
| `tmj-cohort-import` | той самий файл, розд. 6 |
| `tmj-independent-review` | `skills/dental-os-independent-review/` |
| `chat-extraction-package` | `skills/dental-os-handover/` |

## Що лишилося поза git

Архіви в git не входять (`docs/architecture.md`, Data and weights). Жоден із них не потрібен для роботи.

| Файл | Байт | sha256 | Де лежить | Чому поза git |
|---|---|---|---|---|
| `tmj-mri-paket-2026-12-04.zip` | 154 521 | `812682914db1c34413b102c79ba1b4d936eb9caebf4781b965800803db622b68` | у користувача (надіслано 04.12) і в кеші сесії чату | сам пакет; розгорнутий у цій теці |
| `dental-tmj-mri-stage0.zip` | 762 243 | `e364cdab9a983e879b9d285099af3847ffdb62e5e3755d96b21b4289d9856bc7` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `dental-tmj-mri-stage1.zip` | 1 093 689 | `0a3fba45141f0334ba1fb5a9ad2b7760f388f4cd730e7aa50bf0d4aaa25ec85e` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `tmj-patches-2026-11-08-2319.zip` | 219 800 | `d69daced767306cc288a03d822ef4726ac689ba0ed2dfd25e649b3ed15e87315` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `tmj-patches-2026-11-08-evening.zip` | 142 852 | `45bda5408a6efb9e4f292f88a50336b1549d72812b8a42dc890b476f2fd2fd63` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `tmj-patches-2026-11-08-night.zip` | 182 997 | `d1424a2e6511ba099b47206c89a421fabc4042491b7e48a9175d4e189f07ccf3` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `tmj-patches-2026-11-08.zip` | 107 027 | `9f38d90c148f58caea6a86f79817fb57030dd8d3884ca78c9f1608c052713e26` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `tmj-patches-2026-11-09.zip` | 265 300 | `9a68e85dd96ca461375c207629e19893a64bc547f2d248d2c7ad8ee6561bb93a` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `tmj-patches-2026-11-10.zip` | 301 983 | `fa8d413d8b61aee5c7ca8cdb734d32e1ed11d3e37047a68717357842428c387c` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `tmj-patches-2026-11-11.zip` | 385 065 | `210bab2cb6003d9ffa9fbf3a3199b8a0660c2c8f71f24e2c328f6d19063505da` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `tmj-patches-2026-11-12.zip` | 454 635 | `2a1e8fd2b9bec4233081b1f1202dac2de310051985cb18118bb9b5a6f3a3813d` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `tmj-patches-2026-11-12b.zip` | 572 923 | `f40e0be18897637ddaf46d8d543d35b900104f5947acbea163d4ab9fa10e1dba` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `tmj-patches-2026-11-13.zip` | 1 092 847 | `54aa959f3530255925023bbdf684ab77f1eeac58254e3c94834d3109fdf6cbaf` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `tmj-patches-2026-11-13b.zip` | 1 113 779 | `cc35d68d79bca419b5a497981bf937e17d197cfcaba6f154fd161fd18b48da74` | у користувача (надіслано в чаті в жовтні–листопаді) і в кеші сесії чату | знімок коду або патчі; вміст у `main` (`packages/dental-tmj-mri/docs/evidence/session-2026-12-09/patch-archive-vs-main.txt`); не використовувати |
| `audit-evidence-dental-tmj-mri-2026-11-18.zip` | 36 730 | `f0c76ed41498c89a6a4c3effab4d42701fb5c5a5b044cbf2545fbc58beb48313` | у користувача (вкладення чату) | 22 із 24 файлів — у `packages/dental-tmj-mri/docs/evidence/audit-2026-11-18/`; два скрипти лише в архіві (чому — `docs/evidence/README.md` пакета) |
| `dental-os-tmj-mri.skill` | 45 054 | `ab42f3a00144c4f1154164da4a9a9c801346f6a9810ae133acab26de5b75d916` | у користувача (надіслано 10.12) і в кеші сесії чату | файл для ручного підключення скіла; зібраний до перенесення, під старою назвою скіла `tmj-module` |
| `dental-os-independent-review.skill` | 33 244 | `f5d2ef9b90db3aa26e1bed3bdca4f8df4e182403429b8dc8896401fec9c83086` | у користувача (надіслано 10.12) і в кеші сесії чату | файл для ручного підключення скіла; вихідник — `skills/dental-os-independent-review/` на `71a6d3b` |
| `dental-os-handover.skill` | 38 867 | `a0c77e304ff292e2fa51ff4a2f7ff4e43a695f2a843aab2cf2790ff265dbf50d` | у користувача (надіслано 10.12) і в кеші сесії чату | файл для ручного підключення скіла; вихідник — `skills/dental-os-handover/` на `71a6d3b` |

Усі файли кешу сесії станом на 09.12.2026 з sha256 — `packages/dental-tmj-mri/docs/evidence/session-2026-12-09/cache-files.sha256.txt`. Вкладення користувача (промпти, старі версії нотаток) — його власні файли; дослівні копії тих, на які спираються вимоги, лежать у `packages/dental-tmj-mri/docs/inputs/`.

## Чинне стартове повідомлення (10.12.2026)

Вставте першим повідомленням у новий чат того самого Project. Рядок «Сьогодні» заповніть або видаліть.

```
Продовжуємо модуль МРТ СНЩС (dental-tmj-mri) — пакет packages/dental-tmj-mri у монорепо soloveeej/dental_os.

1. Підключи репозиторій soloveeej/dental_os з правом запису. Якщо пушити не можеш — зупинись і скажи, патчів не роби.
2. Прочитай CLAUDE.md і docs/architecture.md, потім скіл .claude/skills/tmj-module/SKILL.md і працюй за ним: він називає файли стану, команди й порядок роботи.
3. Пакет перенесення чату розробки — docs/handoff/dental-tmj-mri/ (спершу MANIFEST.md). Zip із чату не потрібен.
4. Покажи команди й числа: тести пакета, стан мутаційного набору.
5. Нічого з того, що чекає мого рішення (packages/dental-tmj-mri/docs/open-questions.uk.md), не починай і не обирай за мене.
6. Після роботи онови нотатку claude/tmj-mri.md і gate-записи, запуш у main.

Сьогодні: <мої рішення номером і літерою, напр. «Л-1 а, Л-2 а, Л-3 а, Л-4 а» — або що зробити>.
```
