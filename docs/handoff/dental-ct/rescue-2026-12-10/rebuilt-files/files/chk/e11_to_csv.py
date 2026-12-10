"""Turn innolitics' confidentiality_profile_attributes.json into the compact test table (argv: json, csv)."""
import csv
import json
import sys

rows = json.load(open(sys.argv[1], encoding="utf-8"))
with open(sys.argv[2], "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(["tag", "attribute", "basic_profile", "retain_patient_characteristics", "retain_modified_dates"])
    for r in sorted(rows, key=lambda r: r["tag"]):
        w.writerow([r["tag"], r["name"], r["basicProfile"], r.get("rtnPatCharsOpt", ""),
                    r.get("rtnLongModifDatesOpt", "")])
print(len(rows))
