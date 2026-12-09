subagent_type: general-purpose
description: Verify references REF-35..69
run_in_background:

Ти — бібліограф-верифікатор для медичного програмного проєкту (аналіз КПКТ у стоматології). Для кожного пункту списку нижче знайди першоджерело і перевір його бібліографічні дані інструментами.

Правила:
- DOI і PMID бери ЛИШЕ з результатів інструментів. Для PubMed спершу завантаж інструменти: ToolSearch із запитом `select:mcp__PubMed__lookup_article_by_citation,mcp__PubMed__search_articles,mcp__PubMed__get_article_metadata,mcp__PubMed__convert_article_ids`. Для книг і документів поза PubMed — WebSearch (mode "standard") і за потреби WebFetch.
- Нічого не вигадуй. Якщо не знайшов — `"verified": false` і коротко, що саме не вдалося.
- Для книг DOI/PMID може не бути — тоді `"verified": true`, якщо існування, рік і видавця підтверджено надійним джерелом.
- Якщо поширена атрибуція (автор, рік, журнал) розходиться зі знайденим — напиши це в `notes`.
- Працюй ощадно: до ~70 викликів інструментів. Нічого не пиши в проєкт чи пам'ять. Файли пиши лише в `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/`.

Результат — JSON-масив у файлі `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/refs_B.json`. Спершу запиши `refs_B.json.tmp`, потім перейменуй через `mv`. Кожен елемент:
{"id": "REF-35", "short": "коротка назва", "citation": "Автори (рік). Назва. Журнал або видавець, том(номер):сторінки", "year": "рік", "doi": "… або порожньо", "pmid": "… або порожньо", "verified": true/false, "supports": "що саме беремо з джерела — одне речення українською", "notes": "розбіжності, застереження, наприклад «визначено для 2D-ТРГ» — українською"}
У фінальній відповіді коротко підсумуй: скільки знайдено, що не підтверджено.

Список:
REF-35 Glickman I (1953) — класифікація фуркаційних уражень (Clinical Periodontology, підручник).
REF-36 Hamp SE, Nyman S, Lindhe J (1975) Periodontal treatment of multirooted teeth. Results after 5 years. J Clin Periodontol.
REF-37 Tonetti MS, Greenwell H, Kornman KS (2018) Staging and grading of periodontitis: framework and proposal of a new classification and case definition. J Periodontol (та паралельна публікація в J Clin Periodontol).
REF-38 Tarnow DP, Magner AW, Fletcher P (1992) The effect of the distance from the contact point to the crest of bone on the presence or absence of the interproximal dental papilla. J Periodontol.
REF-39 Malmgren O et al. (1982) Root resorption after orthodontic treatment of traumatized teeth. Am J Orthod.
REF-40 Levander E, Malmgren O (1988) Evaluation of the risk of root resorption during orthodontic treatment: a study of upper incisors. Eur J Orthod.
REF-41 Angelieri F et al. (2013) Midpalatal suture maturation: classification method for individual assessment before rapid maxillary expansion. Am J Orthod Dentofacial Orthop.
REF-42 Baccetti T, Franchi L, McNamara JA Jr (2005) The cervical vertebral maturation (CVM) method for the assessment of optimal treatment timing in dentofacial orthopedics. Semin Orthod.
REF-43 KPG index — Kau CH, Pan P, Gallerano RL et al. (2009) A novel 3D classification system for canine impactions — the KPG index.
REF-44 Ericson S, Kurol J — сектор-аналіз положення ретенованого ікла (1986–1988; уточни, яка саме праця вводить сектори).
REF-45 Poggio PM et al. (2006) "Safe zones": a guide for miniscrew positioning in the maxillary and mandibular arch. Angle Orthod.
REF-46 WALA ridge — Andrews LF, Andrews WA (2000) The six elements of orofacial harmony (або перша рецензована праця про WALA, наприклад Ronay et al. 2008).
REF-47 Penn CBCT analysis — Tamburrino RK et al. (2010) The transverse dimension: diagnosis and relevance to functional occlusion. RWISO J.
REF-48 Burstone CJ, Pryputniewicz RJ (1980) Holographic determination of centers of rotation produced by orthodontic forces. Am J Orthod.
REF-49 Cevidanes LH et al. (2005) Superimposition of 3D cone-beam CT models of orthognathic surgery patients. Dentomaxillofac Radiol.
REF-50 Ruellas AC et al. (2016) — регіональна воксельна суперпозиція нижньої щелепи (і/або верхньої) на КПКТ.
REF-51 Steiner CC (1953) Cephalometrics for you and me. Am J Orthod.
REF-52 Ricketts RM (1960) A foundation for cephalometric communication. Am J Orthod.
REF-53 McNamara JA Jr (1984) A method of cephalometric evaluation. Am J Orthod.
REF-54 Jarabak JR, Fizzell JA (1972) Technique and treatment with light-wire edgewise appliances — аналіз Björk–Jarabak (книга).
REF-55 Tweed CH (1954) The Frankfort-mandibular incisor angle (FMIA) in orthodontic diagnosis, treatment planning and prognosis. Angle Orthod.
REF-56 Downs WB (1948) Variations in facial relationships: their significance in treatment and prognosis. Am J Orthod.
REF-57 Jacobson A (1975) The "Wits" appraisal of jaw disharmony. Am J Orthod.
REF-58 Burstone CJ et al. (1978) Cephalometrics for orthognathic surgery. J Oral Surg; та Legan HL, Burstone CJ (1980) Soft tissue cephalometric analysis for orthognathic surgery. J Oral Surg.
REF-59 Arnett GW et al. (1999) Soft tissue cephalometric analysis: diagnosis and treatment planning of dentofacial deformity. Am J Orthod Dentofacial Orthop.
REF-60 Schiffman E et al. (2014) Diagnostic Criteria for Temporomandibular Disorders (DC/TMD) for clinical and research applications. J Oral Facial Pain Headache.
REF-61 Ahmad M et al. (2009) Research diagnostic criteria for temporomandibular disorders (RDC/TMD): development of image analysis criteria and examiner reliability for image analysis. Oral Surg Oral Med Oral Pathol Oral Radiol Endod.
REF-62 Ikeda K, Kawamura A (2009) Assessment of optimal condylar position with limited cone-beam computed tomography. Am J Orthod Dentofacial Orthop.
REF-63 Nolla CM (1960) The development of the permanent teeth. J Dent Child.
REF-64 Demirjian A, Goldstein H, Tanner JM (1973) A new system of dental age assessment. Hum Biol.
REF-65 Willems G et al. (2001) Dental age estimation in Belgian children: Demirjian's technique revisited. J Forensic Sci.
REF-66 Cameriere R et al. (2008) — індекс I3M (відкриті верхівки третіх молярів) для віку 18 років. Int J Legal Med.
REF-67 Cameriere R et al. (2007) Age estimation by pulp/tooth ratio in canines... J Forensic Sci.
REF-68 Klemetti E, Kolmakov S, Kröger H (1994) Pantomography in assessment of the osteoporosis risk group. Scand J Dent Res.
REF-69 Behrents RG et al. (2019) Obstructive sleep apnea and orthodontics: an American Association of Orthodontists White Paper. Am J Orthod Dentofacial Orthop.
