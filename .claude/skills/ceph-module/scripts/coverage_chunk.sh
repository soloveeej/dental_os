#!/bin/bash
# Покриття 95 % інтервалів на фантомах — частиною, із замороженої копії коду (щоб правки під час прогону не
# змішалися з результатом). Результати — поза git. Довгий прогін: дозвіл користувача з оцінкою годин.
# Рахується КОМІТ: незакомічених змін коду й конфігурації (src/, configs/) копія не містить, тому з ними скрипт
# відмовляє (спершу закоміть
# локально; ALLOW_DIRTY=1 - якщо зміни справді не стосуються прогону). Наявну частину не перезаписує.
# usage: coverage_chunk.sh COMMIT NAME N SEED OUT_DIR VARIANTS...
#   COMMIT — коміт, на якому рахувати (HEAD); NAME — мітка частини (A, B, …); N — фантомів; SEED — зерно;
#   OUT_DIR — тека результатів поза репозиторієм; VARIANTS — номери варіантів (dentalceph coverage --help)
#   SAMPLES — вибірок Монте-Карло на фантом (типово 1000; менше за min_samples конфігурації не можна: інтервалів
#   тоді немає, і команда падає на підсумку); WORKERS — процесів (типово 2)
# Варіанти з апріорним Ar з даних без файлу апріорного пропускаються; для механіки — PRIOR=синтетичний файл:
#   PRIOR=configs/priors/ar_synthetic.yaml coverage_chunk.sh HEAD P 1000 0 ~/cov 32 33
set -u
commit=${1:?COMMIT}; name=${2:?NAME}; n=${3:?N}; seed=${4:?SEED}; out=${5:?OUT_DIR}; shift 5
ROOT=$(git rev-parse --show-toplevel) || exit 2
mkdir -p "$out"; out=$(cd "$out" && pwd)
sha=$(git -C "$ROOT" rev-parse --short "$commit") || exit 2
dirty=$(git -C "$ROOT" status --short -- packages/dental-ceph/src packages/dental-ceph/configs | head -5)
if [ -n "$dirty" ] && [ -z "${ALLOW_DIRTY:-}" ]; then
  echo "у коді чи конфігурації пакета є незакомічені зміни - копія коміту $sha їх не містить:"; echo "$dirty"
  echo "закоміть їх (локально, без пушу) і дай цей коміт, або ALLOW_DIRTY=1, якщо вони не стосуються прогону"; exit 2
fi
[ -e "$out/cov_$name.json" ] && { echo "частина $name уже є: $out/cov_$name.json - дай іншу назву або прибери файл сам"; exit 2; }
copy="$out/frozen_$sha"
[ -d "$copy" ] || err=$(git -C "$ROOT" worktree add --detach "$copy" "$sha" 2>&1) || { echo "не вдалося зробити копію $sha: $err"; echo "(стара реєстрація копії: git worktree prune)"; exit 2; }
echo "$sha" > "$out/frozen_commit.txt"
prior=()
[ -n "${PRIOR:-}" ] && prior=(--prior-file "$copy/packages/dental-ceph/$PRIOR")
start=$(date +%s)
( cd "$ROOT" && PYTHONPATH="$copy/packages/dental-ceph/src" uv run --quiet python -m dentalceph.cli \
    --config "$copy/packages/dental-ceph/configs" coverage --n "$n" --seed "$seed" --samples "${SAMPLES:-1000}" \
    --workers "${WORKERS:-2}" "${prior[@]}" --json "$out/cov_$name.json" --variants "$@" ) > "$out/cov_$name.log" 2>&1
rc=$?
echo "exit=$rc seconds=$(( $(date +%s) - start )) commit=$sha n=$n seed=$seed variants=$*" >> "$out/cov_$name.log"
tail -2 "$out/cov_$name.log"
echo "копію коду прибрати після всіх частин: git worktree remove $copy"
exit $rc
