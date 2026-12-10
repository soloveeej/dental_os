"""Mutants for defacing and the folder guard (task 50): copy the package, apply the edits, run test_deface.py."""
import shutil, subprocess, sys
from pathlib import Path
SRC = Path("/home/claude/dental_os/packages/dental-ct")
WORK = Path(sys.argv[1])
D, CLI = "src/dentalct/deface.py", "src/dentalct/cli.py"
MUT = {
 "keeps_soft_tissue": [(D, '    out = np.where(keep, arr, floor).astype(arr.dtype)\n',
                        '    out = np.where(keep | (arr > floor + 100), arr, floor).astype(arr.dtype)\n')],
 "touches_structures": [(D, '    out = np.where(keep, arr, floor).astype(arr.dtype)\n',
                         '    out = np.where(keep, arr + 1, floor).astype(arr.dtype)\n')],
 "empty_labels_ok": [(D, '    if not keep.any():\n        raise DefaceError("the label map is empty: nothing to keep, nothing to deface by")\n', '')],
 "grid_unchecked": [(D, '    if image.GetSize() != labels.GetSize():\n        raise DefaceError(', '    if False:\n        raise DefaceError(')],
 "mark_not_needed": [(D, '    if d.get("defaced") is not True or d.get("recognizable_visual_features") != "NO":\n', '    if False:\n')],
 "digest_not_checked": [(D, '    if not want or got != want:\n', '    if not want:\n')],
 "labels_digest_skipped": [(D, '    want = (d.get("defacing") or {}).get("labels_sha256" if labels else "volume_sha256")\n',
                            '    want = (d.get("defacing") or {}).get("volume_sha256")\n    labels and (want := None)\n    want = want or got if False else want\n')],
 "private_tables_ok": [(D, '        if any(fnmatch.fnmatch(name, pat) for pat in PRIVATE_TABLES):\n', '        if False:\n')],
 "private_dir_ok": [(D, '        if any(part.lower() in PRIVATE_DIRS for part in p.relative_to(folder).parts):\n', '        if False:\n')],
 "dicom_ok": [(D, '        elif name.endswith(DICOM_SUFFIXES) or _looks_like_dicom(p):\n', '        elif False:\n')],
 "raw_names_ok": [(D, '    except StudyIdError:\n        return [f"{rel}: not named by a study ID (raw names never leave)"]\n',
                   '    except StudyIdError:\n        return []\n')],
 "any_json_ok": [(D, '            if _is_sidecar(p):\n                continue\n            problems.append(f"{rel}: not a file the anonymiser or defacing writes")\n',
                  '            continue\n')],
 "any_file_ok": [(D, '        else:\n            problems.append(f"{rel}: not a file the anonymiser or defacing writes")\n    return problems\n',
                  '    return problems\n')],
 "raw_name_shown": [(D, '    return rel.as_posix() if all(ok(x) for x in rel.parts) else f"file {k} of the folder (its name is not a study ID)"\n',
                     '    return rel.as_posix()\n')],
 "sidecar_any_study": [(D, '    if meta is None or meta.get("study_id") != sid.study_id:\n', '    if meta is None:\n')],
 "deface_into_private": [(CLI, '        if (out / private).exists():\n', '        if False:\n')],
 "rvf_kept": [(D, '"recognizable_visual_features": "NO", "defacing": {', '"recognizable_visual_features": "YES", "defacing": {')],
}
names = sys.argv[2:] or list(MUT)
for mid in names:
    dst = WORK / mid
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "docs"))
    for rel, old, new in MUT[mid]:
        p = dst / rel
        s = p.read_text(encoding="utf-8")
        assert s.count(old) == 1, (mid, rel, s.count(old))
        p.write_text(s.replace(old, new), encoding="utf-8")
    cmd = ["uv", "run", "--project", "/home/claude/dental_os", "--no-sync", "env", f"PYTHONPATH={dst / 'src'}",
           "python", "-m", "pytest", str(dst / "tests/test_deface.py"), "-q", "-p", "no:cacheprovider", "-o",
           "addopts=", "-x"]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd="/home/claude/dental_os")
    last = [l for l in (r.stdout + r.stderr).splitlines() if " passed" in l or " failed" in l or "error" in l.lower()][-1:]
    print(mid, "KILLED" if r.returncode == 1 else "SURVIVED" if r.returncode == 0 else f"rc={r.returncode}", last, flush=True)
    shutil.rmtree(dst)
