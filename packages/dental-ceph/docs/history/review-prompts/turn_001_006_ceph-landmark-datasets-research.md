description: Ceph landmark datasets research
subagent_type: general-purpose

---- prompt ----
Research public LATERAL CEPHALOMETRIC radiograph landmark datasets, for a commercial clinical decision-support product (so licence terms matter). Today is 2026-10-29. Use WebSearch and WebFetch (open the official dataset pages and the papers; do not rely on memory).

Datasets to cover:
1. ISBI 2015 challenge dataset (Wang C-W et al., Medical Image Analysis 2016, "A benchmark for comparison of dental radiography analysis algorithms"; ISBI 2014/2015 grand challenge pages, e.g. figshare/ntust pages).
2. Aariz (Scientific Data 2025; figshare DOI 10.6084/m9.figshare.27986417).
3. CL-Detection 2023 (MICCAI 2023 challenge; Zenodo record; overview paper).
4. CL-Detection 2024 — check whether it exists and what it contains.
5. Any OTHER public lateral-ceph landmark datasets released 2024–2026 (search e.g. "cephalometric landmark dataset 2025", "cephalogram dataset Scientific Data 2025", "lateral cephalogram landmark dataset 2026", "PKU cephalogram dataset", "dental cephalometric benchmark", "CVM cephalogram dataset"). List each with the same fields.

For EACH dataset report, with source URLs:
- number of images; devices/centres; image size; pixel spacing (mm/pixel) and whether it is given per image or as one constant;
- number of landmarks and the FULL numbered list of landmark names exactly as the source gives them (and the definition text for each landmark if the source provides definitions — note which ones);
- number of annotators, and which annotation is the reference (e.g. ISBI senior vs junior doctor, or average);
- extra labels (CVM stages, etc.);
- licence EXACTLY as stated on the official dataset page (licence name + short quote under 15 words), the URL, and whether commercial use is allowed; access conditions (registration, DUA, request form);
- known overlaps between datasets (e.g. whether CL-Detection 2023 contains the ISBI 2015 images).

Rules: do not guess. If something is not stated, write "not stated". If a page cannot be opened, say so and give the URL. Keep every verbatim quote under 15 words. Output a structured markdown report: one section per dataset, then a final summary table (dataset | images | landmarks | spacing | licence | commercial use | access).
