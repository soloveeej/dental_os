<!-- Verbatim copy of the clinician's decisions on open questions 1-8, received 2026-10-31 (Ukrainian). Requirement baseline; not edited. Note: the parameter table under item 5 arrived with the cell of apex_tolerance_mm cut after "Δ < −tol → less_than_apex;" (a "|" in "|Δ|" broke the table), so its rest and its basis are missing. -->

Усі вісім пунктів вирішено. Де рішення спирається на наше припущення, а не на джерело, це сказано прямо; усі числові параметри — попередні, у конфігурації позначені provisional: true, а хеш конфігурації пишеться в кожен звіт.
1. Референс 12:00. primary_reference_method = condyle_centre_vertical: вертикаль через центр головки виростка (центр кола, вписаного у верхній контур головки на центральному зрізі; радіус зберігати) і кут до лінії від цього центру до стику заднього краю диска з білямінарною зоною. Це метод RDC/TMD-міток і Drace & Enzmann 1990 (норма — в межах 10° від вертикалі, 95-й перцентиль, DOI); Rammelsberg 1997 визначає вертикаль як перпендикуляр до франкфуртської площини (DOI). У малому полі зору орієнтирів FH немає, тому вертикаль = вісь S–I косо-сагітального зображення; це проксі, нахил голови дає похибку, яку покриває angle_uncertainty_deg. Пороги: зміщення = задній край спереду від 11:30, тобто понад 15° наперед; норма = 11:30–12:30; межа Drace 10° — окремий прапорець beyond_drace_10deg. Критерій проміжної зони лишається обов'язковим другим критерієм (Orsini 1999: найточніший одиночний критерій, DOI).
secondary_reference_method = eminence_slope_perpendicular (Shaefer 2012, DOI): дотична до заднього схилу горбка від точки 12:00 склепіння ямки до найнижчої задньої точки основи горбка; референсом є перпендикуляр до цієї дотичної, проведений через центр виростка; кут заднього краю понад 0° наперед = переднє зміщення. Відповідь на питання: для варіанта «виросток–горбок» береться перпендикуляр, а не сама лінія. Метод не залежить від нахилу голови, але проти артралгії дав чутливість 0,64 проти 0,94 і специфічність 0,95 проти 0,36 (n = 58). Рахувати завжди, зберігати обидва кути; використовувати лише для граничних випадків (п. 5) і для прапорця reference_methods_disagree.
Додатково з Rammelsberg 1997: на медіальних зрізах нормальною варіацією є до +15°, на латеральних — до +30°. Правило RDC/TMD «найгіршого випадку» не змінюємо (мітки йдуть за ним), але якщо єдиний зміщений зріз — найлатеральніший і кут ≤ 30°, ставити прапорець lateral_slice_normal_variant_possible.
2. Назви ступенів випоту. Лишаємо назви шкали Larheim 2001a: none_or_minimal / moderate / marked / extensive — саме цю чотирирівневу шкалу з еталонними зображеннями використовує подальша література. Запропоновані none / minimal / moderate / marked — це інша шкала з Larheim 2001b (безсимптомні добровольці), де marked означає «більше за максимум у добровольців»; її не змішувати, а зберегти лише як визначення порогу випоту. Бінарного визначення випоту в DC/TMD 2014 немає: випіт не входить до жодного діагностичного алгоритму. Бінарність береться з RDC/TMD image analysis (Ahmad 2009): effusion_present = (rdc == frank); операційний критерій для зображення — Westesson & Brooks 1992 «більше, ніж лінія сигналу». Якщо в §4.7 бінарне визначення підписане як DC/TMD — перепідписати.
3. Серії для випоту. Рішення на заміну «лише T2/T2 FS»: випіт оцінюється на будь-якій рідинно-чутливій серії при закритому роті — T2, T2 FS, STIR або PD FS; шкала Larheim (4 ступені за еталонами) — лише на T2 або T2 FS, на STIR/PD FS даються тільки RDC-рівні і бінарне значення з позначкою grading_basis = non_reference_sequence. PD без жиропригнічення і T1 → not_assessable. Підстава: Larheim і Validation Project оцінювали на T2 1,5 Т; Tanaka 2002 показав, що FS T2 виявляє випіт частіше і краще корелює з болем (DMFR 2002); STIR і PD FS — рідинно-чутливі за фізикою контрасту, еталонів Larheim для них немає. Для мозку виростка: набряк — T2 FS, STIR або PD FS (нежиропригнічений T2 — з прапорцем зниженої впевненості); склероз — PD або T1 без жиропригнічення (низький сигнал) плюс низький сигнал на T2. Відповідні рядки в розділах «Пріоритет», «Розбіжності» і «Ворота якості» виправлено.
4. §4.3 і припущення 1 — підтверджую. Відкривання не стандартизоване і в мм невідоме; достатність відкривання оцінюється лише за зображенням через категорію п. 4.6: opening_adequacy ∈ {less_than_apex, to_apex, beyond_apex, not_assessable}. Наслідки: якщо транслація виростка < translation_min_mm — серія не вважається відкритою, reduction = not_assessable; якщо less_than_apex і диск вправився — ddwr без застережень (вправлення на субмаксимальному відкриванні — валідний доказ); якщо less_than_apex і диск не вправився — ddwor із застереженням non_reduction_may_reflect_submaximal_opening і needs_review, бо за зображенням не відрізнити «пацієнт не відкрив» від «не може відкрити через блок» (у closed lock транслація сама обмежена). ddwor_subtype = unknown завжди.
5. Значення [PARAM].
Параметр
Значення v1
Визначення
Підстава
apex_tolerance_mm
1,0 мм, або 2 × PixelSpacing, якщо більше
Δ = горизонтальна відстань між найвищою точкою головки виростка на центральному зрізі відкритого рота і вершиною (найнижчою точкою) горбка; Δ < −tol → less_than_apex;
Δ
translation_min_mm
3,0 мм
зміщення центру виростка закритий → відкритий після жорсткої реєстрації серій по скроневій кістці (ямка + горбок); менше → серія не відкрита
вище похибки реєстрації (≈ 1 піксель) і нижче будь-якої значущої транслації — припущення
mobility_thresholds
не задавати в мм
рухомість = категорія п. 4.6; translation_mm виводиться лише як число без класифікації
RDC/TMD дає категорії без мм; валідованих мм-порогів немає
disc_motion_min_mm
2,0 мм
зміщення диска відносно скроневої кістки закритий → відкритий; менше при транслації виростка ≥ translation_min_mm → ознака застряглого диска (п. 6)
≈ 4 пікселі — припущення
angle_uncertainty_deg
5°
півширина граничної смуги навколо порогів 15° і 10°; кут у смузі → borderline = true, впевненість знижена, звірка з вторинним методом; якщо два методи дають різні категорії через поріг → indeterminate
1 піксель (0,5 мм) по дотичній при радіусі головки 5 мм ≈ 5,7°; замінити емпіричним розкидом ансамблю, коли будуть дані
jma_tolerance_mm
3,0 мм
п. 8
припущення
6. Правила на затвердження. Мішана видимість по зрізах — затверджено в уточненій формі: зміщення на будь-якому зрізі, де диск ідентифікований, → зміщення (правило найгіршого випадку без змін); normal лише коли диск ідентифікований і нормальний принаймні на одному зрізі в кожній третині суглоба (латеральній, центральній, медіальній); інакше → indeterminate з причиною incomplete_coverage; диск не ідентифікований на жодному зрізі → not_visible. Застряглий диск — затверджено: summary = indeterminate + stuck_disc_suspected, але лише за двох умов разом: (а) зміщення диска відносно скроневої кістки < disc_motion_min_mm при транслації виростка ≥ translation_min_mm; (б) при відкритому роті проміжна зона не між виростком і горбком, а ззаду від виростка. Якщо при закритому роті диск зміщений наперед і при відкритому лишається спереду — це звичайний ddwor, не застряглий диск.
7. Обсяг v1 — підтверджую всі чотири пункти. Червоні прапорці (§4.13) не скринінгуються; у кожному звіті фіксований блок «Поза межами оцінки модуля: пухлини, інфекція, переломи, синовіальний хондроматоз, запальні артропатії, позасуглобові знахідки — потрібне читання всього дослідження рентгенологом»; це статичний текст, не обчислюваний тригер. Окремо, з етапів (б) і (в), знахідки в межах обсягу, які вимагають консультації (вільні кальциновані тіла — пункт RDC/TMD; marked/extensive випіт разом зі зміною сигналу мозку; набряк + склероз), отримують рядок «рекомендовано читання рентгенологом» — це маршрутизація знахідок, не скринінг. Wilkes (§4.14) — ні; якщо колись, то лише як «imaging component only» у v2, бо шкала потребує клініки. Ретродискова тканина (§4.10) — не раніше етапу (б). Латеральний крилоподібний м'яз (§4.12) — не планувати.
8. Зіставлення JMA з п. 4.6. Беремо варіант (а) з двома уточненнями, варіант (б) відхилено (він дублює МРТ-категорію з більшою похибкою). Порівнювати однакові величини: з МРТ — хорду зміщення центру виростка закритий → відкритий після реєстрації по скроневій кістці; з JMA — хорду (відстань між початком і кінцем траєкторії виросткової точки) при максимальному відкриванні того самого боку, не криволінійну довжину шляху. Правила: |T_mri| > |T_jma_max| + jma_tolerance_mm → instrument_discrepancy (МРТ показує більше, ніж записаний максимум пацієнта); |T_mri| < |T_jma_max| − jma_tolerance_mm → не розбіжність, а opening_adequacy_vs_jma = submaximal (МРТ знято при неповному відкриванні — це підсилює застереження п. 4); інакше — без прапорця. Обмеження: JMA ≤ 30 днів від МРТ; точки різні (кінематична виросткова точка JMA проти анатомічного центру на МРТ), тому ротація додає похибку порядку зміщення точок × sin(кута) — це покриває допуск 3 мм. Поки немає парсера і хоча б одного реального експорту JMA — прапорець не формується, правило в конфігурації позначене provisional.
Дописати в docs/assumptions.md пункти 13–16: параметри таблиці п. 5 — попередні; normal вимагає покриття трьох третин суглоба; зіставлення JMA — за хордами з допуском 3 мм; вертикаль 12:00 = вісь S–I зображення як проксі перпендикуляра до FH.
Джерела
Звірено за PubMed/PMC (повні тексти Ahmad 2009, Schiffman 2014, Ahmad & Schiffman 2015; анотації Larheim 2001a/b, Pullinger 1985–87, Mallya 2022) і за відкритими сторінками наборів.
• Ahmad M, Hollender L, Anderson Q, et al. RDC/TMD: development of image analysis criteria and examiner reliability for image analysis. Oral Surg Oral Med Oral Pathol Oral Radiol Endod 2009;107:844–860. DOI · PMC3139469
• Schiffman E, Ohrbach R, Truelove E, et al. Diagnostic Criteria for TMD (DC/TMD) for clinical and research applications. J Oral Facial Pain Headache 2014;28:6–27. DOI · PMC4478082
• Peck CC, Goulet JP, Lobbezoo F, et al. Expanding the taxonomy of the DC/TMD. J Oral Rehabil 2014. PMC4520529
• Ahmad M, Schiffman EL. Temporomandibular joint disorders and orofacial pain. Dent Clin North Am 2016;60:105–124. DOI · PMC6762033
• Larheim TA, Westesson PL, Sano T. MR grading of TMJ fluid. Int J Oral Maxillofac Surg 2001;30:104–112. DOI
• Larheim TA, Katzberg RW, Westesson PL, Tallents RH, Moss ME. MR evidence of TMJ fluid and condyle marrow alterations in asymptomatic volunteers and patients. Int J Oral Maxillofac Surg 2001;30:113–117. DOI
• Pullinger AG, Hollender L, Solberg WK, Petersson A. A tomographic study of mandibular condyle position in an asymptomatic population. J Prosthet Dent 1985;53:706–713. DOI
• Pullinger AG, Solberg WK, Hollender L, Guichet D. Tomographic analysis of mandibular condyle position in diagnostic subgroups of TMD. J Prosthet Dent 1986;55:723–729. DOI
• Pullinger AG, Solberg WK, Hollender L, Petersson A. Relationship of mandibular condylar position to dental occlusion factors in an asymptomatic population. Am J Orthod Dentofacial Orthop 1987;91:200–206. DOI
• Mallya SM, Ahmad M, Cohen JR, Kaspo G, Ramesh A. Recommendations for imaging of the TMJ. Position statement AAOMR/AAOP. Oral Surg Oral Med Oral Pathol Oral Radiol 2022;134:639–648. DOI
• Lee C, et al. Anatomically consistent TMJ disc segmentation via semantic anchoring and clinical priors (TISC). arXiv 2606.21177, 2026. arXiv
• Yu et al. Deep learning-based automated diagnosis of TMJ anterior disc displacement. 2024. PMC11671476
• Lee et al. Advantages of deep learning with CNN in detecting disc displacement of the TMJ in MRI. Sci Rep 2022. PMC9256683
• Ito S, et al. Automated segmentation of articular disc of the TMJ on MRI using deep learning. Sci Rep 2022. PMC8741780
• MRI sequences for TMJ ADD with surgical reference, Shanghai Ninth People's Hospital. PMC7930691
• MRI-based deep learning classification for screening TMJ DJD, 2026. PMC13513506
• TMJ assessment in MRI using AI tools: systematic review. Dentomaxillofac Radiol 2024/2025. OUP
• SynthRAD2025 dataset. Grand Challenge · Zenodo
• IXI dataset. brain-development.org
• Radiopaedia, case: bilateral ADD with reduction. radiopaedia.org
• Постанова КМУ від 10.06.2026 № 759 «Про затвердження Технічного регламенту щодо медичних виробів» — огляд HSA · MedPlatforma
• Drace JE, Enzmann DR. Defining the normal temporomandibular joint: closed-, partially open-, and open-mouth MR imaging of asymptomatic subjects. Radiology 1990;177:67–71. DOI
• Rammelsberg P, Pospiech PR, Jäger L, et al. Variability of disk position in asymptomatic volunteers and patients with internal derangements of the TMJ. Oral Surg Oral Med Oral Pathol Oral Radiol Endod 1997;83:393–399. DOI
• Orsini MG, Kuboki T, Terada S, et al. Clinical predictability of temporomandibular joint disc displacement. J Dent Res 1999;78:650–660. DOI
• Shaefer JR, Riley CJ, Caruso P, Keith D. Analysis of criteria for MRI diagnosis of TMJ disc displacement and arthralgia. Int J Dent 2012;2012:283163. DOI · PMC3523517
• Tanaka T, Morimoto Y, Masumi S, Tominaga K, Ohba T. Utility of frequency-selective fat saturation T2-weighted MR images for the detection of joint effusion in the TMJ. Dentomaxillofac Radiol 2002;31:305–312. DOI