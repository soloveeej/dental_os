# Verify soft-tissue and smile norms

- Тип агента: `general-purpose`
- Хід чату: 1-1

## Промпт (дослівно)

````text
Task: verify bibliographic details and specific numeric norms/claims for orthodontic soft-tissue and smile-esthetics parameters. For each item give: (a) full citation with DOI or PMID; (b) the exact value/definition as reported in the source; (c) status: VERIFIED-PRIMARY (seen in abstract / full text / publisher page), VERIFIED-SECONDARY (only reliable secondary sources — name them), NOT VERIFIED (claim not found), or WRONG (source says something else — give the correct value).
Tools: use PubMed tools if available — load them with ToolSearch query "select:mcp__PubMed__search_articles,mcp__PubMed__lookup_article_by_citation,mcp__PubMed__get_article_metadata,mcp__PubMed__get_full_text_article" — plus WebSearch/WebFetch. Never answer from memory; a claim is only verified if you saw it in a source.

Items (claims to check):
1. Legan HL, Burstone CJ 1980, "Soft tissue cephalometric analysis for orthognathic surgery", J Oral Surg 38:744–751. Claims: facial convexity angle G–Sn–Pog' 12 ± 4°; nasolabial angle 102 ± 8°; lower face ratio Sn–Stms : Stmi–Me' ≈ 1:2 (0.5); mentolabial sulcus depth 4 ± 2 mm; G–Sn : Sn–Me' ≈ 1:1; lower face–throat angle 100 ± 7°; interlabial gap 2 ± 2 mm.
2. Arnett GW, Bergman RT 1993, "Facial keys to orthodontic diagnosis and treatment planning" Part I (AJODO 103:299–312) and Part II (103:395–411). Claims: nasolabial angle 85–105°; upper lip length 19–22 mm; maxillary incisor exposure at rest 1–5 mm (women more than men); interlabial gap at rest 1–5 mm.
3. Arnett GW et al. 1999, "Soft tissue cephalometric analysis: diagnosis and treatment planning of dentofacial deformity", AJODO 116:239–253. Claimed sex-specific norms: upper lip length F 21.0±1.9 / M 24.4±2.5 mm; maxillary incisor exposure F 4.7±1.6 / M 3.9±1.2 mm; interlabial gap F 3.3±1.3 / M 2.4±1.1 mm; nasolabial angle F 103.5±6.8 / M 106.4±7.7°.
4. Ricketts RM 1968, "Esthetics, environment, and the law of lip relation", AJO 54:272–289. Claim: E-line — adult lower lip ~2 mm (±2) behind, upper lip ~4 mm behind. What does the source actually state?
5. Steiner S-line: lips should touch the line from soft-tissue pogonion to the midpoint of the nose's S-curve. Which Steiner paper defines it (1953 AJO 39:729–755? 1959? 1960?)
6. Holdaway RA 1983, AJO 84:1–28. Claim: H angle 7–15°, ideal ~10°.
7. Vig RG, Brundo GC 1978, "The kinetics of anterior tooth display", J Prosthet Dent 39:502–504. Claims: mean maxillary central incisor display at rest men 1.91 mm, women 3.40 mm; decreasing with age (<30 y ≈3.4; 30–39 ≈1.6; 40–49 ≈1.0; 50–59 ≈0.5; 60+ ≈0 mm).
8. Tjan AH, Miller GD, The JG 1984, "Some esthetic factors in a smile", J Prosthet Dent 51:24–28. Claims: smile line high/average/low prevalence 10.57% / 68.94% / 20.48%; definitions (high = total crown + contiguous band of gingiva; average = 75–100% of crown + interproximal gingiva; low = <75% of crown).
9. Sarver DM 2001, "The importance of incisor positioning in the esthetic smile: the smile arc", AJODO 120:98–111 — definition of consonant vs non-consonant smile arc.
10. Ackerman MB, Ackerman JL 2002, "Smile analysis and design in the digital era", JCO 36:221–236 — smile arc, buccal corridor ratio, smile index definitions.
11. Sabri R 2005, "The eight components of a balanced smile", JCO 39:155–167 — list of the eight components.
12. Padwa BL, Kaiser MO, Kaban LB 1997, "Occlusal cant in the frontal plane as a reflection of facial asymmetry", J Oral Maxillofac Surg 55:811–816. Claim: cant ≥ 4° is detected.
13. Kokich VO Jr, Kiyak HA, Shapiro PA 1999, "Comparing the perception of dentists and lay people to altered dental esthetics", J Esthet Dent 11:311–324. Get the actual detection thresholds for: maxillary midline deviation; incisor crown angulation (midline cant); gingiva-to-lip distance (gingival display); occlusal plane cant; open gingival embrasure; crown width discrepancy.
14. Kokich VO, Kokich VG, Kiyak HA 2006, "Perceptions of dental professionals and laypersons to altered dental esthetics: asymmetric and symmetric situations", AJODO 130:141–151 — thresholds.
15. Johnston CD, Burden DJ, Stevenson MR 1999, "The influence of dental to facial midline discrepancies on dental attractiveness ratings", Eur J Orthod 21:517–522 — threshold value.
16. Beyer JW, Lindauer SJ 1998, "Evaluation of dental midline position", Semin Orthod 4:146–152 — threshold value (2.2 mm?).
17. Moore T et al. 2005, "Buccal corridors and smile esthetics", AJODO 127:208–213; Roden-Johnson D, Gallerano R, English J 2005, AJODO 127:343–350 — what did each find about buccal corridor size preference?
18. Hulsey CM 1970, "An esthetic evaluation of lip-teeth relationships present in the smile", AJO 57:132–144 — smile line ratio definition/value.
19. Excessive gingival display ("gummy smile") threshold — commonly >3 or >4 mm; find an authoritative source (e.g., Allen EP 1988 Dent Clin North Am; Silberberg N et al. 2009 Eur J Esthet Dent; or a textbook).
20. Lip incompetence definition (interlabial gap at rest threshold, e.g. >3–4 mm) — find an authoritative source if any; otherwise NOT FOUND.
21. Facial thirds approximately equal and lower third split 1/3 : 2/3 — Farkas LG 1994 "Anthropometry of the Head and Face" and/or Proffit, Contemporary Orthodontics (6th ed. 2019) — confirm statements.

Output: one markdown table (item | citation + DOI/PMID | value as reported | status | URL opened), then ≤10 bullets of corrections/caveats. Keep under ~2000 words.
````
