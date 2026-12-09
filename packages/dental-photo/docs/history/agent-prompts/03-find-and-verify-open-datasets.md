# Find and verify open datasets

- Тип агента: `general-purpose`
- Хід чату: 1-1

## Промпт (дослівно)

````text
Task: find and verify OPEN datasets for training/evaluating computer-vision models on dental photographs, for use in a COMMERCIAL product (closed-source SaaS for dentists). For each dataset report: exact name; authors/institution; year; content (number of images / patients, view types); annotation types; license (exact, e.g. CC BY 4.0, CC BY-NC 4.0, custom research-only, unspecified); commercial use allowed? (YES / NO / UNCLEAR); access (direct download / request form / challenge registration); the official URL(s) you actually opened (paper + data page).
Rules: verify existence by opening the official page or paper; never answer from memory; if you cannot verify, write NOT VERIFIED; if nothing exists for a group, write NOT FOUND. Do not invent dataset names.

Search targets:
(1) Intraoral clinical photographs (frontal / buccal / occlusal, with or without retractors): tooth instance segmentation, FDI tooth numbering, caries / plaque / gingivitis / calculus / white-spot detection, orthodontic photo view classification, occlusion / malocclusion classification. Check at least: AlphaDent (arXiv, 2025), datasets of intraoral photographs on Mendeley Data, Figshare, Zenodo, Kaggle, Roboflow Universe, Scientific Data, Data in Brief; Kaggle "Dental condition detection" / "Oral diseases"; any MICCAI / ISBI challenge with intraoral photographs (2023–2026).
(2) Smile / perioral photographs with lip, teeth or gingiva segmentation, or smile landmarks.
(3) Extraoral orthodontic photographs (frontal, profile) with soft-tissue landmarks, e.g. profile-photograph soft-tissue cephalometric landmark datasets.
(4) General facial landmark datasets often used for pretraining — 300W, WFLW, COFW, AFLW / AFLW2000-3D, Menpo, LaPa, CelebAMask-HQ, FFHQ, Helen, iBUG: their license and commercial-use status.
(5) 3D intraoral scan datasets: Teeth3DS / Teeth3DS+ (3DTeethSeg'22, 3DTeethLand'24): public license terms, and whether any version includes colour / texture.

Output: a markdown table per group, then 5–8 bullets: which datasets are realistically usable in a commercial product, which only for internal benchmarking (with the legal caveat), which have unclear licenses. Keep under ~1800 words.
````
