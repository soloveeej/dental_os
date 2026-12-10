# Пакет перенесення модуля бокової ТРГ — маніфест

Ця тека — пакет перенесення розробницького чату модуля `packages/dental-ceph`. Більшість його файлів піднято в репозиторій ще 09.12.2026, у `packages/dental-ceph/docs/history/handover-2026-12-04/`; тут лежать решта файлів пакета, цей маніфест і те, як пакет збирали. Zip із чату більше не потрібен: кожен його файл або лежить у репозиторії, або названо нижче з причиною. Де саме — каже таблиця «Файли пакета».

## Звідки

| | |
|---|---|
| Чат | «ТРГ», розробницький чат модуля: `https://claude.ai/chat/2a9e03eb-cee7-4d42-b1ee-f89fbede2ac4` |
| Пакет | `dental-ceph-paket-2026-12-04.zip`: 1 766 649 байтів, sha256 `c35b3023dcb1f320a2c4883e61fd0db6132648d43459e2ecf8975116c7a78199`, 47 файлів. Зібрано 04.12.2026 за запитом на вісім блоків (дослівно — `packages/dental-ceph/docs/history/user-decisions/request_2026-12-04.md`) |
| `main` на момент збирання | `c0e79da`: так записано в пакеті (`05-hotovi-materialy/00-zmist-materialiv.md`), і знімок коду в пакеті дорівнює цьому коміту |
| Піднято | 09.12.2026 — 24 файли в `packages/dental-ceph/docs/history/handover-2026-12-04/` (коміт `68c23ca`); 10.12.2026 — решта, за запитом `request-2026-12-10.md` (у цій теці). Вміст порівняно з `main` @ `8766beb` (`lift-2026-12-10/manifest-table-check.txt`) |

## Спершу прочитайте: що змінилося після 04.12

Блоки збережено як є, тому частина їхніх слів застаріла. Правду кажуть файли пакета `packages/dental-ceph`: розділ «Стан» у `README.md`, `docs/audit_17_11.md` («Що лишилося»), `docs/stage2.md`, `configs/decisions.yaml`.

1. **Скіли.** `03-skily/` пакета — вісім чернеток від 04.12. Це запис, а не живі скіли: 09–10.12 їх зведено в скіл модуля й розділи трьох спільних скілів, і ці скіли двічі читав агент без контексту чату (`packages/dental-ceph/docs/history/rescue-2026-12-09/agent-checks.md`). Чинні скіли й відповідність — розділ «Скіли».
2. **Стартове повідомлення.** `08-startove-povidomlennia.md` перелічує, що прочитати, і стан на 04.12. Чинний текст — у кінці цього файла.
3. **Нотатка Проєкту.** `05-hotovi-materialy/ceph-analysis.md` — довга нотатка від 25.11. У Проєкті з 10.12 лежить коротка; довга — `packages/dental-ceph/docs/history/ceph-analysis-note-2026-11-25.md`.
4. **План у Claude Docs.** Експорт у пакеті — ревізія 162. 10.12.2026 документ на тій самій ревізії, тож експорт чинний.
5. **Стан.** Код модуля після 04.12 не змінювався (0.11.0.dev30 від 25.11); додано лише документи, докази й скіли. Хеші `main` і числа тестів у блоках — на 04.12.

## Файли пакета

Стан:
- **піднято** — файл лежить у цій теці з тим самим sha256;
- **вже був** — у репозиторії вже лежав файл із тим самим вмістом (порівняно `git hash-object` із `git ls-tree -r origin/main`); копію не піднято;
- **вже був, без останнього порожнього рядка** — той самий текст; файл пакета закінчувався порожнім рядком, який під час коміту 09.12 прибрав хук репозиторію, тому sha256 інший;
- **вже був, під заголовком** — той самий текст, перед яким у репозиторії стоять рядки заголовка;
- **відрізняється** — копія документа репозиторію, яка відрізняється від нього; чинний — файл репозиторію;
- **не піднято** — з причиною.

| Файл пакета | sha256 файла пакета | Стан | Де лежить або чому |
|---|---|---|---|
| `00-zmist.md` | `f73a7c5ee85630f68ded25b6826a906eea754b1b85fb13a76dcce7873f569225` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/00-zmist.md` |
| `01-pasport.md` | `75e90b2051b8b6543ee5e82c5d048249ca4acb79c05f845f6ee34eb8ae528946` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/01-pasport.md` |
| `02-instruktsii-proektu.md` | `f15035a3188cc75d1fd2459150b80bfe4acf93bc1a80aea2100b3844be378315` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/02-instruktsii-proektu.md` |
| `03-skily/druha-nezalezhna-realizatsiia/SKILL.md` | `5c69010e707bae4500de169118ba4fb4b24554d507bfbcdf9223687c00757f2e` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/druha-nezalezhna-realizatsiia/SKILL.md` |
| `03-skily/druha-nezalezhna-realizatsiia/shablon-promptu-druhoi-realizatsii.txt` | `523ad2481059f7e568879fae8e5aa50fc890b511c81008c037b5b65dfb9d5bf4` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/druha-nezalezhna-realizatsiia/shablon-promptu-druhoi-realizatsii.txt` |
| `03-skily/nezalezhnyi-ohliad-z-polomkamy/SKILL.md` | `9f53988bf46bd9c3e349f316fa85d3e5bd4ef931033d8f21e0e9717b4a6abcef` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/nezalezhnyi-ohliad-z-polomkamy/SKILL.md` |
| `03-skily/nezalezhnyi-ohliad-z-polomkamy/shablon-promptu-ohliadu-partii.txt` | `dd226a06cb36c665544cf65d47c83034f757d49ddc06100de4b237fc900fa511` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/nezalezhnyi-ohliad-z-polomkamy/shablon-promptu-ohliadu-partii.txt` |
| `03-skily/nezalezhnyi-ohliad-z-polomkamy/shablon-promptu-ohliadu-znakhidok-ukr.txt` | `dc11c30236c54ae03641d8388d56764de47d5cbc26f39aa6bfca4b4f9fc83607` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/nezalezhnyi-ohliad-z-polomkamy/shablon-promptu-ohliadu-znakhidok-ukr.txt` |
| `03-skily/paket-perenesennia-chatu/SKILL.md` | `7efc41c49beab617f50cab3ad2e601fb832cb9b6192d0eeb1534a9a72ddd3b65` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/paket-perenesennia-chatu/SKILL.md` |
| `03-skily/perevirka-pokryttia-na-fantomakh/SKILL.md` | `586bde40ce7aba7a6db576368425d6c239db6c572f86c2a2f3491c944d62c499` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/perevirka-pokryttia-na-fantomakh/SKILL.md` |
| `03-skily/prodovzhennia-roboty/SKILL.md` | `68e7a758ae431d1b0f5a45c323d1e77808d5ada21620997c79cab299074bf52c` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/prodovzhennia-roboty/SKILL.md` |
| `03-skily/rishennia-likaria-u-kod/SKILL.md` | `699cc8335b7f5f28478d1ac37689db113e73bbfcfe755397d97f9820dcb5daf6` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/rishennia-likaria-u-kod/SKILL.md` |
| `03-skily/zakryttia-znakhidky-audytu/SKILL.md` | `370e053b1a272ba6806007642b58112b9d45e06581dfa0df2a6c0488c2b6684e` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/zakryttia-znakhidky-audytu/SKILL.md` |
| `03-skily/zakryttia-znakhidky-audytu/zrazok-povidomlennia-komitu.txt` | `c56d4519366d9fd67c26894b3b9fc5a8f191840f15ce8e14a2583467a1ff2548` | вже був, без останнього порожнього рядка | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/zakryttia-znakhidky-audytu/zrazok-povidomlennia-komitu.txt` — той самий текст; порожній рядок у кінці прибрав хук `end-of-file-fixer` |
| `03-skily/zakryttia-znakhidky-audytu/zrazok-rozdilu-audytu-P2-05.md` | `2c1edd690d5f20e2b4ed75078e814832e7b08b55926509aabbe98860ba4a3253` | вже був, без останнього порожнього рядка | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/zakryttia-znakhidky-audytu/zrazok-rozdilu-audytu-P2-05.md` — той самий текст; порожній рядок у кінці прибрав хук `end-of-file-fixer` |
| `03-skily/znimky-v-klinitsi/SKILL.md` | `4301bd6e0530ca101a9f0836894ea2a54263a70093678b536af6c20b350942aa` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/03-skily/znimky-v-klinitsi/SKILL.md` |
| `04-baza-znan/04-baza-znan.md` | `28c1c4d8b50174106241eb18ab01fb7e7ed58861c02325967c6f0dd1b4c3b623` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/04-baza-znan/04-baza-znan.md` |
| `04-baza-znan/khronolohiia.md` | `51ad8d953613bd6420336654b143bac22b6155f1f21bc93682d834132d00ae4e` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/04-baza-znan/khronolohiia.md` |
| `04-baza-znan/neperevireni-chysla.md` | `ba60909b091dc72483439d46bf54ba72fa12303f58ec50de9df00819bc2d623f` | вже був, без останнього порожнього рядка | `packages/dental-ceph/docs/history/handover-2026-12-04/04-baza-znan/neperevireni-chysla.md` — той самий текст; порожній рядок у кінці прибрав хук `end-of-file-fixer` |
| `04-baza-znan/reiestr-rishen.md` | `d2a04d663b54121047fbd108613934a9ddff61fb2289cd5e706de2e6deabe779` | піднято | `docs/handoff/dental-ceph/04-baza-znan/reiestr-rishen.md` |
| `04-baza-znan/vidkryti-pytannia.md` | `c27842c4a57246e989fa1b7dc4e9de8da6f1f3f9490bd323b25494215509375c` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/04-baza-znan/vidkryti-pytannia.md` |
| `05-hotovi-materialy/00-zmist-materialiv.md` | `97a7c1fca07a35004fcaceb72e0d98ae9abefb33ee09a7b6edff759b247d5cdc` | піднято | `docs/handoff/dental-ceph/05-hotovi-materialy/00-zmist-materialiv.md` |
| `05-hotovi-materialy/ceph-analysis.md` | `372eb1ee3e26e72724641a7deb43df1286fa332a6e01e7dbb747b4344fae6823` | вже був, під заголовком | `packages/dental-ceph/docs/history/ceph-analysis-note-2026-11-25.md` — той самий текст під рядками заголовка, які додано 09.12 (3 рядки) |
| `05-hotovi-materialy/dental-ceph-0.11.0.dev30-snapshot.zip` | `f3531b6a0494b454b8e5792119dbeb793ddb2cca148803e2ec8d7d67971cbf83` | не піднято | архів і знімок коду: git не приймає архівів, код живе в `packages/dental-ceph` (розділ «Знімок коду») |
| `05-hotovi-materialy/plan-rozrobky-Analiz-bokovoi-TRG.md` | `22154ca812a65be1401653297bde0959ccea5690e7fb053d6d3f39b63b4a9f45` | вже був | `packages/dental-ceph/docs/history/plan-export-2026-11-25.md` |
| `05-hotovi-materialy/prompty.md` | `0a5e7d82033e54e24e325457ccd733bb8ce99958aede9a4e2bfd2a24a2d2a7d2` | вже був, без останнього порожнього рядка | `packages/dental-ceph/docs/history/handover-2026-12-04/05-hotovi-materialy/prompty.md` — той самий текст; порожній рядок у кінці прибрав хук `end-of-file-fixer` |
| `05-hotovi-materialy/repo-docs/configs__decisions.yaml` | `86f5f6003f413ffd0ba1c40aa90771d83385cdd1218b60900e3c9b582a62e588` | вже був | `packages/dental-ceph/configs/decisions.yaml` |
| `05-hotovi-materialy/repo-docs/docs__annotator.md` | `4009a4b220b3f48a81d6bceff645426c898b959ccb1f9ddef59c4248a2898755` | вже був | `packages/dental-ceph/docs/annotator.md` |
| `05-hotovi-materialy/repo-docs/docs__assumptions.md` | `662c3dd57e6dddffb99fad570cb76c8b2ee6bd1f3d8c51a12c5ac9ffbad01874` | вже був | `packages/dental-ceph/docs/assumptions.md` |
| `05-hotovi-materialy/repo-docs/docs__audit_17_11.md` | `9c1c263a8475873cdafcd389879b737add6cf6453896561582d161c78e0aa2fb` | вже був | `packages/dental-ceph/docs/audit_17_11.md` |
| `05-hotovi-materialy/repo-docs/docs__coverage.md` | `5f8c5e3b49f38670085451982399e4ab9768e11ef21562772f31cf659e7ebc0a` | вже був | `packages/dental-ceph/docs/coverage.md` |
| `05-hotovi-materialy/repo-docs/docs__decisions.md` | `84b4d91b81270af1d4fe313f978a692dcb86a574c5b9f0037fcf1f2d829a56e4` | вже був | `packages/dental-ceph/docs/decisions.md` |
| `05-hotovi-materialy/repo-docs/docs__devices.md` | `6fe3a0218c316c9bdb1667a3ce36ba8acf3b23e4b8b442bfd45d6b3a9af201b7` | вже був | `packages/dental-ceph/docs/devices.md` |
| `05-hotovi-materialy/repo-docs/docs__ear_rods.md` | `e63e1ef1eb76350aec623a0f6118b19d066c3fe37b6ba76ad4a2b2921cb0372f` | вже був | `packages/dental-ceph/docs/ear_rods.md` |
| `05-hotovi-materialy/repo-docs/docs__measurements.md` | `aa766212a48fe3fd96feb0e8fda113fb75c9c3574f0fccd58c062c1e9dc8c57c` | вже був | `packages/dental-ceph/docs/measurements.md` |
| `05-hotovi-materialy/repo-docs/docs__primitives.md` | `1236d25258e1c174f520b3b4fe21cf6e7fc3f9ae568e12d90573cb56031930eb` | вже був | `packages/dental-ceph/docs/primitives.md` |
| `05-hotovi-materialy/repo-docs/docs__risks.md` | `d8c4ca674d60cf11ec5e9a56ed8c5772f6954504b8b0852d252e1a1dda1e08f1` | вже був | `packages/dental-ceph/docs/risks.md` |
| `05-hotovi-materialy/repo-docs/docs__stage2.md` | `de5e67ab3c1512f015f809c35a55379de0619bb89c1530bbcc597d9efa7a8efe` | вже був | `packages/dental-ceph/docs/stage2.md` |
| `05-hotovi-materialy/repo-docs/packages-dental-ceph__README.md` | `14c58d16776d23c7662af5639a308dc4d29b58b898004b53aeb1b75809f2c165` | відрізняється | копія документа репозиторію `packages/dental-ceph/README.md`: дорівнює йому на `c0e79da`; чинний файл новіший (коміти `68c23ca`). Копію не піднято |
| `05-hotovi-materialy/repo-docs/reference__README.md` | `d9357ba49c0c4dfb3689f7f1da52ecb9906b6ff024ec113ff8d3cb6459f04899` | вже був | `packages/dental-ceph/reference/README.md` |
| `05-hotovi-materialy/repo-docs/reference__spec__doubling.md` | `32e3385da04f828641e4f5fed52b2ce6da01af692f9433e09563f78545f8044e` | вже був | `packages/dental-ceph/reference/spec/doubling.md` |
| `05-hotovi-materialy/repo-docs/reviews/README.md` | `7e74f4f75aa070312e95d1acb3cf01ef7978a0d1fc7da11c326d518847796b4c` | відрізняється | копія документа репозиторію `packages/dental-ceph/docs/reviews/README.md`: дорівнює йому на `c0e79da`; чинний файл новіший (коміти `68c23ca`). Копію не піднято |
| `05-hotovi-materialy/repo-docs/reviews/audit_17_11_batch_25_11.md` | `9440e159181fd8537dd390646aa85bf3623c2658a150b6d3ab9f58981e1942c9` | вже був | `packages/dental-ceph/docs/reviews/audit_17_11_batch_25_11.md` |
| `05-hotovi-materialy/repo-docs/reviews/audit_17_11_p2_08_p2_03_p2_11.md` | `980f48d426ca4faceeb73a32dcb0104e38b6c6d037f6b5ffbe71132e4831a73e` | вже був | `packages/dental-ceph/docs/reviews/audit_17_11_p2_08_p2_03_p2_11.md` |
| `06-uroky.md` | `18b03ab50bfa1a38332d6916d74e36d683114c2a9ca054f0796cd7146c97e22e` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/06-uroky.md` |
| `07-vidkryti-pytannia-i-kroky.md` | `06686bea868ff82727bb34cc2743c63e38e4859b411db610363031f77334a5b2` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/07-vidkryti-pytannia-i-kroky.md` |
| `08-startove-povidomlennia.md` | `c4d31c83992b1e3a6ec074424c1e7b828a75b81261448a542f11b6c7218ea7d0` | вже був | `packages/dental-ceph/docs/history/handover-2026-12-04/08-startove-povidomlennia.md` |

Разом 47: піднято 2, вже був 37, вже був без останнього порожнього рядка 4, вже був під заголовком 1, відрізняється 2, не піднято 1.

## Знімок коду

`05-hotovi-materialy/dental-ceph-0.11.0.dev30-snapshot.zip` (1 188 384 байти, sha256 `f3531b6a0494b454b8e5792119dbeb793ddb2cca148803e2ec8d7d67971cbf83`) не піднято: git не приймає архівів, а код живе в `packages/dental-ceph`. Знімок порівняно з `main` @ `8766beb` файл за файлом (`lift-2026-12-10/snapshot-compare.txt`): зі 138 файлів 134 збігаються. Чотири відрізняються — `docs/architecture.md`, `scripts/guard_private_files.py`, `packages/dental-ceph/README.md`, `packages/dental-ceph/docs/reviews/README.md`, — і кожен із них дорівнює своєму файлові на `c0e79da`: відмінність — пізніші коміти в `main` (`0b34a71`, `a67450f`, `5346e23`, `68c23ca` і коміт `ceph:` від 10.12.2026, зроблений разом із цим маніфестом), а не втрачена робота. Незакоміченого коду в знімку немає.

## Поза пакетом: що ще зробив чат і де це лежить

| Що | Де |
|---|---|
| архів чату: ТЗ, рішення лікаря дослівно, повідомлення за ходами, хроніка, 39 промптів оглядів, 259 скриптів з тимчасової теки, опис «що було → куди пішло» | `packages/dental-ceph/docs/history/` (його `README.md`; коміти `68c23ca`, `3b40db2`) |
| докази порятунку чату 09–10.12: журнал, прогін кожної команди скілів, дві перевірки скілів агентом, інструменти, підсумковий звіт | `packages/dental-ceph/docs/history/rescue-2026-12-09/` |
| план розробки з Claude Docs, ревізія 162 | `packages/dental-ceph/docs/history/plan-export-2026-11-25.md` |
| звіти незалежних оглядів дослівно | `packages/dental-ceph/docs/reviews/` |
| скіл модуля й розділи про dental-ceph у спільних скілах | розділ «Скіли» |

Піднято разом з маніфестом (у пакеті цього не було): запит на підняття і звіт про нього, те, чим пакет збирали й перевіряли 04.12 (`zbirka-2026-12-04/`), і робочі файли самого підняття (`lift-2026-12-10/`):

| Файл цієї теки | sha256 | Що це |
|---|---|---|
| `request-2026-12-10.md` | `5589f99359f5ca4cdd47813c0cd3083397e9b19b17a6a6bf58c9f17ad1b935e8` | запит користувача від 10.12.2026, за яким це піднято, дослівно (хук додав кінцевий перенос рядка) |
| `report-2026-12-10.md` | `c3f4b159eee633dbd5fcfd27f6fddc730f838736fa89e1c0215046f66425f5b5` | звіт про підняття: що не піднято й не перевірено, коміти, числа, скіли, готові рядки для спільних файлів, команди й вивід |
| `zbirka-2026-12-04/tests-dental-ceph.txt` | `41631eb33053da494762e832d3ddb520750f6a8d37d0d364c0db6096e38f9079` | журнал тестів пакета, якими перевірено стан перед збиранням пакета 04.12 (1137 passed) |
| `zbirka-2026-12-04/tests-repo.txt` | `b77cf10809ecbe3dec541e66d74af5f190bcde6580ff799b0024a9fe25191720` | журнал тестів репозиторію того ж дня (97 passed, 1 skipped) |
| `zbirka-2026-12-04/gen_mech.py.txt` | `0b92f032f2d4a4375e5ec9f7a6369537bee2ef93b6f6394d5c11fd85fbef727b` | скрипт, що зібрав механічні частини пакета: реєстр, відкриті питання, неперевірені числа, хронологію, промпти, копії |
| `zbirka-2026-12-04/extract.py.txt` | `9ffe8753cdb35fbf700a1b9c8624c2c3586b7ef922e12d21f99e30c5245f27f5` | скрипт, що дістав із сторінок історії повідомлення, промпти агентів і відповіді |
| `zbirka-2026-12-04/page.py.txt` | `41781b7e84497b1cf7ab5b2df6619159acf0678e87b56542f7705028fe9ff6b7` | скрипт, що зберігав сторінку історії у файл |
| `lift-2026-12-10/README.md` | `aeb1c2c07afa9b558dfc3a8423dc037081a0f3527606155aef4add45e3f7c308` | що лежить у теці робочих файлів підняття 10.12 |
| `lift-2026-12-10/build_handoff_manifest.py.txt` | `7ae92462668aec1de16fa46cfd0e34c9c482bb6030a54826fd2293b53b6f3b0a` | скрипт, що склав таблицю «Файли пакета» цього маніфесту |
| `lift-2026-12-10/manifest-table-check.txt` | `b6f43699127f2fc294a122bba301e7815dbef71ce6b21e6d20ae02e0d48cf417` | його запуск на `main` @ `8766beb`: рядки збігаються з таблицею |
| `lift-2026-12-10/compare_snapshot.py.txt` | `9fbf813e4eeec22d4f81819a06a05fe923623fa096d2b5a7f6bbdcee5341dd7c` | скрипт, що порівняв знімок коду з `main` файл за файлом |
| `lift-2026-12-10/snapshot-compare.txt` | `df54ea882e0d8f1db1bcab70058839de75f8c58d3505c952673f905817e036cf` | вивід цього порівняння |
| `lift-2026-12-10/run_skill_commands.py.txt` | `8b6b08a10016dc99889154213fd6e49ae610235b2ebd8bf9375f7b068bf4f42a` | скрипт, що запустив кожну команду скілів після перенесення скіла модуля |
| `lift-2026-12-10/gen_refs.py.txt` | `9ce89a8e958f1684721b5c204007b5506e90a37d0d3d3409ce87a8d0d479f969` | скрипт, що оновив довідники скіла модуля з файлів пакета |
| `lift-2026-12-10/skill-commands-run.txt` | `0d71ed8ab49d2af028f69ce235ff9360027f5f625102f31efd2f322d82cb96c2` | журнал того прогону команд: код виходу й час кожної |
| `lift-2026-12-10/fill_also_lifted.py.txt` | `2bc174389a7ed3647be632463a363d8b4e3bf84ca6d3654558c187f3a2c41d6d` | скрипт, що вписує в цей маніфест таблицю «Файл цієї теки» з файлів на диску |
| `lift-2026-12-10/edit_note_lift.py.txt` | `3032848d7ddb04983889ed5ec80105d425c683d7bdc745438f0782588fceda64` | скрипт, що вніс у нотатку Проєкту `claude/ceph-analysis.md` рядки про це підняття: пари «було → стало» |

Скрипти мають суфікс `.txt`, щоб їх ніщо не збирало й не імпортувало. Скрипти `zbirka-2026-12-04/` писано під сесію 04.12, відтоді вони не запускались; скрипти `lift-2026-12-10/` запускались 10.12, їхній вивід лежить поруч.

## Поза git

| Файл | Байтів | sha256 | Де лежить | Чому не в git |
|---|---|---|---|---|
| `dental-ceph-paket-2026-12-04.zip` | 1 766 649 | `c35b3023dcb1f320a2c4883e61fd0db6132648d43459e2ecf8975116c7a78199` | чат «ТРГ», 04.12.2026 | архів; його вміст — у репозиторії (таблиця вище); більше не потрібен |
| `trg-chat-pages-2026-12-09.zip` | 2 617 306 | `a42ef5831bf4987d68de558bf87c0b554dbc1dadc5e0c7dcda4261cd1d1d4a23` | чат «ТРГ», 10.12.2026 | сирі сторінки історії чату: 74 ходи зі 121, 13 МБ тексту, два файли понад 1 МБ. Усе, що з них дістали, — у `packages/dental-ceph/docs/history/`; самі ходи лишаються в чаті |
| `dental-os-ceph.skill` | 47 350 | `2c5b5974bf5d6dcff8e5e0a54ca2b7139e1b84e9ceb78dbb9a00b299114ab7ea` | чат «ТРГ», 10.12.2026 | архів; зібрано з `main` @ `de2eb21`; вихідники — у репозиторії; назва стара — тепер це скіл `ceph-module` |
| `dental-os-audit-fix.skill` | 26 852 | `3aa6228aaa58a8044a2281e950f9205a146227c87e6cd69dce997f0e5b97ca01` | чат «ТРГ», 10.12.2026 | архів; зібрано з `main` @ `de2eb21`; вихідники — у репозиторії |
| `dental-os-independent-review.skill` | 48 598 | `489cae983e569bcd515e9d0f055f4143f28aec4fad5a646d151012cce9ca5876` | чат «ТРГ», 10.12.2026 | архів; зібрано з `main` @ `de2eb21`; вихідники — у репозиторії |
| `dental-os-handover.skill` | 52 225 | `9165e01bc82cba84bb231d61f565fb08d0ed71625b52e743321dc5835a7f86ff` | чат «ТРГ», 10.12.2026 | архів; зібрано з `main` @ `de2eb21`; вихідники — у репозиторії |

Лише в кеші сесії чату (не результати, а проміжні файли збирання 04.12; не піднято): `prompts.json` (42 111 байтів, sha256 `352f3d528938b04c87ed34397ec9d9964c526c11cf27822d31ff337a928d13ec`) — промпти агентів, дістані з історії, їхній текст — у `05-hotovi-materialy/prompty.md` і `packages/dental-ceph/docs/history/review-prompts/`; `note_1.md` (241 032 байти, sha256 `a653ba3b90ce4d33cb00c52a9e52dcc965498a5d9c9e2fdb10f4c5eccf43161f`) — проміжна редакція нотатки Проєкту від 25.11, від остаточної відрізняється двома рядками; `t1.json`, `human.md` і три сирі сторінки історії. Локальна гілка `backup-ceph-skills-740f2c4` у клоні сесії — чернетка коміту скілів до злиття зі скілами інших чатів; її зміст увійшов у `6275ae8`, гілку не пушено.

## Скіли

У цій теці скілів немає. Чинні:

| Чернетка пакета 04.12 (`handover-2026-12-04/03-skily/…`) | Чинний скіл |
|---|---|
| `prodovzhennia-roboty`, `rishennia-likaria-u-kod` | `.claude/skills/ceph-module/` — скіл модуля (до 10.12.2026 — `skills/dental-os-ceph/`) |
| `perevirka-pokryttia-na-fantomakh` | `.claude/skills/ceph-module/`: `references/coverage.md`, `scripts/coverage_chunk.sh` |
| `znimky-v-klinitsi` | `.claude/skills/ceph-module/`: правила пакета; порядок роботи з анотатором — `packages/dental-ceph/docs/annotator.md` |
| `zakryttia-znakhidky-audytu` | `skills/dental-os-audit-fix/` — спільний; розділ «У dental-ceph», `scripts/audit_left.sh`, `references/trg-*` |
| `nezalezhnyi-ohliad-z-polomkamy`, `druha-nezalezhna-realizatsiia` | `skills/dental-os-independent-review/` — спільний; підрозділ «У dental-ceph», `scripts/mutate.py`, `references/trg-*` |
| `paket-perenesennia-chatu` | `skills/dental-os-handover/` — спільний; `scripts/extract_all.py`, `scripts/skill_lint.py`, `references/history-reading.md` |

## Чинне стартове повідомлення

```text
Продовжуємо модуль бокової ТРГ dental-ceph. Підключи репозиторій soloveeej/dental_os з правом запису, увімкни скіл
ceph-module (.claude/skills/ceph-module/ у репозиторії) і зроби його перші дії.
Мої рішення: …
Скажи одним абзацом стан і що чекає моїх рішень, далі працюй за моїми відповідями. Звіт HTML/PDF і нові правила
для Ar з одним контуром поки не роби.
```

Рядок «Мої рішення» допишіть або приберіть.

## Як перевірити маніфест

З кореня клону. Для рядків таблиці «Файли пакета» зі станом «піднято» або «вже був» sha256 файла в `origin/main` має дорівнювати sha256 файла пакета; для рядків таблиці «Файл цієї теки» — sha256, названому в рядку:

```bash
git fetch -q origin && python3 - <<'PY'
import hashlib, re, subprocess
H = "docs/handoff/dental-ceph/"
STATES = ("піднято", "вже був", "вже був, без останнього порожнього рядка", "вже був, під заголовком", "відрізняється", "не піднято")
n = {"package": 0, "this folder": 0, "DIFFERS": 0, "not compared": 0}
for line in open(H + "MANIFEST.md", encoding="utf-8"):
    m = re.match(r"\| `([^`]+)` \| `([0-9a-f]{64})` \| ([^|]+) \|(?: `([^`]+)`)?", line)
    if not m:
        continue
    state = m.group(3).strip()
    if state in STATES and state not in ("піднято", "вже був"):
        n["not compared"] += 1
        continue
    kind, path = ("package", m.group(4)) if state in STATES else ("this folder", H + m.group(1))
    blob = subprocess.run(["git", "show", "origin/main:" + path], capture_output=True).stdout
    same = hashlib.sha256(blob).hexdigest() == m.group(2)
    n[kind if same else "DIFFERS"] += 1
    if not same:
        print("DIFFERS", path)
print(n)
PY
```

Має вийти `'DIFFERS': 0`; `'not compared'` — рядки, де sha256 і не має збігатися (близькі копії, копії документів, знімок коду).
