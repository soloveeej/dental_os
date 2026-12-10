import json, time
from dentalct.synthetic import PhantomConfig, make_phantom
from dentalct.qa.dentition import assess, signs
for germs in ((), (33, 35, 43, 45)):
    t = time.time()
    ph = make_phantom(PhantomConfig(spacing=0.6, germs=germs))
    print("phantom", germs, round(time.time() - t, 1), "s")
    t = time.time()
    s = signs(ph.labels)
    print(json.dumps(s), round(time.time() - t, 1), "s")
    for age in (None, "150M", "034Y"):
        d = assess(ph.labels, age)
        print(age, d["type"], d["blocked"], d["basis"], d.get("segments"), d.get("reasons"))
