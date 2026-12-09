# Verify dental norms and metrics citations

- Тип агента: `general-purpose`
- Хід чату: 1-1

## Промпт (дослівно)

````text
Task: verify bibliographic details and specific numeric claims for dental, periodontal and statistical references used in an orthodontic photo-analysis specification. For each item give: (a) full citation with DOI or PMID; (b) the exact value/definition as reported; (c) status: VERIFIED-PRIMARY (seen in abstract / full text / publisher page), VERIFIED-SECONDARY (reliable secondary source — name it), NOT VERIFIED, or WRONG (give the correct value).
Tools: load PubMed tools with ToolSearch query "select:mcp__PubMed__search_articles,mcp__PubMed__lookup_article_by_citation,mcp__PubMed__get_article_metadata,mcp__PubMed__get_full_text_article" if available, plus WebSearch/WebFetch. Never answer from memory.

Items:
1. Chu SJ, Tan JH, Stappert CF, Tarnow DP 2009, "Gingival zenith positions and levels of the maxillary anterior dentition", J Esthet Restor Dent 21:113–120 — reported zenith positions (distal displacement from the long axis per tooth) and levels (e.g., lateral incisor zenith ~1 mm coronal to the line of central and canine zeniths).
2. Sterrett JD et al. 1999, "Width/length ratios of normal clinical crowns of the maxillary anterior dentition in man", J Clin Periodontol 26:153–157 — central incisor W/L ratio values.
3. Magne P, Gallucci GO, Belser UC 2003, "Anatomic crown width/length ratios of unworn and worn maxillary teeth in white subjects", J Prosthet Dent 89:453–461 — central incisor W/L for unworn and worn teeth.
4. Kurth JR, Kokich VG 2001, "Open gingival embrasures after orthodontic treatment in adults: prevalence and etiology", AJODO 120:116–123 — prevalence (38%?).
5. Normal overjet and overbite values — find an authoritative statement (Proffit WR, Contemporary Orthodontics 6th ed. 2019, or another standard textbook/review): e.g. overjet ~2–3 mm; overbite ~2–3 mm or a fraction (~1/3, 20–30%) of the lower incisor crown.
6. Angle EH 1899, "Classification of malocclusion", Dental Cosmos 41:248–264, 350–357 — confirm citation.
7. Crowding severity categories (e.g. mild ≤3 mm, moderate 4–6 mm, severe >6 mm) — find a standard source, or NOT FOUND.
8. Curve of Spee normal depth (e.g., ~1.5–2 mm; or flat per Andrews 1972 "The six keys to normal occlusion", AJO 62:296–309) — confirm.
9. Cairo F, Nieri M, Cincinelli S, Mervelt J, Pagliaro U 2011, "The interproximal clinical attachment level to classify gingival recessions and predict root coverage outcomes", J Clin Periodontol 38:661–666 — RT1/RT2/RT3 definitions (need interproximal attachment, i.e., clinical probing).
10. Miller PD Jr 1985, "A classification of marginal tissue recession", Int J Periodontics Restorative Dent 5(2):8–13.
11. Placek M, Skach M, Mrklas L 1974, "Significance of the labial frenum attachment in periodontal disease in man. Part I. Classification and epidemiology of the labial frenum attachment", J Periodontol 45:891–894 — the 4 classes.
12. Tarnow DP, Magner AW, Fletcher P 1992, "The effect of the distance from the contact point to the crest of bone on the presence or absence of the interproximal dental papilla", J Periodontol 63:995–996 — the 5 mm finding.
13. Smith BG, Knight JK 1984, "An index for measuring the wear of teeth", Br Dent J 156:435–438; Bartlett D, Ganss C, Lussi A 2008, "Basic Erosive Wear Examination (BEWE)", Clin Oral Investig 12(Suppl 1):S65–S68 — scoring scales.
14. Koo TK, Li MY 2016, "A guideline of selecting and reporting intraclass correlation coefficients for reliability research", J Chiropr Med 15:155–163 — ICC interpretation bands (<0.5 poor, 0.5–0.75 moderate, 0.75–0.9 good, >0.9 excellent?).
15. Landis JR, Koch GG 1977, "The measurement of observer agreement for categorical data", Biometrics 33:159–174 — kappa bands.
16. Wang CW et al. 2016, "A benchmark for comparison of dental radiography analysis algorithms", Med Image Anal 31:63–76 — definitions of MRE and SDR (radii 2, 2.5, 3, 4 mm).
17. Bland JM, Altman DG 1986, "Statistical methods for assessing agreement between two methods of clinical measurement", Lancet 1(8476):307–310.
18. Rüfer F, Schröder A, Erb C 2005, "White-to-white corneal diameter: normal values in healthy humans obtained with the Orbscan II topography system", Cornea 24:259–261 — mean ± SD (11.71 ± 0.42 mm?).
19. Bolton WA 1958, "Disharmony in tooth size and its relation to the analysis and treatment of malocclusion", Angle Orthod 28:113–130 — anterior ratio 77.2% and overall 91.3%.
20. Guo C, Pleiss G, Sun Y, Weinberger KQ 2017, "On calibration of modern neural networks", ICML — temperature scaling; and Angelopoulos AN, Bates S 2021/2023 "A gentle introduction to conformal prediction and distribution-free uncertainty quantification" (arXiv 2107.07511 / Found Trends ML) — confirm citations.
21. Teeth3DS / Teeth3DS+ benchmark paper: Ben-Hamadou A et al., "Teeth3DS: a benchmark for teeth segmentation and labeling from intra-oral 3D scans" (arXiv 2210.06094) and the Teeth3DS+ / 3DTeethSeg'22 challenge paper — confirm citations and the numbers of scans/patients.

Output: one markdown table (item | citation + DOI/PMID | value as reported | status | URL opened), then ≤10 bullets of corrections/caveats. Keep under ~1800 words.
````
