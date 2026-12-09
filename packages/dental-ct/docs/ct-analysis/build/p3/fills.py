# -*- coding: utf-8 -*-
"""Phase-3 fills: sources registry, text fills, new assumptions and open questions."""
from pathlib import Path

_HERE = Path(__file__).resolve().parent

def _read(name):
    return (_HERE / "sections" / name).read_text(encoding="utf-8").strip()

# ---------------------------------------------------------------- sources
# key, topic, title, url, verified (так / частково / вторинне / ні)
_S = [
    ("ISO14971_TOC", "ризики", "ISO 14971:2019 — офіційний перегляд змісту й сфери застосування (VDE)", "https://assets.vde-verlag.de/iec-normen/preview-pdf/info_iso14971%7Bed3.0%7Den.pdf", "так"),
    ("ISO14971", "стандарти", "ISO 14971:2019 — сторінка ISO (підтверджено 2025)", "https://www.iso.org/standard/72704.html", "так"),
    ("ISO24971", "стандарти", "ISO/TR 24971:2020 — сторінка ISO («буде переглянуто»)", "https://www.iso.org/standard/74437.html", "так"),
    ("AAMI34971", "стандарти", "BS/AAMI 34971:2023 Application of ISO 14971 to machine learning in artificial intelligence. Guide", "https://knowledge.bsigroup.com/products/application-of-iso-14971-to-machine-learning-in-artificial-intelligence-guide", "так"),
    ("AAMI_CR34971", "ризики ML", "AAMI CR34971:2022 — опис п'яти сфер у журналі AAMI (1technation)", "https://1technation.com/?p=64777", "так"),
    ("HARMONISED", "стандарти", "Перелік гармонізованих стандартів до MDR (Єврокомісія; згенеровано 17.06.2026)", "https://single-market-economy.ec.europa.eu/single-market/goods/european-standards/harmonised-standards/medical-devices_en", "так"),
    ("IEC62304", "стандарти", "IEC 62304:2006+AMD1:2015 CSV — вебкрамниця IEC; текст п. 4.3 і визначення — за зразком від реселера", "https://webstore.iec.ch/en/publication/22794", "так (редакція); вторинне (текст п. 4.3)"),
    ("IEC62304_ED2", "стандарти", "Стаття про друге видання IEC 62304 (FDIS з 22.05.2026)", "https://criticalsoftware.com/en/newsroom/iec-62304-edition-2-changes", "вторинне"),
    ("IEC62366", "стандарти", "IEC 62366-1:2015+AMD1:2020 CSV — вебкрамниця IEC", "https://webstore.iec.ch/publication/67220", "так"),
    ("IEC81001", "стандарти", "IEC 81001-5-1:2021 (виправлена версія 2025-12) — вебкрамниця IEC", "https://webstore.iec.ch/publication/63293", "так"),
    ("IEC82304", "стандарти", "IEC 82304-1:2016 — вебкрамниця IEC", "https://webstore.iec.ch/publication/26120", "так"),
    ("ISO27001", "стандарти", "ISO/IEC 27001:2022 і Amd 1:2024 — вебкрамниця IEC", "https://webstore.iec.ch/publication/79694", "так"),
    ("ISO42001", "стандарти", "ISO/IEC 42001:2023 — вебкрамниця IEC", "https://webstore.iec.ch/publication/90574", "так"),
    ("ISO23894", "стандарти", "ISO/IEC 23894:2023 — сторінка ISO", "https://www.iso.org/standard/77304.html", "так"),
    ("MDR_ANNEX_I", "MDR", "MDR, додаток I (п. 1–4, 8, 14.2, 17, 23.4) — текст як ухвалено (legislation.gov.uk); звірити з EUR-Lex", "https://www.legislation.gov.uk/eur/2017/745/annex/I/adopted", "вторинне"),
    ("MDR_ANNEX_II_III", "MDR", "MDR, додатки II і III — рубрики технічної документації (legislation.gov.uk, як ухвалено)", "https://www.legislation.gov.uk/eur/2017/745/annex/II/adopted", "вторинне"),
    ("MDR_ANNEX_VI", "MDR", "MDR, додаток VI, частина C, п. 6.5 — UDI для ПЗ (legislation.gov.uk, як ухвалено)", "https://www.legislation.gov.uk/eur/2017/745/annex/VI/part/C/adopted/data.pdf", "вторинне"),
    ("MDR_ANNEX_VIII", "MDR", "MDR, додаток VIII: глава II, пп. 3.3, 3.5, 3.7 (пряме діагностування); правило 11 (legislation.gov.uk, як ухвалено)", "https://www.legislation.gov.uk/eur/2017/745/annex/VIII/adopted/data.pdf", "вторинне"),
    ("MDR_ANNEX_XIV", "MDR", "MDR, додаток XIV, частина A — план клінічної оцінки (legislation.gov.uk, як ухвалено)", "https://www.legislation.gov.uk/eur/2017/745/annex/XIV/adopted", "вторинне"),
    ("MDR_ART52", "MDR", "MDR, ст. 52 — процедури оцінки відповідності (legislation.gov.uk, як ухвалено)", "https://www.legislation.gov.uk/eur/2017/745/article/52/adopted", "вторинне"),
    ("MDR_PMS", "MDR", "MDR, ст. 83–87 — PMS, PSUR, вигіланс (legislation.gov.uk, як ухвалено)", "https://www.legislation.gov.uk/eur/2017/745/article/87/adopted", "вторинне"),
    ("MDR_ART15", "MDR", "MDR, ст. 5(5), 10(9), 10(16), 15 — EUR-Lex; ст. 10(16) звірено за legislation.gov.uk", "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32017R0745", "так"),
    ("MDCG_2019_11", "MDCG", "MDCG 2019-11 rev.1 (червень 2025) — кваліфікація й класифікація ПЗ", "https://health.ec.europa.eu/document/download/b45335c5-1679-4c71-a91c-fc7a4d37f12b_en?filename=mdcg_2019_11_en.pdf", "так"),
    ("MDCG_2021_24", "MDCG", "MDCG 2021-24 rev.1 (квітень 2026) — класифікація виробів", "https://health.ec.europa.eu/document/download/cbb19821-a517-4e13-bf87-fdc6ddd1782e_en?filename=mdcg_2021-24_en.pdf", "так"),
    ("MDCG_2020_1", "MDCG", "Перелік настанов MDCG (MDCG 2020-1 — березень 2020)", "https://health.ec.europa.eu/medical-devices-sector/new-regulations/guidance-mdcg-endorsed-documents-and-other-guidance_en", "так"),
    ("MDCG_2025_6", "MDCG", "MDCG 2025-6 / AIB 2025-1 (червень 2025) — MDR і AI Act", "https://health.ec.europa.eu/document/download/b78a17d7-e3cd-4943-851d-e02a2f22bbb4_en?filename=mdcg_2025-6_en.pdf", "так"),
    ("MDCG_2019_16", "MDCG", "MDCG 2019-16 rev.1 (липень 2020) — кібербезпека", "https://health.ec.europa.eu/document/download/b23b362f-8a56-434c-922a-5b3ca4d0a7a1_en?filename=md_cybersecurity_en.pdf", "так"),
    ("MDCG_2023_1", "MDCG", "MDCG 2023-1 (січень 2023) — виняток для закладів охорони здоров'я", "https://health.ec.europa.eu/document/download/05b15d55-1bcf-4e17-99c4-15c706325847_en?filename=mdcg_2023-1_en.pdf", "так"),
    ("MDCG_2018_5", "MDCG", "MDCG 2018-5 (жовтень 2018) — UDI для ПЗ", "https://health.ec.europa.eu/document/download/4b5b2942-aaab-4b78-a188-df111a8d903e_en?filename=md_mdcg_2018_5_software_en.pdf", "так"),
    ("MDCG_2023_3", "MDCG", "MDCG 2023-3 rev.2 (січень 2025) — вигіланс: опосередкована шкода від рішення на хибній інформації", "https://health.ec.europa.eu/document/download/af1433fd-ed64-4c53-abc7-612a7f16f976_en?filename=mdcg_2023-3_en.pdf", "так"),
    ("MDCG_PMS", "MDCG", "Перелік настанов MDCG: MDCG 2025-10 (PMS, грудень 2025), MDCG 2022-21 (PSUR, грудень 2022) — детально не читано", "https://health.ec.europa.eu/medical-devices-sector/new-regulations/guidance-mdcg-endorsed-documents-and-other-guidance_en", "частково"),
    ("AIACT_ART6", "AI Act", "AI Act, ст. 6 — консолідований текст (AI Act Service Desk, станом на 27.07.2026)", "https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-6", "так"),
    ("AIACT_ANNEX1", "AI Act", "AI Act, додаток I — консолідований текст", "https://ai-act-service-desk.ec.europa.eu/en/ai-act/annex-1", "так"),
    ("AIACT_ART4", "AI Act", "AI Act, ст. 4 у редакції Регламенту 2026/1744", "https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-4", "так"),
    ("AIACT_ART43", "AI Act", "AI Act, ст. 43(3) у редакції Регламенту 2026/1744 і ст. 43(4) — консолідований текст", "https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-43", "так"),
    ("AIACT_ART3", "AI Act", "AI Act, ст. 3, пп. (23) «суттєва модифікація» і (49) «серйозний інцидент» — консолідований текст станом на 27.07.2026", "https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-3", "так"),
    ("AIACT_ANNEX4", "AI Act", "AI Act, додаток IV, п. 2(f) — заздалегідь визначені зміни в технічній документації", "https://ai-act-service-desk.ec.europa.eu/en/ai-act/annex-4", "так"),
    ("AIACT_ART73", "AI Act", "AI Act, ст. 73 — звітність про серйозні інциденти; п. 10 — для медичних виробів", "https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-73", "так"),
    ("OMNIBUS", "AI Act", "Регламент (ЄС) 2026/1744 від 08.07.2026 (Digital Omnibus on AI); ст. 113 — консолідований текст", "https://eur-lex.europa.eu/eli/reg/2026/1744/oj", "так (дати — з преамбули й консолідованого тексту)"),
    ("EP_2025_0404", "AI Act", "Процедура 2025/0404(COD), COM(2025) 1023 — Legislative Observatory ЄП", "https://oeil.europarl.europa.eu/oeil/en/procedure-file?reference=2025%2F0404%28COD%29", "так"),
    ("GLEISS", "AI Act", "Gleiss Lutz: спрощення MDR/IVDR і AI Act (оновлено 07.05.2026)", "https://www.gleisslutz.com/en/know-how/radical-simplification-mdr-and-ivdr-and-broad-inapplicability-ai-act-medical-devices-and-ivds", "вторинне"),
    ("EIFU", "MDR", "Імплементаційний регламент (ЄС) 2021/2226 (зі змінами 2025/1234) — електронні інструкції", "https://eur-lex.europa.eu/eli/reg_impl/2021/2226/2025-07-16/eng/pdf", "так"),
    ("IMDRF_N12", "IMDRF", "IMDRF/SaMD WG/N12FINAL:2014 — категорії ризику SaMD", "https://www.imdrf.org/sites/default/files/docs/imdrf/final/technical/imdrf-tech-140918-samd-framework-risk-categorization-141013.docx", "так"),
    ("IMDRF_N41", "IMDRF", "IMDRF/SaMD WG/N41FINAL:2017 — клінічна оцінка SaMD", "https://www.imdrf.org/sites/default/files/docs/imdrf/final/technical/imdrf-tech-170921-samd-n41-clinical-evaluation_1.pdf", "так"),
    ("IMDRF_N88", "IMDRF", "IMDRF/AIML WG/N88 FINAL:2025 — принципи GMLP; сторінка FDA про GMLP (жовтень 2021)", "https://www.fda.gov/medical-devices/software-medical-device-samd/good-machine-learning-practice-medical-device-development-guiding-principles", "так"),
    ("IMDRF_N73", "IMDRF", "IMDRF/CYBER WG/N73FINAL:2023 — SBOM", "https://www.imdrf.org/sites/default/files/2023-04/Principles%20and%20Practices%20for%20Software%20Bill%20of%20Materials%20for%20Medical%20Device%20Cybersecurity%20%28N73%29.docx", "так"),
    ("CVE_2019_11687", "кібербезпека", "CVE-2019-11687: преамбула DICOM Part 10 може містити заголовок виконуваного файла (PE, ELF) — запис NVD у дзеркалі GCVE", "https://db.gcve.eu/vuln/fkie_cve-2019-11687", "так (дзеркало запису NVD)"),
    ("DICOM_SR", "інтерфейси", "DICOM PS3.3 2026a, C.17.2: Verification Flag (0040,A493), Verifying Observer Sequence (0040,A073)", "https://dicom.nema.org/medical/Dicom/current/output/chtml/part03/sect_C.17.2.html", "так"),
    ("PLD", "відповідальність", "Директива (ЄС) 2024/2853 про відповідальність за дефектну продукцію: ст. 4(1), 21 — текст за дзеркалом EUR-Lex (lawplayer.com), без виправлення 2026 року; ELI: eur-lex.europa.eu/eli/dir/2024/2853/oj", "https://lawplayer.com/eu/act/32024L2853", "вторинне (дзеркало; EUR-Lex інструмент не відкрив)"),
    ("PLD_CORR", "відповідальність", "Виправлення до Директиви (ЄС) 2024/2853, OJ L 2026/90364 від 07.05.2026: у ст. 2(1) «після 8 грудня 2026» замість «після 9 грудня 2026» (іспанське видання OJ); ELI: data.europa.eu/eli/dir/2024/2853/corrigendum/2026-05-07/oj", "https://www.boe.es/doue/2026/90364/L00001-00001.pdf", "так (іспанське видання OJ)"),
    ("GDPR", "дані", "GDPR, ст. 3, 9, 27, 33, 35, 46, 89 — текст як ухвалено (legislation.gov.uk); звірити з EUR-Lex", "https://www.legislation.gov.uk/eur/2016/679/article/33/adopted", "вторинне"),
    ("ADEQUACY", "дані", "Єврокомісія: рішення про належний захист даних (України в переліку немає)", "https://commission.europa.eu/law/law-topic/data-protection/international-dimension-data-protection/adequacy-decisions_en", "так"),
    ("FDA_CDS", "США", "FDA: Clinical Decision Support Software, остаточна настанова від 29.01.2026", "https://www.fda.gov/media/109618/download", "так"),
    ("FDA_QIH", "США", "FDA: код продукту QIH (21 CFR 892.2050)", "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfPCD/classification.cfm?ID=QIH", "так"),
    ("FDA_PCCP", "США", "FDA: Marketing Submission Recommendations for a PCCP for AI-Enabled Device Software Functions", "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/marketing-submission-recommendations-predetermined-change-control-plan-artificial-intelligence", "так"),
    ("FDA_K233925", "подібні вироби", "Relu Creator, K233925", "https://www.accessdata.fda.gov/cdrh_docs/pdf23/K233925.pdf", "так"),
    ("FDA_K251514", "подібні вироби", "Overjet CBCT Assist, K251514", "https://www.accessdata.fda.gov/cdrh_docs/pdf25/K251514.pdf", "так"),
    ("FDA_K243989", "подібні вироби", "Pearl Second Opinion 3D, K243989", "https://www.accessdata.fda.gov/cdrh_docs/pdf24/K243989.pdf", "так"),
    ("FDA_K252538", "подібні вироби", "CephX3D, K252538", "https://www.accessdata.fda.gov/cdrh_docs/pdf25/K252538.pdf", "так"),
    ("FDA_K252934", "подібні вироби", "Diagnocat, K252934", "https://www.accessdata.fda.gov/cdrh_docs/pdf25/K252934.pdf", "так"),
    ("FDA_K223427", "подібні вироби", "Mimics Enlight CMF, K223427", "https://www.accessdata.fda.gov/cdrh_docs/pdf22/K223427.pdf", "так"),
    ("FDA_K151837", "подібні вироби", "CS 3D Imaging, K151837", "https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfpmn/pmn.cfm?ID=K151837", "так"),
    ("FDA_K193301", "подібні вироби", "coDiagnostiX, K193301 (21 CFR 872.4120)", "https://www.accessdata.fda.gov/cdrh_docs/pdf19/K193301.pdf", "так (за нотатками дослідження 01.11.2026)"),
    ("FDA_K232148", "подібні вироби", "X-Guide Surgical Navigation System, K232148 (21 CFR 872.4120)", "https://www.accessdata.fda.gov/cdrh_docs/pdf23/K232148.pdf", "так (за нотатками дослідження 01.11.2026)"),
    ("FDA_K241412", "подібні вироби", "Invisalign System (ClinCheck), K241412", "https://www.accessdata.fda.gov/cdrh_docs/pdf24/K241412.pdf", "так"),
    ("EUDAMED", "подібні вироби", "EUDAMED — публічний API пошуку виробів (клас; MDR чи MDD не показано)", "https://ec.europa.eu/tools/eudamed/api/devices/udiDiData", "частково"),
    ("PEARL_EU", "подібні вироби", "Pearl: сертифікація MDR класу IIa (повідомлення виробника, 2023)", "https://hellopearl.com/news/pearl-receives-industry-first-eu-mdr-certification-for-second-opinion-r-ai-platform-399f2", "вторинне"),
    ("PYPI", "SOUP", "PyPI JSON API — версії й ліцензії пакетів (01.11.2026)", "https://pypi.org/pypi/nnunetv2/json", "так"),
    ("RP172", "клінічні позиції", "European Commission. Radiation Protection No 172: Cone Beam CT for Dental and Maxillofacial Radiology (Evidence-Based Guidelines), 2012. DOI 10.2768/21874", "https://energy.ec.europa.eu/system/files/2014-11/172_1.pdf", "частково (с. 1–41 — офіційний PDF; §4.3–5.5 не прочитано)"),
    ("SEDENTEXCT_V2", "клінічні позиції", "SEDENTEXCT guidelines v2.0 (Final, 2011) — текст, опублікований як RP 172 (копія)", "https://www.becktor.dk/wp-content/uploads/2022/09/indikation_for_optagelse_af_cbct.pdf", "вторинне (копія; сторінки RP 172 не підтверджено)"),
    ("AAOMR2012", "клінічні позиції", "Tyndall DA et al. AAOMR position statement on selection criteria for the use of radiology in dental implantology with emphasis on CBCT. OOOO 2012;113(6):817-826", "https://doi.org/10.1016/j.oooo.2012.03.005", "частково (лише анотація)"),
    ("AAOMR2013", "клінічні позиції", "AAOMR. Clinical recommendations regarding use of CBCT in orthodontics. OOOO 2013;116(2):238-257", "https://aaomr.org/common/Uploaded%20files/Position%20Papers/2013-clinical-rec%20regarding-cbct%20orthodon%20position-statement-by-aaomr.pdf", "так"),
    ("AAE2025", "клінічні позиції", "AAE and AAOMR Joint Position Statement: Use of CBCT in Endodontics 2025 Update. J Endod 2026;52(1):4-13", "https://doi.org/10.1016/j.joen.2025.09.008", "так"),
    ("ESE2019", "клінічні позиції", "Patel S et al. ESE position statement: Use of CBCT in Endodontics. Int Endod J 2019;52(12):1675-1678", "https://doi.org/10.1111/iej.13187", "вторинне (повний текст у копії PDF видавця)"),
    ("EADMFR2014", "клінічні позиції", "Brown J et al. Basic training requirements for the use of dental CBCT by dentists: EADMFR position paper. DMFR 2014;43(1):20130291", "https://doi.org/10.1259/dmfr.20130291", "частково (лише анотація)"),
    ("EADMFR2019", "клінічні позиції", "Matzen LH, Berkhout E. CBCT imaging of the mandibular third molar: EADMFR position paper. DMFR 2019;48(5):20190039", "https://pmc.ncbi.nlm.nih.gov/articles/PMC6747425", "так"),
    ("DIMITRA", "клінічні позиції", "Oenning AC et al. CBCT in paediatric dentistry: DIMITRA project position statement. Pediatr Radiol 2018;48(3):308-316", "https://doi.org/10.1007/s00247-017-4012-9", "частково (лише анотація)"),
    ("EAO2012", "клінічні позиції", "Harris D et al. E.A.O. guidelines for the use of diagnostic imaging in implant dentistry 2011. Clin Oral Implants Res 2012;23(11):1243-1253", "https://doi.org/10.1111/j.1600-0501.2012.02441.x", "частково (лише анотація)"),
    ("AAP2017", "клінічні позиції", "Mandelaris GA et al. AAP Best Evidence Consensus Statement on Selected Oral Applications for CBCT. J Periodontol 2017;88(10):939-945", "https://doi.org/10.1902/jop.2017.170234", "частково (лише анотація)"),
    ("ADA2026", "клінічні позиції", "Benavides E et al. ADA and AAOMR patient selection for dental radiography and CBCT: clinical recommendations. JADA 2026", "https://doi.org/10.1016/j.adaj.2025.10.013", "так (без вставок і таблиць)"),
    ("UA_TR753", "Україна", "Технічний регламент щодо медичних виробів, постанова КМУ № 753 від 02.10.2013 (ред. 03.10.2026) — дзеркало офіційного тексту", "https://docs.dtkt.ua/doc/753-2013-%D0%BF", "вторинне (дослівне дзеркало; звірити з zakon.rada.gov.ua)"),
    ("UA_MOZ142", "Україна", "Методичні рекомендації «Класифікація медичних виробів», наказ МОЗ № 142 від 22.01.2020", "https://moz.gov.ua/uploads/3/16105-dn_20200122_142_dod_1.pdf", "так (необов'язкові)"),
    ("UA_REGISTER", "Україна", "Порядок ведення Реєстру осіб, відповідальних за введення медичних виробів в обіг (наказ МОЗ № 122 від 10.02.2017 у ред. № 2311 від 21.12.2022)", "https://docs.dtkt.ua/doc/z0317-17", "вторинне"),
    ("UA_1209", "Україна", "Постанова КМУ № 1209 від 23.09.2026 (Держлікслужба → Укрфармагентство)", "https://docs.dtkt.ua/doc/1209-2026-%D0%BF", "вторинне"),
    ("UA_MOZ_NEWS", "Україна", "МОЗ: Уряд затвердив нові вимоги до медичних виробів (12.06.2026)", "https://moz.gov.ua/uk/uryad-zatverdiv-novi-vimogi-do-medichnih-virobiv-ta-virobiv-dlya-diagnostiki-in-vitro", "так"),
    ("UA_LIGA_CAL", "Україна", "ЛІГА:ЗАКОН, календар юриста, грудень 2026 (набрання чинності № 758 і № 759)", "https://jurliga.ligazakon.net/calendar/2026/12", "вторинне"),
    ("UA_759", "Україна", "Постанова КМУ № 759 від 10.06.2026 «Про затвердження Технічного регламенту щодо медичних виробів» — дзеркало офіційного тексту", "https://docs.dtkt.ua/doc/759-2026-%D0%BF", "вторинне (дослівне дзеркало)"),
    ("UA_CRATIA", "Україна", "Cratia: огляд нових ТР на основі MDR і IVDR (14.08.2026)", "https://cratia.ua/ua/ukraine-has-approved-new-technical-regulations-on-medical-devices-and-in-vitro-diagnostic-medical-devices-based-on-the-mdr-and-ivdr/", "вторинне"),
    ("UA_DRAFT", "Україна", "МОЗ: проєкт ТР щодо медичних виробів (правки 24.09.2025)", "https://moz.gov.ua/storage/uploads/08b9f6d2-5262-491c-b934-1e0d9e80c3d6/%D0%A2%D0%A0-%D0%BF%D1%80%D0%B0%D0%B2%D0%BA%D0%B8-24.09.2025.pdf", "так (проєкт, не ухвалений текст)"),
    ("UA_DSTU", "Україна", "Перелік національних стандартів до ТР № 753 (наказ МОЗ № 1245 від 11.10.2017 у ред. № 117 від 20.01.2020)", "https://moz.gov.ua/uploads/3/16088-dn_20200120_117_dod_3.pdf", "так"),
    ("UA_2297", "Україна", "Закон України «Про захист персональних даних» № 2297-VI (ред. 14.06.2025) — дзеркало", "https://docs.dtkt.ua/doc/2297-17", "вторинне"),
    ("UA_8153", "Україна", "Європейська правда, 23.10.2026: законопроєкт № 8153 не ухвалено", "https://www.eurointegration.com.ua/articles/2026/10/23/7248359/", "вторинне"),
    ("UA_OSNOVY", "Україна", "Основи законодавства України про охорону здоров'я (ст. 39-1, 40)", "https://docs.dtkt.ua/doc/2801-12", "вторинне"),
    ("UA_AI", "Україна", "CMS: огляд регулювання ШІ в Україні (17.02.2026)", "https://cms.law/en/int/expert-guides/ai-regulation-scanner/ukraine", "вторинне"),
    ("UA_043", "Україна", "Інструкція до ф. 043/о, наказ МОЗ № 110 від 14.02.2012, п. 20; наказ МОЗ № 340 від 28.11.1997 (архів) — дзеркало", "https://docs.dtkt.ua/doc/z0678-12", "вторинне"),
    ("UA_BREACH", "Україна", "Типовий порядок обробки персональних даних, наказ Уповноваженого № 1/02-14 від 08.01.2014 — дзеркало", "https://docs.dtkt.ua/doc/v1_02715-14", "вторинне"),
]
SOURCES = [dict(key=k, topic=t, title=ti, url=u, verified=v) for k, t, ti, u, v in _S]

# ---------------------------------------------------------------- new assumptions and open questions
NEW_A = ["A47", "A48", "A49", "A50", "A51"]
NEW_OQ = ["OQ25", "OQ26", "OQ27", "OQ28", "OQ29", "OQ30", "OQ31", "OQ32", "OQ33", "OQ34", "OQ35", "OQ36", "OQ37", "OQ38", "OQ39"]

# ---------------------------------------------------------------- text fills
FILLS = {}

FILLS["MDR_AFAP"] = ("п. 2 додатка I MDR визначає: вимога зменшувати ризики, наскільки можливо, означає зменшення ризиків, наскільки можливо, "
                     "без погіршення співвідношення користі й ризику. Пункт 4 вимагає, щоб прийнятними були і залишковий ризик кожної небезпеки, "
                     "і загальний залишковий ризик, а про залишкові ризики інформували користувачів ({{SRC:MDR_ANNEX_I}}).")

FILLS["MDR_ORDER"] = ("Порядок пріоритетів задає п. 4 додатка I MDR ({{SRC:MDR_ANNEX_I}}):\n"
                      "1. усунути чи зменшити ризик, наскільки можливо, безпечним дизайном і виготовленням;\n"
                      "2. де доречно, — адекватні захисні заходи, зокрема сигнали тривоги;\n"
                      "3. інформація для безпеки (попередження, застереження, протипоказання) і, де доречно, навчання користувачів.\n\n"
                      "У ISO 14971 цьому відповідає п. 7.1 «Аналіз варіантів контролю ризику».")

FILLS["IEC62304_43"] = (
    "IEC 62304:2006 + AMD1:2015, п. 4.3 ({{SRC:IEC62304}}; текст — за зразком стандарту від реселера, вторинне джерело), "
    "призначає клас за ризиком шкоди від небезпечної ситуації, до якої може призвести ПЗ, у найгіршому сценарії. "
    "Враховуються заходи контролю ризику, зовнішні щодо ПЗ:\n"
    "- **A:** ПЗ не може сприяти небезпечній ситуації, або ризик прийнятний після зовнішніх заходів;\n"
    "- **B:** ризик неприйнятний після зовнішніх заходів, а можлива шкода — несерйозна травма;\n"
    "- **C:** ризик неприйнятний після зовнішніх заходів, а можлива шкода — смерть або серйозна травма.\n\n"
    "**«Серйозна травма»** — травма чи захворювання, що загрожує життю, спричиняє стійке порушення функції чи стійке ушкодження структури тіла "
    "або потребує медичного чи хірургічного втручання, щоб такому порушенню запобігти. Це визначення 3.23 у виданні 2006 року; "
    "поправка 2015 року прибрала з нього слова «прямо чи опосередковано».\n\n"
    "**Друге видання** IEC 62304 ще не опубліковано. За вторинним джерелом, воно може замінити класи A/B/C двома рівнями ({{SRC:IEC62304_ED2}}). "
    "Після публікації розділ 4 перегляне класифікацію."
)

FILLS["AIACT_43_4"] = ("Суттєва модифікація — зміна після введення в обіг, «not foreseen or planned in the initial conformity assessment», "
                       "яка впливає на відповідність вимогам розділу 2 глави III чи змінює призначення (ст. 3(23), {{SRC:AIACT_ART3}}). "
                       "Після неї потрібна нова оцінка відповідності (ст. 43(4), {{SRC:AIACT_ART43}}). Виняток ст. 43(4) для заздалегідь "
                       "визначених змін стосується систем, що продовжують навчатися після введення в обіг. У v1 модель не навчається (A51), "
                       "тож опора плану змін моделей — саме ст. 3(23): зміни, передбачені й описані в технічній документації під час першої "
                       "оцінки (додаток IV, п. 2(f), {{SRC:AIACT_ANNEX4}}), суттєвою модифікацією не є")

FILLS["UDI_TEXT"] = (
    "За додатком VI, частина C, п. 6.5 MDR ({{SRC:MDR_ANNEX_VI}}, текст як ухвалено) і MDCG 2018-5 ({{SRC:MDCG_2018_5}}):\n"
    "- UDI присвоюється на рівні системи ПЗ. Версія ПЗ — механізм контролю виробництва й показується в UDI-PI.\n"
    "- **Новий UDI-DI** потрібен, коли зміна впливає на первісну ефективність, безпеку чи призначення ПЗ або на інтерпретацію даних. "
    "Сюди входять нові чи змінені алгоритми, структури бази даних, платформа, архітектура, новий інтерфейс чи канал взаємодії. "
    "Отже, **кожна нова версія моделі — новий UDI-DI**, і це узгоджується з планом змін (розділ 7.4).\n"
    "- **Дрібні зміни** (виправлення помилок, безпекові латки, ефективність, зручність без впливу на безпеку) — новий UDI-PI.\n"
    "- **Де показувати UDI:** на легко доступному екрані простим текстом («Про програму» чи стартовий екран). "
    "Для ПЗ без інтерфейсу — через API. У `dental-ct` — екран «Про програму», кожен звіт і `provenance` у JSON (R-GEN-06, R-REP-05).\n"
    "- **Україна:** систему UDI за новим ТР планують створити до грудня 2027 ({{SRC:UA_759}})."
)

FILLS["PMS_TEXT"] = (
    "- **Система й план постринкового спостереження** — ст. 83–84 і додаток III MDR ({{SRC:MDR_PMS}}, текст як ухвалено). Документ — DOC-21. Джерела:\n"
    "  - сигнали R-OPS-07;\n"
    "  - скарги;\n"
    "  - література;\n"
    "  - повідомлення з безпеки щодо подібних виробів (розділ 5.4).\n\n"
    "  Постринкове клінічне спостереження (PMCF, додаток XIV, частина B) — періодична вибіркова перевірка згоди лікарів із результатами на знімках клініки. Протокол — фаза 4.\n"
    "- **Звіти.** PSUR потрібен для класів IIa, IIb і III. Для IIa — за потреби, щонайменше раз на два роки; для IIb — щонайменше щороку (ст. 86). "
    "Звіт PMS за ст. 85 — лише для класу I. За новим ТР України теж передбачено PSUR і план PMS ({{SRC:UA_CRATIA}}).\n"
    "- **Вигіланс у ЄС (ст. 87).** Про серйозний інцидент виробник повідомляє негайно, щойно встановив причинний зв'язок або його обґрунтовану можливість, але не пізніше:\n"
    "  - 15 днів — загалом;\n"
    "  - 10 днів — у разі смерті чи неочікуваного серйозного погіршення здоров'я;\n"
    "  - 2 днів — у разі серйозної загрози здоров'ю населення.\n\n"
    "  Дозволено спершу неповний звіт. Для ПЗ шкода зазвичай опосередкована — від рішення, ухваленого на хибній інформації. MDCG 2023-3 rev.2 відносить її до інцидентів ({{SRC:MDCG_2023_3}}).\n"
    "- **Україна.** Строків звітності про інциденти за ТР № 753 і за новим ТР не знайдено (OQ30). Національна база з системою вигілансу — до грудня 2029 ({{SRC:UA_759}}).\n"
    "- **AI Act, ст. 73** (для ЄС — разом з іншими обов'язками для систем за ст. 6(1), тобто з 02.08.2028, розділ 5.3). Для систем ШІ, які самі є медичними виробами за MDR, звітність про серйозні інциденти за AI Act "
    "обмежено інцидентами за ст. 3(49)(c) — порушенням обов'язків за правом ЄС, що захищають основоположні права. Про них повідомляють "
    "національний компетентний орган, визначений державою, де стався інцидент ({{SRC:AIACT_ART73}}, {{SRC:AIACT_ART3}}). "
    "Шкода здоров'ю й надалі йде через вигіланс MDR. Обидва канали — в одній процедурі (DOC-23).\n"
    "- **Коригувальні дії:** відкликання версії (R-OPS-08) і повідомлення клінікам. Процедура — DOC-23."
)

FILLS["IFU_REQ"] = ("зміст — за п. 23.4 додатка I MDR ({{SRC:MDR_ANNEX_I}}). Серед іншого там вимагаються "
                    "характеристики ефективності, залишкові ризики, мінімальні вимоги до обладнання, мереж і ІТ-безпеки (п. 23.4(ab)). "
                    "Для вимірювальної функції — заявлена точність (п. 23.4(h)): її беремо лише з результатів фази 6. Розділи")

FILLS["EIFU"] = ("Імплементаційний регламент (ЄС) 2021/2226 зі змінами 2025/1234 дозволяє для ПЗ надавати інструкцію в електронній формі "
                 "через саме ПЗ замість паперової (ст. 3(3)) ({{SRC:EIFU}}). Вимоги до мови й форми інструкції за ТР України — з консультантом (OQ27)")

FILLS["AAMI_34971_TITLE"] = "BS/AAMI 34971:2023 «Application of ISO 14971 to machine learning in artificial intelligence. Guide» ({{SRC:AAMI34971}})"

FILLS["ML_SECTION"] = _read("_ml_section.md")

FILLS["UA_SECTION"] = _read("_ua_section.md")
FILLS["UA_STEP2"] = ("відповідність ТР № 753 (імовірно клас I з функцією вимірювання; запасний варіант — IIa, OQ27): технічна документація, декларація, "
                     "орган з оцінки відповідності для метрології (для IIa — у повному обсязі), повідомлення Укрфармагентства. До того система працює лише в режимі `research`: на її виходах не ухвалюють клінічних рішень, звіти не підписуються")
FILLS["UA_STEP2_WHEN"] = "до клінічного випуску v1 (після фази 6)"
FILLS["UA_STANDARDS_NOTE"] = _read("_ua_standards.md")

FILLS["POSITIONS"] = _read("_positions.md")
