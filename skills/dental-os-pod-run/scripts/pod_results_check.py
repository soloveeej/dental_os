#!/usr/bin/env python3
"""First look at an archive that came back from a pod, without extracting it.

Prints: size and sha256; whether `models/registry.yaml` already lists that sha256; the check against a SHA256SUMS
file when one is given or lies beside the archive; what `env.txt` says ran (GPU, CPUs, model sha256, `code sha256`,
`code commit`); the steps `run.log` reached, whether the last of them is the packaging step, and its error lines;
the self-tests' last line; the folders that take the space; model files inside with their sha256 against the
registry; file kinds a results archive must never hold; whether it is a trial run (SMOKE=1, no GPU).
A code archive (the one sent to a pod, with a COMMIT file) is recognised and only its sha256 is checked. A models
archive is one that holds weights and neither `env.txt` nor `run.log`, and is not named `_FAILED`.
Exit code:
  1  something does not match or could not be checked: the sha256 against its SHA256SUMS file; the commit or code
     sha256 against --expect-commit / --expect-code (also when `env.txt` or its line is missing, so that they were
     not compared); a file kind a results archive must never hold; not a zip; no such file;
  2  else, a run that did not reach its end: a `_FAILED` archive, the script's own stop line after the last step,
     or a log whose last step is not the packaging step ("Архів результатів");
  0  else. A failed optional part that the run went on after, a LARGE folder, a trial run and a missing SHA256SUMS
     file are printed as warnings and leave the code alone: read the lines, not only the code.

    python3 -I skills/dental-os-pod-run/scripts/pod_results_check.py <archive.zip> [--repo <clone>] [--sums <file>]
                                                                     [--expect-commit <short id>] [--expect-code <sha256 start>]
"""
import argparse
import hashlib
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

NEVER = (".pt", ".pth", ".ply", ".obj", ".stl", ".npz")          # reports only (the gate script's packaging rule)
PACKING = "Архів результатів"                                    # the title of every run script's last step


def sha256_of(fh) -> str:
    h = hashlib.sha256()
    for chunk in iter(lambda: fh.read(1 << 20), b""):
        h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("archive", type=Path)
    ap.add_argument("--repo", type=Path, default=Path.cwd())
    ap.add_argument("--sums", type=Path)
    ap.add_argument("--expect-commit")
    ap.add_argument("--expect-code")
    a = ap.parse_args()
    z_path = a.archive
    if not z_path.is_file():
        print(f"{z_path}: no such file - nothing checked")
        return 1
    if a.sums and not a.sums.is_file():
        print(f"{a.sums}: no such SHA256SUMS file - nothing checked")
        return 1
    with open(z_path, "rb") as fh:
        digest = sha256_of(fh)
    print(f"{z_path.name}: {z_path.stat().st_size} bytes, sha256 {digest}")
    code = 0
    code_commit = None                       # set for a code archive (the one sent TO a pod): it carries COMMIT
    if zipfile.is_zipfile(z_path):
        with zipfile.ZipFile(z_path) as z:
            marks = [n for n in z.namelist() if n.endswith("/COMMIT") and n.count("/") == 1]
            code_commit = z.read(marks[0]).decode("utf-8", errors="replace").strip()[:40] if marks else None
            if not marks and any(n.endswith("/pyproject.toml") and n.count("/") == 1 for n in z.namelist()):
                code_commit = "none"         # source files but no COMMIT: a code archive older than 8.11.2026

    registry = a.repo / "models" / "registry.yaml"
    reg = registry.read_text(encoding="utf-8") if registry.is_file() else ""
    if not reg:
        print("  registry: models/registry.yaml not found under --repo - not compared")
    elif digest in reg:
        block = next((b for b in re.split(r"\n\s+- (?=file: |id: )", reg) if f"sha256: {digest}" in b), "")
        name = re.search(r"file: (\S+)", block)
        run = re.search(r"run: (.*(?:\n\s{6,}\S.*)*)", block)
        print(f"  registry: listed{' as ' + name.group(1) if name else ''}"
              f"{' - ' + ' '.join(run.group(1).split()).strip(chr(39)) if run else ''}")
    elif code_commit:
        print("  registry: code archives are not listed there - docs/STATUS.md names the one to run")
    else:
        print("  registry: NOT listed - add it under 'archives:' (a root: commit) once it is read (never a trial run's)")

    # A chat attachment arrives with a prefix (eea25c48-results_....zip, 1b2c3d4e-SHA256SUMS_....txt) while the sums
    # file names the archive as the pod packed it: the digest decides, the name is compared without that prefix.
    plain = re.sub(r"^[0-9a-f]{8}-", "", z_path.name)
    plain = re.sub(r"[ _]?\(\d+\)(?=\.[A-Za-z0-9]+$)", "", plain)        # "results (1).zip", as a browser saves a second copy

    def listed(path: Path) -> dict:
        """name -> sha256, as `sha256sum` writes them: the digest, blanks, an optional `*`, the name (it may hold
        blanks or a folder: only its last part is kept)."""
        got = {}
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", ln)
            if m:
                got[m.group(2).replace("\\", "/").rsplit("/", 1)[-1]] = m.group(1).lower()
        return got

    sums = a.sums
    if sums is None:
        for cand in sorted(z_path.parent.glob("*SHA256SUMS*.txt")):
            got = listed(cand)
            if digest in got.values() or plain in got or z_path.name in got:
                sums = cand
                break
    if sums:
        got = listed(sums)
        named = got.get(z_path.name) or got.get(plain)
        if digest in got.values():
            print(f"  {sums.name}: OK")
        elif named:
            print(f"  {sums.name}: MISMATCH - it lists another sha256 for {plain}: the file is not the one the pod packed; "
                  "ask for it again")
            code = 1
        else:
            print(f"  {sums.name}: does not list this archive (it names: {', '.join(sorted(got)) or 'nothing'}) - NOT compared")
    else:
        print("  SHA256SUMS: none given or found beside the archive - NOT compared (runs before 2-5 printed none)")

    if not zipfile.is_zipfile(z_path):
        print("  not a zip archive")
        return 1
    stopped = "_FAILED" in z_path.name
    unconfirmed = False                      # an expected commit or code sha256 that could not be compared
    with zipfile.ZipFile(z_path) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        print(f"  {len(infos)} files, {sum(i.file_size for i in infos) / 1e6:.1f} MB unpacked")
        if code_commit == "none":
            print("  an OLD code archive (source files, no COMMIT), not a results archive. Code archives made before")
            print("  13.11.2026 are withdrawn and hold a test with real names (K-36): do not extract it into the")
            print("  repository or copy from it; weights come out by sha256 with skills/dental-os-seg/scripts/restore_models.py")
            return code
        if code_commit:
            print(f"  a CODE archive for a pod (COMMIT {code_commit}), not a results archive: nothing more to read here;")
            print("  its own checks are packages/dental-seg/scripts/build_pod_archive.py's (files against the commit, models,")
            print("  the privacy guard)")
            return code
        top = Counter()
        for i in infos:
            top["/".join(i.filename.split("/")[:2])] += i.file_size
        big = [(k, v) for k, v in top.most_common(3) if v > 50e6]
        for k, v in big:
            print(f"  LARGE: {k} holds {v / 1e6:.0f} MB - documents or meshes may have been packed by mistake (run 2-3, D-60)")

        def text(name):                      # <top folder>/<name>, or <name> at the top of the zip
            hit = [i for i in infos if i.filename.count("/") <= 1 and i.filename.rsplit("/", 1)[-1] == name]
            return z.read(hit[0]).decode("utf-8", errors="replace") if hit else None

        env, log = text("env.txt"), text("run.log")
        bad = [i.filename for i in infos if i.filename.lower().endswith(NEVER)]
        models = [i for i in infos if i.filename.lower().endswith((".pt", ".pth"))]
        if models and env is None and log is None and not stopped:
            # a models archive: weights, with or without their sums beside, and nothing a run writes about itself
            for i in models:
                with z.open(i) as fh:
                    s = sha256_of(fh)
                print(f"  model {i.filename}: sha256 {s} - {'registered' if s in reg else 'NOT in the registry'}")
            print("  a MODELS archive: nothing more to read here; restore_models.py puts registered weights in place")
            return code
        if bad:
            print(f"  NEVER-IN-RESULTS kinds present ({len(bad)}): {bad[:4]}")
            code = 1

        def same(found, wanted: str) -> bool:            # either may be the shorter form of the other
            got = found.group(1) if found else ""
            return bool(got) and (got.startswith(wanted) or wanted.startswith(got))

        commit = sha = None
        if env is None:
            print("  env.txt: none")
        else:
            for ln in env.splitlines():
                if re.search(r"NVIDIA|Tesla|RTX|GeForce|^python |^cpus |code sha256|code commit|models/.*\.pt", ln):
                    print("  env: " + ln.strip()[:150])
            commit = re.search(r"code commit (\w+)", env)
            sha = re.search(r"code sha256 (\w+)", env)
            if not commit:
                print("  env: no 'code commit' line (runs before 3.11.2026 did not record it)")
            if re.search(r"cuda False|no nvidia-smi", env):
                print("  env: NO GPU - a trial run on synthetic data, or a run on CPU: not a pod's result")
        for label, found, wanted in (("code commit", commit, a.expect_commit), ("code sha256", sha, a.expect_code)):
            if not wanted:
                continue
            if found is None:
                print(f"  {label}: NOT compared with the expected {wanted} - env.txt {'has no such line' if env else 'is missing'}")
                unconfirmed = True
            elif same(found, wanted):
                print(f"  {label} as expected")
            else:
                print(f"  {label} NOT the expected {wanted}: the run used other code")
                code = 1
        if log is None:
            print("  run.log: none - whether the run reached its end cannot be told from this archive"
                  " (a trial run started with _pipeline writes no run.log)")
        else:
            lines = log.splitlines()
            steps = re.findall(r"^\[step (\w+)\]", log, flags=re.M)
            print(f"  run.log: {len(lines)} lines; steps seen: {' '.join(dict.fromkeys(steps)) or 'none'}")
            if any("SMOKE=1" in ln for ln in lines[:40]):
                print("  log: a TRIAL run (SMOKE=1, synthetic data): never registered, not a result to analyse")
            last_step = max((n for n, ln in enumerate(lines) if ln.startswith("[step ")), default=-1)
            if last_step < 0:
                print("  log: no step line - the run stopped before its first step")
                stopped = True
            elif PACKING in lines[last_step]:
                print("  log: the last step is the packaging step - the run reached its end: " + lines[last_step].strip()[:90])
            else:
                print("  log: the last step is NOT the packaging step - the run did not reach its end: "
                      + lines[last_step].strip()[:110])
                stopped = True
            for n, ln in enumerate(lines):
                if "ПОМИЛКА на кроці" in ln:
                    # the script's own stop line. The log is appended across attempts: one before the last step
                    # belongs to an earlier attempt, after which the run was continued
                    earlier = n < last_step
                    print(f"  log{' (an earlier attempt, the run was continued)' if earlier else ''}: " + ln.strip()[:170])
                    stopped = stopped or not earlier
                elif "ПОМИЛКА" in ln:
                    print("  log, WARNING - a part failed and the run went on (its results are missing): " + ln.strip()[:150])
                elif re.search(r"ГОТОВО|НЕ ВІДТВОРЕНО|не рахується|Traceback", ln):
                    print("  log: " + ln.strip()[:170])
        tests = text("tests.txt")
        if tests:
            tail = [ln for ln in tests.splitlines() if re.search(r"\d+ (passed|failed|error)", ln) and "examples" not in ln]
            print("  self-tests on the pod: " + (tail[-1].strip()[:120] if tail else "no summary line"))
    if stopped:
        print("  => a run that did NOT reach its end: read run.log's last lines, fix, add a test that fails without the fix,"
              " send a new archive")
    if code:
        return 1
    if stopped:
        return 2
    return 1 if unconfirmed else 0


if __name__ == "__main__":
    sys.exit(main())
