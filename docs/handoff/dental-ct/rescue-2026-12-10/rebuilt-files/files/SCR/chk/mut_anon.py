"""Mutants for the anonymiser (task 47): copy the package, apply the edits, run test_anonymize.py (never the repo)."""
import shutil, subprocess, sys
from pathlib import Path
SRC = Path("/home/claude/dental_os/packages/dental-ct")
WORK = Path(sys.argv[1])
A, V, IO, PR = "src/dentalct/anonymize.py", "src/dentalct/volmeta.py", "src/dentalct/io.py", "src/dentalct/predict.py"
MUT = {
 "leak_station": [(IO, '"ExposureTime", "SliceThickness",', '"ExposureTime", "StationName", "SliceThickness",'),
                  (V, '"model": tech.get("ManufacturerModelName") or None},',
                      '"model": tech.get("ManufacturerModelName") or None, "station": tech.get("StationName")},')],
 "leak_description": [(A, '                warnings += pc["warnings"]\n',
                       '                warnings += pc["warnings"] + [str(getattr(fv.header, "StudyDescription", ""))]\n')],
 "leak_institution": [(A, '"model": tech.get("ManufacturerModelName", ""),',
                       '"model": tech.get("ManufacturerModelName", "") + str(getattr(fv.header, "InstitutionName", "")),')],
 "birth_in_private": [(A, '"patient_name": dates.get("PatientName", ""),',
                       '"patient_name": dates.get("PatientName", "") + str(getattr(fv.header, "PatientBirthDate", "")),')],
 "date_in_sidecar": [(V, '"days_from_first_cbct": int(days_from_first)', '"study": str(info.get("date", "")) or tech.get("StudyDate"), "days_from_first_cbct": int(days_from_first)'),
                     (IO, '"ExposureTime", "SliceThickness",', '"ExposureTime", "StudyDate", "SliceThickness",')],
 "log_case_key": [(A, '        where = f"case {ci}"\n', '        where = f"case {ci} ({case.key})"\n')],
 "log_error_text": [(A, '            log(f"[error] {where}: {code}")\n', '            log(f"[error] {where}: {exc}")\n')],
 "zip_name_in_error": [(A, 'raise AnonymizeError("unsafe path in the archive (absolute or with \'..\')")',
                        'raise AnonymizeError(f"{zpath.name}: unsafe path in the archive")')],
 "list_names": [(A, '                log(f"case {ci}: volume file', '                log(f"{case.key}: volume file'),
                (A, '            log(f"case {ci}: {len(all_series)} DICOM series', '            log(f"{case.key}: {len(all_series)} DICOM series')],
 "cases_table_unchecked": [(A, '    _check_private_location(dst, mapping_csv, private_csv, cases_csv)\n',
                            '    _check_private_location(dst, mapping_csv)\n')],
 "minor_no_warning": [(V, '        warnings.append(MINOR_IN_YEARS)\n', '        pass\n')],
 "header_age_first": [(V, '    age, source = age_string(g("PatientBirthDate"), study_date), "birth_and_study_dates"\n    if not age:\n        age, source = age_string("", "", g("PatientAge")), "header_patient_age"\n',
                       '    age, source = age_string("", "", g("PatientAge")), "header_patient_age"\n    if not age:\n        age, source = age_string(g("PatientBirthDate"), study_date), "birth_and_study_dates"\n')],
 "kept_birth": [(V, 'KEPT_ATTRIBUTES = {"(0010,0040)": "PatientSex", "(0010,1010)": "PatientAge"}',
                 'KEPT_ATTRIBUTES = {"(0010,0040)": "PatientSex", "(0010,1010)": "PatientAge", "(0010,0030)": "PatientBirthDate"}')],
 "sidecar_any_study": [(PR, '    if meta is not None and meta.get("study_id") == sid.study_id:\n', '    if meta is not None:\n')],
 "sidecar_not_copied": [(PR, '        write_json(volmeta.sidecar_path(out / f"{case_id}_image.nii.gz"), meta)\n', '        pass\n')],
}
for mid in sys.argv[2:]:
    dst = WORK / mid
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(SRC, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "docs"))
    for rel, old, new in MUT[mid]:
        p = dst / rel
        s = p.read_text(encoding="utf-8")
        assert s.count(old) == 1, (mid, rel, s.count(old))
        p.write_text(s.replace(old, new), encoding="utf-8")
    cmd = ["uv", "run", "--project", "/home/claude/dental_os", "--no-sync", "env", f"PYTHONPATH={dst / 'src'}",
           "python", "-m", "pytest", str(dst / "tests/test_anonymize.py"), "-q", "-p", "no:cacheprovider", "-o",
           "addopts=", "-x"]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd="/home/claude/dental_os")
    last = [l for l in (r.stdout + r.stderr).splitlines() if " passed" in l or " failed" in l or "error" in l.lower()][-1:]
    print(mid, "KILLED" if r.returncode == 1 else "SURVIVED" if r.returncode == 0 else f"rc={r.returncode}", last, flush=True)
    shutil.rmtree(dst)
