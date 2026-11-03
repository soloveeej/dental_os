"""Embed anon-core.js into the anonymizer page: anonymizer_page.html -> dicom-anonymizer.html."""
from pathlib import Path

here = Path(__file__).parent
page = (here / "anonymizer_page.html").read_text(encoding="utf-8")
core = (here / "anon-core.js").read_text(encoding="utf-8")
assert "/*__ANON_CORE__*/" in page
(here / "dicom-anonymizer.html").write_text(page.replace("/*__ANON_CORE__*/", core), encoding="utf-8")
print("tools/dicom-anonymizer.html built")
