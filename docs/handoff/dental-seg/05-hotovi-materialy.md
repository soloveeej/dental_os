# 5. Готові матеріали

Тексти нижче — дослівно. Довгі документи лежать окремими файлами в `05-materialy/` — це копії файлів репозиторію на
коміті `81c5cfd` (25.11.2026), тобто останні версії з цього чату.

**Код не скопійовано**, і це навмисно: за твоїм правилом проєкту код живе лише в репозиторії
`soloveeej/dental_os`, а zip-архіви з чатів не використовуються. Увесь код цього чату — 85 комітів сесії в `main`,
від `23c9bd0` (01.11, імпорт aligner-seg) до `81c5cfd` (25.11); перелік із темами — `04-baza-znan.md`, розділи 4.3 і
4.5. Знайти їх у клоні: `git log --grep "session_01FE4eWX8MSok5xqPjUmbvdK" --oneline` (клон може бути неглибоким —
спершу `git fetch --deepen=400`).

---

## 5.1 Завдання на виправлення аудиту (твій промпт, який добре спрацював)

Збереглися дослівно правила, формат і порядок; решти першого повідомлення (вступу й вкладень) я вже не бачу.

Правила:
```
1. Спершу прочитай CLAUDE.md, docs/architecture.md, packages/dental-seg/CLAUDE.md і docs/STATUS.md.
2. Аудит бачив лише main. Якщо щось уже виправлено після eaad433 — покажи коміт і тест, не переробляй.
3. Кожну знахідку закривай за її критерієм приймання, з командою та виводом. Не запущено = «не запущено».
4. Коміти з префіксом seg:, тести пакета перед комітом, оновити STATUS.md, decisions.md, CHANGELOG.md.
5. Жодних запусків пода без мого погодження з оцінкою годин.
6. Не вигадуй пороги й норми; де потрібне рішення лікаря — зупинись і спитай мене.
```

Формат:
```
Спершу таблиця: ID знахідки · вже виправлено (коміт) / погоджуюсь / заперечую (з доказом) · план · зусилля. Потім починай з P0-01. Після кожної знахідки: коміт, команда перевірки, вивід.
```

Порядок:
```
1) P0-01 → 2) P1-01 → 3) P1-04 (реєстрація архівів і ваг) → 4) P1-03 → 5) P1-02 → 6) P1-06 → 7) P1-07 + тест детермінованості + тест EC-02 → 8) P2-02, P2-03 → 9) P2-01 → 10) людська частина фази 2 (G-35).
```

Для іншого модуля: заміни `packages/dental-seg/...`, префікс `seg:`, хеш аудитованого коміту й порядок.

## 5.2 Інструкція проєкту (чинна, дослівно)

```
Код проєкту живе лише в приватному GitHub-репозиторії soloveeej/dental_os (монорепо: packages/dental-seg, dental-ct, dental-ceph, dental-tmj-mri). Для будь-якої роботи з кодом спершу підключи цей репозиторій і прочитай його CLAUDE.md та docs/architecture.md; zip-архіви з чатів не використовуй. Стан модуля — у його файлах у репозиторії та в нотатках claude/*.md цього проєкту; після роботи оновлюй їх і пуш у main.
```
Розширена версія для вставки — `02-instruktsii-proiektu.md`.

## 5.3 Твої формулювання, що задають правила (дослівно, з гейту фази 0)

G-06 (Q6):
```
поки юрист не підтвердив, скани клініки лишаються на Mac — для попередньої розмітки й оцінки тесту на CPU. На под вони не йдуть і в жодні ваги не потрапляють, зокрема в дослідницькі. Дослідницькі ваги теж навчаються на поді, а розділ 8 промту дозволяє передачу лише після підтвердження юриста. Юристу ставлю одне питання: чи покривають ті самі згоди, які він перевірив для фото, знеособлені скани та їх передачу підряднику (RunPod) для навчання моделей. Фазу 1 це не гальмує, бо їй потрібні лише відкриті набори.
```

G-11 (13.2), поріг переливу межі:
```
а) — для межі з яснами. Для межі між зубами — окремо 0,5 мм (або 95-й перцентиль розбіжності техніків, якщо він більший). Моя планка — без переливу на сусідній зуб. Перелив 1 мм на контакті вдвічі більший за звичний IPR на фронтальному контакті (≈ 0,5 мм) і псує ширини для Болтона та аналізу місця.
```
Повний текст твоїх відповідей на гейт фази 0 — `05-materialy/GATE_phase0.md`.

## 5.4 Шаблон повідомлення коміту (як у всіх комітах чату)

```
seg: <що змінилося> (D-xx)

<що знайдено / навіщо; що зроблено; що лишилося>

Tests: <файли тестів> (<N>). From packages/dental-seg with torch (python3 -m pytest -q -m "not slow"
tests): <N> passed, <M> deselected. Without torch (uv run pytest packages/dental-seg/tests -m "not slow"): <N>
passed, <K> skipped, <M> deselected. Repository (uv run pytest tests): <N> passed. build_docs.py: all checks passed.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01FE4eWX8MSok5xqPjUmbvdK
```
(У новому чаті рядок `Claude-Session` буде з посиланням на нову сесію. Дат у повідомленнях комітів немає.)

## 5.5 Команди для лікаря — тест клініки (етап 6, D-91)

Пробний запуск на двох сканах, потім те саме без `--limit`:
```bash
dentalseg clinic-test --labels data/raw/clinic_labeled --selection selection/selection.csv \
    --out reports/clinic_test --checkpoint models/teeth3ds_v1.pt \
    --second-route models/cand_b.pt --candidate cand_b=models/cand_b.pt \
    --dentition-list D:/private/dentition.csv \
    --deny-table D:/private/ids.csv --deny-table D:/private/scans_private.csv --limit 2
```
Перед ним — повторний `alignerseg collect` після перегляду лікарем:
```bash
alignerseg collect --returned returned/ --anon anon_share --prelabels prelabels \
    --selection selection/selection.csv --out data/raw/clinic_labeled --report reports/collect_02
```
У чат — лише `reports/clinic_test/clinic_test_results.zip`. Повний runbook — `05-materialy/clinic_test_uk.md`.

## 5.6 Команди для пода 2-5 (G-52, G-61)

На Mac, у теці з архівом:
```bash
shasum -a 256 -c SHA256SUMS_dental-seg-runpod-fd2188b.txt
```
На поді:
```bash
cd /workspace && python3 -m zipfile -e "$(ls -t /workspace/dental-seg-*.zip | head -1)" /workspace && bash /workspace/dental-seg/scripts/runpod_phase2_run5.sh
```
Статус: `bash /workspace/dental-seg/scripts/runpod_phase2_run5.sh status`; журнал
`tail -n 30 -f /workspace/phase2-run5/run.log`. Після завершення: завантажити `results_phase2_run5.zip` і
`SHA256SUMS_phase2_run5.txt`, на Mac `shasum -a 256 -c SHA256SUMS_phase2_run5.txt`, надіслати в чат і лише тоді
зупинити под. Повний runbook — `05-materialy/runpod_phase2_run5.md`.

## 5.7 Файли в `05-materialy/`

| Файл | Що це | Чий текст |
|---|---|---|
| `brief_dental-seg-prompt-v1.2.md` | майстер-промпт (бриф) dental-seg v1.2 — промпт, з якого почався чат; заповнюється й надсилається одним повідомленням | твій промпт, складений в іншому чаті (артефакт «Промт: система сегментації STL-моделей для стоматології», 31.10); копія `claude/dental-seg-prompt.md`; 08.11 доповнено твоїм текстом G-37 |
| `GATE_phase0.md` | твої відповіді на гейт фази 0 (01.11), дослівно | твій |
| `PHASE0_REPORT_uk.md` | звіт фази 0 | мій |
| `PHASE1_REPORT_uk.md` | звіт фази 1 (гейт 05.11) | мій |
| `PLAN_phase2_uk.md` | план фази 2 (погоджено 05.11, G-32…G-35) | мій, погоджено тобою |
| `STATUS.md` | стан пакета на 25.11 (англійською) | мій |
| `decisions.md` | повний журнал: D-01…D-91 (мої), G-01…G-61 (твої відповіді) | мій запис твоїх рішень |
| `thresholds.md` | пороги T-01…T-24, межі T-20, правило оцінки T-21 | погоджено (G-11, G-29, G-31, G-33) |
| `KNOWN_ISSUES.md` | відомі проблеми K-01…K-39 | мій |
| `data-protocol_uk.md` | протокол даних клініки: знеособлення, попередня розмітка, відбір, розмітка, прийом, донавчання | мій, з твоїми рішеннями |
| `clinic_test_uk.md` | runbook тесту клініки (етап 6) для лікаря | мій |
| `side_check_clinic_uk.md` | перевірка сторін на 5–10 сканах клініки (G-59, P2-05) для лікаря | мій, погоджено (G-59) |
| `runpod_phase2_run5.md` | runbook запуску пода 2-5 | мій, запуск погоджено (G-52) |
| `CLAUDE_root.md`, `CLAUDE_dental-seg.md` | правила для Claude (корінь станом на 04.12; пакет) | правила репозиторію |

## 5.8 Інші матеріали поза пакетом
- Нотатка проєкту `claude/dental-seg.md` — стан модуля українською (останнє оновлення — 25.11, після `81c5cfd`).
- Звіт аудиту — `claude/audit-dental-seg-2026-11-08.md` у проєкті.
- Документи Claude Docs (ймовірно, з цього чату): «Гейт фази 1 на RunPod», «dental-seg — план фази 2»,
  «dental-seg — запуск пода 2-1» — посилання в `01-pasport.md`. [ПЕРЕВІРИТИ]
- Ваги й архіви результатів — на Mac (Downloads), sha256 — у `models/registry.yaml`.
