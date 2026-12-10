# Пакет перенесення чату розробки КПКТ — маніфест

Тут лежить те, що чат розробки модуля `packages/dental-ct` (чат «кт») зробив і чого не було в `main`: пакет перенесення від 04.12.2026, розгорнутий із zip у текстові файли; файли архіву порятунку від 10.12.2026, яких репозиторій не мав; два документи Claude Docs; звіт від 10.12.2026. Кожен файл обох zip має рядок в одній із двох таблиць: куди його піднято, де він уже лежав або чому його не піднято.

## Звідки

| | |
|---|---|
| Чат | «кт», чат розробки модуля КПКТ; сесія `https://claude.ai/code/session_01FE4eWYQ43Tc4E1EbsbrmYY` |
| Пакет | `dental-ct-audit-17-11-package.zip`: 537 537 байтів, sha256 `e825e86c4ea83bfddbe98fde7966a311706b8c1693306da166aa0a583439a1b5`, 251 файл. Зібрано 04.12.2026 за запитом на вісім блоків (дослівно — `packages/dental-ct/docs/history/user-answers/request-2026-12-04.md`). `main` тоді — `5eccc41`, останній коміт модуля — `c2643df` |
| Архів порятунку | `kt-chat-rescue-2026-12-10-v2.zip`: 12 541 898 байтів, sha256 `d737b2637c12c5db7742ff32d1131506b834cbe844c7dfaecb9c3ca0ce686675`, 1813 файлів. Зібрано 10.12.2026 за запитом від 09.12 (`packages/dental-ct/docs/history/user-answers/request-2026-12-09.md`); `main` тоді — `bc268aa` |
| Піднято | 10.12.2026 за запитом, текст якого лежить у `docs/handoff/dental-tmj-mri/request-2026-12-10.md` (той самий запит отримав кожен чат). Вміст порівняно з `main` @ `5c0210b` |

## Спершу прочитайте

Блоки пакета збережено як є, тому частина їхніх слів застаріла. Стан модуля каже розділ «Стан» у `packages/dental-ct/README.md`, хронологію чату — `packages/dental-ct/docs/history/README.md`.

1. **Блоки лежать у двох місцях.** Блоки 02, 05, 07, 08, скрипти й завдання пакета з 09.12 лежать у `packages/dental-ct/docs/history/handover-2026-12-04/`. Тут — блоки 00, 01, 04, 06, вісім скілів і решта матеріалів. Де який файл — таблиця «Файли пакета».
2. **Правило даних клініки — не в цій теці.** Чинне правило: кореневий `CLAUDE.md`, пп. 4 і 7, і `packages/dental-ct/docs/data-protocol.md` — том клініки лишається в клініці, под отримує лише відкриті набори. У 29 файлах цієї теки є 256 формулювань, яких тест текстів пакета (`packages/dental-ct/tests/test_data_transfer_texts.py`) не пропустив би всередині `packages/dental-ct`. Це описи знахідок аудиту й того, що прибрано, цитати плану від 28.10, відповіді й завдання дослівно, а також тестові дані самого правила — списки мутантів і журнал порушень. Жоден із цих файлів не є інструкцією. Тест читає лише теку пакета, і його не змінено; саме через нього блоків 00, 01, 04, 06 і ще десяти файлів до 10.12 не було в репозиторії. Справді застарів щодо даних один документ — план від 28.10 (`claude-docs/plan-claude-docs-rev67-2026-12-10.md`): його розділ «Протокол даних клініки» замінили рішення Q5 а й OQ10 а, попередження стоїть у першому рядку файла. Перелік файлів — розділ «Формулювання про дані».
3. **Помилка пакета.** Блоки 00 і 01 кажуть, що чат почався 17.11 і що раніша історія недоступна. Насправді чат почався 30.10, і історія читається цілком: 09–10.12 її зведено в `packages/dental-ct/docs/history/chat-table.md`.
4. **Скіли.** `03-skily/` — вісім скілів у вигляді від 04.12: це запис, а не живі скіли. 09–10.12 їх зведено у два скіли модуля й у доповнення до двох спільних; ті тричі читав агент без контексту чату (`packages/dental-ct/docs/history/session-2026-12-09/skill-check-2026-12-10.md`). Чинні скіли модуля — `.claude/skills/ct-module` і `.claude/skills/ct-stage-gate` (перенесено 10.12 зі `skills/dental-os-ct-module` і `skills/dental-os-stage-gate`); спільні — `skills/dental-os-independent-review` і `skills/dental-os-handover`. Скрипти в `03-skily/*/scripts/` — попередники скриптів цих скілів: їх не запускають.
5. **Стартове повідомлення.** `08-startove-povidomlennia.md` велить прикласти zip і називає вісім старих скілів. Чинний текст — у кінці цього файла.
6. **Стан.** Хеші, числа тестів і стан нотаток у блоках — на 04.12. Код модуля з того часу не змінювався: додано документи, докази, скрипти збірки таблиць фаз 1–4 і скіли.

## Файли пакета

Стан:
- **піднято** — файл лежить у цій теці; sha256 той самий, якщо рядок не каже іншого;
- **вже був** — у `main` уже лежав файл із тим самим вмістом (порівняно `git hash-object` із `git ls-tree -r origin/main`); копію не піднято;
- **вже був, інший кінець файла** — те саме, але файл репозиторію закінчується одним переводом рядка: його додав гук `end-of-file-fixer`, коли файл клали 09.12;
- **повідомлення коміту** — текст дорівнює повідомленню названого коміту `main`; файлом його не піднято;
- **копія документа репозиторію, не піднято** — правило 7 запиту: документи живуть у пакеті репозиторію.

| Файл пакета | sha256 у пакеті | Стан | Де в репозиторії |
|---|---|---|---|
| `00-zmist.md` | `3ab511e6e0eec58617ae5bb04ffecc4a233883c0f34c06e0e94c11fe06df45bd` | піднято | `docs/handoff/dental-ct/00-zmist.md` |
| `01-pasport.md` | `e2eaa08005be27c11ed3a62afa0615432e883b7efe761ede0615cde7a8ad1beb` | піднято | `docs/handoff/dental-ct/01-pasport.md` |
| `02-instruktsii-proiektu.md` | `dc8a35e305f1fb28365883c3115c9a8499392fcd9f5df252fdb170dcd2101809` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/02-instruktsii-proiektu.md` |
| `03-skily/audit-stage-gate/SKILL.md` | `d5544e1d652b01de945963a8f11700129712d92a6718b6b904a171d14255618a` | піднято | `docs/handoff/dental-ct/03-skily/audit-stage-gate/SKILL.md` |
| `03-skily/audit-stage-gate/templates/final-report-template.md` | `087d6c40790dc10830d2a5bf9c2d3e3c1bb9d4bccf8887908ef652f0594e5073` | піднято | `docs/handoff/dental-ct/03-skily/audit-stage-gate/templates/final-report-template.md` |
| `03-skily/audit-stage-gate/templates/gate-record-template.md` | `bdbbf8e1836c001a3a47b737f0c5c3a4542e4418720e27553398a586445c2dae` | піднято | `docs/handoff/dental-ct/03-skily/audit-stage-gate/templates/gate-record-template.md` |
| `03-skily/audit-stage-gate/templates/stage-plan-template.md` | `6f3a22a78ddb892405ef08a690f8a338d654448588a0f819b2fa1da554f68e71` | піднято | `docs/handoff/dental-ct/03-skily/audit-stage-gate/templates/stage-plan-template.md` |
| `03-skily/author-mutants/SKILL.md` | `9799ed4f6cfac8f3c4884c26b2b8c9111b014b6216ad25cf5c6944ea8d453486` | піднято | `docs/handoff/dental-ct/03-skily/author-mutants/SKILL.md` |
| `03-skily/author-mutants/examples/stage6-round4-run.py` | `145deab83751fc1a9877f277f6ed166dc468716a08272da1474c76633a309976` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/author_mutants_runner_example.py` |
| `03-skily/author-mutants/scripts/mutants_runner.py` | `eabaa76bd532cc243416f8d374ebeba51b2430abed782bce9e05cfd21b969797` | піднято | `docs/handoff/dental-ct/03-skily/author-mutants/scripts/mutants_runner.py` |
| `03-skily/chat-handoff-package/SKILL.md` | `e224745e2711623997b010931157516a460722483f24338dd2510f05330522a5` | піднято | `docs/handoff/dental-ct/03-skily/chat-handoff-package/SKILL.md` |
| `03-skily/chat-handoff-package/templates/request.md` | `44f60dedc53ee67bcad63f3e26bb0ba385d6e32bc06f4c5cc8a17e828904dc09` | вже був, інший кінець файла | `packages/dental-ct/docs/history/user-answers/request-2026-12-04.md`; sha256 у репозиторії `5b335424da05e9af9920ca9813ed5c32dbb99b54bb4e298e050e6361770c149f` |
| `03-skily/independent-review/SKILL.md` | `0ca4d888665b343958757d420de87b33e3dcb41b43d443122433e65e06f279a4` | піднято | `docs/handoff/dental-ct/03-skily/independent-review/SKILL.md` |
| `03-skily/independent-review/examples/delta-check-prompt-stage6-2026-11-26.md` | `3a73dda76f298b5c69e0c6562dd50fbc3b8f68b9b422385380d2ed476aa1fc0e` | вже був, інший кінець файла | `packages/dental-ct/docs/history/handover-2026-12-04/prompts/delta-check-prompt-stage6-2026-11-26.md`; sha256 у репозиторії `40ea2e46ef00830a066be3bced1fc80f76097f7b21a048d5139ffe03e649ec84` |
| `03-skily/independent-review/examples/recheck-1-prompt-stage6-FRAGMENT.md` | `e86e06bbfad76265e32c909e2b82dfdfe53082e2b1adaa5152597f40d12aceb6` | вже був, інший кінець файла | `packages/dental-ct/docs/history/handover-2026-12-04/prompts/recheck-1-prompt-stage6-FRAGMENT.md`; sha256 у репозиторії `3ffed25f6782d7a9e6d7d0bd12165726d1918c9d85e87f95b1555a3210644b27` |
| `03-skily/independent-review/templates/delta-check-prompt.md` | `21ef25e728d5ec3c501da25a003a58d3904315b103d7a43f65471dfebed3f470` | піднято | `docs/handoff/dental-ct/03-skily/independent-review/templates/delta-check-prompt.md` |
| `03-skily/independent-review/templates/recheck-prompt.md` | `27df42b3869484910157a50f231d592b7cd90e9cc9d5d29dac8d057bd9a62327` | піднято | `docs/handoff/dental-ct/03-skily/independent-review/templates/recheck-prompt.md` |
| `03-skily/independent-review/templates/review-prompt.md` | `7ba0d1eb289aa0059f6b45a7dbc3c048c86f6679ab04d4459573aa98a6094bb3` | піднято | `docs/handoff/dental-ct/03-skily/independent-review/templates/review-prompt.md` |
| `03-skily/land-stage-branches/SKILL.md` | `debfd97fa9224d738aa1322db8dabe583cf1b3b5addc000555d5ecfa301f8752` | піднято | `docs/handoff/dental-ct/03-skily/land-stage-branches/SKILL.md` |
| `03-skily/land-stage-branches/examples/cascade_s5_s6.sh` | `f5ef9e3716405bf600d6f2fd0ad42de6f193fbdf0f1c71b2b0b34115f0437772` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/cascade_s5_s6.sh` |
| `03-skily/land-stage-branches/examples/dental-case-orchestrator-breakages.py` | `ee87350f979ccb2c015187606738203d9eaf371d3cdcee65bd869307edc6eb36` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-26-landing-stages2-6/dental-case-orchestrator-breakages.py` |
| `03-skily/land-stage-branches/examples/land_final6.sh` | `005478955db05e374fa76992280162e0b329344165c47cbfa5bf7df9b6a62726` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/land_final6.sh` |
| `03-skily/land-stage-branches/examples/land_rebuild6.sh` | `4aea99fe804c9bc363e13f0966dc77cfe4fe150c8eea872ed039ad326e05e416` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/land_rebuild6.sh` |
| `03-skily/land-stage-branches/templates/commit-messages.md` | `0c6740b6ca49ef77670cfd050cdbe47d8acc64fdec86ae7421531f1e3567da4d` | піднято | `docs/handoff/dental-ct/03-skily/land-stage-branches/templates/commit-messages.md` |
| `03-skily/per-file-test-runs/SKILL.md` | `4dd34348aceabddca5f8a43d8edd59dd5b77a0ad73e037c855f5025104ef5c2c` | піднято | `docs/handoff/dental-ct/03-skily/per-file-test-runs/SKILL.md` |
| `03-skily/per-file-test-runs/scripts/files.sh` | `a3be18b367ea73b86b7f3ef31e4b1092106c9927d6a0e730dcd75e90e35ea3df` | піднято | `docs/handoff/dental-ct/03-skily/per-file-test-runs/scripts/files.sh` |
| `03-skily/per-file-test-runs/scripts/root_tests.sh` | `8fe146bf1b2c9636e333be7101cc67d2fdbe67688a5bb6aa4cc40a8db549d8a0` | піднято | `docs/handoff/dental-ct/03-skily/per-file-test-runs/scripts/root_tests.sh` |
| `03-skily/per-file-test-runs/scripts/sum_log.py` | `75135936270af8b14eaf4e283addc0985cc1e060fe00aa6dd11c293290c253ac` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/sum_log.py` |
| `03-skily/per-file-test-runs/scripts/torch_pytest.sh` | `9aacdf6b0b0f4f04a3c3c13080181c6cded63336f1778256fcd8a0f370ac7ad6` | піднято | `docs/handoff/dental-ct/03-skily/per-file-test-runs/scripts/torch_pytest.sh`; той самий вміст колись лежав у `skills/dental-os-stage-gate/scripts/torch_pytest.sh` (історія git) |
| `03-skily/phantom-outputs-compare/SKILL.md` | `6327874ceecdcfedbc4c704aa191f7f4000872aa3ca4d001ac7027c0c13f85c2` | піднято | `docs/handoff/dental-ct/03-skily/phantom-outputs-compare/SKILL.md` |
| `03-skily/phantom-outputs-compare/scripts/ct_fixtures.py` | `3ccdd6b0801dba26e31d6c1a4f693c9a491f536827b9ee2f42288291cb4bbe7b` | піднято | `docs/handoff/dental-ct/03-skily/phantom-outputs-compare/scripts/ct_fixtures.py` |
| `03-skily/phantom-outputs-compare/scripts/gen.sh` | `da310b13c4177443f4e9aede0f732434758bad992ed9cbe899a7f8fcaa438e58` | піднято | `docs/handoff/dental-ct/03-skily/phantom-outputs-compare/scripts/gen.sh` |
| `03-skily/phantom-outputs-compare/scripts/outputs-compare.py` | `38be46faa906635526b0b05b67d6b68f58ba0a4e988fbdc34cd2d16b8fe023fc` | вже був | `packages/dental-ct/docs/history/chat-scripts/casefix__compare.py` |
| `03-skily/phantom-outputs-compare/scripts/outputs-diff-by-key.py` | `8b95258cb912e934833f4ba6b451faab6be308d2a87c2997deb22b9640e75ba2` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/outputs-diff-by-key.py` |
| `03-skily/phantom-outputs-compare/scripts/what_changed.py` | `7fb1ccafb90acfcd1a78c9bf20b43cebbd78c19a8e7fe81805322aedcdc1aac2` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/what_changed.py` |
| `03-skily/project-notes-sync/SKILL.md` | `407365bada1b9a3e46ece6d4f6295a145cbda7d48a5f0b3b41d442e6ace35961` | піднято | `docs/handoff/dental-ct/03-skily/project-notes-sync/SKILL.md` |
| `03-skily/project-notes-sync/templates/module-note-template.md` | `474e40426a594c3bb1b37645d7d75cded9c81bf4121331aeccd5ccbf0b1d1291` | піднято | `docs/handoff/dental-ct/03-skily/project-notes-sync/templates/module-note-template.md` |
| `04-baza-znan.md` | `e9bdae27109d29350b522bd6d20ad9ea5225131c186a02fc41c86e84387fe35e` | піднято | `docs/handoff/dental-ct/04-baza-znan.md` |
| `05-gotovi-materialy.md` | `474b6855142b1759023511766cb640c01c7dd2855f120d1a0697ea42939a7e45` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/05-gotovi-materialy.md` |
| `05-materialy/commit-messages/460fc74-ct.txt` | `c672cf3477de7c75013617b48e08789c5912ad4ceb4adf9fcd3e2084ba348c78` | повідомлення коміту | `git log -1 --format=%B 460fc74` |
| `05-materialy/commit-messages/4d76870-case.txt` | `e632dfdda9bb41dc57f7c41476c14421a5830ba77287a97c161f12372f6ebeec` | повідомлення коміту | `git log -1 --format=%B 4d76870` |
| `05-materialy/commit-messages/8cd8ea9-root.txt` | `efcdf24703a23e46f045356fdbd2229cce3198be91c3cd100e264d553704ae32` | повідомлення коміту | `git log -1 --format=%B 8cd8ea9` |
| `05-materialy/commit-messages/c2643df-ct.txt` | `4bb2f137e8498563390f279618e33bde63d1f77cfd2b457fdd1363c4a772854e` | повідомлення коміту | `git log -1 --format=%B c2643df` |
| `05-materialy/commit-messages/wip-13bb9a4-ct.txt` | `7c0c1a035a89bdaae49b0e996c80dcdedc8a99f8e5a64e4942ece7a36be45beb` | піднято | `docs/handoff/dental-ct/05-materialy/commit-messages/wip-13bb9a4-ct.txt`; кінець файла вирівняно, як це робить гук; sha256 у репозиторії `a9f949dd2d13853f7d31f92d0654513cd0563f6525ab3540f487ea3d4bf041b6` |
| `05-materialy/commit-messages/wip-77afb6c-ct.txt` | `4fcb86c26aaf6c9ba9c5d3a064f7d91d4b181506dce305a696679b61cdf2aa4f` | піднято | `docs/handoff/dental-ct/05-materialy/commit-messages/wip-77afb6c-ct.txt`; кінець файла вирівняно, як це робить гук; sha256 у репозиторії `129a7f8b533c688599b76af28a93a628b1eaf16dd8189bfd4b9ed0cfc71a07ec` |
| `05-materialy/evidence/2026-11-18-stage1/README.md` | `79e3b21cd92e1110ac2cf20b4716f3e4563aba050083baf067629fc6ca3a64e1` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/README.md` |
| `05-materialy/evidence/2026-11-18-stage1/author-mutants-round2.log` | `a6c92da7e49e3d81cdcf5558a0a0cacd83aebd18d820cfcd3cdc213ee1e535d9` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/author-mutants-round2.log` |
| `05-materialy/evidence/2026-11-18-stage1/author-mutants-round2.py` | `88fc91e0ae44cab95f93403981b7a6437154e38de566f573b8ce7f7c655eb7c8` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/author-mutants-round2.py` |
| `05-materialy/evidence/2026-11-18-stage1/author-mutants.py` | `eb3cbb9230a6916846ca5aacb51561aec6274adfcc9242dfbb198ff0558e1f4b` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/author-mutants.py` |
| `05-materialy/evidence/2026-11-18-stage1/full-suite.log` | `e3055813dea39029b8f8cb0d520f2380175feb91145d9cb766a7f1d9a6edf474` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/full-suite.log` |
| `05-materialy/evidence/2026-11-18-stage1/heldout-phrases-a.py` | `35b7ac072d65aa4088129c73bb97b320593388c531d50e23b3b47cb67f25f34c` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/heldout-phrases-a.py` |
| `05-materialy/evidence/2026-11-18-stage1/heldout-phrases-b.py` | `ecff23c6cc468e7bd2b0ce772e49be309621f7ed5ab76bf540401d4fe54176a3` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/heldout-phrases-b.py` |
| `05-materialy/evidence/2026-11-18-stage4/README.md` | `79e3b21cd92e1110ac2cf20b4716f3e4563aba050083baf067629fc6ca3a64e1` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/README.md` |
| `05-materialy/evidence/2026-11-18-stage4/author-mutants-2.jsonl` | `42f419ec6f1cb50d0ff48bfe6f2255be728af7b01fc54872a7c6510ba82e5544` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/author-mutants-2.jsonl` |
| `05-materialy/evidence/2026-11-18-stage4/author-mutants-2.py` | `b3f5b9f916b5d540cd6aa8a0c71abe09b4b8a7405481e16f8ee77675b2f6a1c2` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/author-mutants-2.py` |
| `05-materialy/evidence/2026-11-18-stage4/author-mutants-3-after-recheck-2.jsonl` | `4265666a9d51a77ebc4c8e55decaeef47875d179127b4f57489e7c4efe721b56` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/author-mutants-3-after-recheck-2.jsonl` |
| `05-materialy/evidence/2026-11-18-stage4/author-mutants-3-second-run.jsonl` | `b8d44702c6334feb4016f8578151a9ff5105b2fa83acacd3f3a6167a686e94e0` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/author-mutants-3-second-run.jsonl` |
| `05-materialy/evidence/2026-11-18-stage4/author-mutants-3-third-run.jsonl` | `9ec2761253821655dcd55aad5cb1a3968e58d65f21b384e2d47e8b27bb855de1` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/author-mutants-3-third-run.jsonl` |
| `05-materialy/evidence/2026-11-18-stage4/author-mutants-3.jsonl` | `14d344ffff9f5e5aca78c40e2ebe06de3e5d507560708ed28a7fe1300c001887` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/author-mutants-3.jsonl` |
| `05-materialy/evidence/2026-11-18-stage4/author-mutants-3.py` | `7bf2d4ab2cf7226f748ad70cc7c9187d5cfbd8fc7d4f1d1faf8c1e854f0ed0a0` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/author-mutants-3.py` |
| `05-materialy/evidence/2026-11-18-stage4/author-mutants.jsonl` | `b50f6bda3a729c168d1a24c0e2eea651f9af948adb06bcfb03a7b8765d8a690e` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/author-mutants.jsonl` |
| `05-materialy/evidence/2026-11-18-stage4/author-mutants.py` | `80af5eb940a1eb0fcd6dd64e97ad889fe15722304ed4853fb171a4e6cf01e833` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/author-mutants.py` |
| `05-materialy/evidence/2026-11-18-stage4/memory-probe-fill.log` | `a88baf5a95fe35a709c42f2dc7a909be8c706f4189a87024584a41412c8de09e` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/memory-probe-fill.log` |
| `05-materialy/evidence/2026-11-18-stage4/memory-probe-meshes.log` | `da7d3bc167f62bd19b660f789380955913274b6776167091176503102b98e39b` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/memory-probe-meshes.log` |
| `05-materialy/evidence/2026-11-18-stage4/memory-probe.py` | `36a33818bbb979c6b0d5c764def5854af02d61b3a27e4148876b00848016b9c3` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/memory-probe.py` |
| `05-materialy/evidence/2026-11-18-stage4/recheck-2.md` | `6b5741d3f1ab15295033fab9e502b1e2a51b0bb3ac72c7daf737dae73deffc55` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/recheck-2.md` |
| `05-materialy/evidence/2026-11-18-stage4/recheck.md` | `c8439efb62a9061a8562257be25e6eaab58141c274b38578a8a8bad8ecb8b9a5` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/recheck.md` |
| `05-materialy/evidence/2026-11-18-stage4/review.md` | `efebfa6803e06c60d7bd211bafc04a092cf087eb4e82580291e99d30da308e96` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/review.md` |
| `05-materialy/evidence/2026-11-18-stage4/reviewer-mutants.tsv` | `f4254ea1d3995f41da43a95f820f1060b2e0303ee9b8d425b25bbfe4ee0d3e41` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/reviewer-mutants.tsv` |
| `05-materialy/evidence/2026-11-18-stage4/tests-after-recheck-2-shapes.log` | `9afd4c4aa78ab594a8155c7fa3acb8d911b616ac9d436df84bea178920cb2f9f` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/tests-after-recheck-2-shapes.log` |
| `05-materialy/evidence/2026-11-18-stage4/tests-after-recheck-2.log` | `39e2eb90fa085f9abd8774fa46500abe4716e19e3a0996f661401f9c47016f76` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/tests-after-recheck-2.log` |
| `05-materialy/evidence/2026-11-18-stage4/tests-after-recheck-3.log` | `edd3eaaf5f50687a5f794548fe494016b4cb0efd52a6d6f65aad11c8701eec30` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/tests-after-recheck-3.log` |
| `05-materialy/evidence/2026-11-18-stage4/tests-after-recheck.log` | `6c8ddf485c51dbcf719f233f9f51f45cbc4ba65b83bb16e7b39ad38418489d0d` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage4/tests-after-recheck.log` |
| `05-materialy/evidence/2026-11-18-stage5/README.md` | `79e3b21cd92e1110ac2cf20b4716f3e4563aba050083baf067629fc6ca3a64e1` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/README.md` |
| `05-materialy/evidence/2026-11-18-stage5/author-mutants-2-second-run.jsonl` | `320f31e0fa944fbea041210899647ee0d19533d3251ba3fed3bd97187b175464` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/author-mutants-2-second-run.jsonl` |
| `05-materialy/evidence/2026-11-18-stage5/author-mutants-2.jsonl` | `5e54d8e0ac90da7a280b952cfb6e4cc4a6e04687a1c1a9126ace7865e867b900` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/author-mutants-2.jsonl` |
| `05-materialy/evidence/2026-11-18-stage5/author-mutants-2.py` | `4b4082488c55b9ce257196d8a8840cc1f1f7394434d1a5498ab701ff34a31318` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/author-mutants-2.py` |
| `05-materialy/evidence/2026-11-18-stage5/author-mutants-3.jsonl` | `2b6c8e11dd17b1cc9b4a4c24231774261655160b6d90c1e5401b5b5d435a9242` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/author-mutants-3.jsonl` |
| `05-materialy/evidence/2026-11-18-stage5/author-mutants-3.py` | `0dbe7be273524fba363512aa94c3d4eeff44c1fe5a53f41123735fbb920a19b9` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/author-mutants-3.py` |
| `05-materialy/evidence/2026-11-18-stage5/author-mutants-4.jsonl` | `23c8b0eb9e47ddfda09686149f1674b1d965e3958400ee0caab0f179736c1ab7` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/author-mutants-4.jsonl` |
| `05-materialy/evidence/2026-11-18-stage5/author-mutants-4.py` | `0fb1f68962c5eac268cafbf01dfa589a97e614ea41fdd58c60de85ccf8a697ff` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/author-mutants-4.py` |
| `05-materialy/evidence/2026-11-18-stage5/author-mutants-5.jsonl` | `8b8e5aa34219eda55cd766e75198b7be483bf8ce8ab3133a8c21580dec234122` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/author-mutants-5.jsonl` |
| `05-materialy/evidence/2026-11-18-stage5/author-mutants-5.py` | `4cc7a501f31a2f2a83c27f6a3ee7d030c8aa7983068b71c0776027084d734556` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/author-mutants-5.py` |
| `05-materialy/evidence/2026-11-18-stage5/author-mutants.jsonl` | `54d7500c97c9b2026a1232f1217078c7c788039005710e65b57eb1d6571eaf51` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/author-mutants.jsonl` |
| `05-materialy/evidence/2026-11-18-stage5/author-mutants.py` | `d08cd26043357fb37c8c3100666e437bccb908619758ca5bb7897a858446e8b4` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/author-mutants.py` |
| `05-materialy/evidence/2026-11-18-stage5/recheck-1.md` | `3a20af632ea2f8445cce79e448cac8274a0236a6bed593359825dd9e1bba34ab` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/recheck-1.md` |
| `05-materialy/evidence/2026-11-18-stage5/recheck-2.md` | `4e2946c35a9fcdd266be765a4a9116efca7d4c2c30887bd5c86d9f157f8d231a` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/recheck-2.md` |
| `05-materialy/evidence/2026-11-18-stage5/recheck-3.md` | `4f54b4e4328961cea600c5eedada5850f0931d10fe631b08d14b3330b01d7405` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/recheck-3.md` |
| `05-materialy/evidence/2026-11-18-stage5/review.md` | `f7543103e1afc47164012228c4420b21c81c3921dc9c50902966170106c3d355` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/review.md` |
| `05-materialy/evidence/2026-11-18-stage5/reviewer-mutants.tsv` | `061c525742deb5f6627f921f2068cbf5600659114c26918ad90cd4944487553f` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/reviewer-mutants.tsv` |
| `05-materialy/evidence/2026-11-18-stage5/self-test-without-plugin-autoload.log` | `3eb9312fb537adcba270d850e9db8ec5a0b52011fd7a6947f74a218ea1923d46` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/self-test-without-plugin-autoload.log` |
| `05-materialy/evidence/2026-11-18-stage5/slow-dry-run-after-recheck-2-selftest.txt` | `8b7161bd6cc879be7085cea671874dea6c4d91e96999397b390100f7f53185c0` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/slow-dry-run-after-recheck-2-selftest.txt` |
| `05-materialy/evidence/2026-11-18-stage5/slow-dry-run-after-recheck-2.log` | `f1a7dbc575f2231f6ee4a7c64d53e0883e0cdca68d32af6ff7aba3d426fa451d` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/slow-dry-run-after-recheck-2.log` |
| `05-materialy/evidence/2026-11-18-stage5/slow-dry-run-attempt-1-disk-full.log` | `9683886e6ed83a0511394bc71d795b0077f7179058764ed210070a0f9bff32b8` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/slow-dry-run-attempt-1-disk-full.log` |
| `05-materialy/evidence/2026-11-18-stage5/slow-dry-run-attempt-2-no-selftest-summary.log` | `007b6454ef91d1bd59df47d4d1717ef808a62a98f1968b95a2437d1ccbe5c5a8` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/slow-dry-run-attempt-2-no-selftest-summary.log` |
| `05-materialy/evidence/2026-11-18-stage5/slow-dry-run-attempt-3-colour-table.log` | `66e3bf96a215d086c35470885b1ac56451fad2b3fa0c3e2260def71386cd3f09` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/slow-dry-run-attempt-3-colour-table.log` |
| `05-materialy/evidence/2026-11-18-stage5/slow-dry-run-attempt-4-orientation.log` | `f7a3279847f7bd190733c6ded583375dd262d1fe76a4bea9e213c49789b5ed68` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/slow-dry-run-attempt-4-orientation.log` |
| `05-materialy/evidence/2026-11-18-stage5/slow-dry-run-attempt-5-unvalidated-study.log` | `53f33c51562badf463a1c75f461c0b81ecaaa8d1ea644fcd78055db9686d6688` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/slow-dry-run-attempt-5-unvalidated-study.log` |
| `05-materialy/evidence/2026-11-18-stage5/slow-dry-run.log` | `557257f6b83336ead7be732d9c1c34f10f8a2f9779d1b7fe005e4341a7d4862e` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/slow-dry-run.log` |
| `05-materialy/evidence/2026-11-18-stage5/tests-after-recheck-2-first-run.log` | `785cb85ff8adb0a3b9238798548d6024f8fce5a24e5355feacf279afdca55959` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/tests-after-recheck-2-first-run.log` |
| `05-materialy/evidence/2026-11-18-stage5/tests-after-recheck-2.log` | `c9f22c1a046b0363625e6c52f6dc3de712464838fff79be1fadbf05ae09b3078` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/tests-after-recheck-2.log` |
| `05-materialy/evidence/2026-11-18-stage5/tests-after-recheck-3.log` | `48b07439d8441986c913166e3652be07f288f57e05094421e11d73d64dd91500` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage5/tests-after-recheck-3.log` |
| `05-materialy/evidence/2026-11-18-stages2-3/README.md` | `79e3b21cd92e1110ac2cf20b4716f3e4563aba050083baf067629fc6ca3a64e1` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/README.md` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-2.jsonl` | `a856e96063255b5938d442032394fefcda3dfbca2beb078f3b73eedcd97450e6` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-2.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-2.py` | `e5123c9c044f59ee273ae24ab3947e11b5678e47c002aa00e2b299a5dcfddd8e` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-2.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-3-B5.jsonl` | `7a0eb2bd38cdef72c97a6ae051677649d4b6cd14ade83bc5905b5a1c881aa6ee` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-3-B5.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-3.jsonl` | `133caba2e5b39cf3a3f250c79fcdeb57caa9a93dce158d2156542e13ea54cf70` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-3.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-3.py` | `f0be370d51bfd9320f27ede183f7b50502c67fa1d81466ee1f8aee7afe172c4a` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-3.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-4.jsonl` | `0dc8ed11b053de594468e06155139a9205464e26f5dc68c9190f24a950cca769` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-4.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-4.py` | `89bc9cbe563c127b13a44ec2c1dd986b99be55e7bbf1c301393d86d74d9b5124` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-4.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-5.jsonl` | `db78db4711c5d4fa5620d6b8677321bc93ec2770ce789f7947d5e6de0bf12f45` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-5.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-5.py` | `210a5e0cf9ae13d4f4e2088884de455a37a32996396d0dc3ee93e6d35bb50898` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-recheck-5.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-recheck.jsonl` | `1b97e98a22a5098c1dcb3fe7a9bdc117a91fbf4e0aadd471eabb6f16e4cfe3e0` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-recheck.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-recheck.py` | `e21ccb69bd20c91b62f1ab0f1d3a4f5e00b575c188120442c195efb434f1b4a8` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-recheck.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-review-2.jsonl` | `ef11137dd5d448997e736809517a86f5c8959f2955be28a8c5a9ec6c1857524b` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-review-2.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-review-2.py` | `f6a5709c3d08c1c69ee663f2bd3ba29de670ab9d150ca39af5b749a597b3e739` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-review-2.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-review.jsonl` | `e685fd11c88e6bbd10318303a40b5a2f8ab2f7795ac8be640ec4a64464d35114` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-review.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-after-review.py` | `c754b3dbd7a239ae4ea62112937ad49d1bb69571eeb0abd41304dc691d880932` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-after-review.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-before-review.log` | `f54d079e4209536dac5a46c40e54424d2abd2601c7f027f67fab93f485a9b98a` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-before-review.log` |
| `05-materialy/evidence/2026-11-18-stages2-3/author-mutants-before-review.py` | `223fb2479c2c0b533ba39cc6ac437067e1a6db791c70125186c50633bbc0f205` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/author-mutants-before-review.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/recheck-2.md` | `efd0730befe05486b5eb69923c1b1d33ff1a5394567aa9d74ea63eb0c2fdbbd8` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/recheck-2.md` |
| `05-materialy/evidence/2026-11-18-stages2-3/recheck-3.md` | `8836a8b582e0b1744c658cd78c24040d227af5d2ca3253643275990ac22be428` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/recheck-3.md` |
| `05-materialy/evidence/2026-11-18-stages2-3/recheck-4.md` | `f9375a5f0aa580b2c9b9d693453e798f379766b9daceb33bf9cd9fb48172b435` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/recheck-4.md` |
| `05-materialy/evidence/2026-11-18-stages2-3/recheck-5.md` | `a0711411640b9621e4a5a56038486200f9f1343bffcac070f32dfb450d7e2211` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/recheck-5.md` |
| `05-materialy/evidence/2026-11-18-stages2-3/recheck-6-delta.md` | `5a41a13e367fe0e700fddf27f38195749627a1e0b6b98c214e9d5ec22aa11255` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/recheck-6-delta.md` |
| `05-materialy/evidence/2026-11-18-stages2-3/recheck.md` | `12c5afc48d7b6a27a012a4a96b9b949cf1e6bf573b05d48d9ae6afdbb4a4fd44` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/recheck.md` |
| `05-materialy/evidence/2026-11-18-stages2-3/review.md` | `5b59a8e394e9f93f20673332ceccdef4343bcccce9760c0797970f9c840aed81` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/review.md` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-2.jsonl` | `04794bb279ed5940a9129113746d4f0b29995575affb5f1166710f939ff08f34` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-2.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-2.py` | `13503c4917d8281e9368396ac5832bbb56ea9470e8360eaf466b0963b0f8c3bd` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-2.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-3.jsonl` | `d4b7231ea2b2dda8a82fae78f7191bbd337e560c61992350ee3694664fd7cf2b` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-3.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-3.py` | `7d8a0566dbecc08b75863e6d235aa384741918a7b5892ad8b2c594b90c381c91` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-3.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-4.jsonl` | `b3794e6c204751598f3c045f3d1aaedbf3c8b7472551a2c006a1a678c105ef42` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-4.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-4.py` | `2192efaaee301cf1efa6a5ff285acd65cb90791279bdfba7f22e350f6af29ddc` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-4.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-5.jsonl` | `b225c219e84643b8010c613d7f8f946fc6058d94312274feef5685e0fec7a7cc` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-5.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-5.py` | `9cf9541e2afa307587ed27da4bb8c7811b9572315e85becb9f9b973cbdd11a2a` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-5.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-6.jsonl` | `4f8ea887aacb914b9d15f659384054ff62f9f6e444c63cef869d8e9305aa4880` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-mutants-recheck-6.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-mutants.py` | `0770719e2e916a0824f3803dc9380160c6cbd699d9bb96ddc2f2f2661899ed8b` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-mutants.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun-2.jsonl` | `6095850ea81ee2b26f8d736434a74a91670dad5a8d06375eec39ccda908d2af7` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun-2.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun-2.py` | `455859eda278b9508c58a3282538fa6e41a35180d823bfa223b71f1b2fd0a2b6` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun-2.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun-3.jsonl` | `aee09e8b594d709f80f95f7fb2a17c263acd7c2868b7e529c23faa73351e1550` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun-3.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun-3.py` | `7d2a6a76bffd929868854182c21513e649e4b250cb9d6e6a54856cf0276523ad` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun-3.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun.jsonl` | `ab117bb5f2d67cd2c3e58a374e35630c6da8334a0fba06df52f02f9184747d9f` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun.jsonl` |
| `05-materialy/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun.py` | `c0f00e1ea914fc0ea23da0319b737081939730583d60b7234df4e8977c7be5ca` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/reviewer-survivors-rerun.py` |
| `05-materialy/evidence/2026-11-18-stages2-3/tests-after-recheck-2-a.log` | `6f510720731e62256b4331392618b4a7d195820ed92b4e9bddd90fb2d070c4d1` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/tests-after-recheck-2-a.log` |
| `05-materialy/evidence/2026-11-18-stages2-3/tests-after-recheck-2-b.log` | `f67e0a5e3191366cac7cf2776ed7456b56f4d287c0553551d6cea74201efe924` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/tests-after-recheck-2-b.log` |
| `05-materialy/evidence/2026-11-18-stages2-3/tests-after-recheck-3-a.log` | `75d438da916d8cf17bdef73be3ed4b732769163f91a3be40a81bbcb3716d23de` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/tests-after-recheck-3-a.log` |
| `05-materialy/evidence/2026-11-18-stages2-3/tests-after-recheck-3-b.log` | `038dbe3780990d03047b982a2cdbe2bbfbc193f79428cc55382b62d22b16f0df` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/tests-after-recheck-3-b.log` |
| `05-materialy/evidence/2026-11-18-stages2-3/tests-after-recheck-3-c.log` | `6818d6e59322a864fbe0949c02f176f2b214ab5ae674c6f3e86378c080d4f349` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/tests-after-recheck-3-c.log` |
| `05-materialy/evidence/2026-11-18-stages2-3/tests-after-recheck-4-new.log` | `c1672b605ee1275d105ecb5e74e470d3d24a7fad7561bbd2ba0ad84feb4e15b2` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/tests-after-recheck-4-new.log` |
| `05-materialy/evidence/2026-11-18-stages2-3/tests-after-recheck-4.log` | `07899154218c070e85585fe10d33df1f73445b5a994928a2252a2347ec4f77fb` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/tests-after-recheck-4.log` |
| `05-materialy/evidence/2026-11-18-stages2-3/tests-after-recheck-5.log` | `d83f4d3fcd25dbb14bb6289443d1fa172e9e3ccb20b9c95e69894d394a456fed` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/tests-after-recheck-5.log` |
| `05-materialy/evidence/2026-11-18-stages2-3/tests-after-recheck.log` | `d7dca0a0474a9c73dcf033fbf99ed9ae4126867542987ef00a81de5293d82be3` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stages2-3/tests-after-recheck.log` |
| `05-materialy/evidence/2026-11-25-landing-stages2-5/README.md` | `79e3b21cd92e1110ac2cf20b4716f3e4563aba050083baf067629fc6ca3a64e1` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/README.md` |
| `05-materialy/evidence/2026-11-25-landing-stages2-5/dental-case-tests.log` | `ed19fb6c2591bdce9690d6f86a8058ed4739cfbbfa2672e8189f1c7b71347a58` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-landing-stages2-5/dental-case-tests.log` |
| `05-materialy/evidence/2026-11-25-landing-stages2-5/full-suite.log` | `45bd6f8431889be8cee0eaf310ac270242466f4c79ab6b12f2cd1801a9ab16cd` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-landing-stages2-5/full-suite.log` |
| `05-materialy/evidence/2026-11-25-landing-stages2-5/root-tests.log` | `028794dea0490aaaa14e3825ad3f3f26c134b2df75f4dbab538dfc12c89f24aa` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-landing-stages2-5/root-tests.log` |
| `05-materialy/evidence/2026-11-25-stage6/README.md` | `79e3b21cd92e1110ac2cf20b4716f3e4563aba050083baf067629fc6ca3a64e1` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/README.md` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-after-delta-check.jsonl` | `4d01691adc8fb63f7f7630f97fb048cc63fdd63490706934167a642f07d67e6e` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-after-delta-check.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-after-delta-check.py` | `3226da31d04364ffc58ad1cb592fda58613039f8ac783251146f5d65aba828de` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-after-delta-check.py` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-after-recheck-2-b.jsonl` | `c6a0d244dbf4d8a73c1a8649cee7157c8fd0ec327bae92364b4b4dfd3cfc5f39` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-after-recheck-2-b.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-after-recheck-2-b.py` | `0a31b5107a4c3f263e19d58f5c4f72c6b43b708ee087adf5fb81751c65dfa420` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-after-recheck-2-b.py` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-after-recheck-2.jsonl` | `e83c4c3bf6aa710008128cb234b028231919ecab91106a150363bb1b6db81598` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-after-recheck-2.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-after-recheck-2.py` | `145deab83751fc1a9877f277f6ed166dc468716a08272da1474c76633a309976` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/author_mutants_runner_example.py` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-after-recheck.jsonl` | `1f19f5c6f31beb83ffd7dff9dd74c3850b4a8c609c07e41e3f89c7d2ff81a7f6` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-after-recheck.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-after-recheck.py` | `3b670dae39a19ca902809a47e17a3a549afc3e4572e8549b6151e59ad694c31b` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-after-recheck.py` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-after-review-2.jsonl` | `5d677b7d8518f7ba26b6f78a079fe8636a4a17009fd4ff24b499c6c0c826e911` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-after-review-2.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-after-review.jsonl` | `d16d67c455eaf39a77a345061102bceeeed9397ea64861af6b3247982451b639` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-after-review.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-after-review.py` | `d98786c48abde2f150c8bcc23bc5ff788f6237209b81dae7f3086c36fe0d6462` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-after-review.py` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-late-fixes.jsonl` | `7b5b9ad8919afb537a7bea0f103c4f9d6d00c2e6da35973cbc930c59bea19669` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-late-fixes.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-late-fixes.py` | `4e6c82cf34930b51c642acad94d0f2560b37cd78ce7ff5e3294307de97fda643` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-late-fixes.py` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-slabs.jsonl` | `48bb783d0a6e20c71d23b86c684f2c9fc647bdebc5995e35d7f2ce8d5d38fb04` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-slabs.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants-slabs.py` | `408ce0de9d778e9ebdf051b8c82cbe9ee58632883298f958bb61585117e0b1fa` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants-slabs.py` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants.jsonl` | `bb1c00d914d85d401d289c81361887424227adb0309e691a77eecc9ec2588dc2` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/author-mutants.py` | `205c1936598a6cc7ad62bfd62d4d10d02362b08a9630cc13e426e3b412c3676c` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/author-mutants.py` |
| `05-materialy/evidence/2026-11-25-stage6/full-suite-1.log` | `5986d55fa351bb74e075fefb2e32e750805e7aaa72239cd65bb1a2f4fddad9db` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/full-suite-1.log` |
| `05-materialy/evidence/2026-11-25-stage6/full-suite-2.log` | `0936ae96b9203795fc9ebd3b67a2e0336c9430e4b30efaeb34e0fb3a5a2e9405` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/full-suite-2.log` |
| `05-materialy/evidence/2026-11-25-stage6/full-suite-3.log` | `2353d7ec66030c5520eb56a71e60b48efc3dc00c6d75c554b1f7c4fbfd82fd7c` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/full-suite-3.log` |
| `05-materialy/evidence/2026-11-25-stage6/full-suite-after-recheck-reruns.log` | `af42b2aaf6a0d6d52a2e0919aee07ff4865fc6c9ebaf2d375ab591238f2507b0` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/full-suite-after-recheck-reruns.log` |
| `05-materialy/evidence/2026-11-25-stage6/full-suite-after-recheck-rest.log` | `e0322f0e57ea6324e17921cb4b34d397ee68408768860022392a576a4cc49bb1` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/full-suite-after-recheck-rest.log` |
| `05-materialy/evidence/2026-11-25-stage6/full-suite-after-recheck.log` | `79deb76c7d291ff237015ddb01a7d6d62a04a9120cd7762a9455b5589e27ee62` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/full-suite-after-recheck.log` |
| `05-materialy/evidence/2026-11-25-stage6/full-suite-after-review-partial.log` | `f1ba7f031b81e13809a9dda3a1230466a0e0ab818783f1ed447052582c5c0059` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/full-suite-after-review-partial.log` |
| `05-materialy/evidence/2026-11-25-stage6/full-suite-after-review.log` | `11a2d0f92c13039c68f70bcd61d8fd70a9e18bc6eaff693de9d02a482ba48550` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/full-suite-after-review.log` |
| `05-materialy/evidence/2026-11-25-stage6/full-suite-merged-with-stages2-5.log` | `4c75052bb9c0f9cf3f7c4b28391e077fbeaaf88ee5272947d1b639776dac079c` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/full-suite-merged-with-stages2-5.log` |
| `05-materialy/evidence/2026-11-25-stage6/outputs-compare.py` | `38be46faa906635526b0b05b67d6b68f58ba0a4e988fbdc34cd2d16b8fe023fc` | вже був | `packages/dental-ct/docs/history/chat-scripts/casefix__compare.py` |
| `05-materialy/evidence/2026-11-25-stage6/outputs-diff-by-key-after-recheck-2-vs-16dada3.txt` | `a4b962a3ebf22ef9a3b157261a07b737eb6583b7d2995a3b9f98925051f6de97` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/outputs-diff-by-key-after-recheck-2-vs-16dada3.txt` |
| `05-materialy/evidence/2026-11-25-stage6/outputs-diff-by-key-after-recheck-2.txt` | `a37b281bdc565ceba8c784372ef48a0bf168ec5f2ff8008677d950ac24e1ef3d` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/outputs-diff-by-key-after-recheck-2.txt` |
| `05-materialy/evidence/2026-11-25-stage6/outputs-diff-by-key-after-recheck-vs-16dada3.txt` | `3b73389767bfc5db940d74769dcb043fe38c0025650099e62da2837f4de419bb` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/outputs-diff-by-key-after-recheck-vs-16dada3.txt` |
| `05-materialy/evidence/2026-11-25-stage6/outputs-diff-by-key-after-recheck.txt` | `7de8b57179b0caed78bfbd9336151ffe7e706e2620dce47ab41b5cc0055819a9` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/outputs-diff-by-key-after-recheck.txt` |
| `05-materialy/evidence/2026-11-25-stage6/outputs-diff-by-key-after-review.txt` | `ab16b90f90a473a8374f45eed50c04763bb26a5a3cb6e0ead391bb245296a33a` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/outputs-diff-by-key-after-review.txt` |
| `05-materialy/evidence/2026-11-25-stage6/outputs-diff-by-key.py` | `8b95258cb912e934833f4ba6b451faab6be308d2a87c2997deb22b9640e75ba2` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/outputs-diff-by-key.py` |
| `05-materialy/evidence/2026-11-25-stage6/recheck-2.md` | `8b2ff425dfbced9ffe57e8eb1307215dd926abefec31daf691a1c7a4007cf086` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/recheck-2.md` |
| `05-materialy/evidence/2026-11-25-stage6/recheck-3-delta.md` | `d45a90c572510bf1323df3367308f96b84605be44aeca34a6a42f74a8e1c93ae` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/recheck-3-delta.md` |
| `05-materialy/evidence/2026-11-25-stage6/recheck.md` | `c308e4bf7e8acf338741557b40aaf069eeb70e59777eec6f06958b6b204158ef` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/recheck.md` |
| `05-materialy/evidence/2026-11-25-stage6/reruns-after-fix.log` | `2eccf5c713c39c30fa5e52ec8209ec0ea7d597698342f2b1106754c965df33cd` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/reruns-after-fix.log` |
| `05-materialy/evidence/2026-11-25-stage6/reruns-after-rebase.log` | `ce3f5252e25cce0d1a40941aa14551b0bff245b5b437622ab51bd584fd997cf9` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/reruns-after-rebase.log` |
| `05-materialy/evidence/2026-11-25-stage6/reruns-after-review-2.log` | `b631ea42641b986ffac289ec9da650c6c318b2af36569089cdc5fb2da388f01e` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/reruns-after-review-2.log` |
| `05-materialy/evidence/2026-11-25-stage6/reruns-after-review.log` | `7d7272599f2ff07baaf96d5c8c491c5c2bbb2488af97fa6d7273dff6726124a4` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/reruns-after-review.log` |
| `05-materialy/evidence/2026-11-25-stage6/review.md` | `5fe302a0d4ed6ef63bcaedb3466aab31015113090013395554c4d4b455683c1e` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/review.md` |
| `05-materialy/evidence/2026-11-25-stage6/reviewer-mutants-delta-check.jsonl` | `c2d41b7d9e8a5eaed17b71d9f6e292f65f92d5395c61efe46238183e884dcd61` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/reviewer-mutants-delta-check.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/reviewer-mutants-delta-check.py` | `ca6ec6fff3efbda018ebd46d745d817cabee2dad679eb98a86e649a579e708a3` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/reviewer-mutants-delta-check.py` |
| `05-materialy/evidence/2026-11-25-stage6/reviewer-mutants-recheck-2.jsonl` | `748c84a994655db6bc575b715d76238a31bed377530c43af33a8afd3b6128d25` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/reviewer-mutants-recheck-2.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/reviewer-mutants-recheck-2.py` | `a3e2d9e268ed7f50fa53f08d699c9e6e3678ce4b3e2c4d8b42c8f1cf460b5ff1` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/reviewer-mutants-recheck-2.py` |
| `05-materialy/evidence/2026-11-25-stage6/reviewer-mutants-recheck-slabs.py` | `304f2d4667f3cb8dcd6852504067d158f0abb186e98bf61b84a02632d1ab76bb` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/reviewer-mutants-recheck-slabs.py` |
| `05-materialy/evidence/2026-11-25-stage6/reviewer-mutants-recheck.jsonl` | `2713d9dfbaea8b96f8afdd88e536348347dc4a1df9a0be39a02bdff0cd4fab75` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/reviewer-mutants-recheck.jsonl` |
| `05-materialy/evidence/2026-11-25-stage6/reviewer-mutants-recheck.py` | `7df18f8ebb9e24e5ee06756114684f788dbf20e41956517d49f3333a380b0068` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/reviewer-mutants-recheck.py` |
| `05-materialy/evidence/2026-11-25-stage6/slow-dry-run.log` | `3841a5088dba991d07e3725b0ae5802fe6547ec99dd33e1b7947325dda3103db` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/slow-dry-run.log` |
| `05-materialy/evidence/2026-11-25-stage6/tests-after-recheck-2-b.log` | `54f11deea622ad7edda28df9c2dbf4bccaa0d41c6a5f141dc6a98a8e5c4a5748` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/tests-after-recheck-2-b.log` |
| `05-materialy/evidence/2026-11-25-stage6/tests-after-recheck-2.log` | `50312460a80f61cb98a02161d8214e9d46777410d9f7af0a5ae544de11d1e60f` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/tests-after-recheck-2.log` |
| `05-materialy/evidence/2026-11-25-stage6/tests-merged-after-delta-check.log` | `b56469f67b7e9f272797545ac4468f0c4f829c445ec36f891e85588c057e184c` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/tests-merged-after-delta-check.log` |
| `05-materialy/evidence/2026-11-25-stage6/torch-after-recheck.log` | `78a11cebf8eb5364c3830f12d23fa0b26e3e0289d6ef07e78bbd0d449b160248` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/torch-after-recheck.log` |
| `05-materialy/evidence/2026-11-25-stage6/torch-merged-with-stages2-5.log` | `b6ea27f3bbc924b9052091a054a3cbb5fd1dc42f2c2b3be0e0f3617cfbe968f3` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/torch-merged-with-stages2-5.log` |
| `05-materialy/evidence/2026-11-25-stage6/torch-slabs.log` | `7d15df019504254843c1c581fa828db9a699a1310e663f95e0ca48c8e54fd99a` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/torch-slabs.log` |
| `05-materialy/evidence/2026-11-25-stage6/walk-guard-tests.log` | `e5bdf2395c35b8a5277f695daf54e131bdce7c9c9a5249ba5902204a4d3021b2` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-25-stage6/walk-guard-tests.log` |
| `05-materialy/evidence/2026-11-26-landing-stages2-6/README.md` | `79e3b21cd92e1110ac2cf20b4716f3e4563aba050083baf067629fc6ca3a64e1` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-18-stage1/README.md` |
| `05-materialy/evidence/2026-11-26-landing-stages2-6/dental-case-orchestrator-breakages.jsonl` | `51c20c8794dc769e35adb2e3e5283e04b6987dcb89096627806cafbc70d7317d` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-26-landing-stages2-6/dental-case-orchestrator-breakages.jsonl` |
| `05-materialy/evidence/2026-11-26-landing-stages2-6/dental-case-orchestrator-breakages.py` | `ee87350f979ccb2c015187606738203d9eaf371d3cdcee65bd869307edc6eb36` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-26-landing-stages2-6/dental-case-orchestrator-breakages.py` |
| `05-materialy/evidence/2026-11-26-landing-stages2-6/dental-case-orchestrator-repro.py` | `d5c8219841c5e57ff19d1ceff3d83f32cb52218ce78760a8caae8a2027d1d0c4` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-26-landing-stages2-6/dental-case-orchestrator-repro.py` |
| `05-materialy/evidence/2026-11-26-landing-stages2-6/dental-case-tests.log` | `a9ba1785712c2d3f1b63797f3a00e65a8ade4e74b03dc6815ae9fb3c0395dc4f` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-26-landing-stages2-6/dental-case-tests.log` |
| `05-materialy/evidence/2026-11-26-landing-stages2-6/landing-tree-text-tests.log` | `0ac2685dbdaaea03c99843287b37053a4324a9e7656165b2afefeb4f3936b27a` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-26-landing-stages2-6/landing-tree-text-tests.log` |
| `05-materialy/evidence/2026-11-26-landing-stages2-6/root-tests.log` | `9972cbd36c946e49bf501bd8e004ffbdc9c2cf64770434b9ad306f0a45dd29a4` | вже був | `packages/dental-ct/docs/reviews/evidence/2026-11-26-landing-stages2-6/root-tests.log` |
| `05-materialy/project-notes/claude__ct-segmentation.md` | `f26494a05620ee802cad9810c6f46133d202370c19aa95ed6a7e124ee31947b4` | піднято | `docs/handoff/dental-ct/05-materialy/project-notes/claude__ct-segmentation.md` |
| `05-materialy/project-notes/claude__dental-os-repo.EXCERPT-26-11.md` | `6535301fb49030eef0ff0cee2b65762d7decbd2ef71f2cbfc21d826ff0d4efc3` | піднято | `docs/handoff/dental-ct/05-materialy/project-notes/claude__dental-os-repo.EXCERPT-26-11.md` |
| `05-materialy/project-notes/claude__index.EXCERPT-26-11.md` | `105d7eb656ae339b070b885f35c03d1db33ab878353499ff67fba83290f224bb` | піднято | `docs/handoff/dental-ct/05-materialy/project-notes/claude__index.EXCERPT-26-11.md` |
| `05-materialy/project-notes/claude__patient-avatar.EXCERPT-26-11.md` | `b7067b8574418273bbf11c7ae83ea065cf83e0826b305296f07401cfd7d619ac` | піднято | `docs/handoff/dental-ct/05-materialy/project-notes/claude__patient-avatar.EXCERPT-26-11.md` |
| `05-materialy/prompts/delta-check-prompt-stage6-2026-11-26.md` | `3a73dda76f298b5c69e0c6562dd50fbc3b8f68b9b422385380d2ed476aa1fc0e` | вже був, інший кінець файла | `packages/dental-ct/docs/history/handover-2026-12-04/prompts/delta-check-prompt-stage6-2026-11-26.md`; sha256 у репозиторії `40ea2e46ef00830a066be3bced1fc80f76097f7b21a048d5139ffe03e649ec84` |
| `05-materialy/prompts/recheck-1-prompt-stage6-FRAGMENT.md` | `e86e06bbfad76265e32c909e2b82dfdfe53082e2b1adaa5152597f40d12aceb6` | вже був, інший кінець файла | `packages/dental-ct/docs/history/handover-2026-12-04/prompts/recheck-1-prompt-stage6-FRAGMENT.md`; sha256 у репозиторії `3ffed25f6782d7a9e6d7d0bd12165726d1918c9d85e87f95b1555a3210644b27` |
| `05-materialy/records/2026-11-18-audit-stage1.md` | `90933478cab56d1d596bd01e18560e8d063a42554cb00e11c51ccc8b97cfbe76` | вже був | `packages/dental-ct/docs/reviews/2026-11-18-audit-stage1.md` |
| `05-materialy/records/2026-11-18-audit-stage4.md` | `7a7d04c42aead4feb92e04570bc8f80e6ccbb92d363a9bc39400ea26f61a10f8` | вже був | `packages/dental-ct/docs/reviews/2026-11-18-audit-stage4.md` |
| `05-materialy/records/2026-11-18-audit-stage5.md` | `86a15770dd0b94fe15a26c0f32c5f19895c83335a8e1166e98a0b5a11d538bc9` | вже був | `packages/dental-ct/docs/reviews/2026-11-18-audit-stage5.md` |
| `05-materialy/records/2026-11-18-audit-stages2-3.md` | `4d7ad47d81d5f90bb94e01400d5c1385a8d92548e53f06f43f38da84810f507a` | вже був | `packages/dental-ct/docs/reviews/2026-11-18-audit-stages2-3.md` |
| `05-materialy/records/2026-11-25-audit-stage6.md` | `0ad6c4355d1dcdf9c4ab7c4995e535fa28b7c7c61524ba94240b562379bc5e8f` | вже був | `packages/dental-ct/docs/reviews/2026-11-25-audit-stage6.md` |
| `05-materialy/records/README-dental-ct-section-Stan-2026-11-26.md` | `f6268a06e1676f8fd8d72d3a157743afd47da2a139cbc444a15aa54e5d28943a` | копія документа репозиторію, не піднято | `packages/dental-ct/README.md` — розділ «Стан» станом на 26.11: слово в слово лежить у комітах `c2643df` і `8cd8ea9`; у `main` той самий, крім рядка заголовка |
| `05-materialy/reports/final-report-2026-11-26.md` | `663d0f2c614563d4d112804d3f1be27e5583a9d936950400080e6f69f02a6761` | піднято | `docs/handoff/dental-ct/05-materialy/reports/final-report-2026-11-26.md`; кінець файла вирівняно, як це робить гук; sha256 у репозиторії `779368f01b04eb559f1f8ad476f9dfc71114f44611f23270a61e86d90f26e25e` |
| `05-materialy/reports/reply-to-push-hook-2026-11-26.md` | `f6377ee164dd793fd701183275e8976e19742886873ec6dee56e8291965d3ee5` | вже був, інший кінець файла | `packages/dental-ct/docs/history/handover-2026-12-04/reports/reply-to-push-hook-2026-11-26.md`; sha256 у репозиторії `2c5f3672413702d668afbbd85e6fbe563ea9a605da0cbac656ff7df2f0deec4b` |
| `05-materialy/scripts/author_mutants_runner_example.py` | `145deab83751fc1a9877f277f6ed166dc468716a08272da1474c76633a309976` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/author_mutants_runner_example.py` |
| `05-materialy/scripts/cascade_s5_s6.sh` | `f5ef9e3716405bf600d6f2fd0ad42de6f193fbdf0f1c71b2b0b34115f0437772` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/cascade_s5_s6.sh` |
| `05-materialy/scripts/ct_fixtures.py` | `f1c03d4339c7774ed75d9fa9b5104ac2a8f98eac7112be873ea1af9f0e85503f` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/ct_fixtures.py` |
| `05-materialy/scripts/files_t.sh` | `0b60efe11753d4eb679a15b1482e8364a826b1a1c5c7b4279c7f0c39359096f3` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/files_t.sh` |
| `05-materialy/scripts/gen.sh` | `4163ab83241989ada2ffc56e7817653ad4ca083134d2a61171e582cb0397b121` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/gen.sh` |
| `05-materialy/scripts/land_final6.sh` | `005478955db05e374fa76992280162e0b329344165c47cbfa5bf7df9b6a62726` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/land_final6.sh` |
| `05-materialy/scripts/land_rebuild6.sh` | `4aea99fe804c9bc363e13f0966dc77cfe4fe150c8eea872ed039ad326e05e416` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/land_rebuild6.sh` |
| `05-materialy/scripts/one-off/stage6-fill.py` | `7ebe2dfdb9464c3568395a5649a376abaa79075ad4271bae9dc88ed1dd4ab1fd` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/one-off/stage6-fill.py.txt` |
| `05-materialy/scripts/one-off/stage6-final_docs.py` | `7a608b5bd6f1a6f50d94a2306cce5eccbcaa613498ead8bc021b14dbf6f69ac1` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/one-off/stage6-final_docs.py.txt` |
| `05-materialy/scripts/one-off/stage6-record.py` | `0f923c0aee9cdc9b412061131039f7e151ad57c095bd0e8c5f7d557f6cc9fe4d` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/one-off/stage6-record.py.txt` |
| `05-materialy/scripts/root_tests.sh` | `587040a8fb15b5cdab8eeeecb4540fe8c6da3ac0a98f4b5e1ab778ab5c1236b6` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/root_tests.sh` |
| `05-materialy/scripts/sum_log.py` | `75135936270af8b14eaf4e283addc0985cc1e060fe00aa6dd11c293290c253ac` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/sum_log.py` |
| `05-materialy/scripts/torch_pytest.sh` | `75cf7856605c9888fc828c35f90879c4aa85d96546fdf16a8c23add5dd8b7b64` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/torch_pytest.sh` |
| `05-materialy/scripts/what_changed.py` | `7fb1ccafb90acfcd1a78c9bf20b43cebbd78c19a8e7fe81805322aedcdc1aac2` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/scripts/what_changed.py` |
| `06-uroky.md` | `13612f6af9cdd1e6223a14721ff18ac742d68fb464206ebd59ee659c9d64c0d5` | піднято | `docs/handoff/dental-ct/06-uroky.md` |
| `07-vidkryti-pytannia.md` | `902856608d980da8fc6391c3eb13289f62f2cc24a2c22cf72790cf20d9f4ba77` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/07-vidkryti-pytannia.md` |
| `08-startove-povidomlennia.md` | `a3bec3c38a0a79add498ab6ee23b002c1241b1a52652e932a6af79e2db4ead8e` | вже був | `packages/dental-ct/docs/history/handover-2026-12-04/08-startove-povidomlennia.md` |

Разом 251 файл: піднято 33, вже було 207, вже було з іншим кінцем файла 6, повідомлень комітів 4, копій документів репозиторію 1.

Перевірити обидві таблиці проти коміту — з кореня клону:

```bash
git fetch origin main && python3 docs/handoff/dental-ct/verify_manifest.py . origin/main
```

## Архів порятунку

Архів від 10.12 тримав те, що було в історії чату й у кеші його сесії. Головне з нього 09–10.12 лягло в `packages/dental-ct/docs/history/` і `packages/dental-ct/docs/ct-analysis/build/`. Решту розібрано тепер: 326 файлів піднято в `rescue-2026-12-10/` під тими самими шляхами, що в архіві. Рядок на кожен файл архіву — `manifest-rescue-archive.tsv`: шлях в архіві, розмір, sha256, стан, де в репозиторії, sha256 там, примітка.

| Тека архіву | Що це | Файлів | Піднято звідси | Лежить у репозиторії | Є в git інакше | Інша версія, не піднято | Сира історія, не піднято | Не бере `.gitignore` | Порожні |
|---|---|---|---|---|---|---|---|---|---|
| `handover-package-2026-12-04/` | пакет від 04.12 цілком — ті самі 251 файл, що в таблиці «Файли пакета» | 251 | — | 246 | 4 | 1 | — | — | — |
| `held-back-from-repository/` | 12 дослівних текстів і 2 файли збірки таблиць, яких до 10.12 не було в репозиторії, і пояснення до них | 15 | 10 | 5 | — | — | — | — | — |
| `plan-tables-build-with-every-input/` | дерево збірки таблиць фаз 1–4 з усіма входами | 82 | — | 80 | — | 2 | — | — | — |
| `chat-table-notes/` | таблиця всього, що було в чаті, по ходах — докладніша за `chat-table.md` | 6 | 6 | — | — | — | — | — | — |
| `rebuilt-files/` | файли робочих тек чату, зібрані з історії: скрипти етапів, списки мутантів, завдання рецензентам, чернетки | 435 | 207 | 96 | 8 | 120 | — | 3 | 1 |
| `recovered-on-2026-12-04/` | те, що 04.12 відновлено з журналу сесії 26.11: команди посадки, записані файли | 73 | 55 | 18 | — | — | — | — | — |
| `working-notes/` | робочі нотатки, скрипти й журнали порятунку 09–10.12 | 60 | 45 | 12 | 1 | — | — | — | 2 |
| `history-digest/` | витяги з історії: відповіді асистента, завдання агентам, записані файли, команди | 501 | 1 | 104 | 4 | 1 | 391 | — | — |
| `history-turns/` | кожен хід чату окремим файлом | 228 | — | — | — | — | 198 | — | 30 |
| `history-pages/` | ті самі ходи сторінками інструмента історії | 160 | — | — | — | — | 160 | — | — |
| (два файли в корені) | `README.md` і `EXCLUDED.txt` архіву | 2 | 2 | — | — | — | — | — | — |
| **Разом** | | **1813** | **326** | **561** | **17** | **124** | **749** | **3** | **33** |

Стани в `manifest-rescue-archive.tsv`:
- `lift` — піднято в `rescue-2026-12-10/`;
- `main`, `main-eol` — той самий вміст уже лежав у `main` (другий — з іншим кінцем файла чи пробілами в кінцях рядків);
- `dup` — той самий вміст, що у файлі, піднятому цим кроком під іншим шляхом (з пакета чи з іншої теки архіву);
- `commit-message` — текст є повідомленням названого коміту `main`;
- `git-history` — той самий вміст лежить в історії `main`, але не в нинішньому дереві (примітка називає blob);
- `version` — інша версія файла, який тримає репозиторій: проміжний стан коду, тесту, скрипта чи документа. Знайдено за шляхом, куди його писав чат, за єдиною такою назвою серед скриптів і схем цього чату або за спільними рядками (частка — у примітці; поріг 0,6). Не піднято за правилом 7 запиту: код і документи живуть у пакеті, проміжні версії — в історії чату;
- `draft` — чернетка файла, піднятого цим кроком (та сама назва, понад 0,6 спільних рядків);
- `history` — сира історія чату (нижче, «Що лишилось поза git»);
- `ignored` — не піднято: шлях, під яким файл мав би лягти, не бере `.gitignore` репозиторію (примітка називає правило); правила не обходили;
- `empty` — порожній файл (хід без тексту).

## Поза пакетом і архівом

Цього не було ні в пакеті, ні в архіві; зроблено тим самим чатом і піднято 10.12.2026.

| Файл | sha256 | Що це |
|---|---|---|
| `docs/handoff/dental-ct/claude-docs/plan-claude-docs-rev67-2026-12-10.md` | `4d38b7b055a6a46c7fa442541f877622b46af015703ab4648c9384bd0a675bd6` | Claude Docs «Сегментація й аналіз КПКТ — план розробки», ревізія 67, експорт у Markdown 10.12.2026 під рядком-штампом. План від 28.10.2026, застарів: специфікація модуля — `packages/dental-ct/docs/ct-analysis/`; sha256 тексту без штампа `fac467a8d7b48759e6a59b733c96e219b62a0faaf149601c26034be834a2a43f` |
| `docs/handoff/dental-ct/claude-docs/dpia-claude-docs-rev65-2026-12-10.md` | `9625c24c7cc91f87315008b2c897d039626007fb876b5700534999317b7963b1` | Claude Docs «DPIA: знімки КПКТ клініки для розробки dental-ct (DOC-26)», ревізія 65, експорт 10.12.2026 під рядком-штампом. Чернетка v0.3 від 05.11.2026, не підписана; називає контролера так, як його названо в документі, - повним іменем з по батькові (до підняття `main` називав власника без по батькові); sha256 тексту без штампа `46e038308e6f5022f1a7a0586f8cfb35fe7ab55f2b698e28d7c96d4b80ac2dbf` |
| `docs/handoff/dental-ct/reports/final-report-2026-12-10.md` | `701da38a26dce4faa0d25b2752ad2e71cac90fdda09549780401d4b33e79ad55` | звіт чату від 10.12.2026 за запитом від 09.12 (порятунок кешу, скіли), дослівно, під рядком-заголовком; sha256 тексту без штампа `079403ba41e5cd9273c14dfb2638022417dbb7e39cec996e0657da626e500edd` |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/inventory.py` | `4f8c7bf287df55a462578e1a389154f7cbd136d40ab6080f4621c7cf881fa951` | робочий файл підняття: перше порівняння теки з `origin/main` за вмістом (`git hash-object` проти `git ls-tree -r`) |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/triage.py` | `1a930744961f1f88a3378379f12f4359fae209a5ef1b6083b7729c58711aea0f` | робочий файл підняття: вирішує долю кожного файла пакета й архіву: порівняння з `origin/main` за вмістом, правила «версія файла репозиторію», стани обох таблиць; пише `plan.tsv` |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/stage.py` | `15d776d318b42a0b0f268abb3d6e3c792172054f1319d1140d2a8d33fc0e3c81` | робочий файл підняття: перша проба: копіює файли плану в окреме дерево, щоб перевірити назви, розміри й сторожа |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/build_manifest.py` | `cb28f6c4d9105bb8ce521c47b42bd23d927cc04fb9530fb9e9dc403e29b51330` | робочий файл підняття: складає цю теку й обидві таблиці з плану `triage.py` |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/package_rule_reading.py` | `b4e8811a06465626ffe4c100b96cc58ea52b5d2de1864c600c3078b6162d9ad7` | робочий файл підняття: читає файли правилом формулювань із тесту текстів пакета, не запускаючи й не змінюючи тест; з нього — розділ «Формулювання про дані» |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/personal_scan.py` | `203c74c8917295144a40ae231f695b7aafc89e508bd91d3e1c7a9960663cb237` | робочий файл підняття: рахує рядки з власними назвами, адресами й номерами за зразками з окремого файла; сам файл зразків не піднято - він і є переліком того, що шукали |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/decode_exports.py` | `40c463cb0b7a80f21606cf2d1df635e955ae7b9ba8f201472a5cf4f495ffc41f` | робочий файл підняття: розкодовує два експорти Claude Docs із відповіді конектора |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/artifact_vs_repo.py` | `50eed4d818b499f4b05df24408a3309a20356bf44136255d4da79c1fcfbe288b` | робочий файл підняття: порівнює опубліковану сторінку «Знеособлювач КПКТ» з `packages/dental-ct/tools/dicom-anonymizer.html` |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/ct_pointer_edits.py` | `e6fa6ac8d5e8b7600cf52ce765c6a0062ed1d0e2bcb605057a2fb8f279f2d2c2` | робочий файл підняття: точні заміни в трьох документах `packages/dental-ct`, що вказують на цю теку (коміт `ct:`) |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/note_update.py` | `18f63509ff27a9079350150285afeaeb132b16b5de0355d75da3b8681930f3bf` | робочий файл підняття: точні заміни в нотатці Проєкту `claude/ct-segmentation.md` |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/run_checks.sh` | `5c25f8a13c7d72100cca829dd34784689718f3fed717f939b610cc7e8cfda593` | робочий файл підняття: перевірки без запису: сторож, гуки коміту, правила `.gitignore`, два сканери |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/cache_pass.py` | `f396772839456d95071dfb61cb257b190ab36d653d3e7baf920413c0ba5fe447` | робочий файл підняття: кеш сесії поза архівом: що з нього піднято і перелік того, що лишилось тільки в кеші |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/assemble_more.py` | `b4df976b0d2e2354659f0118970ca495a36f97bb478ce3477111d3d281344611` | робочий файл підняття: збирає файли останніх кроків (звіт, файли кешу, підготовлений перенос, нотатки) і пише факти для `build_manifest.py` |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/facts.json` | `26ba97589645fc506ee5fc82d476a8325ebadcc2fdc49e3a459eb833a51ba5aa` | робочий файл підняття: факти, з якими `build_manifest.py` склав теку востаннє: шляхи кешу сесії, архіви з sha256, описи файлів |
| `docs/handoff/dental-ct/lift-2026-12-10/tools/skill_text_edits.py` | `bc990674b7cdd6290a84c372cb4f61acd75c3dbff64d5ba807fcb92c20ce26b5` | робочий файл підняття: перенос скілів, правки руками після скрипта переносу: точні заміни у двох скілах і в README архіву чату |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/plan.tsv` | `a01f75b29847c289c05108eaad1b9cabaf64311bf551a63e8d7727fecaa4ee22` | робочий файл підняття: план `triage.py`: рядок на кожен файл пакета й архіву - джерело обох таблиць |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/checks-commits-1-2.txt` | `54d50ff64a78dcf2211bc4dd5cf81aed993db3471c4cdd0ad24f73a921d3f50b` | робочий файл підняття: перевірки без запису перед першими двома комітами: сторож, гуки, `.gitignore`, два сканери |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/ct-static-rules.txt` | `c76224fb11b106a3e04f09618f8ac8049cb5e9073725888cd801b066a472e3a7` | робочий файл підняття: чотири файли тестів пакета, що читають документи, на дереві з обома комітами (підсумкового рядка pytest у журналі немає: 358 passed, 2 skipped - за рядками поступу) |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/root-tests-with-handoff.txt` | `fdcccd5471f9d9bae9dabd7f8fd20de5d93dc60c230d09c975a931db452492bf` | робочий файл підняття: тести репозиторію, перший прогін: `main` @ `8766beb` і тека (374 файли) |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/root-tests-final.txt` | `34ea784bed6678d01d83293ee9eb9ce72a44dc0d2be03719be857648396276d2` | робочий файл підняття: тести репозиторію на дереві перших двох комітів: `main` @ `5c0210b`, тека (378 файлів) і три документи пакета |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/push-and-verify-1.txt` | `dc46deb8c869681b6c82a518a5b37bdb97a171b2aa7967480997902067853bbc` | робочий файл підняття: ребейз, пуш перших двох комітів і звірка таблиць з `origin/main` |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/checks-commit-3.txt` | `492541dbdadabea378ed46f0fdeafbdce4e2bddbecbeb7d4e7731be0237681b0` | робочий файл підняття: перевірки без запису перед третім комітом (43 файли): сторож, гуки, `.gitignore`, два сканери |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/root-tests-report-commit.txt` | `dad7c3badf95f8fdc28884b8b3eb564a70a1d64cdcf4efd89eae3936968b18e7` | робочий файл підняття: тести репозиторію на дереві третього коміту: `main` @ `60091c1` і 43 файли |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/push-and-verify-3.txt` | `d20aecd82a6fd702a154f78ab921206c55cf977d95592cf15508617e6fe25ef1` | робочий файл підняття: звірка таблиць із третім комітом, ребейз на `887ad3b`, пуш і звірка з `origin/main` @ `62eecb6` |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/root-tests-after-push.txt` | `421a8a7fcfa4b43dfb5e8d3dceb911c4a6024909b437e867181e41cd9c962c5a` | робочий файл підняття: тести репозиторію на запушеному дереві `62eecb6` |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/checks-commit-4.txt` | `41103addbf140d7158de66fcbc7ca9a99086c756cfe7fbf0e52be4d808ea159b` | робочий файл підняття: перевірки без запису перед четвертим комітом (11 файлів): сторож, гуки, `.gitignore`, два сканери |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/root-tests-commit-4.txt` | `b7ffe802074e2aefe60e09bb17bf637148c5fc03f8259b1746b54d4dd1a4a20a` | робочий файл підняття: тести репозиторію на дереві четвертого коміту: `main` @ `62eecb6` і 11 файлів |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/push-and-verify-4.txt` | `0e3a397a4a4cadb8eab4493065d60d668fa6f2ae4ff7539ba5ed161a5d32dee3` | робочий файл підняття: звірка таблиць із четвертим комітом, ребейз на `3148418`, пуш і звірка з `origin/main` @ `d577b9a` |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/root-tests-after-push-4.txt` | `f638515094452c8d7e6071dc0b2114145bfbedea0a9c7ae539e23be6b545735d` | робочий файл підняття: тести репозиторію на запушеному дереві `d577b9a` |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/skills-move-checks.txt` | `b4d1c7cfb94ebd2a91ee216618ee3388329497e72a946f56f607ea002e8c67c0` | робочий файл підняття: перенос скілів: лінт двох скілів, розбір їхніх скриптів, тести скілів і сторожа на дереві з переносом (`main` @ `a54757c` і 28 файлів) |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/skills-move-tests.txt` | `ba3190245dbbcc2e9a3350348e1f9ba581bd303e0cef6b2ecfc14ee89368ac0e` | робочий файл підняття: перенос скілів: `state.sh`, тести документів пакета й тести репозиторію скриптами гейту з нового місця, на тому самому дереві |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/skills-move-static-1.log` | `ccf6f5631e6d4ad01e93be24d7d35dd8b270ac8b88f9ba622de559392d35e864` | робочий файл підняття: журнал `files.sh` того прогону: чотири файли тестів пакета, що читають документи |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/skills-move-root-1.log` | `e0e3b2ee2a0f3fe2521e94bcf77f4d44cd01c1dc0a4ba7cf7b1317e1b8e29445` | робочий файл підняття: журнал `root_tests.sh` того прогону: тести репозиторію |
| `docs/handoff/dental-ct/lift-2026-12-10/logs/checks-commit-skills.txt` | `8672ee5074e962415b1008140b9431cf6ffb00112617196e0bc7b75562103dbf` | робочий файл підняття: перевірки без запису на файлах двох комітів переносу (`2c5c925`, `8be2def`) після ребейзу на `a2b7dea`: сторож, гуки, `.gitignore`, старі назви в живих файлах, тести скілів, лінт |
| `docs/handoff/dental-ct/lift-2026-12-10/README.md` | `46048ce6b7086f1cc1e4bec48ef20c0297feaf609fd2a685e40dba73d9414d89` | опис теки з робочими файлами підняття |
| `docs/handoff/dental-ct/verify_manifest.py` | `1d7277ff214c909d31644814e6603b84185f674e6d5891523a403d98e22aa9d7` | перевірка обох таблиць проти коміту; написана для звірки після пушу |
| `docs/handoff/dental-ct/report-2026-12-10.md` | `963422c43f6aa7e984d2e02535a13cc0885cade50b2b325878bae3946c332e80` | звіт про це підняття в порядку запиту, з готовими рядками для спільних файлів |
| `docs/handoff/dental-ct/cache-files-2026-12-10.sha256.txt` | `3f469219891e2d3355f394bbed37004a3a3114154b33003d76356d1463599250` | перелік файлів кешу сесії, яких немає в git: sha256, розмір, шлях; клони й пробні дерева названо групами |
| `docs/handoff/dental-ct/lift-2026-12-10/cache-lifted.tsv` | `e772823bbc4181435a0058e645c4054ca431a85bea3acf0d1e98a096e2a5aa20` | короткий перелік файлів кешу поза архівом порятунку і що з кожним: піднято, вже в git, повідомлення коміту, інша версія |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/build/values.json` | `028f17f6a7c05f7e7cdbe0fcc244e528775901fd5aa74d69d33b862709c7c82f` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/build/values.json`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/final2/texts-early.log` | `bfef7608842261ce8782c4088d638d9fce0c4b55f68e5749e80aa55c030d6311` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/final2/texts-early.log`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/final3/root-1.log` | `f2005cea931cf135cb61c5d58608808c667962c7826875193ed6a3f9fde31cc0` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/final3/root-1.log`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/final3/static-1.log` | `955ed67e26aa897f8e3de5c15816de28bd3ed5b728ea37cd145c12bac792b7d4` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/final3/static-1.log`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/final4/root-1.log` | `4f70a45b5000290dac7aa1ff820583498a452e0547aad590b0191fb48b5f7ef5` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/final4/root-1.log`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/final4/static-1.log` | `c0c2ea1395f68f418a8ab7889dc0a35cd5a9de0875c19cb3456f2138a7e21b04` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/final4/static-1.log`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/inventory/repo_blobs.tsv` | `79d7f7906b41db064ab0d63893e9d68748a9d4721d28da915ea5f4d4b8b26838` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/inventory/repo_blobs.tsv`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/inventory/scratch_files.tsv` | `3333bca28876d78a365710e3d151d038106f08d1107ea5c61fd618d9ce8e5374` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/inventory/scratch_files.tsv`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/mut_demo/log.jsonl` | `98d3fccca231c06c4baef9e4db17b9d22f29f8d94234cb4c839e9fef80a739bc` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/mut_demo/log.jsonl`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/port.log` | `1e3662e914c19861889368176e3ba85dd4ffc15d1cdb7b1ec8ed5fec814c00be` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/port.log`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/report-draft.md` | `8bfe9f8257b2688d23e58d19cafc26b0b53b07433ec9d9be2b680f6e31875629` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/report-draft.md`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/sandbox2.compare.txt` | `1ffb18fa130b813858a0378c2e5db82c2bd02c7618972bb9f5b6b48a722f97b4` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/sandbox2.compare.txt`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/sandbox2.seeds.txt` | `f44edca17c3764dd989451dbae098831b2e521bb4131f36699042b967ed0c34d` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/sandbox2.seeds.txt`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/sandbox2.seg1.out` | `1d8187923525af85a916d370cc9922d1549143b17d498682cc7561c75530be4e` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/sandbox2.seg1.out`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/sandbox2.seg2.out` | `00a1d31463a77fcb8e1d8e8c786f6d36d201b5526dbb702aaa603b5e6f53a269` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/sandbox2.seg2.out`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/sandbox2.seg3.out` | `1d54832f1228aba66d826c37131eb2e478a9f2f81a09107a5793afda584b6978` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/sandbox2.seg3.out`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/sandbox_replay.py` | `161f211e95f45d0283a7034c2ad2b835489cf386f2b5c3c477dd0f018349b0ff` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/sandbox_replay.py`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/sandbox_run.out` | `b306b72433e7e4b264a10ca89cf31effd1d92c1d0df214da856ed6ec93fcd4ed` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/sandbox_run.out`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/show_replies.py` | `7b0bf4ecc62ef3c14d8d7ebf9ea33ee3ab0a30585017706ca37176d3b3174026` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/show_replies.py`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/rescue/uv-sync.log` | `c0c43545e47e5cf72e2310e48229dff1d0314377e7140897f6c1b2d21bc094c4` | файл кешу сесії поза архівом порятунку (`<scratch>/rescue/uv-sync.log`) |
| `docs/handoff/dental-ct/lift-2026-12-10/cache/skills/apply_shared_additions.py` | `e017e1a9302bdce15e9d269c5a45258b8ccbe406f14849195eaa7ce95c433372` | файл кешу сесії поза архівом порятунку (`<scratch>/skills/apply_shared_additions.py`) |
| `docs/handoff/dental-ct/lift-2026-12-10/prepared/README.md` | `8dd0be3b8063b8f2a74ebbce242d344bb13844b126b0dd6031f87db90b00ee88` | перенос двох скілів модуля в `.claude/skills/`, підготовлений і застосований 10.12 на слово користувача: що зробив скрипт, що зроблено руками, що лишилось зведеному кроку |
| `docs/handoff/dental-ct/lift-2026-12-10/prepared/prepared-skill-move.sh` | `0eccac920914a537c67163163ab1e4e28c886972e99cffef4491dac9102379ab` | скрипт переносу, як його запущено: два `git mv`, заміна назв і шляхів, зміна тесту; нічого не комітить |
| `docs/handoff/dental-ct/lift-2026-12-10/prepared/tests-test_ct_skills.py.diff` | `321b84169302e993851e37a241f743d0265b293886a00dea7817c53710bc3608` | зміна `tests/test_ct_skills.py`, яку застосував скрипт переносу |
| `docs/handoff/dental-ct/lift-2026-12-10/prepared/trial-log.txt` | `30bb4d0c2a4500f9eb5cfd725200674148592516ecdbfd9fc9a7be793d134d03` | проба скрипта переносу на окремому дереві `main` @ `60091c1`: тести скілів, перевірка назв, ті самі тести без зміни тесту |
| `docs/handoff/dental-ct/lift-2026-12-10/prepared/trial-log-main-cbb7b66.txt` | `8ab0683575007f42c9e63737e575d899f6d2c4ffe6ff3e16d4726d2288cfee63` | проба скрипта переносу ще раз, на окремому дереві `main` @ `cbb7b66`, після переносу скілів чату «фото» |
| `docs/handoff/dental-ct/lift-2026-12-10/PROGRESS.md` | `e119f179261974b7be59e545fdb1e3c36693b486988e267511a849c0c7f65084` | робочі нотатки чату за 09-10.12 цілком, разом із цим підняттям; `rescue-2026-12-10/working-notes/PROGRESS.md` - їхній стан на час архіву |
| `docs/handoff/dental-ct/manifest-rescue-archive.tsv` | `00fce9309839dee3691c811b41e3a6f07eee66e2985f26e815c36c3d6516b07f` | таблиця архіву порятунку, файл за файлом (розділ «Архів порятунку») |

Опублікований артефакт «Знеособлювач КПКТ» (`https://claude.ai/artifact/19bXfGy9mLZ4kyE6CSZEWx`) — це код: він живе в `packages/dental-ct/tools/dicom-anonymizer.html`, і копії тут немає. 10.12.2026 сторінка артефакта збігалася з файлом `main` знак у знак (28 984 знаки).

## Формулювання про дані

Файли цієї теки з формулюваннями, яких правило формулювань пакета не пропустило б у `packages/dental-ct` (п. 2 розділу «Спершу прочитайте»). Число — скільки таких формулювань у файлі; рахував `lift-2026-12-10/tools/package_rule_reading.py`.

| Файл | Формулювань |
|---|---|
| `docs/handoff/dental-ct/00-zmist.md` | 1 |
| `docs/handoff/dental-ct/01-pasport.md` | 1 |
| `docs/handoff/dental-ct/04-baza-znan.md` | 1 |
| `docs/handoff/dental-ct/05-materialy/reports/final-report-2026-11-26.md` | 1 |
| `docs/handoff/dental-ct/06-uroky.md` | 1 |
| `docs/handoff/dental-ct/claude-docs/dpia-claude-docs-rev65-2026-12-10.md` | 6 |
| `docs/handoff/dental-ct/claude-docs/plan-claude-docs-rev67-2026-12-10.md` | 2 |
| `docs/handoff/dental-ct/rescue-2026-12-10/held-back-from-repository/docs-ct-analysis-build/p2/requirements.py` | 2 |
| `docs/handoff/dental-ct/rescue-2026-12-10/held-back-from-repository/docs-ct-analysis-build/p4/_need.md` | 2 |
| `docs/handoff/dental-ct/rescue-2026-12-10/held-back-from-repository/docs-history/development-prompt-2026-10-30.md` | 4 |
| `docs/handoff/dental-ct/rescue-2026-12-10/held-back-from-repository/docs-history/review-prompts/t078-093__Independent-review-of-age-rules.md` | 2 |
| `docs/handoff/dental-ct/rescue-2026-12-10/held-back-from-repository/docs-history/review-prompts/t091-055__Independent-review-of-audit-stage-1.md` | 9 |
| `docs/handoff/dental-ct/rescue-2026-12-10/held-back-from-repository/docs-history/review-prompts/t091-154__Recheck-of-audit-stage-1-fixes.md` | 4 |
| `docs/handoff/dental-ct/rescue-2026-12-10/held-back-from-repository/docs-history/user-answers/turn-077-unverified-age-brief.md` | 2 |
| `docs/handoff/dental-ct/rescue-2026-12-10/held-back-from-repository/docs-history/user-answers/turn-088-units-row-device-rows.md` | 1 |
| `docs/handoff/dental-ct/rescue-2026-12-10/held-back-from-repository/docs-history/user-messages-verbatim.md` | 1 |
| `docs/handoff/dental-ct/rescue-2026-12-10/history-digest/replies.md` | 10 |
| `docs/handoff/dental-ct/rescue-2026-12-10/rebuilt-files/files/SCR/audit/final_report_draft.md` | 1 |
| `docs/handoff/dental-ct/rescue-2026-12-10/rebuilt-files/files/SCR/audit/mutants_stage1.py` | 15 |
| `docs/handoff/dental-ct/rescue-2026-12-10/rebuilt-files/files/SCR/audit/round2/mutants_r2.py` | 25 |
| `docs/handoff/dental-ct/rescue-2026-12-10/rebuilt-files/files/SCR/audit/round2/record.py` | 12 |
| `docs/handoff/dental-ct/rescue-2026-12-10/rebuilt-files/files/SCR/commit_age_ct.txt` | 2 |
| `docs/handoff/dental-ct/rescue-2026-12-10/rebuilt-files/files/SCR/p2/requirements.py` | 2 |
| `docs/handoff/dental-ct/rescue-2026-12-10/rebuilt-files/files/SCR/projdoc_evening.md` | 1 |
| `docs/handoff/dental-ct/rescue-2026-12-10/rebuilt-files/files/home/claude/.project_sync/ct-analysis.md` | 1 |
| `docs/handoff/dental-ct/rescue-2026-12-10/rebuilt-files/files/home/claude/ct-segmentation.md` | 3 |
| `docs/handoff/dental-ct/rescue-2026-12-10/working-notes/build-scripts/update_notes.py` | 2 |
| `docs/handoff/dental-ct/rescue-2026-12-10/working-notes/build-scripts/update_notes_2.py` | 2 |
| `docs/handoff/dental-ct/rescue-2026-12-10/working-notes/run-logs/texts-offenders.txt` | 140 |

## Що лишилось поза git

- **Сира історія чату.** 749 файлів архіву, 34 МБ: ходи чату у трьох виглядах (`history-turns/`, `history-pages/`, більша частина `history-digest/`). Не піднято: це сам чат із кожним викликом інструмента й кожним виводом, а не його результат; сканер бачить у такому тексті лише вигляд рядків, не зміст (кореневий `CLAUDE.md`, п. 4); два файли більші за 1 МБ. Зміст зведено в `packages/dental-ct/docs/history/chat-table.md` і `user-messages.md`, відповіді асистента користувачу за всі ходи — `rescue-2026-12-10/history-digest/replies.md`. Лежить у самому чаті й в архіві `kt-chat-rescue-2026-12-10-v2.zip` (вкладення чату). sha256 кожного файла — у `manifest-rescue-archive.tsv`.
- **13 файлів, яких немає і в архіві.** Ходи 60, 67, 69 і 74 у трьох виглядах і відновлений із них давній `tests/test_anonymize.py`: у них є рядки, схожі на номер картки з часом скану, а в ході 60 — на номер телефону. Перелік — `rescue-2026-12-10/EXCLUDED.txt`. Лишаються тільки в самому чаті.
- **Інші версії файлів репозиторію** — 124 файли архіву і один файл пакета (стани `version` і `draft`). Лежать в архіві; чинні версії — у репозиторії за шляхом із таблиці.
- **Не бере `.gitignore`** — 3 файли архіву: `rebuilt-files/files/SCR/audit/runs/queue.sh`, `rebuilt-files/files/SCR/audit/runs/queue2.sh`, `rebuilt-files/files/SCR/audit/runs/queue3.sh`. Правило `runs/` тримає поза git прогони тренувань; теку з такою назвою мав і робочий каталог аудиту. Правила не змінено й не обійдено, тож ці файли лежать лише в архіві.
- **Архіви** — сім файлів, вкладення чату; git архівів не бере (`docs/architecture.md`, Data and weights):

| Файл | Байтів | sha256 | Що це |
|---|---|---|---|
| `dental-ct-audit-17-11-package.zip` | 537 537 | `e825e86c4ea83bfddbe98fde7966a311706b8c1693306da166aa0a583439a1b5` | пакет перенесення від 04.12; розгорнутий тут |
| `kt-chat-rescue-2026-12-10.zip` | 12 369 942 | `e26c75ead39019ab7a1e41f4a7c089ef4b2e7dddbd8fe20137f7516eb091f44e` | перший архів порятунку від 10.12; його замінив другий |
| `kt-chat-rescue-2026-12-10-v2.zip` | 12 541 898 | `d737b2637c12c5db7742ff32d1131506b834cbe844c7dfaecb9c3ca0ce686675` | архів порятунку від 10.12; розібраний тут, поза git із нього лишилась сира історія |
| `dental-os-ct-module.skill` | 37 801 | `e851b8cb1b36174114de34ef1676076ab606298df8b63f9dd5d6b82c21549e79` | файл скіла під старою назвою, зібраний 10.12 з `main` @ `bc268aa` скриптом `skills/dental-os-handover/scripts/pack_skill.py`; після переносу скілів застарів |
| `dental-os-stage-gate.skill` | 37 280 | `85332c2c6bcc3c58df3dcadd2a406ec4129f3389b8c15e3e63ee2430c5b8e26a` | те саме: стара назва, після переносу скілів застарів |
| `dental-os-independent-review.skill` | 50 864 | `b01d831e3041b0cb3f07d7a0a46ea1d4fc4304687b00130cb81399a22ff5be8b` | спільний скіл, зібраний 10.12 з `main` @ `bc268aa` тим самим скриптом; рядки про dental-ct у ньому називають два скіли модуля за старими назвами |
| `dental-os-handover.skill` | 57 139 | `24300fb772563064e6f66d9c1395da49bced1c81f1c8a69a4e0692a05b50b65c` | спільний скіл, зібраний 10.12 з `main` @ `bc268aa` тим самим скриптом |

- **Кеш сесії.** Із файлів кешу, яких не взяв архів порятунку, піднято 21 (`lift-2026-12-10/cache/`; що з кожним файлом короткого переліку - `lift-2026-12-10/cache-lifted.tsv`). Решту, чого немає в git, - 46 файлів - названо з sha256 у `cache-files-2026-12-10.sha256.txt`: ранні чернетки скілів, копії нотаток Проєкту, чотири сирі читання історії, оригінал скрипта з назвою міста, попередній стан робочих нотаток. Клони репозиторію, пробні дерева, згенеровані виходи фантома й розгорнуті архіви (51 тек, 70822 файлів) названо там групами: нового в них немає. Кеш зникає разом із сесією.
- **Журнал сесії.** У ньому можуть бути особисті дані; лежить у кеші сесії.

Змінено під час підйому:
- `docs/handoff/dental-ct/rescue-2026-12-10/working-notes/build-scripts/assemble_history.py` — назву міста клініки замінено на `[ПРИХОВАНО]` у двох рядках; решта дослівно
- у 57 файлах з піднятих кінець файла вирівняно до одного переводу рядка — так само, як це зробив би гук `end-of-file-fixer` під час коміту. Для файлів пакета sha256 після цього названо в їхньому рядку, для файлів архіву — у стовпці `repo_sha256`.

## Розбіжності з `main`

- Знімок розділу «Стан» із пакета (`05-materialy/records/README-dental-ct-section-Stan-2026-11-26.md`) слово в слово лежить у README комітів `c2643df` і `8cd8ea9`; у `main` розділ той самий, крім рядка заголовка. Розбіжності немає.
- Копій коду пакета репозиторію в пакеті перенесення немає. Усі 213 файлів пакета, що вже лежали в репозиторії (докази, записи гейтів, скрипти, чотири блоки), збігаються з `main` за вмістом.
- Документ Claude Docs «Сегментація й аналіз КПКТ — план розробки» досі тримає розділ «Протокол даних клініки» в редакції від 28.10. У репозиторії цей протокол замінено (`packages/dental-ct/docs/data-protocol.md`); сам документ цей чат не змінював.

## Зведеному кроку

Готові рядки для спільних файлів - `claude/index.md`, кореневий `CLAUDE.md`, `docs/architecture.md`, речення для кореневого `README.md` - у `report-2026-12-10.md` цієї теки, розділ 5. Два скіли модуля перенесено в `.claude/skills/` 10.12 на слово користувача, разом зі зміною `tests/test_ct_skills.py` і двох рядків кореневого `README.md`; запис переносу й те, що після нього лишилось зведеному кроку, - `lift-2026-12-10/prepared/` (спершу його `README.md`).

## Чинне стартове повідомлення

```text
Продовжуємо модуль dental-ct (КПКТ).

Що зроблено:
- Аудит від 17.11.2026 закрито: етапи 1–6 на main — 460fc74 (етап 1), c2643df / 4d76870 / 8cd8ea9 (етапи 2–6).
- Записи гейтів і докази — packages/dental-ct/docs/reviews/.
- 09–10.12.2026: архів чату розробки, скрипти збірки таблиць фаз 1–4, скіли й пакет перенесення — у репозиторії
  (packages/dental-ct/docs/history/README.md, docs/handoff/dental-ct/MANIFEST.md).
- Модель не навчена, под не запускали, знімків клініки не торкались.

Що відкрито:
- Мої рішення Л-1…Л-8 (нотатка Проєкту claude/audit-dental-ct-2026-11-17-part3.md, розділ 9). Л-2 зроблено за (а),
  Л-6 — обережно (канали не показуються), Л-3 відкрите.
- Питання з розділів «Відкрите після етапу» записів гейтів.
- P1-09: S-INT і фаза 4 — продуктовий под не запускати. P2-02: передбачення шарами на nnU-Net.
- Запис про дозвіл ToothFairy3 у docs/licences.md. Сім службових гілок аудиту.
- План ризиків: валідатор фази 3 дає три помилки (H35, R-REV-04, BT-78).

Як працюємо: за інструкціями Проєкту й кореневим CLAUDE.md; процедури — скіли ct-module і ct-stage-gate (`.claude/skills/` у репозиторії: сесія з підключеним репозиторієм бачить їх сама);
незалежний огляд — скіл dental-os-independent-review.

Перший крок:
- Підключи soloveeej/dental_os і роби перші дії за скілом модуля.
- Коротко скажи, що бачиш, і дай мені Л-1…Л-8 з варіантами й рекомендацією, щоб я відповів.
- До моєї відповіді коду не змінюй.
```
