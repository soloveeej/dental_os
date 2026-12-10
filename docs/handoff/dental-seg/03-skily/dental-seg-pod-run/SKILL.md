---
name: dental-seg-pod-run
description: Готує запуск пода RunPod для dental-seg — пропозиція з оцінкою годин на погодження, скрипт і runbook, пробний прогін на синтетиці, архів коду з моделями й sha256, інструкція для мене. Застосовувати, коли потрібне навчання чи оцінка на GPU або я пишу «готуй под», «запуск 2-x», «перезбери архів».
---

# Запуск пода для dental-seg

## Кроки
1. **Пропозиція (D-xx, «proposed, for the user's decision (G-01)»).** Що міряємо і навіщо, кроки з часом кожного,
   разом годин і на чому ґрунтується оцінка (час кроків попередніх запусків), що вимкнути, щоб було дешевше
   (`EDGE=0`, `POSEIDON=0`…), які дані (лише відкриті: Teeth3DS+, Poseidon3D; скани клініки — ніколи, G-06).
2. **Погодження:** спитати варіантами (рекомендований першим): «погодити повністю (≈ X год)», «без частини Y
   (≈ Z год)», «не зараз». Без мого «так» под не готується до запуску. Відповідь — G-xx (скіл
   `dental-seg-decision-record`).
3. **Скрипт** `scripts/runpod_phase2_runN.sh` (з теки пакета): кроки з відновленням після обриву, `status | stop |
   restart`, `SMOKE=1 … _pipeline` для пробного прогону, звірка sha256 моделей із `models/registry.yaml`, запис
   `env.txt` (`code commit …`, `code sha256` = `dentalseg.bench.code_sha256()[:16]`), перевірка витоку перед
   оцінкою, `dentalseg register-models` і `SHA256SUMS_phaseN_runM.txt` в архіві результатів, перевірка приватності
   перед архівом, `results_*_FAILED.zip` при збої. Тести скрипта — `tests/dentalseg/test_ds_runscripts.py`.
4. **Runbook** `docs/runpod_phase2_runN.md` українською: статус, що робить запуск, под (GPU від 24 ГБ — RTX A6000 або
   A40; важливіші ≥ 16 vCPU і ≥ 48 ГБ RAM; диск ≥ 80 ГБ; On-Demand), запуск, кроки й час, результати, «якщо
   зупинився». Зразок — `05-materialy/runpod_phase2_run5.md`.
5. **Пробний прогін на синтетиці (CPU):** `SMOKE=1 WORKSPACE=<scratch> bash scripts/runpod_phase2_runN.sh _pipeline`
   — усі кроки, exit 0; потім те саме з розпакованого архіву (не з клону).
6. **Архів коду** з коміту, що записав погодження:
   - `git archive --format=zip --prefix=dental-seg/ <коміт>:packages/dental-seg -o dental-seg-runpod-<коміт>.zip`;
   - докласти `dental-seg/models/teeth3ds_v1.pt`, `main_v1.pt` (і `cand_b.pt`, якщо потрібен) та файл
     `dental-seg/COMMIT` з хешем; sha256 моделей звірити з реєстром;
   - `shasum -a 256 dental-seg-runpod-<коміт>.zip > SHA256SUMS_dental-seg-runpod-<коміт>.txt`;
   - у STATUS і runbook: назва архіву, sha256, що має показати `env.txt` (`code commit <коміт>`,
     `code sha256 <16 знаків>`); старі архіви — «відкликано».
7. **Надіслати мені** архів і файл SHA256SUMS (SendUserFile) з інструкцією:
   - на Mac: `shasum -a 256 -c SHA256SUMS_dental-seg-runpod-<коміт>.txt` → `OK`;
   - на поді: `cd /workspace && python3 -m zipfile -e "$(ls -t /workspace/dental-seg-*.zip | head -1)" /workspace &&
     bash /workspace/dental-seg/scripts/runpod_phase2_runN.sh`;
   - статус: `… status`, журнал `tail -n 30 -f /workspace/phase2-runN/run.log`; повну команду з розпакуванням удруге
     не запускати;
   - результати: завантажити `results_phase2_runN.zip` і `SHA256SUMS_phase2_runN.txt`, на Mac `shasum -a 256 -c`,
     надіслати в чат і **лише тоді зупинити под** (після зупинки все стирається, G-41).
8. **Якщо код змінився, а под ще не запускали** — спитати, чи запускав; якщо ні — перезібрати архів з `main`, той самий
   план і оцінка (G-61), старий відкликати.

## Критерії якості
- Жодного запуску без мого погодження з годинами; оцінка — з виміряного часу, невиміряне названо.
- Пробний прогін пройшов з розпакованого архіву, а не лише з клону.
- Архів = тека пакета на конкретному коміті байт у байт + моделі + `COMMIT`; sha256 надіслано разом з ним.
- На под не потрапляє жодного скану клініки чи таблиці ID.

## Приклад
Вхід: «под 2-5 ще не запускав, а аудит щось змінив» (18.11).
Результат: G-61; архів `dental-seg-runpod-fd2188b.zip`, sha256
`bc0c3297af7370886cb13cd343a30597d8a465b0cc4408f5f6352ace8e13a107`, 301 файл пакета + `COMMIT` + teeth3ds_v1,
main_v1; `env.txt` має показати `code commit fd2188b` і `code sha256 1d4062319f0e6162`; пробний прогін з розпакованого
архіву — 12 кроків за 14 хв, exit 0; архіви 12.11 і 13.11 відкликано.

## Що покласти поруч
- `05-materialy/runpod_phase2_run5.md` (зразок runbook), `scripts/runpod_phase2_run5.sh` у репозиторії (зразок скрипта).
