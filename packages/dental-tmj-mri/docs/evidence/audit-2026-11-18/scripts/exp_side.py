"""Audit experiment E2: does a side named by a tag/description that contradicts the absolute
position of the slab raise anything? Synthetic DICOM only (the package's own test generator)."""
import sys, tempfile, pathlib, json
sys.path.insert(0, sys.argv[1])                      # tests dir (synthetic_dicom helpers)
from synthetic_dicom import SeriesSpec, StudySpec, write_study
from tmjmri.ingest.inventory import build_inventory
from tmjmri.assemble import study_from_inventory, ReportBlocked

def run(name, series):
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="audit_side_"))
    write_study(StudySpec(series), tmp / "in")
    doc, _ = build_inventory(tmp / "in", salt="t")
    (study,) = doc["studies"]
    print(f"== {name}")
    for s in study["series"]:
        if s["is_localizer"]:
            continue
        c = s["geometry"]["center_lps_mm"]
        print(f"   se{s['series_number']}: centre_x={c[0]:+.1f} side={s['side']['value']} method={s['side']['method']} "
              f"conflict={s['side']['conflict']} evidence={s['side']['evidence']} needs_confirmation={s['needs_confirmation']}")
    print("   study laterality:", study["laterality"], "| joints:", [j["side"] for j in study["joints"]],
          "| quality:", study["quality"]["status"])
    try:
        st = study_from_inventory(study, "anon-x")
        print("   study_from_inventory: OK (report not blocked); limitations:", st["limitations"])
    except ReportBlocked as e:
        print("   study_from_inventory: BLOCKED:", e)

# (a) only the LEFT joint scanned (x = +50 mm, patient left in LPS) but every description says R
run("unilateral, slab at x=+50 (patient LEFT), descriptions say R", [
    SeriesSpec("PD_TSE_SAG_R_CLOSED", joint_x=+50.0, series_number=2, acq_time="101500"),
    SeriesSpec("PD_TSE_SAG_R_OPEN", joint_x=+50.0, series_number=3, acq_time="102500"),
    SeriesSpec("T2_TSE_FS_SAG_R_CLOSED", joint_x=+50.0, series_number=4, acq_time="103500", te=90.0, tr=4000.0),
])
# (b) the same with the DICOM Laterality tag R and no side in the description
run("unilateral, slab at x=+50 (patient LEFT), Laterality tag = R", [
    SeriesSpec("PD_TSE_SAG_CLOSED", joint_x=+50.0, side_tag="R", series_number=2, acq_time="101500"),
    SeriesSpec("PD_TSE_SAG_OPEN", joint_x=+50.0, side_tag="R", series_number=3, acq_time="102500"),
])
# (c) control: unilateral, no tag, no side in description -> absolute geometry
run("control: unilateral at x=+50, no side named", [
    SeriesSpec("PD_TSE_SAG_CLOSED", joint_x=+50.0, series_number=2, acq_time="101500"),
    SeriesSpec("PD_TSE_SAG_OPEN", joint_x=+50.0, series_number=3, acq_time="102500"),
])
# (d) bilateral study, BOTH descriptions swapped
run("bilateral, both descriptions swapped", [
    SeriesSpec("PD_TSE_SAG_L_CLOSED", joint_x=-50.0, series_number=2, acq_time="101500"),
    SeriesSpec("PD_TSE_SAG_L_OPEN", joint_x=-50.0, series_number=3, acq_time="102500"),
    SeriesSpec("PD_TSE_SAG_R_CLOSED", joint_x=+50.0, series_number=4, acq_time="103500"),
    SeriesSpec("PD_TSE_SAG_R_OPEN", joint_x=+50.0, series_number=5, acq_time="104500"),
])
