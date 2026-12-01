# apps/patient-viewer — the viewer of a dental_os case

**Research use only — not for clinical decision-making.** Platform phase 3 (`packages/dental-case/docs/phase3.md`,
decisions Д-46…Д-62). Commit prefix `viewer:`.

A static page - HTML, CSS, one JavaScript module and three.js - that `dentalcase serve` (in `packages/dental-case`)
serves on 127.0.0.1. The page shows what the server gives and computes nothing a clinician reads as a measurement:

- the 3D scene: the surfaces dental-ct wrote of the CBCT that defines the patient frame, grouped as teeth, bone,
  sinuses, airway and restorations; transparency per layer, one section plane, the patient's right and left marked;
  every other study listed as not drawn, with its link's level and reasons; without them, a schema labelled
  «схема, не модель пацієнта» (brief 5.7);
- the modules' caveats in their own words on the screen with their data: dental-ct's «Не оцінено», «Обмежено» and
  «Вимкнені перевірки», dental-tmj-mri's notices, every result's review status, validation state and mode;
- the confirmation queue - what the case waits for from the clinician, and with which tool (the module's own, or the
  platform's review layer) - with the count of requests;
- the clinician's decisions of the platform's level (whether a pair is one patient, its side, whether a module result
  is used): the evidence first, then the platform's outcome, then one answer with its note; the module's report opens
  as it is in a sandboxed frame.

Every word comes from the platform's glossary (uk / en); every value of the case is put on the page as text, never as
markup; nothing is kept in the browser; no request leaves the server it came from (no CDN, web font or telemetry).

## Run

```sh
uv run python packages/dental-case/scripts/make_demo_case.py /tmp/demo         # a synthetic case the modules made
uv run dentalcase serve /tmp/demo/case --viewer apps/patient-viewer/web --actor clinician:dr-demo
```

The server prints one link per actor (`http://127.0.0.1:<port>/#token=…`); open it in a browser on the same computer.
The token stays in the page's memory only (a reload needs the link again). Ctrl-C stops the server.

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
demo case and on a case without 3D data; it is skipped where no Python with Playwright is found
(`VIEWER_BROWSER_PYTHON`) or no Chrome (`VIEWER_CHROME`; default `/usr/bin/google-chrome`, else Playwright's own).
`DENTAL_CASE_PHASE2_CACHE` lends it the made scans of dental-case's tests.
