"""Mutants for the fixes of the anchor recheck (my own check of the new tests; the repository is never modified).
Same mechanism as the reviewers' runner: a copy of one package's src per mutant, exact-once replacements, PYTHONPATH
at the copy, an import check.  Usage: python3 -I mutants3.py <results.json> [ids...]"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("/home/claude/dental_os")
WORK = Path(__file__).resolve().parent
MUT = WORK / "mut"
PKG = {"ct": ("dental-ct", True), "seg": ("dental-seg", False), "ceph": ("dental-ceph", True)}
CONTRACT = "tests/test_anchor_contract.py"
CT_ANCHOR = "packages/dental-ct/tests/test_anchor.py"
CT_ANON = "packages/dental-ct/tests/test_anonymize.py"
CT_DEFACE = "packages/dental-ct/tests/test_deface.py"
SEG = "packages/dental-seg/tests/test_anonymize.py"
CEPH = "packages/dental-ceph/tests/test_deid.py"
CEPH_DEV = "packages/dental-ceph/tests/test_devices.py"
CT_FAST = [CONTRACT, CT_ANCHOR]

TOK_CT = ('            if token in lock.read_text(encoding="utf-8"):\n                lock.unlink()\n',
          '            if True:\n                lock.unlink()\n')
REAL = ("    return p.resolve() if p.is_symlink() else p\n", "    return p\n")
M = [
    ("K1", "ct", "dentalct/anchor.py", [('ANCHOR_TAG = "anchor"\n', 'ANCHOR_TAG = "anchor"\nraise SystemError("k")\n')],
     [CT_ANCHOR], "canary ct"),
    ("K2", "seg", "alignerseg/anonymize.py", [('ANCHOR_TAG = "anchor"\n', 'ANCHOR_TAG = "anchor"\nraise SystemError("k")\n')],
     [SEG], "canary seg"),
    ("K3", "ceph", "dentalceph/deid.py", [("FATAL_CODES = (", 'raise SystemError("k")\nFATAL_CODES = (')], [CEPH],
     "canary ceph"),
    # the survivors of the recheck
    ("F4", "ct", "dentalct/deface.py", [('            pat.get("age_status") not in volmeta.AGE_STATUSES or \\\n', "")],
     [CT_DEFACE], "guard: any age_status passes"),
    ("U1", "ct", "dentalct/volmeta.py", [('AGE_STATUSES = ("known", "unknown", "unreadable", "unverified")',
                                         'AGE_STATUSES = ("known", "unknown", "unreadable")')], [CT_DEFACE],
     "guard refuses unverified"),
    ("L8", "ct", "dentalct/anonymize.py",
     [("    if dry_run:\n        return _anonymize_cbct(src, dst, mapping_csv, pairs_csv, private_csv, True, log)\n",
       "    if dry_run:\n        with table_lock(mapping_csv, \"dry\"):\n            return _anonymize_cbct(src, dst, "
       "mapping_csv, pairs_csv, private_csv, True, log)\n")], CT_FAST, "ct: a dry run takes the lock"),
    ("L9", "ct", "dentalct/anonymize.py",
     [("    _check_private_location(Path(dst), Path(mapping_csv),\n                            Path(private_csv) if "
       "private_csv else Path(mapping_csv).with_name(\"cbct_private.csv\"),\n                            "
       "cases_table(mapping_csv, private_csv))\n", "")], CT_FAST, "ct: no location check before the lock"),
    ("L9b", "ct", "dentalct/anonymize.py", [("    _refuse_old_sidecars(Path(dst))\n    try:\n", "    try:\n")], CT_FAST,
     "ct: the v1-sidecar refusal only after the lock"),
    ("R3", "ct", "dentalct/migrate.py", [("                check_written(_read_csv(mapping_csv), anon, day0)\n", "")],
     [CT_ANCHOR], "migrate: no re-read after the append"),
    ("R3b", "ct", "dentalct/migrate.py", [('    if row.get("jaw") == ANCHOR_TAG and any(', '    if False and any(')],
     [CT_ANCHOR], "migrate: the anchor row appended twice"),
    ("R4", "seg", "alignerseg/anonymize.py", [("            check_written(_read_csv(mapping_csv), anon, day0)\n", "")],
     [SEG, CONTRACT], "seg: no re-read after the append"),
    ("R4b", "seg", "alignerseg/anonymize.py",
     [('                                                                 "scan date of the patient it knew", now)],\n'
       '                        key=("anon_id", "jaw"))\n',
       '                                                                 "scan date of the patient it knew", now)])\n')],
     [SEG, CONTRACT], "seg: the anchor row not deduplicated"),
    ("R4c", "seg", "alignerseg/anonymize.py",
     [("            held = held_anchor(mapping_csv, anon)  # set since this run read the table: adopted, not doubled\n"
       "            if held is not None:\n                anchors[anon] = held\n                return held\n", "")],
     [SEG, CONTRACT], "seg: an anchor set meanwhile not adopted"),
    ("R5", "ceph", "dentalceph/deid.py",
     [("        check_written(_read_csv(ids_csv), anon, day0)        # anchor_race — зупиняє весь запуск\n", "")],
     [CEPH, CONTRACT], "ceph: no re-read after the append"),
    ("R5b", "ceph", "dentalceph/deid.py",
     [("        held = held_anchor(ids_csv, anon)       # поставлений, відколи запуск прочитав таблицю: узято, не подвоєно\n"
       "        if held is not None:\n            st.anchors[anon] = held\n            return held\n", "")],
     [CEPH, CONTRACT], "ceph: an anchor set meanwhile not adopted"),
    ("R6", "ceph", "dentalceph/deid.py",
     [("                    if getattr(e, \"code\", \"\") in FATAL_CODES:\n                        raise                  "
       "             # таблиці ID не можна вірити: зупинено весь запуск\n", "")],
     [CEPH, CONTRACT], "ceph: an anchor race stops only its image"),
    ("R7", "ct", "dentalct/anonymize.py",
     [("            held = held_anchor(mapping_csv, anon)      # set since this run read the table: adopted, not doubled\n"
       "            if held is not None:\n                anchors[anon] = held\n                return held\n", "")],
     CT_FAST, "ct: an anchor set meanwhile not adopted"),
    ("G2", "ct", "dentalct/anonymize.py",
     [("                    _append_csv(private_csv, PRIVATE_FIELDS, priv_rows[-1:])\n", ""),
      ("        old = _read_csv(dst / \"manifest_cbct.csv\")\n",
       "        _append_csv(private_csv, PRIVATE_FIELDS, priv_rows)\n        old = _read_csv(dst / \"manifest_cbct.csv\")\n")],
     CT_FAST, "ct: private rows appended at run end"),
    ("D12", "ct", "dentalct/migrate.py",
     [("            if s.series_uid == uid and _hash_files(s.files) == sha:", "            if s.series_uid == uid:")],
     [CT_ANCHOR], "migrate: series by UID only"),
    ("D13", "ct", "dentalct/migrate.py",
     [('        return "unknown"            # a number without a unit', '        return "unverified"            # a number '
       'without a unit')], [CT_ANCHOR], "migrate: no unit -> unverified"),
    ("D14", "ct", "dentalct/migrate.py", [('        if src.is_file() and src.suffix.lower() == ".zip":', "        if False:")],
     [CT_ANCHOR], "migrate: zip never re-read"),
    ("D15", "ct", "dentalct/migrate.py", [("            shutil.rmtree(tmp, ignore_errors=True)\n", "            pass\n")],
     [CT_ANCHOR], "migrate: extraction left in TMPDIR"),
    ("D18", "ct", "dentalct/cli.py",
     [("    except Exception as exc:  # noqa: BLE001 - its text may hold a path with a card number: the type only\n"
       "        _log(f\"error: the migration stopped: {type(exc).__name__} (no details shown: they may name files)\")\n"
       "        return 2\n", "")], [CT_ANCHOR], "cmd_migrate: traceback"),
    ("V2", "ct", "dentalct/cli.py",
     [('            meta = volmeta.read_sidecar(p, foreign_ok=sid.kind in ("phantom", "public"))',
       "            meta = volmeta.read_sidecar(p)")], [CT_ANCHOR], "_study ignores foreign_ok"),
    ("V3", "ct", "dentalct/predict.py",
     [('    meta = volmeta.read_sidecar(input_path, foreign_ok=sid.kind in ("phantom", "public"))',
       "    meta = volmeta.read_sidecar(input_path)")], [CT_ANCHOR], "predict ignores foreign_ok"),
    ("S6", "seg", "alignerseg/anonymize.py",
     [('            tmp = path.with_name(f".{path.name}.tmp")     # through a temporary file: a kill never truncates it\n',
       "            tmp = path\n")], [SEG, CONTRACT], "seg: table rewritten in place"),
    # the new findings
    ("N1", "ct", "dentalct/migrate.py", [("            if pc is not None:\n                # the row says what the sidecar",
                                          "            if False:\n                # the row says what the sidecar")],
     [CT_ANCHOR], "migrate: manifest age not rewritten"),
    ("N3a-ct", "ct", "dentalct/anchor.py",
     [("    except BaseException:\n        with contextlib.suppress(OSError):\n            lock.unlink()", 
       "    except BaseException:\n        with contextlib.suppress(OSError):\n            pass")], [CONTRACT],
     "ct lock: left behind after a failed write"),
    ("N3a-seg", "seg", "alignerseg/anonymize.py",
     [("    except BaseException:\n        with contextlib.suppress(OSError):\n            lock.unlink()",
       "    except BaseException:\n        with contextlib.suppress(OSError):\n            pass")], [CONTRACT],
     "seg lock: left behind after a failed write"),
    ("N3a-ceph", "ceph", "dentalceph/deid.py",
     [("    except BaseException:\n        with contextlib.suppress(OSError):\n            lock.unlink()",
       "    except BaseException:\n        with contextlib.suppress(OSError):\n            pass")], [CONTRACT],
     "ceph lock: left behind after a failed write"),
    ("N3b-ct", "ct", "dentalct/anchor.py", [TOK_CT], [CONTRACT], "ct lock: removes another run's lock"),
    ("N3b-seg", "seg", "alignerseg/anonymize.py", [TOK_CT], [CONTRACT], "seg lock: removes another run's lock"),
    ("N3b-ceph", "ceph", "dentalceph/deid.py", [TOK_CT], [CONTRACT], "ceph lock: removes another run's lock"),
    ("N3c", "ct", "dentalct/migrate.py",
     [("    _preconditions(mapping_csv, folders, private_csv)        # before the lock", "    pass  # before the lock")],
     [CT_ANCHOR], "migrate: refusals only inside the lock"),
    ("N3d", "ceph", "dentalceph/deid.py",
     [('    if device is not None and not any(p_.name == device for p_ in (profiles or ())):     # до замка (N3)\n'
       '        raise DeidError("device_unknown", f"профілю апарата «{device}» немає в configs/devices/")\n', ""),
      ("    profiles = list(profiles or ())\n    src, dst, ids_csv",
       "    profiles = list(profiles or ())\n    if device is not None and not any(p_.name == device for p_ in profiles):\n"
       "        raise DeidError(\"device_unknown\", \"x\")\n    src, dst, ids_csv")], [CEPH_DEV],
     "ceph: device check after the lock"),
    ("N4", "ct", "dentalct/anonymize.py", [("                stopped = exc\n                break\n", "                raise\n")],
     CT_FAST, "ct: a fatal stop skips the cases table and the manifest"),
    ("N4-seg", "seg", "alignerseg/anonymize.py",
     [('    _write_manifest(dst / "manifest.csv", rows, _read_csv(private_csv), anchors.get if fatal else anchor_of)\n'
       '    if fatal:\n        raise fatal\n',
       '    if fatal:\n        raise fatal\n    _write_manifest(dst / "manifest.csv", rows, _read_csv(private_csv), anchor_of)\n')],
     [SEG], "seg: a fatal stop skips the manifest of the scans done"),
    ("N4b-seg", "seg", "alignerseg/anonymize.py",
     [("                try:\n                    anchor_of(anon, day)                # the first dated scan of a new patient "
       "sets it - before\n                except AnchorStop as exc:               # the file: a stop leaves nothing of "
       "this scan\n                    log(f\"[stop] {exc}\")\n                    fatal = exc\n                    "
       "tags.discard(tag)\n                    break\n                _save_atomic(dst / out_name, V, mesh.faces, "
       "colors=mesh.colors if keep_colors else None)\n",
       "                _save_atomic(dst / out_name, V, mesh.faces, colors=mesh.colors if keep_colors else None)\n"
       "                try:\n                    anchor_of(anon, day)\n                except AnchorStop as exc:\n"
       "                    log(f\"[stop] {exc}\")\n                    fatal = exc\n                    tags.discard(tag)\n"
       "                    break\n")], [SEG, CONTRACT], "seg: the scan written before its anchor"),
    ("N5", "ct", "dentalct/anonymize.py", [("                        except RuntimeError:\n",
                                            "                        except ZeroDivisionError:\n")], [CT_ANCHOR],
     "ct: a half-written volume shows RuntimeError"),
    ("N6-ct", "ct", "dentalct/anchor.py", [REAL], [CONTRACT], "ct: a link to the table replaced"),
    ("N6-seg", "seg", "alignerseg/anonymize.py", [REAL], [CONTRACT], "seg: a link to the table replaced"),
    ("N6-ceph", "ceph", "dentalceph/deid.py", [REAL], [CONTRACT], "ceph: a link to the table replaced"),
    ("BOM-seg", "seg", "alignerseg/anonymize.py",
     [('    with open(path, newline="", encoding="utf-8-sig") as fh:\n        return list(csv.DictReader(fh))\n',
       '    with open(path, newline="", encoding="utf-8") as fh:\n        return list(csv.DictReader(fh))\n')],
     [CONTRACT], "seg: a BOM table read as utf-8"),
    ("BOM-ct", "ct", "dentalct/anonymize.py",
     [('    with open(path, newline="", encoding="utf-8-sig") as fh:\n        return list(csv.DictReader(fh))\n',
       '    with open(path, newline="", encoding="utf-8") as fh:\n        return list(csv.DictReader(fh))\n')],
     [CONTRACT], "ct: a BOM table read as utf-8"),
]


def make(mid, pkg, rel, edits):
    pdir, cfg = PKG[pkg]
    root = MUT / mid
    if root.exists():
        shutil.rmtree(root)
    shutil.copytree(REPO / "packages" / pdir / "src", root / pdir / "src",
                    ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    if cfg:
        shutil.copytree(REPO / "packages" / pdir / "configs", root / pdir / "configs")
    f = root / pdir / "src" / rel
    text = f.read_text(encoding="utf-8")
    for old, new in edits:
        n = text.count(old)
        if n != 1:
            raise SystemExit(f"{mid}: pattern occurs {n} times in {rel}: {old[:70]!r}")
        text = text.replace(old, new)
    f.write_text(text, encoding="utf-8")
    return root / pdir / "src", rel[:-3].replace("/", ".")


def run(mid, pkg, rel, edits, tests, what):
    src, module = make(mid, pkg, rel, edits)
    env = {**os.environ, "PYTHONPATH": str(src), "PYTHONDONTWRITEBYTECODE": "1"}
    probe = "import importlib.util as u; print(u.find_spec(%r).origin)" % module
    chk = subprocess.run(["uv", "run", "--no-sync", "python", "-c", probe], cwd=REPO, env=env, capture_output=True,
                         text=True)
    where = chk.stdout.strip()
    if not where.startswith(str(src)):
        return {"id": mid, "error": f"import check failed: {where} {chk.stderr[-300:]}"}
    t0 = time.time()
    p = subprocess.run(["uv", "run", "--no-sync", "pytest", *tests, "-x", "-p", "no:cacheprovider", "-W", "ignore",
                        "-o", "addopts=", "-m", "not slow", "-rfE", "--tb=line"], cwd=REPO, env=env,
                       capture_output=True, text=True)
    out = p.stdout + p.stderr
    (WORK / "logs" / f"mut_{mid}.log").write_text(out)
    failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", out, flags=re.M)
    summary = [ln for ln in out.splitlines() if re.search(r"\d+ (passed|failed|error)", ln)]
    shutil.rmtree(MUT / mid, ignore_errors=True)
    return {"id": mid, "what": what, "rc": p.returncode, "killed_by": failed[0] if failed else None,
            "summary": summary[-1].strip("= ") if summary else out[-300:], "seconds": round(time.time() - t0)}


if __name__ == "__main__":
    out_path = Path(sys.argv[1])
    want = sys.argv[2:]
    results = json.loads(out_path.read_text()) if out_path.exists() else {}
    for m in M:
        if want and m[0] not in want:
            continue
        r = run(*m)
        results[m[0]] = r
        out_path.write_text(json.dumps(results, indent=1))
        status = "SURVIVED" if r.get("rc") == 0 else ("ERROR" if "error" in r else f"killed by {r['killed_by']}")
        print(f"{m[0]:9} {status:90.90} ({r.get('seconds')} s)", flush=True)
