# Пакет перенесення модуля фото — маніфест

Ця тека — пакет перенесення розробницького чату модуля `packages/dental-photo`, розгорнутий із zip у текстові файли. Zip із чату більше не потрібен: кожен його файл або лежить тут, або вже був у репозиторії, або названий нижче з причиною, чому його не піднято.

## Звідки

| | |
|---|---|
| Чат | «фото», розробницький чат модуля: `https://claude.ai/chat/50952b06-ca74-4312-aa1a-1cf9ac7a3210` |
| Пакет | `dental-photo-handoff-2026-12-04.zip`: 274 095 байт, sha256 `ef7151b269aa2ff1cc7c2cd100fb61417827e360ba3af12835b1cd07fdd667dd`, 60 файлів. Зібрано 04.12.2026 за запитом на вісім блоків (дослівно — `packages/dental-photo/docs/history/request-handoff-2026-12-04.md`) |
| `main` на момент збирання | `c0e79da` (02.12.2026); останній коміт модуля тоді — `799975a` (25.11.2026). Так записано в самому пакеті (`00-zmist.md`, `08-startove-povidomlennia.md`) |
| Піднято | 10.12.2026 за запитом від 10.12. Той самий текст запиту отримав чат «мрт», він лежить у `docs/handoff/dental-tmj-mri/request-2026-12-10.md`; другої копії тут немає. Вміст порівняно з `main` @ `8766beb` |
| Звіт | `report-2026-12-10.md` у цій теці: що не піднято й чому, коміти, числа, скіли, готові рядки для спільних файлів |

## Спершу прочитайте: що змінилося після 04.12

Блоки збережено як є, тому частина їхніх слів застаріла. Правду кажуть файли пакета `packages/dental-photo`: розділ «Стан» у `README.md`, `docs/open-questions.md`, `docs/knowledge-base.md`.

1. **Блоки 4, 6 і 7 мають наступників.** 09.12 базу знань, уроки й відкриті питання перенесено в `packages/dental-photo/docs/` (`knowledge-base.md`, `lessons.md`, `open-questions.md`) і доповнено: у базі знань новий розділ 4.13, уроків стало 42 замість 30, у відкритих питаннях додано пропозиції, на які лікар не відповів. Тут лежать тексти від 04.12.
2. **Розділ «Чого я не бачу» в `00-zmist.md` застарів.** 09.12 бриф і відповіді на Q1–Q5 знайдено серед вкладень чату, усі ходи перечитано, скрипти Word-карток забрано з комп'ютера клініки. Тепер це `packages/dental-photo/docs/history/` (бриф, відповіді, усі повідомлення лікаря дослівно) і `packages/dental-photo/tools/archive_census/`.
3. **Скіли.** `03-skily/` — десять скілів у вигляді від 04.12. Це запис, а не живі скіли: 09–10.12 їх зведено в три чинні (`.claude/skills/photo-*`) й доповнення до двох спільних. Чинні двічі читав агент без контексту чату (`packages/dental-photo/docs/evidence/skills-fresh-agent-check-2026-12-10.md`). Що куди ввійшло — розділ «Скіли» нижче.
4. **Стартове повідомлення.** `08-startove-povidomlennia.md` велить додавати файли пакета й називає стан на 04.12. Чинний текст — у кінці цього файла.
5. **Скрипти перепису архіву.** У пакеті лежали версії `q4_views.py`, `q4_faces.py` і двох їхніх тестів, старіші за ті, якими рахували на комп'ютері клініки. У репозиторії — остаточні: `packages/dental-photo/tools/archive_census/`, sha256 звірено з комп'ютером клініки 09–10.12. Старих версій тут немає.
6. **Назви файлів.** У пакеті вони були кирилицею (`04-БАЗА-ЗНАНЬ.md`), тут — латиницею (`04-baza-znan.md`). Посилання всередині блоків лишилися на старі назви; відповідність — у таблиці нижче.
7. **Стан.** Версія, хеші `main` і числа тестів у блоках — на 04.12. Код модуля не змінювався з 25.11 (`015ba80`); відтоді додано документи, докази, скрипти перепису й скіли.

## Файли пакета

Стан:
- **піднято** — файл лежить у цій теці з тим самим sha256, під латинською назвою;
- **вже був** — у репозиторії вже лежав файл із тим самим вмістом (порівняно `git hash-object` із `git ls-tree -r`); копію не піднято;
- **під штампом** — той самий текст уже лежав у репозиторії під штампом дати й редакції; копію не піднято;
- **в історії** — копія документа репозиторію, якою він був на 04.12; цей вміст є в історії `main`, чинний файл новіший; копію не піднято;
- **відрізняється** — старіша версія файла, ніж у репозиторії; копію не піднято, чинний — файл репозиторію (п. 5 вище).

| Файл пакета | sha256 | Стан | Де в репозиторії |
|---|---|---|---|
| `00-ЗМІСТ.md` | `e0235b184e9b26e2734539803ea48d0fd0b07aee4326716784790189adb52271` | піднято | `docs/handoff/dental-photo/00-zmist.md` |
| `01-ПАСПОРТ.md` | `e3711f8cc44988c37fc6069d72b749870d7a51123c83d88ac4b83da61b4f1e09` | піднято | `docs/handoff/dental-photo/01-pasport.md` |
| `02-ІНСТРУКЦІЇ-ПРОЄКТУ.md` | `b92ca98d2f8fbdd6e0211fd7c1da3c9c5062b73b694dbb64600a79b867724857` | піднято | `docs/handoff/dental-photo/02-instruktsii-proiektu.md` |
| `03-СКІЛИ/audit-fixes-with-breaks/SKILL.md` | `c1f2c557ce43b1124ecb62c229601df7da82f96a11e500089e578d61bcc8b6a1` | піднято | `docs/handoff/dental-photo/03-skily/audit-fixes-with-breaks/SKILL.md` |
| `03-СКІЛИ/audit-fixes-with-breaks/safe_edit.py` | `ec5fc387f5065d2f70a4f2c7aba42bd4746c97463f94590f1efce8b863d80c22` | піднято | `docs/handoff/dental-photo/03-skily/audit-fixes-with-breaks/safe_edit.py` |
| `03-СКІЛИ/clinic-archive-census/SKILL.md` | `4e9112a80b7b66686eca3c08e47525b261e05891a96108c990fea681b8cc07fc` | піднято | `docs/handoff/dental-photo/03-skily/clinic-archive-census/SKILL.md` |
| `03-СКІЛИ/dental-photo-dev-cycle/SKILL.md` | `7a29ba9c47a10aee1ca38739a4a9e5c3e8e2f86559d1310935be74a223d0c96d` | піднято | `docs/handoff/dental-photo/03-skily/dental-photo-dev-cycle/SKILL.md` |
| `03-СКІЛИ/independent-verification/SKILL.md` | `af7a39849041dc607e07ef75b22a71f0a15ad3396552676a730017f4a1a1d550` | піднято | `docs/handoff/dental-photo/03-skily/independent-verification/SKILL.md` |
| `03-СКІЛИ/license-and-dataset-check/SKILL.md` | `f03b48e583698af65a5d4abef81a8f148cde353c6c9634fa12ba750ea92d059b` | піднято | `docs/handoff/dental-photo/03-skily/license-and-dataset-check/SKILL.md` |
| `03-СКІЛИ/module-contract-change/SKILL.md` | `5da2c71d623f5cea438da8306a821c810d36ec5c19c62ced249de261f36478fc` | піднято | `docs/handoff/dental-photo/03-skily/module-contract-change/SKILL.md` |
| `03-СКІЛИ/module-contract-change/refresh_photo_fixtures.py` | `3d2c54644d0495f6cd24af5052bf5ccbb6db14373f4346a456025f4f830eb1eb` | піднято | `docs/handoff/dental-photo/03-skily/module-contract-change/refresh_photo_fixtures.py` |
| `03-СКІЛИ/project-notes-update/SKILL.md` | `638e2f91a91438285db986fbfe45286576545073e28bb296ab9e111a93ae9d8a` | піднято | `docs/handoff/dental-photo/03-skily/project-notes-update/SKILL.md` |
| `03-СКІЛИ/resume-and-verify/SKILL.md` | `c54b3d321200286c69bfcc723dcca5ca32d4bef1b8b42e3f442b1685c48ce93d` | піднято | `docs/handoff/dental-photo/03-skily/resume-and-verify/SKILL.md` |
| `03-СКІЛИ/resume-and-verify/chat_extract_prompts_scripts.py` | `22d9a44dcc796925e952cd432b996e79ec26d59cc6ee273ef84d92552b9e65ed` | піднято | `docs/handoff/dental-photo/03-skily/resume-and-verify/chat_extract_prompts_scripts.py` |
| `03-СКІЛИ/resume-and-verify/chat_page_summary.py` | `3fe4c25c640ab2b7d27034e2170477fbd0263256cb116cc9ef25ec04dc66914f` | піднято | `docs/handoff/dental-photo/03-skily/resume-and-verify/chat_page_summary.py` |
| `03-СКІЛИ/spec-doc-update/SKILL.md` | `aa3c1532dbe5850a328c0f4e13832b74e6a05f35c571bf1812cffb93e8b6cf2e` | піднято | `docs/handoff/dental-photo/03-skily/spec-doc-update/SKILL.md` |
| `03-СКІЛИ/test-split-from-archive/SKILL.md` | `c61a9511625dd49bea6d025db370fa066fac1e311e134e38266301ff298e0f12` | піднято | `docs/handoff/dental-photo/03-skily/test-split-from-archive/SKILL.md` |
| `04-БАЗА-ЗНАНЬ.md` | `72e2eb0e14ce5924d51a06b7b85f00ad7e79ed8ddd9fdde851ef70fa939973b7` | піднято | `docs/handoff/dental-photo/04-baza-znan.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/README.md` | `c6fa97dfd9c37762edf377f2e72452f5ad381725dbf06c130eb2bb2cbab5fb88` | піднято | `docs/handoff/dental-photo/05-gotovi-materialy/README.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/README-пакета.md` | `4fe155f481e3eb3f5ec29310a8fa1ca4734a53a3a20e7e35b1926c70674c774a` | в історії | `packages/dental-photo/README.md` на коміті `799975a` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/adr/0001-stage1-runs-on-doctor-annotations.md` | `bc7af7e16226bf6b5cb25774de4153ad0f15fff18101397d41cd907b581679af` | вже був | `packages/dental-photo/docs/adr/0001-stage1-runs-on-doctor-annotations.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/adr/0002-millimetres-only-through-calibration.md` | `00e992bab0d31e11e8dec10cd853bc005d7b76cd6a0b32bfc0663eff485a15e9` | вже був | `packages/dental-photo/docs/adr/0002-millimetres-only-through-calibration.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/adr/0003-targets-require-verified-norms.md` | `83e869e3f4c36783f2a24dc3c609edf75d68778ee3f944e26fa3ae70a1b6d604` | вже був | `packages/dental-photo/docs/adr/0003-targets-require-verified-norms.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/adr/0004-annotation-frame-after-flip.md` | `94805f667f71572081862ac0a248065be9a87d474c6e02708f58b6f1eee1f8e6` | вже був | `packages/dental-photo/docs/adr/0004-annotation-frame-after-flip.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/adr/0005-monte-carlo-median-and-symmetric-pose.md` | `e3da79f451b91a69d79e7c869c6e27b375750a3b8763b76aba84d0677d80dcb4` | вже був | `packages/dental-photo/docs/adr/0005-monte-carlo-median-and-symmetric-pose.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/adr/0006-review-is-atomic-and-keeps-its-history.md` | `974f95b8966f6f560a57896e50998c0fe89626381addf0f0d36803df9f41033e` | вже був | `packages/dental-photo/docs/adr/0006-review-is-atomic-and-keeps-its-history.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/adr/0007-typed-value-in-the-review.md` | `94506573f1aaf470aaeb5ee1d83bd01fa549e4f56f67914284881a4e9c13f7d8` | вже був | `packages/dental-photo/docs/adr/0007-typed-value-in-the-review.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/adr/0008-costly-error-rule-per-case.md` | `77e053f341879bb02f10bd648f81b6669416c2558b08dbdbb6b5b5d3d9f436b5` | вже був | `packages/dental-photo/docs/adr/0008-costly-error-rule-per-case.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/adr/0009-days-from-the-anchor-and-clinic-side-import.md` | `5a7cddd3a16efb3bde88de0de50bac1645ebfb405bf24c6691508c7b8e1f68c3` | вже був | `packages/dental-photo/docs/adr/0009-days-from-the-anchor-and-clinic-side-import.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/adr/0010-dental-seg-scans-and-side-evidence.md` | `73a067d7962e579caf337126ecb14d8eae78dfac2bb744c26f1138eacdae807e` | вже був | `packages/dental-photo/docs/adr/0010-dental-seg-scans-and-side-evidence.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/annotation-guide/README.md` | `b61541278c3157ee9f04dc6391966ff57b8cd108c79aa57a19144f050d5e1ceb` | вже був | `packages/dental-photo/docs/annotation-guide/README.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/data-protocol.md` | `bfa4be0ebddfb5abf5befe61962ffc533762f596b06af814025b8e657472f3b1` | вже був | `packages/dental-photo/docs/data-protocol.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/licenses.md` | `c608e7cd4230138376562b83e7c9f45ec5e578c5b4f13f318a817c7ab915a111` | вже був | `packages/dental-photo/docs/licenses.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/stl-export.md` | `872d7912a1fb11521f791d38430e40053a36756d5e19f9c5b3e165dcf6f537f5` | вже був | `packages/dental-photo/docs/stl-export.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/docs/stl-geometry.md` | `0a71a4e6692b9d0f9b3f8ad41da3178a51396e4a81fb93bdcc86bb20d03e782e` | вже був | `packages/dental-photo/docs/stl-geometry.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/документи-пакета-з-репозиторію/requirements-README.md` | `fe3bbdb0b96e2b22914f65585029eb387a2f0fad579636eaf5d673cfe3c2609e` | вже був | `packages/dental-photo/requirements/README.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/промпти-субагентів/01-verify-model-library-licenses.md` | `173a01c5c9b523af7919b60eb96f25a70f9b1907e46b4f372ffeeca48d7e6dc2` | вже був | `packages/dental-photo/docs/history/agent-prompts/01-verify-model-library-licenses.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/промпти-субагентів/02-verify-model-library-licenses-v2.md` | `7297c1f8362561fd4fa5e8eb5f3ab4fcd3df95ae19eab934c1e8fe70d5b9c129` | вже був | `packages/dental-photo/docs/history/agent-prompts/02-verify-model-library-licenses-v2.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/промпти-субагентів/03-find-and-verify-open-datasets.md` | `951957a7cef434e76164284dfa220578a5e56ae40917616ff7a4f159eb243f3f` | вже був | `packages/dental-photo/docs/history/agent-prompts/03-find-and-verify-open-datasets.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/промпти-субагентів/04-verify-soft-tissue-and-smile-norms.md` | `e777fffd0efbe187a9edf584e97a7db34d7a852622e95dc2032409eebee9b9ff` | вже був | `packages/dental-photo/docs/history/agent-prompts/04-verify-soft-tissue-and-smile-norms.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/промпти-субагентів/05-verify-dental-norms-and-metrics-citations.md` | `2f4f09053c3139baf479c1c3d103a602da03b9b5e1762d0250348df637d6fff5` | вже був | `packages/dental-photo/docs/history/agent-prompts/05-verify-dental-norms-and-metrics-citations.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/промпти-субагентів/06-verify-regulatory-status-facts.md` | `9c0d7e416bf5e265997886fcb8b46bb2cc2a3d31b723e22192f591665ea8da11` | вже був | `packages/dental-photo/docs/history/agent-prompts/06-verify-regulatory-status-facts.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/промпти-субагентів/07-independent-review-of-the-spec.md` | `1cb5ab35e5837e81f603f6a6464324d6d468299254c13ce8ea744f00a96a89e7` | вже був | `packages/dental-photo/docs/history/agent-prompts/07-independent-review-of-the-spec.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/промпти-субагентів/08-build-the-evaluation-harness.md` | `230476123bc002415c4a32937e42cb56e4a1825bfd1be2d418fa3928be2d8ec0` | вже був | `packages/dental-photo/docs/history/agent-prompts/08-build-the-evaluation-harness.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/промпти-субагентів/09-build-stl-geometry-module.md` | `3bc32c26fa19ca75255a0b88574982be7e2f074a2c18a4422b996ac0ecd079ad` | вже був | `packages/dental-photo/docs/history/agent-prompts/09-build-stl-geometry-module.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/промпти-субагентів/10-independent-code-review-of-mvp.md` | `b80575f751e4657cf0e4d1642a8bd9244382cc1a6bc6c8fd39083fd8a88012a6` | вже був | `packages/dental-photo/docs/history/agent-prompts/10-independent-code-review-of-mvp.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/скрипти-перепису-архіву/exif_census.py` | `e05732218898720eb49dc9f92240ad5d3c781cd29e2d29f06907d81b90f43c14` | вже був | `packages/dental-photo/tools/archive_census/exif_census.py` |
| `05-ГОТОВІ-МАТЕРІАЛИ/скрипти-перепису-архіву/extra.py` | `d10bc3d99476b802cffea48223905cde16cd0c4db0353cd681330bfbe71013dd` | вже був | `packages/dental-photo/tools/archive_census/extra.py` |
| `05-ГОТОВІ-МАТЕРІАЛИ/скрипти-перепису-архіву/flow.py` | `dc99f484562076f967170d6e4b06f709458c1a63c0bb0d90f50d400907b4b0ec` | вже був | `packages/dental-photo/tools/archive_census/flow.py` |
| `05-ГОТОВІ-МАТЕРІАЛИ/скрипти-перепису-архіву/keywords.py` | `cab5c1e268a53a1c430d5121e2fe3fbec6f59bade443f5afa445f6f2796e77e2` | вже був | `packages/dental-photo/tools/archive_census/keywords.py` |
| `05-ГОТОВІ-МАТЕРІАЛИ/скрипти-перепису-архіву/q4_faces.py` | `b89ffa7ca4888aa819817f0bbe7c5522d3ccd55faaa0806c66c033ec55a145cc` | відрізняється | `packages/dental-photo/tools/archive_census/q4_faces.py` — чинний файл |
| `05-ГОТОВІ-МАТЕРІАЛИ/скрипти-перепису-архіву/q4_views.py` | `4ea15b66ac6ab80f5167ec9b0e1079d9373bf975d11fd0695b88300bac196baf` | відрізняється | `packages/dental-photo/tools/archive_census/q4_views.py` — чинний файл |
| `05-ГОТОВІ-МАТЕРІАЛИ/скрипти-перепису-архіву/structure.py` | `37706ef7c40e06240e252cf73b352a6f20624002044560bc37e92f890056f56e` | вже був | `packages/dental-photo/tools/archive_census/structure.py` |
| `05-ГОТОВІ-МАТЕРІАЛИ/скрипти-перепису-архіву/test_q4_faces.py` | `9561daf617eebb3c762c0103627860bd7529526db3560ce3c6839816d5e457ac` | відрізняється | `packages/dental-photo/tools/archive_census/tests/test_q4_faces.py` — чинний файл |
| `05-ГОТОВІ-МАТЕРІАЛИ/скрипти-перепису-архіву/test_q4_views.py` | `027a82069a360373b0e30243490a9da34d6d6064ad1816a193865423d63fbfee` | відрізняється | `packages/dental-photo/tools/archive_census/tests/test_q4_views.py` — чинний файл |
| `05-ГОТОВІ-МАТЕРІАЛИ/специфікація-модуля-фото-rev147.md` | `78e6b471c3e786f393ef7d825233b77f0efc4a8f7674788ce3c1f44abad0baff` | під штампом | `packages/dental-photo/docs/spec/photo-spec-rev147.md` |
| `05-ГОТОВІ-МАТЕРІАЛИ/тексти-з-чату.md` | `f4fdcc00830c50edeaf965ba10b7b5d5c40dc1e5b989a03f565eecf76e51cef4` | вже був | `packages/dental-photo/docs/history/chat-texts.md` |
| `06-УРОКИ.md` | `792bbf28629941cf2e1db957fe7857b8c7ad4100b938702d45528e1e3f6af803` | піднято | `docs/handoff/dental-photo/06-uroky.md` |
| `07-ВІДКРИТІ-ПИТАННЯ.md` | `9e974632e70e617e8f9c6518701418f7d6c6f27c78a85b5aec2f98293520eae6` | піднято | `docs/handoff/dental-photo/07-vidkryti-pytannia.md` |
| `08-СТАРТОВЕ-ПОВІДОМЛЕННЯ.md` | `42f4a58ae4eb12a65ed748d480b2cad7190b7a205e2f981a03f495753cd95c49` | піднято | `docs/handoff/dental-photo/08-startove-povidomlennia.md` |

Разом 60: піднято 22, уже було 32, під штампом 1, в історії 1, відрізняються 4.

Про три рядки не зі станом «піднято» чи «вже був»:

- **Специфікація.** Знімок у репозиторії — це файл пакета з двома відмінностями: зверху додано штамп (що це експорт, редакція 147, дата), а рядок підпису під заголовком, у якому стояло ім'я автора документа, замінено на «Документ створено 30.10.2026; редакція 147.». Решта тексту та сама байт у байт: 347 998 байт, sha256 `04904946ca3e03d3a5869f16b5df6e7bb501ea3c4a1f5f7184fa84c96487be4f`.
- **`README-пакета.md`** — README пакета `dental-photo`, яким він був з 25.11 (`799975a`) до 10.12 (`3fe69c5`, де його доповнено).
- **Чотири файли перепису** (`q4_faces.py`, `q4_views.py` і два тести). У пакет потрапили версії з історії чату. Скрипти на комп'ютері клініки потім правили на місці: поріг `face_red_max` проти хибних «облич» на внутрішньоротових знімках, колонка списку українською, умова повного сеансу. Тести в репозиторії відновлено з історії чату й змінено: вони шукають скрипти рівнем вище, а назви тек у них умовні, з роками 2090–2099. У копії `test_q4_views.py` з пакета теки звались вигаданими, але правдоподібними прізвищами з датами 2026 року; такий файл у репозиторій не йде (`CLAUDE.md`, п. 4).

Перевірити таблиці цього файла проти коміту — з кореня клону:

```bash
git fetch origin main && python3 docs/handoff/dental-photo/verify_manifest.py . origin/main
```

## Поза пакетом: що ще піднято 10.12.2026

Це зробив той самий чат, а в `main` цього не було.

| Файл | sha256 | Що це |
|---|---|---|
| `docs/handoff/dental-photo/03-skily/README.md` | `043973b5210cff9cd42ef91b1288731c33b57463654261170a940d22610a20f8` | написано 10.12: чому десять скілів пакета лежать тут записом і де чинні |
| `docs/handoff/dental-photo/extra/report-skillset-2026-12-10.md` | `2c33aaebeb58920ee8f4d0823c4b1fda80f8ea42b4a1ef68037f8cbc25c43d99` | звіт чату від 10.12 (близько 02:00 за Києвом) на запит про скілсет і порятунок кешу сесії, дослівно під рядком-заголовком; до цього був лише в чаті |
| `docs/handoff/dental-photo/extra/rescue-log-2026-12-09.md` | `479ade64e552b32219203c8bd14771573af7b7906ab72407223c1832e39d6473` | робочий журнал порятунку кешу 09–10.12, дослівно (англійською, писався для себе): що знайдено в кеші, що прочитано, у якому порядку зроблено. Стану не описує |
| `docs/handoff/dental-photo/extra/make_index2.py` | `f498f94b6b06412608e9e035c9236ac69a60725b1d6ac37f13046b3728ec5cc6` | одноразовий скрипт чату: 10.12 вніс рядки чату «фото» в нотатку `claude/index.md`. Уже застосований; повторно не запускати |
| `docs/handoff/dental-photo/cache-outside-git-2026-12-10.tsv` | `b59e9d084086dfbc659684981c07d36cf3ba813ac9b88d552aa1ad30d5c6fbbb` | перелік файлів кешу сесії, вмісту яких немає в репозиторії: місце, шлях, байти, sha256, причина |
| `docs/handoff/dental-photo/verify_manifest.py` | `17c06ed86e19d735750759863749e20a10f892b83053f4af5ecc8a37d611a91e` | перевірка цього маніфесту проти коміту; написана 10.12 для звірки після пушу |
| `docs/handoff/dental-photo/report-2026-12-10.md` | `e35ed579ea63fc6895708645e8beaa1d5c22917bac8499865b3edda77f4e9810` | звіт про це підняття в порядку, який задає запит, з готовими рядками для спільних файлів (додано другим комітом `root:`) |
| `docs/handoff/dental-photo/lift-2026-12-10/README.md` | `f3c46cf07d72b764ae81915c985724024915877d081c6d83a69723759888ff0e` | робочі файли цього підняття: що є що |
| `docs/handoff/dental-photo/lift-2026-12-10/logs/checks.txt` | `0073a3c9bdb5cf5eaa071eb75902ea4f1f6aeb104c14406a134e452bd9db6ea0` | команди перевірок цього підняття і їхній вивід (додано другим комітом `root:`) |
| `docs/handoff/dental-photo/lift-2026-12-10/tools/make_manifest.py` | `1e4e937760384652924ad05ccec0b08a01cf429232e2dbba19d381d4867b9ded` | програма, що склала цей файл |
| `docs/handoff/dental-photo/lift-2026-12-10/tools/manifest_template.md` | `862afd898a73410825495745c381ab14b198f0c67064ee81dcfe071088dbe2f8` | текст цього файла без таблиць |
| `docs/handoff/dental-photo/lift-2026-12-10/tools/outside.tsv` | `c4ad60a0ca420fa1db582371dfa0c74e8dc6cbe6ca04487262893efcdf957deb` | рядки таблиці «Що лишилося поза git» |
| `docs/handoff/dental-photo/lift-2026-12-10/tools/make_cache_list.py` | `421057587697761a82c7a9d496c33753d2a0e6ba70971be56c49c6aed9e7e4f3` | програма, що склала `cache-outside-git-2026-12-10.tsv` |
| `docs/handoff/dental-photo/lift-2026-12-10/tools/move_photo_skills.sh` | `1c39a1c983c735338faf69f6aa76748caa7fd6e322f18b20cb7b93cffd15e437` | перенесення трьох скілів модуля в `.claude/skills/photo-*`: перевірене на пробних копіях і застосоване 10.12 (коміт `918b82f`) |
| `packages/dental-photo/docs/evidence/archive-census-2026-11/q4_views.first-run.out.txt` | `e5385829f412e21ac23feaf506539cc9a9c1559a7053989c7926007b4a4b9086` | вихід першого прогону `q4_views.py` на теках фото (31.10), до порога `face_red_max`: лише кількості й гістограми; до цього — на комп'ютері клініки й у кеші сесії (той самий коміт `photo:`) |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/README.md` | `5870511c2744d65ce1396131790c77ccee971df192a855efe8faaa5daaca0e1e` | журнали чотирьох прогонів скрипта `breaks_clean_run.sh` 09–10.12 і їхній опис; три перші до цього лежали лише в кеші сесії, четвертий зроблено після перенесення скілів |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/a5-x30/baseline.log` | `2c84a1a93f1750226833d1eec88af2b8a0c5816dfd32fe0909318f65cb199b55` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/a5-x30/breaks.json` | `ac04c02d89a0dfcfd5e5ab64cdfb7bf98f5354bd6e65baf8c22b13cdc22caee8` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/a5-x30/breaks.log` | `c57dd9bcf33b48306920e2325a4cb12a05612f165af9e9d470188e2c39479cd4` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/a5-x30/breaks.meta.txt` | `37082f23b85423332e076efe08517310cbc0a743447956bdf9ebd3e9927e8416` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/combos/baseline.log` | `3b9c826a15ecee939a526fa1cb687b4295203abc06363b8e7957c4ed07bb43e3` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/combos/breaks.json` | `35d588f4c6570709120ec7f36dfccceed21d3a79a1aea15e3bbadecb9c82cafb` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/combos/breaks.log` | `76a153a7a5b868584d1056d279775b9761605b4466caacc5efc6621aa5a8586a` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/combos/breaks.meta.txt` | `c03b4ec36f7dbcad83a21be3faf8ee7ed3f9ebd528f4737765e6f77cfc7117eb` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/x30-from-new-place/baseline.log` | `0fdfab0dc1dd0872858446e4f09218db6b699c7dae80f821de6b847659d8fbd7` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/x30-from-new-place/breaks.json` | `63a9c93a3c71a79798bf5e8fb3540cb96d60a7ae2c87839eafcd6f07a0076fb9` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/x30-from-new-place/breaks.log` | `88547b6735ec2757001464b9d883f462cbfc0c1a7ff55b6a605c391d9240ced7` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/x30-from-new-place/breaks.meta.txt` | `18cf0d0766edc7e909ee2fc94171275642136b6118159d3b3051efd4ac0366e7` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/x30-z01/baseline.log` | `ded76bfbe152820a95a998d1a06f158dcf30fc674baf63dead15d5a2dcfa253e` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/x30-z01/breaks.json` | `8c61372166710881bb1066d3360f9ede1f16dc57a912f58a9f84afb19abea2ac` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/x30-z01/breaks.log` | `6201f1d158a82e8b19aaa7421ed5e77d419ec47c11d13045a3261ccd95131005` | те саме |
| `packages/dental-photo/docs/evidence/breaks-script-runs-2026-12-10/x30-z01/breaks.meta.txt` | `b38791974c981ecf503f85da70a240545d2d0b6a857bbf60f15774e26784908d` | те саме |

Перевірено й не піднімалось, бо вже є або нічого не змінилось:

- **Специфікація в Claude Docs** — редакція 147, та сама, що в знімку. Перевірено 10.12 читанням змін після редакції 147: змін немає; гілок коментарів у документі немає. Інших документів Claude Docs чат не має.
- **Архів коду 0.1.0** (`photo-analysis-mvp-v0.1.0.zip`): усі 137 його файлів є в репозиторії — 83 з тим самим вмістом у `main` зараз, 54 в історії (імпорт — `1dd6801`).
- **Клон сесії:** незапушених комітів, гілок і stash не було.
- **Нотатка Проєкту** `claude/photo-analysis.md` — чинна з 10.12; якою вона була до скорочення — `packages/dental-photo/docs/history/project-note-2026-11-25.md`.

## Скіли

У цій теці скілів немає, крім запису `03-skily/`. Чинні на 10.12.2026:

| Скіл | Де | До 10.12 | Для чого |
|---|---|---|---|
| `photo-module` | `.claude/skills/photo-module/` | `skills/dental-os-photo/` | робота з модулем: зміна, знахідки аудиту, контракт з платформою, стан |
| `photo-spec` | `.claude/skills/photo-spec/` | `skills/dental-os-photo-spec/` | правка специфікації в Claude Docs |
| `photo-clinic-archive` | `.claude/skills/photo-clinic-archive/` | `skills/dental-os-clinic-archive/` | перепис архіву на комп'ютері клініки; список пацієнтів для тесту |
| `dental-os-independent-review` | `skills/dental-os-independent-review/` | там само | спільний: незалежний огляд окремими агентами; цей чат додав `references/other-reviews.md` |
| `dental-os-handover` | `skills/dental-os-handover/` | там само | спільний: опис чату й кешу, збереження в репозиторій, скіли; цей чат додав `scripts/heredoc_files.py` |

**Три скіли модуля перенесено 10.12** зі `skills/` у `.claude/skills/` (коміт `918b82f`; документи пакета фото пішли слідом — `025bd41`). Їхнє місце й назви тримав кореневий тест `tests/test_photo_skills.py`, а запит від 10.12 забороняв чатові змінювати `tests/` і кореневий `README.md`. Чат назвав суперечність і спитав; користувач відповів «так». Перенесення зроблено скриптом `lift-2026-12-10/tools/move_photo_skills.sh` разом із тестом і трьома рядками `README.md`. Чим перевірено — `lift-2026-12-10/README.md`.

Розділ «Skills» у `docs/architecture.md` ще каже, що скіли лежать у `skills/<назва>/`: це спільний файл, його оновить зведений крок.

Куди ввійшов кожен скіл пакета:

| Скіл пакета (04.12) | Чинне місце |
|---|---|
| `dental-photo-dev-cycle` | `.claude/skills/photo-module/SKILL.md` |
| `audit-fixes-with-breaks` | `.claude/skills/photo-module/SKILL.md` («Робочий цикл») і `references/audit-findings.md`; `scripts/breaks_clean_run.sh`. Допоміжний `safe_edit.py` не перенесено: він лише перевіряв, що заміна знаходить своє місце рівно один раз |
| `module-contract-change` | `.claude/skills/photo-module/references/contract-change.md`; `scripts/refresh_photo_fixtures.py` (переписаний: відмовляється працювати, коли в теці фікстур є незакомічені зміни) |
| `project-notes-update` | `.claude/skills/photo-module/SKILL.md`, «Як завершувати роботу» |
| `clinic-archive-census` | `.claude/skills/photo-clinic-archive/` |
| `test-split-from-archive` | `.claude/skills/photo-clinic-archive/` (`SKILL.md`, `references/decisions.md`) |
| `independent-verification` | `skills/dental-os-independent-review/`; `references/other-reviews.md`, розд. 1, 4, 5 |
| `license-and-dataset-check` | `skills/dental-os-independent-review/references/other-reviews.md`, розд. 2 |
| `resume-and-verify` | `.claude/skills/photo-module/SKILL.md`, «Перші дії»; читання власного чату — `skills/dental-os-handover/` (його `scripts/heredoc_files.py` замінив два скрипти цього скіла) |
| `spec-doc-update` | `.claude/skills/photo-spec/` |

## Що лишилося поза git

Архіви й ваги моделей у git не входять (`docs/architecture.md`, Data and weights). Жоден із цих файлів не потрібен для роботи.

| Файл | Байт | sha256 | Де лежить | Чому поза git |
|---|---|---|---|---|
| `dental-photo-handoff-2026-12-04.zip` | 274 095 | `ef7151b269aa2ff1cc7c2cd100fb61417827e360ba3af12835b1cd07fdd667dd` | у користувача (надіслано в чаті 04.12) і в кеші сесії чату | сам пакет; розгорнутий у цій теці |
| `photo-analysis-mvp-v0.1.0.zip` | 382 309 | `2147df18d9ec44da073aab4cde02fddb0dd41c8f4b5a4ecf51cc29a7a712a365` | у користувача (надіслано в чаті 30.10) і у файлах чату | знімок коду 0.1.0; усі 137 файлів є в репозиторії (імпорт — `1dd6801`); не використовувати |
| `photo-analysis-contracts.zip` | невідомо | невідомий: файла в кеші сесії немає | у користувача (надіслано в чаті 30.10) | контракти 0.1.0; за записом у `packages/dental-photo/docs/history/README.md` їхній вміст імпортовано 17.11 (`1dd6801`). 10.12 не перевірялось: порівнювати нема з чим |
| `dental-os-photo.skill` | 33 223 | `fa1941dd22f2ea76520ebad2b76004200f746450a1132654c187bd9dd6e8e2f6` | у користувача (надіслано в чаті 10.12) і в кеші сесії чату | файл для ручного підключення скіла, зібраний до перенесення під старою назвою; тепер це `photo-module` у `.claude/skills/` |
| `dental-os-clinic-archive.skill` | 21 626 | `6bec769420d8a11b3f09c4dd439864c8e7438b7160e85e160de4772fc8363363` | у користувача (надіслано в чаті 10.12) і в кеші сесії чату | файл для ручного підключення скіла, зібраний до перенесення під старою назвою; тепер це `photo-clinic-archive` у `.claude/skills/` |
| `dental-os-independent-review.skill` | 38 808 | `602c5dffdccab6d4c0d39aa505017ce909d97804937396cc75cf97e2dd5adedb` | у користувача (надіслано в чаті 10.12) і в кеші сесії чату | файл для ручного підключення спільного скіла; вихідник — `skills/dental-os-independent-review/` на `c51149a`; інші чати відтоді його доповнили |
| `dental-os-handover.skill` | 41 574 | `cefeac402044becfd6fe04d903f83ac245eac60500c475957aef9b7017c34f34` | у користувача (надіслано в чаті 10.12) і в кеші сесії чату | файл для ручного підключення спільного скіла; вихідник — `skills/dental-os-handover/` на `c51149a`; інші чати відтоді його доповнили |
| `face_detection_yunet_2023mar.onnx` | 232 589 | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` | на комп'ютері клініки поруч зі скриптами перепису і в кеші сесії чату | ваги моделі (OpenCV Zoo, MIT); джерело й sha256 — `packages/dental-photo/tools/archive_census/README.md` |

Скіл специфікації (тоді `dental-os-photo-spec`, тепер `photo-spec`) показано в чаті вночі 10.12 карткою: у нього лише `SKILL.md`, окремого файла немає. Усі чотири файли `.skill` зібрано до перенесення; сесії з підключеним репозиторієм вони не потрібні — вона бере скіли з `.claude/skills/`.

Решта кешу сесії — похідні файли: сторінки історії чату, робочі копії нотаток і скілів, пробні пакунки, запасні копії перед злиттями, вхідні файли для перевірки скриптів. Перелік із sha256 і причиною для кожного — `cache-outside-git-2026-12-10.tsv` (260 рядків). Кеш сесії зникне разом із сесією; унікального в ньому не лишилось.

На комп'ютері клініки лишаються файли з назвами тек і карток пацієнтів (списки кандидатів, кеші підрахунку). Їх не копіювали й не копіюють: `packages/dental-photo/tools/archive_census/README.md`.

## Чинне стартове повідомлення (10.12.2026)

Вставте першим повідомленням у новий чат того самого Проєкту. Рядок «Сьогодні» заповніть або видаліть.

```
Продовжуємо модуль аналізу стоматологічних фото — пакет packages/dental-photo у монорепо soloveeej/dental_os.

1. Підключи репозиторій soloveeej/dental_os з правом запису. Якщо пушити не можеш — зупинись і скажи, патчів не роби.
2. Прочитай CLAUDE.md і docs/architecture.md, потім скіл модуля фото .claude/skills/photo-module/SKILL.md і працюй за ним: він називає файли стану, команди й порядок роботи.
3. Пакет перенесення чату розробки — docs/handoff/dental-photo/ (спершу MANIFEST.md). Zip із чату не потрібен.
4. Покажи команди й числа: тести пакета, check-config.
5. Нічого з того, що чекає мого рішення (packages/dental-photo/docs/open-questions.md), не починай і не обирай за мене.
6. Після роботи онови розділ «Стан» у packages/dental-photo/README.md і нотатку claude/photo-analysis.md, запуш у main.

Сьогодні: <мої рішення з номерами питань — або що зробити, напр. «онови специфікацію під код»>.
```
