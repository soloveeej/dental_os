# Команди запуску пода з прикладом виводу

> Знімок на 10.12.2026, main @ 3b40db2; правду кажуть файли. Кожну команду запущено 09.12.2026 в
> хмарному контейнері сесії (Linux, Python 3.13, 2 CPU, без GPU). Команди — з кореня репозиторію, якщо не
> сказано інше. Хеші й кількість файлів у виводі — того дня: з кожним комітом вони інші.

## Статичні перевірки скрипта пода (з теки пакета)

```console
$ cd packages/dental-seg
$ bash -n scripts/runpod_phase2_run5.sh; echo $?
0
$ python3 -m pytest -q -p no:cacheprovider tests/dentalseg/test_ds_runscripts.py
48 passed in 0.62s
```

`test_ds_runscripts.py` тримає те, на чому запуски вже падали: функцію, яку викликають, але не визначили;
функцію, що закінчується на `[ тест ] && …` під `set -e`; `ctx` на 1, 2, 8 і 96 процесорах.

## Архів коду для пода

```console
$ python3 packages/dental-seg/scripts/build_pod_archive.py --commit 9f96fc4 --out <тека> \
      --model teeth3ds_v1.pt --model main_v1.pt
<тека>/dental-seg-runpod-9f96fc4.zip  15.1 MB
  commit 9f96fc4: 337 tracked files byte-identical to it, COMMIT, 2 model file(s); 340 files in all
  models/teeth3ds_v1.pt  sha256 001fe09d8d3135549b66c378ab6398c63d77cac1a116886760c93d0fcaba6436 (as registered)
  models/main_v1.pt  sha256 86b78e2ec2a4fa331be8ff794ac7aa721ea47caeaeb13dafbb4ed665d5786cef (as registered)
  code sha256 e18d2df87585b5bb  - the run's env.txt must show this and 'code commit 9f96fc4'
  privacy guard: passed on 338 files
  sha256 a0bdfd978884500902359aeb2a9d5f4d1ccc069a13ef7292516b000e030aa586  -> SHA256SUMS_dental-seg-runpod-9f96fc4.txt
  on the Mac, next to both files: shasum -a 256 -c SHA256SUMS_dental-seg-runpod-9f96fc4.txt
```

Це пробний архів: **на под його ніхто не надсилав**. Чинний архів запуску називає
`packages/dental-seg/docs/STATUS.md` («Next step»).

Збирач відмовляє й не лишає архіву, якщо: коміту немає в `origin/main` (обхід лише для проби —
`--allow-unpushed`); моделі немає в `packages/dental-seg/models/`; її sha256 не той, що в
`models/registry.yaml`; назва моделі в реєстрі не унікальна (спільне `model.pt` пілотів). Моделі бере з
`packages/dental-seg/models/` клону, код — з коміту, а не з робочого дерева.

## Пробний прогін скрипта з розпакованого архіву (у фоні)

```console
$ python3 -I -m zipfile -e <тека>/dental-seg-runpod-9f96fc4.zip <нова тека>
$ cd <нова тека>/dental-seg
$ SMOKE=1 WORKSPACE=<інша нова тека> PYTHONPATH=$PWD/src bash scripts/runpod_phase2_run5.sh _pipeline > <журнал> 2>&1; echo "exit $?" >> <журнал>
```

Початок і кінець журналу (архів `9f96fc4`, скрипт запуску 2-5, 2 CPU):

```text
[step 1] Середовище й моделі   (23:25:17)
…
code sha256 e18d2df87585b5bb
code commit 9f96fc4 (archive of the repository)
[step 2] Самоперевірка коду (автотести)   (23:25:23)
610 passed, 3 skipped, 3 deselected, 31 warnings in 624.05s (0:10:24)
[step 3] Дані Teeth3DS+   (23:35:50)
…
[step 12] Архів результатів, sha256 і записи реєстру   (23:40:56)
0 errors, 0 warnings; deny list: none.
…
ГОТОВО за 15 хв. Результати: <тека>/results_phase2_run5.zip
exit 0
```

Що перевірити в журналі: `code commit` і `code sha256` ті самі, що надрукував збирач; усі кроки по порядку;
перевірка приватності — `0 errors, 0 warnings`; останній рядок — `exit 0`. Три пропущені тести — це тести
реєстру монорепо, якого в архіві немає. Потім — архів результатів самого пробного прогону:

```console
$ python3 -I skills/dental-os-pod-run/scripts/pod_results_check.py <тека>/results_phase2_run5.zip --repo . \
      --expect-commit 9f96fc4 --expect-code e18d2df87585b5bb
results_phase2_run5.zip: 1409673 bytes, sha256 52a7757003347992ab89c05a7a9741ea64257bafd6ac83400f1ed661280fd8ca
  registry: NOT listed - add it under 'archives:' (a root: commit) once it is read
  SHA256SUMS_phase2_run5.txt: OK
  211 files, 1.6 MB unpacked
  …
  code commit as expected
  code sha256 as expected
  run.log: none
  self-tests on the pod: 610 passed, 3 skipped, 3 deselected, 31 warnings in 624.05s (0:10:24)
```

Архів пробного прогону в реєстр не вносять: це синтетика. `run.log: none` — бо журнал пробного прогону
пишеш ти сам (перенаправленням), а не скрипт.

## Архів, що повернувся з пода

Завершений запуск (код 0):

```console
$ python3 -I skills/dental-os-pod-run/scripts/pod_results_check.py results_phase2_run4.zip --repo .
results_phase2_run4.zip: 7010452 bytes, sha256 128e29f839f951cef64533d10c947f1fec7bdd51abbec7b10232261aa4a38e85
  registry: listed as results_phase2_run4.zip - Phase 2, pod run 2-4 (docs/phase2/run4_results_uk.md)
  SHA256SUMS: none given or found beside the archive (runs before 2-5 printed none)
  194 files, 24.2 MB unpacked
  env: NVIDIA A40, 46068 MiB, 595.91.07
  env: python 3.12.3 | torch 2.8.0+cu128 | cuda True | dental-seg 0.2.0.dev0
  env: cpus 96 | workers 24 | variants teeth3ds_v1 cand_b teeth3ds_v1_tta cand_b_tta | threads per variant 16
  env: 001fe09d8d3135549b66c378ab6398c63d77cac1a116886760c93d0fcaba6436  models/teeth3ds_v1.pt
  env: 2394a93a6496ae4bba07f288668f6ca247b959d19b290811ff04dcf7cad38abd  models/cand_b.pt
  env: code sha256 7cadc41747807b82
  env: code commit 77e770d (archive of the repository)
  run.log: 691 lines; steps seen: 1 2 3 4 5 6 7 8 9 10 11
  log (an earlier attempt, the run was continued): ПОМИЛКА на кроці ? (рядок 345 скрипта).
  self-tests on the pod: 462 passed, 3 deselected, 29 warnings in 1079.36s (0:17:59)
$ echo $?
0
```

Рядок `log (an earlier attempt, the run was continued)` — зупинка попередньої спроби в тому самому журналі:
після неї запуск продовжили, і він дійшов до кінця. Зупинений запуск (код 2):

```console
$ python3 -I skills/dental-os-pod-run/scripts/pod_results_check.py results_phase2_run2_FAILED.zip --repo .
results_phase2_run2_FAILED.zip: 1246612 bytes, sha256 07ce8b2f3af22fda40eec64ecbfed85d27188bc8b48557b773f6af503f937efd
  registry: listed as results_phase2_run2_FAILED.zip - Phase 2, pod run 2-2, the first attempt stopped at step 5 (D-55)
  …
  run.log: 109 lines; steps seen: 1 2 3 4 5
  log: ПОМИЛКА на кроці 5 (рядок 304 скрипта).
  self-tests on the pod: 405 passed, 3 deselected, 27 warnings in 1156.92s (0:19:16)
  => a STOPPED run: read run.log's last lines, fix, add a test that fails without the fix, send a new archive
$ echo $?
2
```

Код виходу: 1 — щось не збігається (sha256 з файлом `SHA256SUMS`, коміт чи `code sha256` з очікуваними,
заборонений вид файла, не zip); інакше 2 — запуск зупинився; інакше 0. Опції й рядки виводу:
- `--sums <файл SHA256SUMS>` звіряє sha256 архіву (файл поруч з архівом скрипт знаходить сам). Звіряє за
  sha256, а назву порівнює без префікса вкладення, тож `1a2b3c4d-results_….zip` і
  `5e6f7a8b-SHA256SUMS_….txt` з чату підходять одне до одного. Якщо для цього архіву у файлі інший sha256 —
  рядок `MISMATCH` і код 1; якщо файл про інший архів — `does not list this archive`.
- `--expect-commit <коміт>` і `--expect-code <початок code sha256>` звіряють `env.txt` з надісланим архівом
  коду: `code commit as expected` або `NOT the expected …`.
- Вкладення чату мають префікс у назві (`eea25c48-results_…zip`): у реєстрі скрипт шукає за sha256, а не за
  назвою.
- `LARGE: <тека> holds … MB` — тека в архіві понад 50 МБ: так запуск 2-3 привіз 2 ГБ документів у двох теках.
- Архів моделей: рядок на кожен `.pt` з sha256 і `registered` або `NOT in the registry`, потім
  `a MODELS archive`.
- `log, WARNING - a part failed and the run went on` — додатковий крок не вдався, а запуск пішов далі: його
  результатів в архіві немає. Код виходу від цього не змінюється, тож цей рядок шукай очима.
- Архів коду (той, що йде на под) скрипт упізнає за файлом `COMMIT` і звіряє лише sha256. Старий архів коду
  без `COMMIT` він називає `an OLD code archive`: такі відкликано, у репозиторій їх не розпаковують (K-36).

## Розпакувати архів з пода

```console
$ mkdir <нова порожня тека> && python3 -I -m zipfile -e <архів> <нова порожня тека>
```

Скрипти розбору лежать в іншій теці; Python, що читає розпаковане, — з `-I`.

## Команди на поді й на Mac

Їх не запускають у сесії: вони — в інструкції запуску `packages/dental-seg/docs/runpod_phase2_runN.md`, а
зразок повідомлення користувачу — `references/message-template.md`. 09.12.2026 под не запускався.
