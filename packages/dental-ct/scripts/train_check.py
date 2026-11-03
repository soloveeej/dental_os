"""Quick health check of the dental-ct nnU-Net training on the pod.

    python3 /workspace/dental-ct/scripts/train_check.py

Reads only: the nnU-Net training log, dataset.json, the run's pid file, nvidia-smi and disk usage.
Changes nothing, safe to run at any time while the training goes on.
"""
import glob
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import time
from datetime import datetime

WS = os.environ.get("WORKSPACE", "/workspace")
RUN = f"{WS}/ct-run-toothfairy3"
NN = f"{WS}/ct-data/nnunet"


def num(s):
    try:
        return float(s)
    except ValueError:
        return float("nan")


def fmt(x, d=3):
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{d}f}".replace(".", ",")


def hours(sec):
    m = int(sec // 60)
    return f"{m // 60} год {m % 60:02d} хв"


warn = []

# --- the pipeline process -------------------------------------------------------------------
step = open(f"{RUN}/.current_step").read().strip() if os.path.exists(f"{RUN}/.current_step") else "?"
alive = False
if os.path.exists(f"{RUN}/run.pid"):
    try:
        os.kill(int(open(f"{RUN}/run.pid").read().strip()), 0)
        alive = True
    except (OSError, ValueError):
        pass
done = os.path.exists(f"{RUN}/.done_8")

# --- training log -----------------------------------------------------------------------------
folds = sorted(glob.glob(f"{NN}/results/Dataset502_*/nnUNetTrainer_DentalNoLR__*__3d_fullres/fold_0"))
if not folds:
    raise SystemExit(f"Тренування ще не почалося: немає теки fold_0 у {NN}/results (крок {step}).")
F = folds[-1]
E, plan, best, last_ts, mirror = {}, None, None, None, None
ep = None
for path in sorted(glob.glob(f"{F}/training_log_*.txt")):
    for line in open(path, errors="replace"):
        line = line.rstrip()
        m = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", line)
        if m:
            last_ts = m.group(1)
        if (m := re.search(r": Epoch (\d+)$", line)):
            ep = int(m.group(1))
            E[ep] = {}
        elif (m := re.search(r"dentalct: ([\d.]+) s per epoch, budget ([\d.]+) h -> (\d+) epochs", line)):
            plan = (float(m.group(1)), float(m.group(2)), int(m.group(3)))
        elif (m := re.search(r"dentalct: mirroring allowed on axes (.*), left-right axis (\S+) excluded", line)):
            mirror = (m.group(1), m.group(2))
        elif (m := re.search(r"New best EMA pseudo Dice: (\S+)", line)) and ep is not None:
            best = (num(m.group(1)), ep)
        elif ep is not None:
            for key, pat in (("train", r"train_loss (\S+)"), ("val", r"val_loss (\S+)"),
                             ("t", r"Epoch time: ([\d.]+) s"), ("lr", r"Current learning rate: (\S+)")):
                if (m := re.search(pat, line)):
                    E[ep][key] = num(m.group(1))
            if (m := re.search(r"Pseudo dice \[(.*)\]", line)):
                s = re.sub(r"np\.float\d+\(|\)", "", m.group(1))
                E[ep]["dice"] = [num(x) for x in s.split(",") if x.strip()]

eps = sorted(e for e in E if "t" in E[e])
if not eps:
    raise SystemExit("У журналі ще немає жодної завершеної епохи — зачекайте кілька хвилин.")
cur = eps[-1]
total = plan[2] if plan else 1000
times = [E[e]["t"] for e in eps[-20:]]
t_ep = statistics.median(times)
left = max(0, total - cur - 1) * t_ep

print(f"Тренування: епоха {cur + 1} з {total} ({100 * (cur + 1) / total:.0f} %), "
      f"{fmt(t_ep / 60, 1)} хв на епоху -> лишилось ≈ {hours(left)} (+ валідація й архіви ≈ 1 год)")
print(f"Процес: {'працює' if alive else 'усе завершено' if done else 'НЕ працює'}, крок {step}")
if not alive and not done:
    warn.append("процес тренування не працює: подивіться кінець журналу "
                f"(tail -n 30 {RUN}/run.log) або архів results_*_FAILED.zip у {WS}")

if mirror:
    print(f"Дзеркалення: осі {mirror[0]}, вісь ліво-право ({mirror[1]}) вимкнена"
          + (" — як і має бути" if mirror[1] == "2" else ""))
    if mirror[1] != "2":
        warn.append(f"вимкнено дзеркалення не по тій осі ({mirror[1]} замість 2) — напишіть")
else:
    warn.append("у журналі немає рядка про дзеркалення dentalct — тренер не той? напишіть")

# --- losses and dice ---------------------------------------------------------------------------
def at(back):
    e = eps[max(0, len(eps) - 1 - back)]
    return E[e].get("train"), E[e].get("val"), e


tr, va, _ = at(0)
tr50, va50, e50 = at(50)
print(f"Втрати (від'ємні, менше = краще): train {fmt(tr)} / val {fmt(va)};"
      f" на епосі {e50 + 1}: {fmt(tr50)} / {fmt(va50)}")
if any(isinstance(x, float) and math.isnan(x) for x in (tr, va)):
    warn.append("втрати стали nan — тренування зламалося, надішліть журнал")

ema, ema_hist = None, {}
for e in eps:
    d = [x for x in E[e].get("dice", []) if not math.isnan(x)]
    if d:
        mean = sum(d) / len(d)
        ema = mean if ema is None else 0.9 * ema + 0.1 * mean
        ema_hist[e] = ema
e_ago = eps[max(0, len(eps) - 51)]
print(f"Pseudo Dice (середній по класах, згладжений): {fmt(ema)}; 50 епох тому {fmt(ema_hist.get(e_ago))}"
      + (f"; найкращий {fmt(best[0])} на епосі {best[1] + 1}" if best else ""))

UK = {"mandible": "нижня щелепа", "maxilla": "верхня щелепа", "canal_left": "лівий нижньощелепний канал",
      "canal_right": "правий нижньощелепний канал", "sinus_left": "ліва пазуха", "sinus_right": "права пазуха",
      "pharynx": "глотка", "bridge": "міст", "crown": "коронка", "implant": "імплант",
      "incisive_canal_left": "лівий різцевий канал", "incisive_canal_right": "правий різцевий канал",
      "lingual_canal": "язиковий канал"}


def title(k):
    m = re.match(r"(tooth|pulp)_(\d+)$", k)
    return (("зуб " if m.group(1) == "tooth" else "пульпа ") + m.group(2)) if m else UK.get(k, k)


names = {}
dj = glob.glob(f"{NN}/raw/Dataset502_*/dataset.json")
if dj:
    labels = json.load(open(dj[0]))["labels"]
    names = {int(v) - 1: title(k) for k, v in labels.items() if int(v) > 0 and k != "ignore"}
recent = [E[e]["dice"] for e in eps[-10:] if E[e].get("dice")]
if recent:
    n = max(len(r) for r in recent)
    avg = []
    for i in range(n):
        v = [r[i] for r in recent if i < len(r) and not math.isnan(r[i])]
        if v:
            avg.append((sum(v) / len(v), names.get(i, f"клас {i + 1}")))
    avg.sort()
    print("Найслабші класи (середнє за 10 епох): "
          + "; ".join(f"{name} {fmt(v, 2)}" for v, name in avg[:8]))
    good = sum(1 for v, _ in avg if v >= 0.8)
    print(f"Класів із Dice ≥ 0,8: {good} з {len(avg)}")

if len(eps) > 70:
    early = statistics.median(E[e]["t"] for e in eps[10:60])
    if t_ep > 1.5 * early:
        warn.append(f"епохи сповільнились: {t_ep:.0f} с проти {early:.0f} с на початку")
if last_ts:
    age = time.time() - datetime.strptime(last_ts, "%Y-%m-%d %H:%M:%S").timestamp()
    if alive and age > max(900, 4 * t_ep):
        warn.append(f"журнал не оновлювався {hours(age)} — можливо, тренування зависло")

# --- GPU, CPU and disks ----------------------------------------------------------------------
def cpu_limit():
    """CPUs this container may use: affinity, capped by the cgroup quota."""
    n = len(os.sched_getaffinity(0))
    for qf, pf in (("/sys/fs/cgroup/cpu.max", None),
                   ("/sys/fs/cgroup/cpu/cpu.cfs_quota_us", "/sys/fs/cgroup/cpu/cpu.cfs_period_us")):
        try:
            if pf is None:
                q, p = open(qf).read().split()[:2]
            else:
                q, p = open(qf).read().strip(), open(pf).read().strip()
            if q not in ("max", "-1"):
                return max(1, min(n, round(int(q) / int(p))))
            return n
        except (OSError, ValueError):
            continue
    return n


def cpu_seconds():
    """CPU time used so far by every process of this container (its own PID namespace)."""
    tot = 0
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                f = open(f"/proc/{d}/stat").read().rsplit(")", 1)[1].split()
                tot += int(f[11]) + int(f[12])
            except (OSError, IndexError, ValueError):
                pass
    return tot / os.sysconf("SC_CLK_TCK")


SECONDS = 10
c0, w0 = cpu_seconds(), time.time()
us, gpu = [], None
for _ in range(SECONDS):
    try:
        q = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20)
        gpu = [x.strip() for x in q.stdout.strip().splitlines()[0].split(",")]
        us.append(int(gpu[0]))
    except Exception:
        pass
    time.sleep(1)
busy = (cpu_seconds() - c0) / (time.time() - w0)
ncpu = cpu_limit()
if us:
    avg = sum(us) / len(us)
    print(f"GPU за {SECONDS} с: завантаження в середньому {avg:.0f} % (від {min(us)} до {max(us)} %), "
          f"пам'ять {int(gpu[1]) / 1024:.0f} з {int(gpu[2]) / 1024:.0f} ГБ, {gpu[3]} °C")
else:
    avg = None
    print("GPU: nvidia-smi недоступний")
print(f"Процесор: зайнято в середньому {fmt(busy, 1)} з {ncpu} доступних ядер")
if alive and avg is not None:
    if avg < 30:
        warn.append("GPU майже простоює — якщо так і за кілька хвилин, напишіть")
    elif avg < 75:
        print("  GPU частину часу чекає, поки процесор готує дані: "
              + ("ядра зайняті майже всі — допоможе под із більшою кількістю vCPU"
                 if busy > 0.85 * ncpu else
                 "вільні ядра є — допоможе більше процесів підготовки (nnUNet_n_proc_DA) у наступному запуску"))
for p in ("/", WS):
    du = shutil.disk_usage(p)
    print(f"Диск {p}: зайнято {100 * du.used / du.total:.0f} %, вільно {du.free / 1e9:.0f} ГБ")
    if du.free < 3e9:
        warn.append(f"на {p} лишилось менше 3 ГБ")
if not os.path.ismount(WS) and os.stat(WS).st_dev == os.stat("/").st_dev:
    warn.append(f"{WS} лежить на диску контейнера: Stop зітре модель і результати — "
                "скачайте results_*.zip і model_*.zip до зупинки пода")

print()
print("Попереджень немає." if not warn else "Увага:\n- " + "\n- ".join(warn))
print(f"Графік: {F}/progress.png (відкрийте в Jupyter)")
