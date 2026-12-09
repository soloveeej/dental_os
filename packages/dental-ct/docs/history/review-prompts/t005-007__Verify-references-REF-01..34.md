subagent_type: general-purpose
description: Verify references REF-01..34
run_in_background:

Ти — бібліограф-верифікатор для медичного програмного проєкту (аналіз КПКТ у стоматології). Для кожного пункту списку нижче знайди першоджерело і перевір його бібліографічні дані інструментами.

Правила:
- DOI і PMID бери ЛИШЕ з результатів інструментів. Для PubMed спершу завантаж інструменти: ToolSearch із запитом `select:mcp__PubMed__lookup_article_by_citation,mcp__PubMed__search_articles,mcp__PubMed__get_article_metadata,mcp__PubMed__convert_article_ids`. Для книг, стандартів і документів поза PubMed — WebSearch (mode "standard") і за потреби WebFetch.
- Нічого не вигадуй. Якщо не знайшов — `"verified": false` і коротко, що саме не вдалося.
- Для книг і стандартів DOI/PMID може не бути — тоді `"verified": true`, якщо існування, рік і видавця підтверджено надійним джерелом.
- Якщо поширена атрибуція (автор, рік, журнал) розходиться зі знайденим — напиши це в `notes`.
- Працюй ощадно: до ~70 викликів інструментів. Нічого не пиши в проєкт чи пам'ять. Файли пиши лише в `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/`.

Результат — JSON-масив у файлі `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/refs_A.json`. Спершу запиши `refs_A.json.tmp`, потім перейменуй через `mv`. Кожен елемент:
{"id": "REF-01", "short": "коротка назва", "citation": "Автори (рік). Назва. Журнал або видавець, том(номер):сторінки", "year": "рік", "doi": "… або порожньо", "pmid": "… або порожньо", "verified": true/false, "supports": "що саме беремо з джерела — одне речення українською", "notes": "розбіжності, застереження, наприклад «визначено для панорамних знімків» — українською"}
У фінальній відповіді коротко підсумуй: скільки знайдено, що не підтверджено.

Список:
REF-01 European Commission, Radiation Protection No 172: Cone beam CT for dental and maxillofacial radiology — evidence-based guidelines (SEDENTEXCT), 2012.
REF-02 AAOMR position statement on selection criteria for imaging in dental implants (Tyndall et al., 2012, Oral Surg Oral Med Oral Pathol Oral Radiol).
REF-03 Joint AAO–AAOMR position statement on clinical recommendations regarding CBCT in orthodontics (2013).
REF-04 AAE and AAOMR joint position statement: use of CBCT in endodontics, 2015 update.
REF-05 EADMFR — релевантна позиція чи настанова щодо КПКТ (знайди, що існує; якщо нічого — так і напиши).
REF-06 ISO 3950 (Dentistry — Designation system for teeth and areas of the oral cavity) — актуальна редакція.
REF-07 DICOM PS3.15 Annex E — Attribute Confidentiality Profiles (Basic Profile, Retain Patient Characteristics Option, Retain Longitudinal Temporal Information with Modified Dates Option, Clean Pixel Data Option).
REF-08 Isensee F. et al., «Scaling nnU-Net for CBCT segmentation», arXiv 2411.17213 (2024).
REF-09 Підсумкова стаття челенджу ToothFairy2 (Medical Image Analysis; запис repositum.tuwien.at/handle/20.500.12708/229264).
REF-10 Стаття Clin Oral Investig 2022, PMC9474376 — точність КПКТ для дегісценцій і фенестрацій.
REF-11 Baldini B. et al., J Dent 2025 — AI-злиття КПКТ і внутрішньоротового скану (re.public.polimi.it/handle/11311/1286992).
REF-12 DentalSegmentator — Dot G. et al. (стаття; ваги на Zenodo 10829675).
REF-13 Winter GB (1926) Principles of exodontia as applied to the impacted mandibular third molar — книга.
REF-14 Pell GJ, Gregory GT (1933) Impacted mandibular third molars: classification and modified technique for removal. Dental Digest.
REF-15 Rood JP, Shehab BA (1990) The radiological prediction of inferior alveolar nerve injury during third molar surgery. Br J Oral Maxillofac Surg.
REF-16 AO CMF classification of mandible fractures (Cornelius CP et al., 2014, Craniomaxillofac Trauma Reconstr).
REF-17 Loukota RA et al. (2005) Subclassification of fractures of the condylar process of the mandible. Br J Oral Maxillofac Surg.
REF-18 Spiessl B, Schroll K (1972) — класифікація переломів виросткового відростка (книга).
REF-19 Zingg M et al. (1992) Classification and treatment of zygomatic fractures. J Oral Maxillofac Surg.
REF-20 Le Fort R (1901) Étude expérimentale sur les fractures de la mâchoire supérieure. Rev Chir.
REF-21 Kan JY et al. (2011) Classification of sagittal root position in relation to the anterior maxillary osseous housing for immediate implant placement. Int J Periodontics Restorative Dent.
REF-22 Vertucci FJ (1984) Root canal anatomy of the human permanent teeth. Oral Surg Oral Med Oral Pathol.
REF-23 Schneider SW (1971) A comparison of canal preparations in straight and curved root canals. Oral Surg Oral Med Oral Pathol.
REF-24 Estrela C et al. (2008) A new periapical index based on cone beam computed tomography. J Endod.
REF-25 Heithersay GS (1999) — класифікація інвазивної цервікальної резорбції (Quintessence Int).
REF-26 Patel S et al. (2018) External cervical resorption: a three-dimensional classification. Int Endod J.
REF-27 Andreasen — класифікація травм зубів (підручник Andreasen JO et al. або настанови IADT) — знайди першоджерело.
REF-28 Lekholm U, Zarb GA (1985) Patient selection and preparation. In: Brånemark P-I et al. Tissue-integrated prostheses — книга.
REF-29 Misch CE — класифікація щільності кістки D1–D4 (кінець 1980-х; стаття або книга).
REF-30 Misch CE, Judy KWM (1987) — класифікація SA1–SA4 для субантральної аугментації.
REF-31 Cawood JI, Howell RA (1988) A classification of the edentulous jaws. Int J Oral Maxillofac Surg.
REF-32 Seibert JS (1983) Reconstruction of deformed, partially edentulous ridges, using full thickness onlay grafts. Compend Contin Educ Dent.
REF-33 Schwarz F et al. (2007) Characteristics of peri-implantitis defect configurations... Clin Oral Implants Res.
REF-34 Goldman HM, Cohen DW (1958) The infrabony pocket: classification and treatment. J Periodontol.
