# Verify TMJ literature facts

- Given on 2026-10-30 in the development chat to a `general-purpose` agent; the text below is the prompt as sent.
- Cited by: docs/literature-check-2026-10-30.md.
- Recovered on 2026-12-09 from the chat history, which keeps the inputs of tool calls and not their results: the agent's report is not kept.

---

Goal: verify facts that will be hard-coded into the clinical rules of a TMJ MRI analysis module. For every item return VERBATIM quotes (with section or table name) from the primary source, or write "NOT FOUND in accessible text". Never paraphrase from memory; a wrong threshold is worse than "not found". Use the PubMed MCP tools (load them first with ToolSearch query "select:mcp__PubMed__get_full_text_article,mcp__PubMed__get_article_metadata,mcp__PubMed__search_articles,mcp__PubMed__lookup_article_by_citation,mcp__PubMed__convert_article_ids") and WebSearch/WebFetch for anything outside PubMed. Do not write files.

Items:
A. Schiffman et al. 2014, DC/TMD (PMC4478082, PMID 24482784, doi 10.11607/jop.1151):
  (1) exact criteria for "disc displacement without reduction, with limited opening" vs "without limited opening": the maximum assisted opening threshold and whether vertical incisal overlap is included;
  (2) the target sensitivity/specificity that defines a valid diagnostic criterion (≥70% / ≥95%?);
  (3) what it says about imaging criteria for disc displacement (MRI) and for degenerative joint disease (CT);
  (4) any statement that electronic/instrumental devices need evidence of diagnostic accuracy before being used as criteria.
B. Ahmad & Schiffman 2016, Dent Clin North Am 60:105–124 (PMC6762033, PMID 26614951):
  (1) imaging definitions of flattening, subcortical sclerosis, subcortical cyst/pseudocyst, surface erosion, osteophyte, generalized sclerosis;
  (2) DJD/osteoarthritis grading (grade 1 vs grade 2, the 2 mm threshold, "visible in two orientations" rule, merging erosion + cyst);
  (3) MRI disc-position criteria for normal vs displaced (posterior band at 11:30–12:30, intermediate zone position) and the definition of "indeterminate";
  (4) effusion categories.
C. Larheim, Katzberg, Westesson, Tallents, Moss 2001, Int J Oral Maxillofac Surg 30:113–117 (PMID 11405445): abstract — names of the fluid grades, percentages in asymptomatic volunteers (is it 81% none/minimal and 19% moderate, with no marked?), marrow findings.
D. Larheim, Westesson, Sano 2001, Int J Oral Maxillofac Surg 30:104–112 (PMID 11405444): any fluid grade names.
E. Westesson & Brooks 1992, AJR 159:559–563 (PMID 1503025): the MR criterion used for effusion.
F. Tasaki et al. 1996, Am J Orthod Dentofacial Orthop 109:249–262 (PMID 8607470): the list of disc positions, and the criteria for posterior and sideways displacement if available.
G. Orsini et al. 1998, OOOOE 86:489–497 (PMID 9798238): what the four criteria for normal disc position are.
H. Murakami et al. 1993, Dentomaxillofac Radiol 22:205–207 (PMID 8181648): disc configuration category names (biconcave, biplanar, hemiconvex, biconvex, folded?). If the abstract lacks them, find a secondary source that attributes these categories to Murakami 1993 and quote it with URL.
I. Pullinger, Hollender, Solberg, Petersson 1985, J Prosthet Dent 53:706–713 (PMID 3858537): does the abstract, or a secondary source (give URL), state the (P−A)/(P+A)×100 formula and the ±12% concentric range?
J. Wilkes 1989 (PMID 2923691): citation metadata only.
K. Data-availability statements (verbatim) and cohort facts for: Yu et al. 2024 Front Physiol (PMC11671476); Lee et al. 2022 Sci Rep (PMC9256683), with cohort size; Shanghai QIMS 2021 (PMC7930691), with cohort size, number of sequences and reference standard; Ito et al. 2022 Sci Rep (PMC8741780); the 2026 J Clin Med MRI DJD paper (PMC13513506), with cohort size and whether it has MRI + CBCT pairs; TISC, arXiv 2606.21177 (any code/data availability). Also look for "Liu et al. 2025" in the Chinese journal Stomatology on nnU-Net segmentation of TMJ disc/condyle/fossa on MRI; give the full citation if found, else NOT FOUND.
L. Mallya et al. 2022 AAOMR/AAOP position statement (PMID 35963768): recommended TMJ MRI protocol elements (sequences, slice thickness, open/closed mouth, 3D, cine) — quote the abstract.

Output format: one compact block per item: status VERIFIED / PARTIAL / NOT FOUND; verbatim quote(s), ≤ 60 words each, with their location; then one formatted citation line (first 3 authors + et al., title, journal year;vol:pages, DOI, PMID, PMCID). Nothing else.
