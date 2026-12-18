# Пакет перенесення чату розробки dental-seg — маніфест

Ця тека — пакет перенесення чату розробки `packages/dental-seg` (чат «stl»), розгорнутий із zip у текстові файли. Zip із чату більше не потрібен: кожен його файл або лежить тут, або вже був у репозиторії з тим самим вмістом, або названий нижче з причиною. Коду, вимог і стану модуля тут немає: стан — у `packages/dental-seg/docs/STATUS.md`. Де маніфест каже «вже був» чи «відрізняється», чинний — файл репозиторію.

## Звідки

| | |
|---|---|
| Чат | «stl», чат розробки `packages/dental-seg` (01.11–10.12.2026); його сесія — `https://claude.ai/code/session_01FE4eWX8MSok5xqPjUmbvdK` |
| Пакет | `dental-seg-paket.zip`: 245 721 байт, sha256 `0802bd20d0fdd69d4cb06a999f50d1bd2140310f56cebdeed8dda30a26d3bd96`, 30 файлів. Зібрано 04.12.2026 за запитом на вісім блоків (дослівно — `skills/dental-os-handover/references/request-2026-12-04.md`) |
| `main` на момент збирання | останній коміт пакета dental-seg — `81c5cfd` (25.11.2026): так записано в `01-pasport.md`. Вершини `main` пакет не записав; за датами комітів це `5eccc41` (02.12.2026) |
| Піднято | 10.12.2026 за запитом користувача від того ж дня. Текст запиту байт у байт лежить у `docs/handoff/dental-tmj-mri/request-2026-12-10.md` після рядка-коментаря (чати отримали той самий запит; sha256 вкладення цього чату — `4fe25c8647f2a2f32a311a5cf74b309aa1e0b17bc93b8a1ae2769e1e9e61e3ae`), тому тут його не повторено. Вміст порівняно з `main` @ `dd6cacd` |
| Звіт | `report-2026-12-10.md` у цій теці: що не піднято й не перевірено, коміти, готові рядки для спільних файлів |
| Як перевірити | `git fetch origin main && python3 docs/handoff/dental-seg/verify_manifest.py . origin/main` |

## Спершу прочитайте: що змінилося після 04.12

Блоки збережено як є, тому частина їхніх слів застаріла. Правду про стан кажуть файли пакета `packages/dental-seg`: `docs/STATUS.md`, `docs/decisions.md`, `KNOWN_ISSUES.md`.

1. **«Чого я не бачу» в `00-zmist.md` застаріло.** 04.12 чат бачив лише кінець розмови. 09.12 історію чату прочитано цілком, 107 ходів: `packages/dental-seg/docs/history/chat-inventory-2026-12-09_uk.md` — вкладення з sha256, відповіді користувача дослівно, що куди перенесено.
2. **Скіли.** `03-skily/` — сім скілів у вигляді від 04.12. Це запис, а не живі скіли: 09–10.12 їх зведено в три чинні, які тричі читав агент без контексту чату. Де що тепер — розділ «Скіли».
3. **Посилання `05-materialy/<файл>` у блоках.** Копій документів репозиторію сюди не піднято: кожна лежить у репозиторії за шляхом із таблиці «Файли пакета». Дві копії, `STATUS.md` і `decisions.md`, — це файли, якими вони були на коміті `81c5cfd`; чинні новіші.
4. **Стартове повідомлення.** `08-startove-povidomlennia.md` описує стан на 25.11. Чинний текст — у кінці цього файла.
5. **Документи Claude Docs.** 04.12 чат не бачив, що робилося в документах Claude Docs (`00-zmist.md`). 10.12 усі три відкрито й експортовано: `packages/dental-seg/docs/history/claude-docs/`. Знахідка — там само, в `README.md`: план фази 2 у Claude Docs зупинився на 6.11 і називає два рішення того дня G-36 і G-37, а в репозиторії з 8.11 це G-38 і G-39. За рішенням користувача (G-62) 10.12 у документ додано примітку про це вгорі, ревізія 19; експорт — ревізія 18, до примітки.
6. **Стан.** Хеші `main`, числа тестів і перелік відкритого в блоках — на 25.11–04.12. Після того додано збирач архіву коду для пода й скрипти розборів (D-92), теку `docs/history/` і скіли. Поведінка продукту не змінилась. Результатів пода 2-5 і тесту клініки на справжніх сканах чат не отримував.
7. **Ваги.** `00-zmist.md` каже, що ваг у сесії немає. Тепер їх розкладає `skills/dental-os-seg/scripts/restore_models.py` з архівів користувача, звіряючи sha256 з `models/registry.yaml`.

## Файли пакета

Стан:
- **піднято** — файл лежить у цій теці з тим самим sha256;
- **вже був** — у репозиторії вже лежав файл із тим самим вмістом (порівняно `git hash-object` із `git ls-tree -r`); копію не піднято;
- **відрізняється** — копія документа репозиторію, яка відрізняється від чинного файла (п. 3 вище); копію не піднято, чинний — файл репозиторію.

Разом 30: піднято 15, вже було 13, відрізняються 2.

| Файл пакета | sha256 | Стан | Де в репозиторії |
|---|---|---|---|
| `00-zmist.md` | `5e690f0d7da89ec672a1659dbba4d74beff36bf285034aa29972f5843af41931` | піднято | `docs/handoff/dental-seg/00-zmist.md` |
| `01-pasport.md` | `1338f0b9beaba2d38a1ba3c2c759c659350b9421e39c12466a7f28651845da8d` | піднято | `docs/handoff/dental-seg/01-pasport.md` |
| `02-instruktsii-proiektu.md` | `b3fe51a631e20745a86aaf45b032a28d8e0f62710dddcca117e5cb4676f256d7` | піднято | `docs/handoff/dental-seg/02-instruktsii-proiektu.md` |
| `03-skily/dental-os-commit-push/SKILL.md` | `d70d7083a5d54538b2771a5b12cfa10eca3c6ec43ad93f9d26272dd4bf3ffc99` | піднято | `docs/handoff/dental-seg/03-skily/dental-os-commit-push/SKILL.md` |
| `03-skily/dental-os-project-note/SKILL.md` | `900a904143a2dfbfcea7eaa0132a31e01779971bc11fcef415d3bd01aa566c9e` | піднято | `docs/handoff/dental-seg/03-skily/dental-os-project-note/SKILL.md` |
| `03-skily/dental-seg-audit-fix/SKILL.md` | `250ae1476557ee585f9d11a14704b0688a2c9cbc0b182f1ea3b0a0e687e1975a` | піднято | `docs/handoff/dental-seg/03-skily/dental-seg-audit-fix/SKILL.md` |
| `03-skily/dental-seg-clinic-test/SKILL.md` | `cac4859e52502ac9c7bbd425112f710e229abb9b1f9f5c7dd21e4e419d86e691` | піднято | `docs/handoff/dental-seg/03-skily/dental-seg-clinic-test/SKILL.md` |
| `03-skily/dental-seg-decision-record/SKILL.md` | `373e6bb404eb5df99e33568b99b88e8fccb61c06985d560b7ecbcc55cd754f2f` | піднято | `docs/handoff/dental-seg/03-skily/dental-seg-decision-record/SKILL.md` |
| `03-skily/dental-seg-pod-results/SKILL.md` | `0882efc7b23f694cabc1dff80e3d3de70bd57b05aaddf86249aeff3910c0d297` | піднято | `docs/handoff/dental-seg/03-skily/dental-seg-pod-results/SKILL.md` |
| `03-skily/dental-seg-pod-run/SKILL.md` | `cb6dbb964f4d681672460f03e573ab4471a629c70dc41b27b606a1815baf7209` | піднято | `docs/handoff/dental-seg/03-skily/dental-seg-pod-run/SKILL.md` |
| `04-baza-znan.md` | `8df88d1344ce751f8f1df5582af19f1eb73fead32aa1082fcafdfd7f9f32a191` | піднято | `docs/handoff/dental-seg/04-baza-znan.md` |
| `05-hotovi-materialy.md` | `6a305cd1bf1754913dd223503d2162e05eee9ef35234a88f951d96fa86510876` | піднято | `docs/handoff/dental-seg/05-hotovi-materialy.md` |
| `05-materialy/CLAUDE_dental-seg.md` | `37852828318c9a02effd1f7ff040c26bf1aecc3fe3574939371ee0f0a517105a` | вже був | `packages/dental-seg/CLAUDE.md` |
| `05-materialy/CLAUDE_root.md` | `c5c3b5b9d92f2a72008c7fc39ba8663b040205068ce467ab193d86ea7e785269` | вже був | `CLAUDE.md` |
| `05-materialy/GATE_phase0.md` | `a808be7892fd50500d89cfc4a3172f5ba2f49dc78e0a7b6189752a8dd76b00bb` | вже був | `packages/dental-seg/docs/phase0/GATE.md` |
| `05-materialy/KNOWN_ISSUES.md` | `c4146232d5a5bdaebec1808ec1a1dcee737efda86c0139b33e4f8ae81820a5ae` | вже був | `packages/dental-seg/KNOWN_ISSUES.md` |
| `05-materialy/PHASE0_REPORT_uk.md` | `29596b35f4e735f09fdb8f2f5fa5e59b42231be4206defb68fb16b8858b94af7` | вже був | `packages/dental-seg/docs/phase0/PHASE0_REPORT_uk.md` |
| `05-materialy/PHASE1_REPORT_uk.md` | `afa9ea66784fbde2124866b3d751839b8e98f3a8b788dd22209e36f8b6d97c1d` | вже був | `packages/dental-seg/docs/phase1/PHASE1_REPORT_uk.md` |
| `05-materialy/PLAN_phase2_uk.md` | `0f7f4c3d09a7f5bb952d34f37ba46edd635ba45bf5c35f2fb29f05580bb2d966` | вже був | `packages/dental-seg/docs/phase2/PLAN_uk.md` |
| `05-materialy/STATUS.md` | `9ce2462624d5d1c1f1586797c9afadd69628238d8dea9d127de3582c91f2c28a` | відрізняється | `packages/dental-seg/docs/STATUS.md` |
| `05-materialy/brief_dental-seg-prompt-v1.2.md` | `a37eed05a56a422ca47d379dc89e0923af16d36b52f48db8e5ff75d3eda86f85` | вже був | `packages/dental-seg/docs/brief/dental-seg-prompt-v1.2.md` |
| `05-materialy/clinic_test_uk.md` | `d7ea6dce4e5d006e4227e498674978ff09efa12c6c00f5164cedaee2d22bbc1c` | вже був | `packages/dental-seg/docs/phase2/clinic_test_uk.md` |
| `05-materialy/data-protocol_uk.md` | `997051fa8f2d94614215c6507b9c2cdff3526831ab3b68bc879e6b7dd2e9d4e5` | вже був | `packages/dental-seg/docs/data-protocol.md` |
| `05-materialy/decisions.md` | `12caba2fd85d7f766c1573ba85f27713ec06ef5df4a91b9d5cc11c14c8a95341` | відрізняється | `packages/dental-seg/docs/decisions.md` |
| `05-materialy/runpod_phase2_run5.md` | `adef1a1dde651348c20992fbfacb561b0d95c05d7ce87d33fccee4382fa4333f` | вже був | `packages/dental-seg/docs/runpod_phase2_run5.md` |
| `05-materialy/side_check_clinic_uk.md` | `0ccf3dea780f87e5d5915bfe4aa9e761a9bee311155f6587bea47c5b648eeeb5` | вже був | `packages/dental-seg/docs/phase2/side_check_clinic_uk.md` |
| `05-materialy/thresholds.md` | `6e49297c5ac4b1fdedbf27f4806a3cebc8d6369790c7ac2885da7f13165fefb7` | вже був | `packages/dental-seg/docs/thresholds.md` |
| `06-uroky.md` | `5a7d09fa1ef9997f0b87bfb61bb074b2f5c74ffcabf6da299e32ee243edac986` | піднято | `docs/handoff/dental-seg/06-uroky.md` |
| `07-vidkryti-pytannia.md` | `c55477a6b1b34209fe254c20c2bcdc8f37a3fe6551ac03d4f685c2b1042b04b7` | піднято | `docs/handoff/dental-seg/07-vidkryti-pytannia.md` |
| `08-startove-povidomlennia.md` | `b9fa7571b4ab3e1215e634599aeee8cd112cb2017db4dde9bcce650b41216bd2` | піднято | `docs/handoff/dental-seg/08-startove-povidomlennia.md` |

## Поза пакетом: що ще піднято 10.12.2026

Те, що чат зробив після 04.12 і чого ще не було в `main`. Документи й журнали пакета dental-seg пішли в його теку `docs/history/` комітом `seg:`; решта — у цю теку. sha256 — на день підняття.

| Файл | sha256 | Що це |
|---|---|---|
| `docs/handoff/dental-seg/report-2026-12-10.md` | `8b9c9bba50648400a5db91a0e84e59870ea4acf2a96d44c9c13688b9eff37786` | звіт про підняття: що не піднято й не перевірено, коміти, готові рядки для спільних файлів, команди з виводом |
| `docs/handoff/dental-seg/verify_manifest.py` | `e480a7426196e8688cadf1ce3f0bb3f1e5ace31ed9bacf844cc57479e71e80fe` | звіряє цей маніфест із комітом: кожен рядок обох таблиць |
| `docs/handoff/dental-seg/cache-files-2026-12-10.sha256.txt` | `af298e2eda4bd8d1b49b0cd4779662f9f5323c17a2b63916ef696df3ee3ef53c` | перелік файлів кешу сесії, що лишилися поза git: sha256, розмір, шлях (236 файлів) |
| `docs/handoff/dental-seg/extra/scan.py` | `90b1792ef3d5bfc410a2e4150d95520245b3f0591c58ed29e0617dcb405f302e` | скрипт чату від 04.12: перелік записів журналу сесії (ним складали пакет) |
| `docs/handoff/dental-seg/extra/tscan.py` | `654fecc292f2190ecaa6caefcca07aa4d232705d234d615bdd8c18908c361ad6` | скрипт чату від 09.12: перелік ходів журналу сесії |
| `docs/handoff/dental-seg/extra/inventory.py` | `fb8f1301b66b56875090e509999ef2db3d0de7a0568097132f52305d027e6120` | скрипт чату від 09.12: опис файлів кешу — розмір, sha256, вміст zip без розпакування |
| `docs/handoff/dental-seg/extra/zpeek.py` | `88940fadcbe52a1d8da646616258765292b592df70fa013753abdf76572327ac` | скрипт чату від 09.12: перелік вмісту zip без розпакування |
| `docs/handoff/dental-seg/extra/hdigest.py` | `78ec57b8c4a3153015a501e0f19ec4a8a9748eb5d7fbd500e2060ad2f10def28` | скрипт чату від 09.12: стислий виклад збережених сторінок історії чату |
| `docs/handoff/dental-seg/extra/hlean.py` | `e3dd63b161d3ec3a3fc9ffe607c8e1d32c7dca8b7bf328d714fedb0d40f04b11` | скрипт чату від 09.12: сторінки історії без довгих входів інструментів |
| `docs/handoff/dental-seg/extra/hlean2.py` | `c7eedcdacfcb062781e0b36a3aa0c81c9bf994eec2e8758ea37048a156bb9f38` | скрипт чату від 09.12: те саме для кінця чату |
| `docs/handoff/dental-seg/extra/hgrep.py` | `0c25c8c3d082a31e2afe4cd091b3be3c72d3b3993fa4ce5f9fa186ea053dc3e3` | скрипт чату від 09.12: пошук рядка в збережених сторінках історії |
| `docs/handoff/dental-seg/extra/hfiles.py` | `9ea2e4a1636bc3676d9dfc2506bbe05498047a4a7912c3247f43740bfaa7e898` | скрипт чату від 09.12: які файли чат створив поза репозиторієм, за історією |
| `docs/handoff/dental-seg/extra/hrecover.py` | `c0b687d2ea946b190a2ad9c37d7a14326d7a8daec5d52c0b8430f3f6b9cd7af3` | скрипт чату від 09.12: відновлення скриптів з історії чату (ним повернуто `docs/phase2/analysis_scripts/`) |
| `docs/handoff/dental-seg/extra/build_index.py` | `30e432298d8c223dc4bded93c166b67b98c43aded614226dbca1306f479ed68b` | скрипт чату від 10.12: ним оновлено `claude/index.md` Проєкту; уже застосовано, вдруге не запускати |
| `docs/handoff/dental-seg/lift-2026-12-10/README.md` | `c94c9edc6814de6ff32f0aa0307b8c1d449ad0c76568c0429aa39b7d7bd36135` | опис робочих файлів підняття 10.12 і що показала проба перенесення скілів |
| `docs/handoff/dental-seg/lift-2026-12-10/tools/make_manifest.py` | `b751792159a6e0dee82a7215a6f670d3669ef5788f77d4e291d1f353ef279b92` | програма, що записала цей маніфест |
| `docs/handoff/dental-seg/lift-2026-12-10/tools/pkg_compare.py` | `dbd04ba2e66d12892f3709d804b4e167b3931709fa06118d58e36a9645e5d705` | порівняння 30 файлів пакета з деревом `origin/main` за вмістом |
| `docs/handoff/dental-seg/lift-2026-12-10/tools/make_cache_list.py` | `b668a4b24d9f8a01e851644c8ebf9bc195a10cd1b6739443d47c5736dd1b77ab` | програма, що записала перелік файлів кешу |
| `docs/handoff/dental-seg/lift-2026-12-10/tools/compare_claude_docs.py` | `87cb215d1ac652ff41aeb541bfa668e97857780b91a3ec628154c0201f54dcfc` | порівняння експортів Claude Docs із документами пакета; читає лише репозиторій |
| `docs/handoff/dental-seg/lift-2026-12-10/tools/skills_move_trial.sh` | `23c46e1fac1ac750972b9191f9cf4b33375acd23618ec3a4ab0257069ec706fc` | проба перенесення двох скілів у `.claude/skills/` в окремому робочому дереві; нічого не комітить |
| `docs/handoff/dental-seg/lift-2026-12-10/tools/skills_move_test_edit.py` | `f027a8c023c03b65940ae789d2c52d73768fc6493e0045d1f46622e1c85b49f7` | правка `tests/test_seg_skills.py`, якої вимагає перенесення; застосована лише в пробі |
| `docs/handoff/dental-seg/lift-2026-12-10/logs/claude-docs-compare.txt` | `62054c33e52fd378f38efed8bfd80eb7b0dcdc8d5d7dd23d374549dfe6df1c0c` | вивід порівняння експортів Claude Docs 10.12 |
| `docs/handoff/dental-seg/lift-2026-12-10/logs/skills-move-trial.txt` | `edd4a6de01ccbc38fa6b9da248a19eed4ff73796cf26f44350b18fdc9973a353` | вивід проби перенесення скілів на `main` @ `8766beb` |
| `docs/handoff/dental-seg/lift-2026-12-10/logs/package-checks.txt` | `16188d6f269397fa358ea243ffc4c6ad544cc3b1ee3ff12924ed5cf8fb8ce43f` | тести пакета без torch, `build_docs.py` і самоперевірка схеми перед комітом `seg:` |
| `packages/dental-seg/docs/history/claude-docs/README.md` | `b7568742ca641342fa85b29a5f42cb61dae153e95a1cf5fd0dc201e2b8c4c472` | опис трьох експортів і що знайшло порівняння з файлами пакета |
| `packages/dental-seg/docs/history/claude-docs/plan-phase2-rev18-2026-12-10_uk.md` | `c04375b0e244392330906c99961000abba667ed0ab211f93f6d0c1f46dafdeaf` | Claude Docs «dental-seg — план фази 2», ревізія 18, експорт 10.12.2026 |
| `packages/dental-seg/docs/history/claude-docs/runpod-phase2-run1-rev6-2026-12-10_uk.md` | `7fb5e49566aafe94cbecb796c1a598f14c61bc1613dad9af46fedd95e2d02602` | Claude Docs «dental-seg — запуск пода 2-1», ревізія 6, експорт 10.12.2026 |
| `packages/dental-seg/docs/history/claude-docs/runpod-phase1-gate-rev25-2026-12-10_uk.md` | `1b4116c3d8cb8cc15fb8359f329a6ab2c22e9dabe8fa3ffc649e4a46d962a11e` | Claude Docs «Гейт фази 1 на RunPod», ревізія 25, експорт 10.12.2026 |
| `packages/dental-seg/docs/history/runs-2026-12-10/README.md` | `c6412be4f457b753a874f2748c2b749291bfe85b3a87e463ac3af389e4b32197` | опис журналів прогонів 9–10.12.2026 |
| `packages/dental-seg/docs/history/runs-2026-12-10/pod-script-trial-2026-12-09.txt` | `6cb19cf964db2ed7b66aa23ad79de3eaa68b2e7723befaa55b0bdd3a10f8d7dd` | пробний прогін скрипта запуску 2-5 на синтетиці (12 кроків, код 0) |
| `packages/dental-seg/docs/history/runs-2026-12-10/four-suites/summary.txt` | `dd1f3f568a112b203a877c36e537925d1f97c41313386be2e710c6d541229315` | чотири набори перевірок 10.12.2026: підсумок скрипта |
| `packages/dental-seg/docs/history/runs-2026-12-10/four-suites/notorch.txt` | `dd76cd9d6842d90168c6e464f37ae52a06cf18feb674f2df6c2421f4ccd74d98` | чотири набори перевірок 10.12.2026: тести пакета без torch (573 passed, 36 skipped) |
| `packages/dental-seg/docs/history/runs-2026-12-10/four-suites/torch.txt` | `6a5798209acb167b57651e19d1285a372165b6bbeda06434ea4445a8082f0513` | чотири набори перевірок 10.12.2026: тести пакета з torch і трьома моделями (613 passed) |
| `packages/dental-seg/docs/history/runs-2026-12-10/four-suites/root.txt` | `0a56d78fc6ef6000e1d556297b146b637713278e8568f28b857ce11750ead8bb` | чотири набори перевірок 10.12.2026: тести репозиторію (167 passed, 1 skipped) |
| `packages/dental-seg/docs/history/runs-2026-12-10/four-suites/docs.txt` | `916b0aed5c452c8f1e0e237455c01fc3ea8d1b8ab9cefdff3856f3f5fcb20664` | чотири набори перевірок 10.12.2026: `build_docs.py` (all checks passed) |
| `packages/dental-seg/docs/history/runs-2026-12-10/four-suites/schema.txt` | `77fc1ae34215e194248ea75ae411d10d87e1c17d5c2af03b1f9558dd80621ee6` | чотири набори перевірок 10.12.2026: самоперевірка схеми (5 valid, 45 invalid caught) |
| `packages/dental-seg/docs/history/runs-2026-12-10/repository-suite-at-8c36fd3/summary.txt` | `520e40d3ee9089e3d403fc278ca2b2f01a36ca175154afe669da4884f4fe12e8` | перевірки на `main` @ `8c36fd3` перед останнім пушем 10.12: підсумок скрипта |
| `packages/dental-seg/docs/history/runs-2026-12-10/repository-suite-at-8c36fd3/root.txt` | `7e6bf70888798b521fb9f5d982870d92712b6dec67d079a790481a971e074bde` | перевірки на `main` @ `8c36fd3` перед останнім пушем 10.12: тести репозиторію (180 passed, 1 skipped) |
| `packages/dental-seg/docs/history/runs-2026-12-10/repository-suite-at-8c36fd3/docs.txt` | `916b0aed5c452c8f1e0e237455c01fc3ea8d1b8ab9cefdff3856f3f5fcb20664` | перевірки на `main` @ `8c36fd3` перед останнім пушем 10.12: `build_docs.py` |
| `packages/dental-seg/docs/history/runs-2026-12-10/repository-suite-at-8c36fd3/schema.txt` | `77fc1ae34215e194248ea75ae411d10d87e1c17d5c2af03b1f9558dd80621ee6` | перевірки на `main` @ `8c36fd3` перед останнім пушем 10.12: самоперевірка схеми |
| `packages/dental-seg/docs/history/runs-2026-12-10/analysis-rerun-2026-12-09/numbering_only_teeth3ds_v1.txt` | `0c018874f07aa9cbb5b65d354499ce1698cd8640cb6bb34ad35c4777fa3ee976` | список сканів Teeth3DS+ лише з помилкою нумерації, який `run2-4/oracle.py` записав при повторному запуску 09.12 (рядків: 25) |
| `packages/dental-seg/docs/history/runs-2026-12-10/analysis-rerun-2026-12-09/numbering_only_teeth3ds_v1_tta.txt` | `1577b8b957c91ddeb513fbe8f6f603cf31d555a47be8d16352bcac7b93fbb4a1` | список сканів Teeth3DS+ лише з помилкою нумерації, який `run2-4/oracle.py` записав при повторному запуску 09.12 (рядків: 27) |
| `packages/dental-seg/docs/history/runs-2026-12-10/analysis-rerun-2026-12-09/numbering_only_cand_b.txt` | `4fcd09a784d718045902e96f4eb8642a90e63d18d33ff0fe76eedb36706ff122` | список сканів Teeth3DS+ лише з помилкою нумерації, який `run2-4/oracle.py` записав при повторному запуску 09.12 (рядків: 31) |
| `packages/dental-seg/docs/history/runs-2026-12-10/analysis-rerun-2026-12-09/numbering_only_cand_b_tta.txt` | `e1d8f39afee02e62339fb91649b2c14c7c784e962b2f5d9d6a603d05eb349781` | список сканів Teeth3DS+ лише з помилкою нумерації, який `run2-4/oracle.py` записав при повторному запуску 09.12 (рядків: 33) |

Тим самим комітом `seg:` доповнено три документи пакета: `packages/dental-seg/docs/history/README.md` (два рядки таблиці), `packages/dental-seg/docs/STATUS.md` і `packages/dental-seg/CHANGELOG.md` (запис про 10.12).

Незапушених комітів, гілок і stash у клоні сесії 10.12 не було.

## Скіли

У цій теці живих скілів немає. Чинні скіли чату — у `skills/` репозиторію; їхні правила тримає `tests/test_seg_skills.py`:

| Скіл | Де | Для чого |
|---|---|---|
| `dental-os-seg` | `skills/dental-os-seg/` | робота з модулем сегментації сканів і з роботою клініки |
| `dental-os-pod-run` | `skills/dental-os-pod-run/` | запуск пода й архів, що з нього повернувся |
| `dental-os-audit-fix` | `skills/dental-os-audit-fix/` | знахідки незалежного аудиту; спільний із чатом «ТРГ», який додав розділ про dental-ceph і свої файли |
| `dental-os-independent-review` | `skills/dental-os-independent-review/` | спільний скіл огляду окремими агентами (написав чат «мрт»); цей чат додав рядки про dental-seg і `scripts/review_packet.sh` |

**Місце скілів.** Запит від 10.12 велить покласти скіли в `.claude/skills/<префікс>-<назва>/`. Цей чат їх не переніс: `docs/architecture.md` (розділ Skills) і кореневий `README.md` кажуть, що скіли лежать у `skills/<назва>/`, а `tests/test_seg_skills.py` перевіряє саме ці шляхи й назви. Після самого перенесення падають 17 із 54 тестів скілів; ці три файли запит змінювати забороняє. Пробу з повним переліком потрібних змін записано в `lift-2026-12-10/` (`README.md`, `logs/skills-move-trial.txt`). 10.12 користувач вирішив лишити їх у `skills/` до зведеного кроку (G-63 у `packages/dental-seg/docs/decisions.md`). Чинне місце кожного скіла каже кореневий `README.md`, розділ «Скіли Claude».

Сім скілів пакета від 04.12 (`03-skily/`) і де їхній зміст тепер:

| Скіл пакета від 04.12 | Де це тепер |
|---|---|
| `dental-os-commit-push` | `skills/dental-os-seg/SKILL.md`, «Робочий цикл», кроки 4–7; `skills/dental-os-seg/scripts/seg_tests.sh` |
| `dental-os-project-note` | `skills/dental-os-seg/SKILL.md`, «Робочий цикл», крок 8, і «Як завершувати роботу» |
| `dental-seg-audit-fix` | `skills/dental-os-audit-fix/` |
| `dental-seg-clinic-test` | `skills/dental-os-seg/references/clinic.md` |
| `dental-seg-decision-record` | `skills/dental-os-seg/SKILL.md`, «Робочий цикл» (питання й записи); `skills/dental-os-seg/references/decisions.md` |
| `dental-seg-pod-results` | `skills/dental-os-pod-run/SKILL.md`, «Цикл Б. Архів повернувся з пода»; `skills/dental-os-pod-run/scripts/pod_results_check.py` |
| `dental-seg-pod-run` | `skills/dental-os-pod-run/SKILL.md`, «Цикл А. Новий запуск» |

## Що лишилося поза git

| Файл | Байт | sha256 | Де лежить | Чому не в git |
|---|---|---|---|---|
| `dental-seg-paket.zip` | 245 721 | `0802bd20d0fdd69d4cb06a999f50d1bd2140310f56cebdeed8dda30a26d3bd96` | файли чату «stl» (надіслано 04.12.2026); копія — у кеші сесії | архів: у git архіви не входять. Розгорнуто в цій теці |
| `dental-os-audit-fix.skill` | 27 264 | `7cd7d0100b444f96e115a9c4b0b6e5928ada8a648005f5bee0f3a7162e3df8c7` | файли чату «stl» (надіслано 10.12.2026) | архів скіла, зібраний з `main` @ `8c36fd3`; вихідник — `skills/dental-os-audit-fix/` |
| `dental-os-independent-review.skill` | 48 825 | `966d1389d80cf10aa5649bedda829c6d35f9943fc1151225c593e658ce3478dd` | файли чату «stl» (надіслано 10.12.2026) | архів скіла, зібраний з `main` @ `8c36fd3`; вихідник — `skills/dental-os-independent-review/` |
| `dental-os-pod-run.skill` | 26 808 | `21bf0f733c4a02fe4f11293f08738a621e3ff263fd63ecba7da9cf387b0a3268` | файли чату «stl» (надіслано 10.12.2026) | архів скіла, зібраний з `main` @ `8c36fd3`; вихідник — `skills/dental-os-pod-run/` |
| `dental-os-seg.skill` | 42 355 | `3f27c55fde53eca0ef346c9eb5a33f1187f196437b6dcd2aafca547b505c1fd2` | файли чату «stl» (надіслано 10.12.2026) | архів скіла, зібраний з `main` @ `8c36fd3`; вихідник — `skills/dental-os-seg/` |
| `dental-seg-runpod-fd2188b.zip` | — | `bc0c3297af7370886cb13cd343a30597d8a465b0cc4408f5f6352ace8e13a107` | у користувача (надіслано в чаті 18.11.2026) | чинний архів коду для пода 2-5, у ньому ваги; запис — `packages/dental-seg/docs/STATUS.md` |

Ще поза git:

- **Вкладення й завантаження чату** (архіви результатів подів, архіви коду, ваги) — це файли користувача; розмір і sha256 кожного — `packages/dental-seg/docs/history/chat-inventory-2026-12-09_uk.md`, розділ 2. Ваги й архіви подів записано в `models/registry.yaml`.
- **Файли з ідентифікаторами пацієнтів** не копіювались нікуди: два вкладення чату (звіт аудиту від 08.11 і завдання на виправлення за ним), старий архів коду `aligner-seg-runpod.zip` (sha256 `1139f07675e9a48635d00d15e78df13cff41ed31d8ee529d528d8bcd932d4f03`) і архіви коду для подів, зібрані до 13.11. Сама історія чату містить ідентифікатори у двох ходах. Користувачу варто ці файли видалити (K-36).
- **Кеш сесії** — 236 файлів, перелік із sha256 — `cache-files-2026-12-10.sha256.txt` у цій теці. Це ранні чернетки скілів і власний пакувальник (їх замінили чинні скіли й `skills/dental-os-handover/scripts/pack_skill.py`), копії нотаток Проєкту, сторінки історії чату (у двох є ідентифікатори), журнали проміжних прогонів (підсумки — `packages/dental-seg/docs/phase2/test_run.txt`), робочі нотатки. Кеш живе, доки живе сесія.
- **Клони й пробні дерева в кеші** (12 376 файлів, 579 МБ) — копії репозиторію й архіви на синтетиці для перевірки скриптів; нового в них немає.
- **Свіжий клон підняття 10.12 і тека поруч із ним** — у кеші сесії. Програми, порівняння й журнали з них лежать у `lift-2026-12-10/` цієї теки; у кеші лишились сирі експорти Claude Docs (ті самі байти — у файлах `packages/dental-seg/docs/history/claude-docs/` після коментаря), проміжні виводи й два пробні робочі дерева з перенесеними скілами (не закомічено).

## Чинне стартове повідомлення (10.12.2026)

```
Продовжуємо розробку dental-seg (сегментація й нумерація зубів на інтраоральних сканах), фаза 2.

1. Підключи репозиторій soloveeej/dental_os з правом запису. Прочитай CLAUDE.md, docs/architecture.md, packages/dental-seg/CLAUDE.md, packages/dental-seg/docs/STATUS.md і нотатку Проєкту claude/dental-seg.md. Якщо права запису немає — скажи одразу.
2. Далі працюй за скілом dental-os-seg (вихідник — skills/dental-os-seg/SKILL.md у репозиторії; якщо теки там немає, чинне місце каже кореневий README.md, «Скіли Claude»). Перша команда: bash skills/dental-os-seg/scripts/seg_state.sh. Для пода — скіл dental-os-pod-run, для знахідок аудиту — dental-os-audit-fix.
3. Правила: скани клініки — лише на Mac, на под і в жодні ваги не йдуть (G-06); кожен под — лише з мого погодження з оцінкою годин (G-01); порогів і норм не вигадувати; «не запускалось» — не «пройдено», показувати команду й вивід; жодних ідентифікаторів пацієнтів; коміти seg:, тести перед комітом; після роботи оновити STATUS, decisions, CHANGELOG і нотатку Проєкту.
4. Ваг у новій сесії немає. Скажи, які файли прикріпити: архів коду для пода (у ньому teeth3ds_v1.pt і main_v1.pt) і models_phase2_run3.zip (cand_b.pt). Їх розкладає skills/dental-os-seg/scripts/restore_models.py, звіряючи sha256 з models/registry.yaml.
5. Пакет перенесення попереднього чату — docs/handoff/dental-seg/ (спершу MANIFEST.md). Zip прикладати не треба.

Почни з короткого звіту: що в STATUS «Next step», що чекає мене, що чекає людей — і що пропонуєш зробити зараз.
```

Якщо надсилаєте результати пода 2-5, додайте рядок: «Ось results_phase2_run5.zip і SHA256SUMS_phase2_run5.txt — розбери запуск 2-5». Якщо результати тесту клініки — «Ось clinic_test_results.zip — розбери тест клініки».
