# apps/patient-viewer — the viewer of a dental_os case

**Research use only — not for clinical decision-making.** Platform phases 3 and 4
(`packages/dental-case/docs/phase3.md`, `docs/phase4.md`; decisions Д-46…Д-86, Д-99…Д-103). Commit prefix `viewer:`.

A static page - HTML, CSS, one JavaScript module and three.js - that `dentalcase serve` (in `packages/dental-case`)
serves on 127.0.0.1. The page shows what the server gives and computes nothing a clinician reads as a measurement:

- the 3D scene: the surfaces dental-ct wrote of the CBCT that defines the patient frame, grouped as teeth, bone,
  sinuses, airway and restorations, each file asked for by the sha256 the case names; all of them or none (a surface
  not received leaves the schema and the reason, never a partial scene); seen from the front and never mirrored -
  the patient's right on the screen's left, marked; transparency per layer, one section plane; every other study
  listed as not drawn, with its link's level and reasons; without them, a schema labelled «схема, не модель
  пацієнта» (brief 5.7);
- the face scans (phase 4; brief 5.3, 8): one whose link is approximate is drawn only when the clinician turns its
  layer on - semi-transparent, with «наближено — не для вимірів» on the screen and the section off while it is on,
  off again with every new drawing, nothing of the choice kept; any face scan can be looked at alone, in its own
  frame («власна система скану — не суміщено»: no side marked, no section); «масштаб не перевірено», «масштаб
  заявлено — зубами не підтверджено» or «масштаб не збігається із зубами» stands on the screen with either while
  it is so (decision Д-113: only a verified scale is millimetres). No face scan is drawn in place without being
  turned on: in this version its link is approximate at best (Д-112). In the evidence of a face pair a registration
  that did not hold is worded «суміщення не відбулося», never as a layer's level (Д-120), and what each fit was made
  with is among its values (Д-121). The page reads exactly the surface file dental-face writes and no other format;
  a file it cannot read is not drawn, and the page says why. A face is shown to the clinician and the assistant
  only: for another role the server gives no face surface and the page offers none (decision Д-102);
- the modules' caveats in their own words on the screen with their data: dental-ct's report banners, disclaimers and
  warnings, «Не оцінено», «Обмежено» and «Вимкнені перевірки», every module's words about its result, how it checked
  its input's quality, every result's review status, validation state and mode as its file says it (a mode
  `clinical` allows nothing by itself);
- the confirmation queue - what the case waits for from the clinician, and with which tool (the module's own, or the
  platform's review layer) - with the count of requests;
- the clinician's decisions of the platform's level (whether a pair is one patient, its side, whether a module result
  is used): the evidence first («Докази»: the results, their reports, dental-ct's own values of each fusion and its
  numbers of each tooth), then the platform's outcome («Висновок платформи»: each check with its state and what it
  found, the levels, the links), then one answer with its note - for a stop gone stale, the answers the queue gives; the
  module's report opens as it is in a sandboxed frame. When the server refuses because the case changed since the page
  showed it (another person's decision), the page shows the case again once and says why; «показати кейс знову» does
  it at any time.

Every word comes from the platform's glossary (uk / en); every value of the case is put on the page as text, never as
markup; nothing is kept in the browser; no request leaves the server it came from (no CDN, web font or telemetry).

## Run

```sh
uv run python packages/dental-case/scripts/make_demo_case.py /tmp/demo         # a synthetic case the modules made
uv run dentalcase serve /tmp/demo/case --viewer apps/patient-viewer/web --actor clinician:dr-demo
```

The server prints one link per actor (`http://127.0.0.1:<port>/#token=…`); open it in a browser on the same computer.
The token stays in the page's memory only: the browser's own reload needs the link again (the page's «показати кейс
знову» keeps it). Ctrl-C stops the server.

## three.js

`web/vendor/three-subset.min.js` is three.js 0.187.0 (MIT, `web/vendor/THREE-LICENSE.txt`) - the parts `vendor/entry.js`
names, bundled and minified by esbuild 0.28.2, both pinned with their integrity in `vendor/package-lock.json`;
`web/vendor/bundle.json` records the sha256 of the entry, the lock file and the bundle (554 KB, under the repository's
1024 KB hook). To make it again:

```sh
cd apps/patient-viewer/vendor && npm ci --ignore-scripts && python3 build_bundle.py
```

## Tests

```sh
uv run pytest apps/patient-viewer/tests
```

`test_page.py` holds the page without a browser (its files, no outside address, no inline script or style, no markup
from data, the pinned bundle, every word in the glossary). `test_in_browser.py` drives it in a headless Chrome on the
demo case (the scene, the caveats, the sides on the screen, both languages, a decision another clinician's overtook
and the answer given again, the report), on copies of it (a surface the builder did not take; a surface changed on
disk; one the server keeps refusing as changed: no partial scene, no loop; a late answer for another day; a stop
gone stale; the face scan placed by the clinician's answers: its approximate layer off, on and off again - drawn
semi-transparent, as the renderer itself is told -, a scan alone, a surface the page cannot read, a role that is
shown no face; a second face scan with a declared calibration and an attempt that did not hold beside its
registration: the words of its scale, alone and with a tolerance that makes it a mismatch, and of its pair's
evidence) and on a case without 3D data; it is skipped where no Python with Playwright is found
(`VIEWER_BROWSER_PYTHON`) or no Chrome (`VIEWER_CHROME`; default `/usr/bin/google-chrome`, else Playwright's own).
`DENTAL_CASE_PHASE2_CACHE` lends it the made scans of dental-case's tests.
