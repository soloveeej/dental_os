#!/usr/bin/env python3
"""First look at an archive that came back from a pod, without extracting it.

Prints: size and sha256; whether `models/registry.yaml` already lists that sha256; the check against a SHA256SUMS
file when one is given or lies beside the archive; what `env.txt` says ran (GPU, CPUs, model sha256, `code sha256`,
`code commit`); the steps `run.log` reached and its closing or error lines; the self-tests' last line; the folders
that take the space; model files inside with their sha256 against the registry; file kinds a results archive must
never hold. A code archive (the one sent to a pod, with a COMMIT file) is recognised and only its sha256 is checked.
Exit code: 1 when something does not match - the sha256 against its SHA256SUMS file, the commit or code sha256
against --expect-commit / --expect-code, a file kind a results archive must never hold, not a zip at all; else 2 for
a stopped run (a `_FAILED` archive, or the script's own stop line after the last step); else 0. A failed optional
step that the run went on after, and a LARGE folder, are printed as warnings and leave the code alone.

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
        rows = [ln.split() for ln in path.read_text(encoding="utf-8", errors="replace").splitlines()]
        return {r[1].lstrip("*"): r[0].lower() for r in rows if len(r) >= 2 and re.fullmatch(r"[0-9a-fA-F]{64}", r[0])}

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
            print(f"  {sums.name}: does not list this archive (it names: {', '.join(sorted(got)) or 'nothing'}) - not compared")
    else:
        print("  SHA256SUMS: none given or found beside the archive (runs before 2-5 printed none)")

    if not zipfile.is_zipfile(z_path):
        print("  not a zip archive")
        return 1
    stopped = "_FAILED" in z_path.name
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
        bad = [i.filename for i in infos if i.filename.lower().endswith(NEVER)]
        models = [i for i in infos if i.filename.lower().endswith((".pt", ".pth"))]
        has_env = any(i.filename.endswith("/env.txt") and i.filename.count("/") <= 1 for i in infos)
        if models and not has_env:                       # a models archive: weights, with or without their sums beside
            for i in models:
                with z.open(i) as fh:
                    s = sha256_of(fh)
                print(f"  model {i.filename}: sha256 {s} - {'registered' if s in reg else 'NOT in the registry'}")
            print("  a MODELS archive: nothing more to read here; restore_models.py puts registered weights in place")
            return code
        if bad:
            print(f"  NEVER-IN-RESULTS kinds present ({len(bad)}): {bad[:4]}")
            code = 1

        def text(suffix):
            hit = [i for i in infos if i.filename.endswith(suffix) and i.filename.count("/") <= 1]
            return z.read(hit[0]).decode("utf-8", errors="replace") if hit else None

        env = text("/env.txt")
        if env is None:
            print("  env.txt: none")
        else:
            for ln in env.splitlines():
                if re.search(r"NVIDIA|Tesla|RTX|GeForce|^python |^cpus |code sha256|code commit|models/.*\.pt", ln):
                    print("  env: " + ln.strip()[:150])
            commit = re.search(r"code commit (\w+)", env)
            sha = re.search(r"code sha256 (\w+)", env)
            def same(found, wanted: str) -> bool:        # either may be the shorter form of the other
                got = found.group(1) if found else ""
                return bool(got) and (got.startswith(wanted) or wanted.startswith(got))

            if a.expect_commit:
                good = same(commit, a.expect_commit)
                print(f"  code commit {'as expected' if good else 'NOT the expected ' + a.expect_commit + ': the run used other code'}")
                code = code if good else 1
            if a.expect_code:
                good = same(sha, a.expect_code)
                print(f"  code sha256 {'as expected' if good else 'NOT the expected ' + a.expect_code + ': the run used other code'}")
                code = code if good else 1
            if not commit:
                print("  env: no 'code commit' line (runs before 3.11.2026 did not record it)")
        log = text("/run.log")
        if log is None:
            print("  run.log: none")
        else:
            lines = log.splitlines()
            steps = re.findall(r"^\[step (\w+)\]", log, flags=re.M)
            print(f"  run.log: {len(lines)} lines; steps seen: {' '.join(dict.fromkeys(steps)) or 'none'}")
            last_step = max((n for n, ln in enumerate(lines) if ln.startswith("[step ")), default=-1)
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
        tests = text("/tests.txt")
        if tests:
            tail = [ln for ln in tests.splitlines() if re.search(r"\d+ (passed|failed|error)", ln) and "examples" not in ln]
            print("  self-tests on the pod: " + (tail[-1].strip()[:120] if tail else "no summary line"))
    if stopped:
        print("  => a STOPPED run: read run.log's last lines, fix, add a test that fails without the fix, send a new archive")
    return 1 if code else (2 if stopped else 0)


if __name__ == "__main__":
    sys.exit(main())
