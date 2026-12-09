subagent_type: general-purpose
description: Technical sources for phase 2
run_in_background: True

You are a research assistant for the architecture of a dental CBCT analysis medical-device software (Python, nnU-Net segmentation, on-prem clinic deployment, later an EU server). Verify current facts with tools (WebSearch, WebFetch of official pages, GitHub repos, standards bodies). Nothing from memory: every claim needs a URL you actually fetched or a search result that states it. If unconfirmed, mark verified=false.

Questions:
1. OHIF Viewer (v3.x, current release as of October 2026): licence; does it display AND edit DICOM Segmentation (labelmap brush/eraser tools, export/save SEG back to PACS or file)? Does it display DICOM SR TID 1500 measurement reports? MPR? Curved MPR / panoramic reconstruction for dental arches (native or plugin)? 3D volume rendering? Can it work fully offline / from local files or a local DICOMweb server (e.g., Orthanc)? Any regulatory statement (e.g., "not for clinical use", not FDA-cleared)? Also check whether there is a dental-specific mode/extension.
2. IHE profiles "AI Results (AIR)" and "AI Workflow for Imaging (AIW-I)": current status (trial implementation / final text), year, URLs.
3. Python libraries to create DICOM Segmentation, Surface Segmentation and Structured Report TID 1500: highdicom (licence, SEG/SR TID1500 support, current version), dcmqi (licence, what it supports), pydicom (licence). Does highdicom support Surface Segmentation?
4. Orthanc DICOM server: licence, DICOMweb plugin, suitability as local PACS for an on-prem clinic deployment.
5. HL7 FHIR R5 ImagingSelection resource: status (published in R5, maturity level), and FHIR DiagnosticReport/Observation for imaging measurements — any relevant implementation guide for imaging AI results (e.g., IHE AIR mapping to FHIR, "FHIR Imaging" IG) — status.
6. Defacing / face removal for CT or CBCT volumes (de-identification of facial soft tissue): existing open-source tools and methods for CT (not only MRI), licences; any evaluation papers. Also, does DICOM PS3.15 Annex E define a "Clean Recognizable Visual Features" option (name and what it means)?
7. Conformal prediction for uncertainty of measurements derived from segmentation / regression in medical imaging: 2–4 key references (tutorial-level and medical imaging applications) with DOI.
8. SBOM formats and medical device cybersecurity: CycloneDX and SPDX (status, ISO standard?), IEC 81001-5-1:2021 scope (one line), and whether FDA/EU expects an SBOM (one line each, with URL).

Output: write a JSON array to /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/research_p2_tech.json — first write with suffix .tmp, then mv into place. Each element: {"question": n, "id": "T-01"..., "topic": "...", "claim": "precise statement in English", "url": "...", "date_checked": "2026-10-31", "verified": true|false, "notes": "..."}. Then a short summary (max 30 lines) at /tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/research_p2_tech_summary.md (same .tmp → mv rule), separating confirmed from unconfirmed. Finish within about 25 minutes; if time runs short, write what you have (both files) and mark what is missing.
