# Verify dataset licences

- Given on 2026-10-30 in the development chat to a `general-purpose` agent; the text below is the prompt as sent.
- Cited by: docs/data-licenses.md.
- Recovered on 2026-12-09 from the chat history, which keeps the inputs of tool calls and not their results: the agent's report is not kept.

---

Goal: record the exact licence and terms of several imaging datasets for docs/data-licenses.md of a personal, non-commercial research project (TMJ MRI analysis; training runs on rented cloud GPUs). For each dataset fetch the official page(s) with WebFetch/WebSearch and return VERBATIM licence statements with their URLs. Never infer a licence from memory; if not found, write NOT FOUND and list where you looked. Do not write files. Note: the shell in your environment cannot reach most websites; use WebFetch/WebSearch only.

For each dataset answer: licence name and version; commercial use allowed?; registration or data-use agreement required?; redistribution / derivative terms; required attribution or citation; any clause restricting cloud processing, scraping/bulk download, or use for machine-learning training; file format (DICOM / NIfTI / MHA / PNG / JPEG); modalities and scanners/centres if stated.

Datasets:
1. SynthRAD2025 — Zenodo record 14918089, https://synthrad2025.grand-challenge.org/data , arXiv 2502.17609 (is head-and-neck MRI–CT included? which centres/vendors?).
2. IXI dataset — https://brain-development.org/ixi-dataset/ : licence, scanners per site (Hammersmith Philips 3T, Guy's Philips 1.5T, IOP GE 1.5T?), modalities (T1, T2, PD...), file format.
3. Radiopaedia — https://radiopaedia.org/terms and https://images.radiopaedia.org/licence : content licence (CC BY-NC-SA 3.0?), and any clause about scraping, bulk/automated download, or machine-learning/AI use. Also note what format case images are served in.
4. HaN-Seg — Zenodo 7442914 and https://lit.fe.uni-lj.si/en/research/resources/HaN-Seg/ .
5. SegRap2023 challenge dataset.
6. TotalSegmentator — the training dataset licence (Zenodo) and the model-weights licence, especially which tasks are restricted to non-commercial use, and whether the open tasks include the mandible / mandibular condyle or any TMJ structure.
7. Any public CBCT dataset of TMJ condyles / condylar osteoarthritis from the Cevidanes group (University of Michigan, DCBIA): public download or by request? Give the URL.

Output: a compact table (dataset | licence | commercial | DUA/registration | ML/cloud clauses | format | URL), then per dataset the verbatim quotes (≤ 50 words each) with URLs. Nothing else.
