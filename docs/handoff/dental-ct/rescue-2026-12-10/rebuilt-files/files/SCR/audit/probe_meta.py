import sys, collections
sys.path.insert(0, "tests")
from dentalct.synthetic import make_phantom
from dentalct.analysis import analyze_case
import test_metamorphic as TM
ph = make_phantom()
a = analyze_case(ph.hu, ph.labels, "phantom:p", trust_phantom_id=True, log=lambda *x: None)
img = ph.labels
c = 2 * img.GetOrigin()[0] + (img.GetSize()[0] - 1) * img.GetSpacing()[0]
m = analyze_case(TM._reflected(ph.hu), TM._reflected(ph.labels, relabel=True), "phantom:m", trust_phantom_id=True, log=lambda *x: None)
bad = []
orig_assert = TM.__dict__.get("test_each_site_pair_and_structure_measures_as_its_mirror")
# re-run the body, collecting instead of asserting
import types
src = open("tests/test_metamorphic.py", encoding="utf-8").read()
start = src.index("def test_each_site_pair_and_structure_measures_as_its_mirror")
end = src.index("@pytest.mark.xfail", start)
body = src[start:end].replace("    assert not bad, bad[:25]\n", "    return bad\n")
ns = dict(TM.__dict__)
exec(body, ns)
bad = ns["test_each_site_pair_and_structure_measures_as_its_mirror"]((a, m, c))
cnt = collections.Counter((b[0][0], next((k for k in reversed(b[0]) if isinstance(k, str) and not k.isdigit() and not k.startswith("frozenset")), "")) for b in bad)
for k, n in sorted(cnt.items()):
    print(n, k)
for b in bad[:60]:
    print(b)
