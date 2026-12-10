"""Take the anonymiser artifact's HTML from the session transcript (the Artifact read printed it inline) and compare
it with packages/dental-ct/tools/dicom-anonymizer.html of the clone."""
import difflib, hashlib, json, pathlib, sys

transcript, repo_file, out = sys.argv[1], pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
html = None

def walk(x):
    global html
    if isinstance(x, str):
        if "<cowritten-artifact-html>" in x and "</cowritten-artifact-html>" in x and "AnonCore" in x and html is None:
            a = x.index("<cowritten-artifact-html>") + len("<cowritten-artifact-html>")
            b = x.index("</cowritten-artifact-html>")
            html = x[a:b].strip("\n")
    elif isinstance(x, dict):
        for v in x.values():
            walk(v)
    elif isinstance(x, list):
        for v in x:
            walk(v)

with open(transcript, encoding="utf-8", errors="replace") as f:
    for line in f:
        if "cowritten-artifact-html" not in line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get("type") == "user":            # tool results come back as user records
            walk(rec)
        if html:
            break
assert html, "artifact HTML not found in the transcript"
out.write_text(html, encoding="utf-8")
body_at = html.index("<body>") + len("<body>")
page = html[body_at:html.rindex("</body></html>")].strip("\n")
repo = repo_file.read_text(encoding="utf-8").strip("\n")
print("artifact page chars:", len(page), "sha256", hashlib.sha256(page.encode()).hexdigest()[:16])
print("repo file chars:    ", len(repo), "sha256", hashlib.sha256(repo.encode()).hexdigest()[:16])
print("identical:", page == repo)
if page != repo:
    d = list(difflib.unified_diff(repo.splitlines(), page.splitlines(), "repo", "artifact", lineterm="", n=0))
    print("diff lines:", len(d))
    for row in d[:60]:
        print(row[:230])
