# Промпти, які спрацювали (дослівно)

Частина А — промпти, які я давав окремим агентам (рецензентам, дослідникам, другій реалізації). Скопійовано механічно з історії чату «ТРГ» (read_conversation, ходи 1 і 114), без змін. Промптів інших оглядів (етап 1, серії Ж…П, кроки етапу 2) у цьому пакеті немає: ті ходи історії я не відкривав (див. 00-zmist.md).
Частина Б — ваші власні повідомлення, які добре задавали роботу (дослівно).

## Частина А. Промпти агентам

### А1. Ceph landmark datasets research

Коли й навіщо: 29.10.2026 — перед складанням плану (таблиця датасетів і ліцензій у плані). Хід чату: 1.

```text
Research public LATERAL CEPHALOMETRIC radiograph landmark datasets, for a commercial clinical decision-support product (so licence terms matter). Today is 2026-10-29. Use WebSearch and WebFetch (open the official dataset pages and the papers; do not rely on memory).

Datasets to cover:
1. ISBI 2015 challenge dataset (Wang C-W et al., Medical Image Analysis 2016, "A benchmark for comparison of dental radiography analysis algorithms"; ISBI 2014/2015 grand challenge pages, e.g. figshare/ntust pages).
2. Aariz (Scientific Data 2025; figshare DOI 10.6084/m9.figshare.27986417).
3. CL-Detection 2023 (MICCAI 2023 challenge; Zenodo record; overview paper).
4. CL-Detection 2024 — check whether it exists and what it contains.
5. Any OTHER public lateral-ceph landmark datasets released 2024–2026 (search e.g. "cephalometric landmark dataset 2025", "cephalogram dataset Scientific Data 2025", "lateral cephalogram landmark dataset 2026", "PKU cephalogram dataset", "dental cephalometric benchmark", "CVM cephalogram dataset"). List each with the same fields.

For EACH dataset report, with source URLs:
- number of images; devices/centres; image size; pixel spacing (mm/pixel) and whether it is given per image or as one constant;
- number of landmarks and the FULL numbered list of landmark names exactly as the source gives them (and the definition text for each landmark if the source provides definitions — note which ones);
- number of annotators, and which annotation is the reference (e.g. ISBI senior vs junior doctor, or average);
- extra labels (CVM stages, etc.);
- licence EXACTLY as stated on the official dataset page (licence name + short quote under 15 words), the URL, and whether commercial use is allowed; access conditions (registration, DUA, request form);
- known overlaps between datasets (e.g. whether CL-Detection 2023 contains the ISBI 2015 images).

Rules: do not guess. If something is not stated, write "not stated". If a page cannot be opened, say so and give the URL. Keep every verbatim quote under 15 words. Output a structured markdown report: one section per dataset, then a final summary table (dataset | images | landmarks | spacing | licence | commercial use | access).
```

### А2. Review ceph definitions critically

Коли й навіщо: 29.10.2026 — незалежна звірка визначень точок і норм плану (правки внесено 30.10). Хід чату: 1.

```text
You are an expert orthodontist and cephalometrics methodologist reviewing a draft plan for a lateral-ceph analysis module (clinical decision support, outputs checked by a doctor). Be a demanding reviewer. Find concrete ERRORS or misleading statements in the definitions, sign conventions, norm attributions and planes below. Do not rewrite the plan; return a numbered list of findings, each with: item, what is wrong, the correct version, how confident you are, and a source (verify with WebSearch/WebFetch or PubMed where you can; say "from memory" if not verified). Also list anything important that is MISSING for the stated measurements to be computable. Keep it under ~900 words. Reply in English.

Coordinate convention: mm, x forward (toward face), y up. "Horizontal" lines directed back->front, "vertical" lines (NA, NB, A-Pog, E-line) directed top->bottom; normal = direction rotated +90 deg, so "+" = anterior or superior. line_angle(L1,L2) = incl(L1) - incl(L2), + when L2's anterior end is lower. axis_angle(L, axis) = angle between the posterior ray of line L and the tooth axis (apex->incisal tip), 0-180. tilt(L, axis) = signed angle between line (top->bottom) and tooth axis, + = crown anterior to the line. proj_dist(P,Q,L) = (P-Q)·u_L. perp_dist(P,Q,L) = (Q-P)·n_L.

Landmarks (definition; source cited in plan):
S centre of sella turcica; N most anterior point of frontonasal suture; Or lowest point of infraorbital margin (bilateral, midpoint); Po highest point of external auditory meatus, anatomical (bilateral midpoint; machine porion not used); A deepest point of concavity between ANS and prosthion; B deepest point between infradentale and Pog; Pog most anterior point of bony chin; Me lowest point of symphysis; Gn: options (a) midpoint on contour between Pog and Me, (b) intersection of contour with bisector of angle between N-Pog and mandibular plane, (c) most anterior-inferior point — undecided; Go constructed: point on the mandibular angle contour where the bisector of the angle between the ramus tangent through Ar (tangent point RP) and the lower-border tangent through Me (tangent point MT) meets the contour; Ar intersection of external contour of cranial base with posterior contour of condylar process (Björk); ANS, PNS tips of nasal spines; U1T/L1T incisal edge of most labial central incisor; U1A/L1A root apices; U1L/L1L most labial point of the crown (for Steiner U1-NA mm and L1-NB mm); Ls/Li most anterior lip points; Sn junction of columella and upper lip; Pog' soft-tissue pogonion; Prn pronasale; Cm columella point (most anterior point of columella); G' soft-tissue glabella; N', Me', Sts, Sti; M6c midpoint of first-molar cusp overlap; P4c midpoint of first-premolar cusp overlap; cortical plate points UAL/UAP/LAL/LAI at incisor apex level (Handelman 1996).

Planes: SN; FH = Po->Or; PP = PNS->ANS; MP Steiner = Go->Gn; MP Tweed/Downs = MT->Me tangent to lower border; MP Björk/Jarabak = Go->Me; FOP functional = M6c->P4c (used for Wits, overjet/overbite per Ricketts, 3D reference); bisected OP = M6c->midpoint(U1T,L1T) (Downs); claim: Steiner's occlusal plane is drawn through the overlap of first premolar and first molar cusps (i.e. functional), NOT bisected — the user's spec said Steiner and Downs both use the bisected plane.

Measurements (definition | norm | attribution):
SNA angle3(S,N,A) | 82, SD 2 or 3 | Steiner 1953. SNB | 80 | Steiner. ANB = SNA-SNB | 2±2 | Steiner. Wits = proj_dist(A,B,FOP) (+ = AO ahead, Class II) | F 0 mm, M -1 mm | Jacobson 1975. SN-GoGn line_angle(SN, Go->Gn) | 32, SD 4 or 5 | Steiner. FMA line_angle(FH, MT->Me) | 25±5 | Tweed 1954. SN-PP | ~8±3 | source unknown. N-S-Ar 123±5, S-Ar-Go 143±6, Ar-Go-Me 130±7, sum 396±6 | Björk 1969; Jarabak & Fizzell 1972. S-Go/N-Me 62-65 % | Jarabak. ANS-Me/N-Me ~55 % | Wylie & Johnson 1952. U1-SN axis_angle(N->S, U1 axis) ~103±6 | source unknown (not in original Steiner). U1-PP axis_angle(ANS->PNS, U1 axis) 112-117 | "Burstone", unconfirmed. U1-NA deg = tilt(N->A, U1 axis) 22; U1-NA mm = sdist(U1L, N->A) 4 | Steiner. L1-NB deg 25; L1-NB mm = sdist(L1L, N->B) 4 | Steiner. IMPA axis_angle(Me->MT, L1 axis) 90±5 | Tweed. U1-L1 = angle between vectors U1T->U1A and L1T->L1A | Steiner 130 or 131; Downs 135.4 (130-150.5). L1-A-Pog = sdist(L1T, A->Pog) +1±2 mm | Ricketts 1981. Overjet = proj_dist(U1T, L1T, FOP) 2.5±2.5; Overbite = perp_dist(U1T, L1T, FOP), + = overlap, 2.5±2 | Ricketts 1981. Lower lip to E-line (Prn->Pog') -2±2 mm at ~9 yrs | Ricketts. Upper lip to E-line ~-4 mm adults | Ricketts (via secondary). Nasolabial angle3(Cm, Sn, Ls) 102±8 | Legan & Burstone 1980. Facial convexity = 180 - angle3(G', Sn, Pog'), + when Sn anterior to G'-Pog' (convex) 12±4 | Legan & Burstone 1980. 3D reference angles: SN-FOP, FH-FOP, PP-FOP = line_angle(L, FOP); MP-FOP = line_angle(FOP, MP); U1-FOP / L1-FOP = angle between tooth axis and FOP perpendicular, + crown forward. Linear norms compared in the norm's magnification scale: z = (x·m - M)/SD, m unknown for most classic sets.

Specifically check: Steiner's occlusal plane; whether Steiner's U1-NA / L1-NB mm are measured from the most labial crown point; Steiner interincisal norm (130 vs 131); Tweed FMA/IMPA norms and whether SDs exist; Björk/Jarabak polygon norms and SDs and attribution; the Wits original sample and whether Jacobson used the functional occlusal plane; Legan & Burstone values and the definition of Cm and of the convexity angle; Ricketts lower-lip norm and its age change; definition of Articulare; Gnathion definitions in Jacobson/Steiner; whether the cortical plate measurement in Handelman 1996 is parallel to PP/MP or perpendicular to the tooth axis; any sign-convention bug.
```

### А3. Independent review of P2-08 and P2-03

Коли й навіщо: аудит 17.11 — перший варіант огляду P2-08 і P2-03 (потім розширено до P2-11). Хід чату: 114.

```text
Ти — незалежний рецензент коду (окремий агент, не автор змін). Відповідай українською. Нічого не комітуй і не пушь; працюй лише у своєму робочому дереві (worktree, у якому ти запущений); не вигадуй джерел, норм, порогів; що не перевірив — пиши «не перевірено».

Репозиторій — монорепо dental_os; пакет packages/dental-ceph (аналіз бокової ТРГ, Python, CLI `dentalceph`). Спершу прочитай кореневий CLAUDE.md, у packages/dental-ceph: README.md (абзаци «Аудит 17.11», P2-08 і P2-03 у розділі «Стан»), docs/audit_17_11.md (розділи «P2-08» і «P2-03»), docs/assumptions.md (пункти 28, 30, 41, 98, 99, 100).

ПРЕДМЕТ ОГЛЯДУ — два коміти на main: cae75ac (аудит P2-08) і abb9ab5 (аудит P2-03). Дивись `git show cae75ac`, `git show abb9ab5`.

Знахідки незалежного аудиту 17.11 (дослівно):
- dental-ceph-P2-08: «SD асиметрії взято з вибірки, відібраної як симетрична: Sanders 2014, критерії включення — «no dental or skeletal asymmetries on clinical exam», збіг середніх ліній, клас I, 10–18 років. Документи згадують лише вік. Зсув олив (Choi 2015 — дорослі) діє для всіх вікових груп, хоча Pancherz і Gökbuget 1996 показують, що машинний Po з віком опускається». Наслідок: «Природну асиметрію пацієнтів недооцінено: тест χ² частіше дасть «асиметрія або помилка контуру», а оцінка ротації буде надто впевненою». Виправлення: «дописати обмеження вибірки в docs/assumptions.md; asymmetry_sd_mm — verify для всіх, не лише дорослих; зсув олив — verify для віку до 18». Критерій приймання: «рядки в unconfirmed і assumptions.md».
- dental-ceph-P2-03: «Джерела без повної довідки: у пакеті немає жодного DOI чи PMID клінічної літератури (пошук знайшов лише DOI наборів Aariz і HaN-Seg). «Jacobson 1976» для SNA, ANB, SN–GoGn не підтверджується анотацією PMID 1066054; Choi 2015 у PubMed не знайдено; джерела h для Go, Ar, Co, U6, ікла названо лише країнами». Наслідок: «Норму показано як звірену; число не можна перевірити». Виправлення: «DOI або PMID і сторінка в source кожної норми й кожного числа geometry.yaml; до того — verify: true». Критерій приймання: «check-config вимагає DOI, PMID чи рішення з ідентифікатором для кожного числа без verify».
- Крок 4 розділу 9 аудиту (спільний для P2-03, P2-04, P2-08): «Повний перелік непідтверджених чисел: дописати unconfirmed; DOI для звірених джерел (Sanders 2014, Pancherz і Gökbuget 1996, Jacobson 1975); решту позначити verify». Критерій: «тест «коментар verify ↔ запис у unconfirmed»; у розділі 8 наступного аудиту — 0 рядків без позначки». Розділ 8 аудиту («Числа без джерела»; позначка — запис у unconfirmed, verify, confirm_by_clinician чи no_z, що доходить до результату; число з рішенням лікаря з ідентифікатором не вносилось) мав рядки: смуга 1,08–1,16; U1 23,5 мм; SN − 7°; D 1355–1524 і 1440 мм; g «визначено» 0,5; промінь (2,3; −10,3) мм і σ (2,3; 2,8); ρ-поріг 3,0; h Go / Ar, Co / U6 / ікло; допуск середини пари 0,5 мм; 0,96–1,04; 0,11; 0,07; S–N 71 ± 3 мм M 1,10; 60–64 мм M 1,109; SNA 82 ± 3,5; ANB 2 ± 2; SN–GoGn 32 ± 5; Wits SD 2,0; measure.py 10 пікселів (найменша довжина лінійки) і deid.py 20 файлів (серія зрізів) — «позначити як технічне»; з позначкою вже були SN–PP, U1–SN (no_z) і |z| ≤ 2 (confirm_by_clinician). P2-04 (уже закрито раніше) додав записи unconfirmed для більшості цих чисел.

ЩО ПЕРЕВІРИТИ
1. Чи виконано критерії приймання P2-08, P2-03 і кроку 4. Чи лишилося в configs/geometry.yaml, configs/uncertainty.yaml, configs/norms/*.yaml число без позначки й без джерела (і чи можна так сказати про числа розділу 8, зокрема 10 пікселів і 20 файлів — їх цими комітами не чіпали; оціни, чи це прогалина кроку 4). Чи check-config (config.py: numeric_keys, _ancestors, _check_ref, check_sources, _check_decisions, перевірка норм) справді ловить кожен вид порушення і чи можна число обійти: рядок «1.5» замість числа, bool, вкладені списки, списки словників, ключ sources з крапкою, ключ sources на верхньому рівні, порожній список, словник без cite, рішення з note_uk без decision тощо. Чи не стала конфігурація відхилятися там, де не повинна (наприклад, порівняльні варіанти `dentalceph coverage` у cli.py, що змінюють числа конфігурації, — чи вони ще завантажуються).
2. Джерела — звір через PubMed (інструменти mcp__PubMed__get_article_metadata і mcp__PubMed__get_full_text_article; якщо їх у тебе немає — так і напиши): PMID 24935152 (Sanders et al. 2014, повний текст PMC4047766: критерії включення, табл. 3 і 4 — 12 SD у geometry.yaml, asymmetry_sd_mm: vertical Or 0.75, Po 0.88, Ar/Co 1.02 (CdP), Go 1.43, U6 0.90, L6 0.88; horizontal Or 1.48, Po 1.72, Ar/Co 2.01, Go 1.66, U6 1.00, L6 0.98), PMID 8921658 (Pancherz і Gökbuget 1996), 1054214 (Jacobson 1975), 1066054 (Jacobson 1976), 11605875 (Yoon 2001). Чи кожне твердження в cite / where / docs (assumptions.md 98–100, audit_17_11.md, README, коментарі конфігів) справді є в джерелі, DOI правильні, нічого не перебільшено.
3. Реєстр configs/decisions.yaml: чи ідентифікатор, дата й зміст кожного рішення збігаються з записом рішень лікаря — файл /home/claude/outputs/ceph-analysis.md (поза репозиторієм; розділ «## Рішення лікаря (30.10)»; прочитай лише його) і коментарі configs/*.yaml (там, наприклад, «рішення 30.10, А1», «рішення 30.10, Б1»); чи кожне число в sources прив'язано до того рішення, яке справді його встановило. ТЗ-7 — розділ 7 ТЗ модуля; у ТЗ дослівно: «невизначеність ± (Монте-Карло: точки збурюються за своєю похибкою з валідації, ≥ 500 вибірок)»; samples: 1000 спирається на нього з приміткою «технічне» — оціни, чи це чесно.
4. P2-08: asymmetry_sd_mm у блоці assumptions результату для будь-якого віку, коли SD асиметрії брали участь, і не з'являється, коли не брали; central_ray.offset_mm; чи тексти assumptions.md 98–99 точні.
5. Норми: SNA, ANB, SN_GoGn, Wits тепер verify: true — перевір, що z і статуси норм у виході measure не змінилися (лише позначка; наприклад, порівняй вихід measure на типовому фантомі `uv run dentalceph phantom …` чи через Python до і після — git stash / git worktree на cae75ac проти abb9ab5), ref, docs/measurements.md.
6. σ точок у конфігурації (unconfirmed sigma_mm, measure.py: "sigma_mm": "config" in cov_src) — чи правильно і чи не перелічується там, де не брала участі.
7. Навмисні поломки: зроби 15–30 мутацій нового коду (config.py, measure.py — asymmetry_sd_mm і sigma_mm, docs_gen.py), кожну окремо, і після кожної запускай з кореня робочого дерева: `uv run pytest packages/dental-ceph/tests/test_audit_17_11.py -k "p2_03 or p2_08 or p2_04" -p no:cacheprovider -o addopts="" -q` (≈ 10 с; якщо поломка зачіпає інше — ще потрібний файл тестів). Повертай файл після кожної. Перелічи, які поломки тести НЕ ловлять. Повну обойму (`uv run pytest packages/dental-ceph -p no:cacheprovider -o addopts="" -q`, ≈ 8 хв) запусти один раз на незмінному коді, якщо встигнеш.
8. Якість: повідомлення check-config зрозумілі лікареві українською; README і docs узгоджені з кодом і між собою (версії, кількість тестів, номери пунктів); немає приватних даних пацієнтів.

ЗВІТ (українською, стисло): (а) таблиця знахідок: № | серйозність (серйозна / середня / дрібна) | файл:рядок | суть | доказ (команда й вивід) | що виправити; (б) мутації — кожна з результатом «ловиться / не ловиться»; (в) що звірено в PubMed і результат; (г) що не перевірено. Без загальних слів і похвал.
```

### А4. Independent review of P2-08, P2-03, P2-11

Коли й навіщо: аудит 17.11 — огляд P2-08, P2-03 і P2-11; звіт — docs/reviews/audit_17_11_p2_08_p2_03_p2_11.md. Хід чату: 114.

```text
Ти — незалежний рецензент коду (окремий агент, не автор змін). Відповідай українською. Нічого не комітуй і не пушь; працюй лише у своєму робочому дереві (worktree, у якому ти запущений); не вигадуй джерел, норм, порогів; що не перевірив — пиши «не перевірено». Контейнер буває перезапускається: ПИШИ ЗВІТ ПОСТУПОВО — після кожного розділу перевірки дописуй знахідки у файл /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_p2/report.md (створи теку), щоб частковий результат не загубився.

Репозиторій — монорепо dental_os; пакет packages/dental-ceph (аналіз бокової ТРГ, Python, CLI `dentalceph`). Спершу прочитай кореневий CLAUDE.md, у packages/dental-ceph: README.md (абзаци «Аудит 17.11» у розділі «Стан», зокрема P2-08, P2-03, P2-11), docs/audit_17_11.md (розділи «P2-08», «P2-03», «P2-11»), docs/assumptions.md (пункти 28, 30, 41, 46, 98, 99, 100, 101).

ПРЕДМЕТ ОГЛЯДУ — три коміти на main: cae75ac (аудит P2-08), abb9ab5 (P2-03), cb607be (P2-11). Дивись `git show <хеш>`.

Знахідки незалежного аудиту 17.11 (дослівно):
- dental-ceph-P2-08: «SD асиметрії взято з вибірки, відібраної як симетрична: Sanders 2014, критерії включення — «no dental or skeletal asymmetries on clinical exam», збіг середніх ліній, клас I, 10–18 років. Документи згадують лише вік. Зсув олив (Choi 2015 — дорослі) діє для всіх вікових груп, хоча Pancherz і Gökbuget 1996 показують, що машинний Po з віком опускається». Наслідок: «Природну асиметрію пацієнтів недооцінено: тест χ² частіше дасть «асиметрія або помилка контуру», а оцінка ротації буде надто впевненою». Виправлення: «дописати обмеження вибірки в docs/assumptions.md; asymmetry_sd_mm — verify для всіх, не лише дорослих; зсув олив — verify для віку до 18». Критерій приймання: «рядки в unconfirmed і assumptions.md».
- dental-ceph-P2-03: «Джерела без повної довідки: у пакеті немає жодного DOI чи PMID клінічної літератури (пошук знайшов лише DOI наборів Aariz і HaN-Seg). «Jacobson 1976» для SNA, ANB, SN–GoGn не підтверджується анотацією PMID 1066054; Choi 2015 у PubMed не знайдено; джерела h для Go, Ar, Co, U6, ікла названо лише країнами». Наслідок: «Норму показано як звірену; число не можна перевірити». Виправлення: «DOI або PMID і сторінка в source кожної норми й кожного числа geometry.yaml; до того — verify: true». Критерій приймання: «check-config вимагає DOI, PMID чи рішення з ідентифікатором для кожного числа без verify».
- dental-ceph-P2-11: «Правило sagittal_class можна ввімкнути самим конфігом: check-config приймає enabled: true (X8), хоча Г1 не вирішено. У пакеті стан «вимкнено» тримає лише тест test_clinical_rules_disabled_until_confirmed. sigma_mm.default приймає будь-яке число без джерела». Наслідок: «Інтерпретацію чи інтервали можна ввімкнути без рішення лікаря». Виправлення: «enabled: true — лише з decided і датою рішення; число σ — лише з source». Критерій приймання: «check-config відхиляє обидва випадки».
- Крок 4 розділу 9 аудиту (спільний для P2-03, P2-04, P2-08): «Повний перелік непідтверджених чисел: дописати unconfirmed; DOI для звірених джерел (Sanders 2014, Pancherz і Gökbuget 1996, Jacobson 1975); решту позначити verify». Критерій: «тест «коментар verify ↔ запис у unconfirmed»; у розділі 8 наступного аудиту — 0 рядків без позначки». Розділ 8 аудиту («Числа без джерела»; позначка — запис у unconfirmed, verify, confirm_by_clinician чи no_z, що доходить до результату; число з рішенням лікаря з ідентифікатором не вносилось) мав рядки: смуга 1,08–1,16; U1 23,5 мм; SN − 7°; D 1355–1524 і 1440 мм; g «визначено» 0,5; промінь (2,3; −10,3) мм і σ (2,3; 2,8); ρ-поріг 3,0; h Go / Ar, Co / U6 / ікло; допуск середини пари 0,5 мм; 0,96–1,04; 0,11; 0,07; S–N 71 ± 3 мм M 1,10; 60–64 мм M 1,109; SNA 82 ± 3,5; ANB 2 ± 2; SN–GoGn 32 ± 5; Wits SD 2,0; measure.py 10 пікселів (найменша довжина лінійки) і deid.py 20 файлів (серія зрізів) — «позначити як технічне»; з позначкою вже були SN–PP, U1–SN (no_z) і |z| ≤ 2 (confirm_by_clinician). P2-04 (закрито раніше) додав записи unconfirmed для більшості цих чисел.

ЩО ПЕРЕВІРИТИ
1. Чи виконано критерії приймання P2-08, P2-03, P2-11 і кроку 4. Чи лишилося в configs/geometry.yaml, configs/uncertainty.yaml, configs/norms/*.yaml, configs/rules/*.yaml число без позначки й без джерела (і чи можна так сказати про числа розділу 8, зокрема 10 пікселів і 20 файлів у коді — їх не чіпали; оціни, чи це прогалина кроку 4). Чи check-config (config.py: numeric_keys, _ancestors, _check_ref, check_sources, _check_decisions, перевірка норм, _check_rules — sagittal_class, перевірка sigma_mm) ловить кожен вид порушення і чи можна його обійти: рядок «1.5» замість числа, bool, вкладені списки, списки словників, ключ sources з крапкою чи на верхньому рівні, порожній список, словник без cite, note_uk без decision, enabled: 1, decided з часом, σ у per_landmark словником тощо. Чи порівняльні варіанти `dentalceph coverage` (cli.py: _PE_FORMER та інші правки конфігурації) і фікстури тестів ще завантажуються.
2. Джерела — звір через PubMed (mcp__PubMed__get_article_metadata, mcp__PubMed__get_full_text_article; якщо інструментів немає — так і напиши): PMID 24935152 (Sanders et al. 2014, повний текст PMC4047766: критерії включення, табл. 3 і 4 — 12 SD у geometry.yaml asymmetry_sd_mm: vertical Or 0.75, Po 0.88, Ar/Co 1.02 (CdP), Go 1.43, U6 0.90, L6 0.88; horizontal Or 1.48, Po 1.72, Ar/Co 2.01, Go 1.66, U6 1.00, L6 0.98), PMID 8921658 (Pancherz і Gökbuget 1996), 1054214 (Jacobson 1975), 1066054 (Jacobson 1976), 11605875 (Yoon 2001). Чи кожне твердження в cite / where / docs (assumptions.md 98–101, audit_17_11.md, README, коментарі конфігів) справді є в джерелі, DOI правильні, нічого не перебільшено.
3. Реєстр configs/decisions.yaml: чи ідентифікатор, дата й зміст кожного рішення збігаються із записом рішень лікаря — файл /home/claude/outputs/ceph-analysis.md (поза репозиторієм; прочитай лише розділ «## Рішення лікаря (30.10)», приблизно рядки 66–135) і коментарі configs/*.yaml («рішення 30.10, А1», «рішення 30.10, Б1» тощо); чи кожне число в sources прив'язано до рішення, яке справді його встановило. ТЗ-7 — розділ 7 ТЗ модуля; у ТЗ дослівно: «невизначеність ± (Монте-Карло: точки збурюються за своєю похибкою з валідації, ≥ 500 вибірок)»; samples: 1000 спирається на нього з приміткою «технічне» — оціни, чи це чесно.
4. P2-08: asymmetry_sd_mm у блоці assumptions результату для будь-якого віку, коли SD асиметрії брали участь, і не з'являється, коли не брали; central_ray.offset_mm; чи тексти assumptions.md 98–99 точні.
5. Норми: SNA, ANB, SN_GoGn, Wits тепер verify: true — перевір, що z і статуси норм у виході measure не змінилися (лише позначка), напр. порівняй вихід на типовому фантомі між cae75ac і abb9ab5 (`git stash` / окремий `git worktree add` у теці scratchpad), ref, docs/measurements.md.
6. σ точок: unconfirmed sigma_mm, measure.py ("sigma_mm": "config" in cov_src), sigma_mm.source (P2-11) — правильно; не перелічується там, де не брала участі; --sigma-mm лишається для дослідів.
7. P2-11: sagittal_class — enabled лише true/false; true лише з decided РРРР-ММ-ДД і (якщо названо) decision з реєстру; чи код правила (measure.py, _sagittal_class) не вмикається якось інакше; чи інші правила й межі планувальника, як і досі, не вмикаються.
8. Навмисні поломки: зроби 20–30 мутацій нового коду (config.py, measure.py — asymmetry_sd_mm і sigma_mm, docs_gen.py), кожну окремо, і після кожної запускай з кореня робочого дерева `uv run pytest packages/dental-ceph/tests/test_audit_17_11.py -k "p2_03 or p2_08 or p2_04 or p2_11" -p no:cacheprovider -o addopts="" -q` (≈ 10 с; якщо поломка зачіпає інше — ще потрібний файл тестів). Повертай файл після кожної. Перелічи, які поломки тести НЕ ловлять. Повну обойму пакета (≈ 8 хв) не запускай — автор уже прогнав (963 passed).
9. Якість: повідомлення check-config зрозумілі лікареві українською; README і docs узгоджені з кодом і між собою (версії, кількість тестів, номери пунктів); немає приватних даних пацієнтів.

ЗВІТ (українською, стисло; той самий текст — і у файлі report.md): (а) таблиця знахідок: № | серйозність (серйозна / середня / дрібна) | файл:рядок | суть | доказ (команда й вивід) | що виправити; (б) мутації — кожна з результатом «ловиться / не ловиться»; (в) що звірено в PubMed і результат; (г) що не перевірено. Без загальних слів і похвал.
```

### А5. Independent second implementation of doubling

Коли й навіщо: аудит 17.11, P2-02 — друга реалізація подвоєння й зсуву Ar лише за специфікацією reference/spec/doubling.md. Хід чату: 114.

```text
You are writing an INDEPENDENT second implementation of a small piece of geometry for a cephalometry package, from a written specification only. Independence is the whole point: a test will later compare your implementation with the package's main implementation on 10 000+ inputs, and any disagreement will be investigated. If you copy or peek at the main implementation, the check becomes worthless.

Repository: /home/claude/dental_os (monorepo). Package: /home/claude/dental_os/packages/dental-ceph.

STRICT RULES ON WHAT YOU MAY READ:
- You MAY read: packages/dental-ceph/reference/spec/doubling.md (THE specification — your only source of truth), packages/dental-ceph/reference/README.md, packages/dental-ceph/reference/ref_measures.py and packages/dental-ceph/reference/test_ref_selfcheck.py (an earlier independent implementation of other formulas — use only as a style example).
- You MUST NOT read, grep, list or open anything under packages/dental-ceph/src/, packages/dental-ceph/tests/, packages/dental-ceph/docs/, packages/dental-ceph/configs/, or any other package. Do not search the repository for function names. Do not import dentalceph.
- Do not modify any existing file. Create only the two new files below.

WHAT TO WRITE:
1. packages/dental-ceph/reference/ref_doubling.py — implements EXACTLY the interface in section 7 of the spec (function names, argument names and order, return structures and key names as written there). Python standard library only (math); no numpy. Vectors are tuples (x, y) of floats; angles in degrees; "no value" is None. Keep each formula next to a short quotation (Ukrainian is fine) of the spec line it implements, like ref_measures.py does. Module docstring: say it was written from reference/spec/doubling.md only.
2. packages/dental-ceph/reference/test_ref_doubling_selfcheck.py — at least 20 hand-derived test cases (pytest), each with its derivation in a comment, computed by hand from the spec (not by calling the implementation and pasting its output). Cover: pixel <-> model conversion with and without mirroring; rotate; horizontal_deg for FH, HP_SN_minus_7 (S–N minus 7°) and image fallbacks; central ray from Po and from ear-rod marks (and rho <= 1 -> ValueError); geometric and predicted doubling (g on one axis only, rotation only, with alpha != 0); single_midpoints; oblique projection (and the degenerate parallel case); pair() orientation rule (independent of contour order; the tie-break by the first non-zero component; explicit orient), residual, psi from one pair (psi >= 0), inconsistent when sin psi > 1, h None; the Ar pair (oblique expected, psi from the residual along v — including a geometry where the ramus direction u points DOWN, i.e. u_h,y < 0, where psi must still be >= 0, and an inconsistent case); ar_pair_directions reasons; ar_directions with each fallback and the 20 degree rule; ar_shift with u and with rp_mid; the K4 case (ar_u_other_side, RP on the other side's contour); ar_sides: both sides' shifts and midpoints, names (posterior / anterior with Ba, without Ba, and the plus/minus tie), the Ba limit flags, the weights of the likelihood model (0, 1, q/2) and of the reject model, probabilities, and the deterministic side for each of its outcomes; rp_midpoint for the same contour and for the other side's contour.
   A numeric self-consistency check is also welcome (e.g. verify by direct line intersection that the true Ar m_s lies on the base line through A with direction v AND on the line through A − s·w with direction u), but it must be in addition to the hand-derived cases.

Run your tests with:
  cd /home/claude/dental_os/packages/dental-ceph && uv run pytest reference/test_ref_doubling_selfcheck.py -q -p no:cacheprovider -o addopts=""
(They must pass. Ignore a warning about UV_NATIVE_TLS.)

If the specification is ambiguous, contradictory or incomplete anywhere, DO NOT guess silently: choose the most literal reading, implement it, mark it in a comment "SPEC AMBIGUITY: ...", and list every such point in your final report. Also list anything in the spec you believe is mathematically wrong (with your derivation).

Do not commit, do not push, do not run git commands that change anything.

FINAL REPORT (your last message): (1) the two file paths and their line counts; (2) the test command and its full summary line; (3) the numbered list of spec ambiguities / suspected errors, each with the reading you implemented; (4) a confirmation that you did not read src/, tests/, docs/ or configs/ (say honestly if you did).
```

### А6. Independent review of the audit batch

Коли й навіщо: 25.11.2026 — огляд партії P2-09, P2-06, P2-02, P3-01…P3-08; звіт — docs/reviews/audit_17_11_batch_25_11.md. Хід чату: 114.

```text
You are an independent reviewer of recent changes to the dental-ceph package (lateral cephalogram analysis, a clinical decision-support module) in the monorepo /home/claude/dental_os (package: packages/dental-ceph, import name dentalceph). You did not write this code. Your job is to find defects, not to praise. Read the repository's CLAUDE.md first (rules: privacy, no invented clinical numbers, etc.).

SCOPE — these commits on main (use `git show <hash>`; the audit they answer is described in packages/dental-ceph/docs/audit_17_11.md):
1. 92ce77f (P3-06) + d923c72 (root guard): a zip case is unpacked into ceph_unzip/ next to ids.csv; clear_unzip_leftovers() deletes folders of dead processes with shutil.rmtree; the dry run removes folders it created. HIGHEST PRIORITY: can this code ever delete something it should not (a user's folder, a live run's files, something outside ceph_unzip/, through a symlink, a folder whose name merely matches, PID reuse, ids.csv given as a relative path or a symlink, two imports with different ids.csv in the same folder, the shared folder dst or the input folder src placed inside ceph_unzip/)? Can originals still be left behind? Is anything written outside the clinic folder?
2. 151a2f3 (P3-07): every file the module writes into ceph_pending/ and the shared folder, and those folders, get one fixed modification time (dentalceph/filetime.py). Is any file or folder the module writes there missed (check every write in src/dentalceph/deid.py, measure.py write_case, cli.py, and anything else that writes into the shared folder — e.g. prior_journal, annotator output, redaction files)? Is the access time also fixed? Any risk to other behaviour?
3. eac818d (P3-05): the dry run of `dentalceph import` counts its plan; `coverage --prior-file` with an unreadable file is a message. Are the counts right in every branch (already imported, restore, skipped, errors, zip cases)? Other tracebacks left on the same paths?
4. 2b4e4d3 (P2-06): tests/test_ceph_reference_3d_contract.py (repository root) — does it really hold the contract it states in docs/architecture.md (frame, axes, incisor axes, mirror/turn invariance, hidden_profile_side)? Would a plausible defect slip through?
5. 3972ef5 (P2-02): reference/spec/doubling.md, reference/ref_doubling.py (written by another agent from the spec only), tests/test_reference_doubling.py, tests/test_reference_agreement.py::test_spec_snapshot_is_current. Does the comparison test compare what it claims (does any check pass vacuously, e.g. a loop that rarely runs, a branch never reached, tolerances too loose, values taken from the module's own output instead of recomputed)? Does the spec contradict the doctor's decisions as stated in packages/dental-ceph/docs/decisions.md?
6. f7d7f20 (P3-08) and 0010a55 (P3-01, P3-02): quick check only.
7. b0ef552 (P2-09, the decisions register configs/decisions.yaml and its checks in src/dentalceph/config.py — functions covers, _check_decisions, check_sources, follow_register): correctness of the "sets" rule (a number in sources or a norm ref with {decision: X} counts only if X is in force and X.sets covers the key with the same value). Look for ways a changed number could pass without a decision.

METHOD: read the diffs and the surrounding code; run the relevant tests (commands: `cd /home/claude/dental_os && uv run pytest packages/dental-ceph/tests/<file> -q -p no:cacheprovider -o addopts=""` for package tests; `uv run pytest tests/<file> -q -p no:cacheprovider -o addopts=""` for repository tests; the whole package suite takes ~10 minutes — run it at most once). Make deliberate breaks (mutations) of the NEW code to see which ones the tests miss — write a small script under /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_batch/ that applies each break, runs the targeted tests and ALWAYS restores the file (try/finally; verify restoration byte-for-byte). Reproduce any suspected defect with a concrete command or a small script before reporting it.

RULES: do not commit, push or run git commands that change anything; do not leave any repository file modified (check `git status --short` at the end: it must show nothing modified by you). Never use real patient data; synthetic only.

DELIVERABLE: write your full report in Ukrainian (code identifiers in English) to /tmp/claude-0/-home-claude/f9781be3-7903-530f-b662-2d4b2f3e22c5/scratchpad/review_batch/report.md, structured as: verdict (2–3 sentences); findings table (No., severity serious/medium/minor, commit, what is wrong, evidence — the command/script and its output, suggested fix); mutation table (id, file, break, caught by which test or MISSED); what you did not check. Your final message: the verdict, the counts (serious/medium/minor; mutations caught/total), and the list of findings in one line each.
```

### А7. Продовження перерваного агента (SendMessage: Resume ceph definitions review)

Коли: 30.10.2026 — рецензента визначень зупинив ліміт; повідомлення відновило його з тими самими вимогами.

```text
Please resume the critical review from where you stopped (the rate limit has reset) and return the numbered findings list as originally asked. Two changes since your brief: (1) FOP is now built from computed midpoints M6c = mid(U6, L6 mesiobuccal cusp tips of first molars) and PMc = mid(UPM, LPM buccal cusp tips of a premolar — first or second still to decide; Aariz labels the second premolar); (2) MP–FOP is defined as line_angle(FOP, MP) so it is positive in a typical face. Everything else in the brief is unchanged. Keep it under ~900 words, English.
```

## Частина Б. Ваші повідомлення, що задавали роботу

Дослівно. Джерело: перегляд чату (Б1, Б2), стислий підсумок моєї пам'яті розмови, де ваші слова наведено в лапках (Б3–Б10), і вкладення цього запиту (Б11).

### Б1. Відновлення роботи після перерви (30.10.2026)

```text
Продовжуй з місця, де зупинився, спершу перевір, що вже зроблено
```

### Б2. Коротке «далі» (30.10.2026)

```text
продовжу
```

### Б3. Перехід у репозиторій і старт етапу 2 (06.11.2026)

```text
«підключи репозиторій soloveeej/dental_os» П1 - а , П2- б і починай етап 2
```

### Б4. Відповідь на Р2 і Р3 (06.11.2026)

```text
p2- так p3 a+в
```

### Б5. Наступний крок етапу 2

```text
роби крок 3
```

### Б6. Наступний крок етапу 2

```text
виконуй крок — 4
```

### Б7. Дозвіл іти далі

```text
ок, рухайся далі
```

### Б8. Відповідь на Р17 і Р18 (13.11.2026; поруч — розгорнуті міркування до Р18, їх зміст — у реєстрі рішень)

```text
17-a 18
```

### Б9. Закриття аудиту 17.11 (18.11.2026) — зразок завдання з рішеннями й межами

```text
Незалежний аудит dental-ceph від 17.11 лежить у Проєкті: claude/audit-dental-ceph-2026-11-17.md і частини -part2, -part3, -part4 (знахідки — part3; кроки й рішення — part4, розділ 9). Закрий P1-02 і P1-03, потім P1-01: кожну окремим комітом, з тестами з поля «Критерій приймання». Далі — P2-04 і P2-05. Мої рішення: РЛ-1 — (а), доросла норма до 18 років без статусу, з позначкою; РЛ-2 — (а), значення, позначка й значення для обох боків; РЛ-3 — (а), відмова. Звіт HTML/PDF (крок 6 етапу 2) і нові правила для Ar з одним контуром поки не роби. Після кожної знахідки онови claude/ceph-analysis.md.
```

### Б10. Продовження (25.11.2026)

```text
продовжуй
```

### Б11. Запит на цей пакет (04.12.2026)

```text
Мені потрібно витягти з цього чату все цінне, щоб відтворити роботу в нових проєктах і чатах без доступу до цієї історії.

Пройди всю розмову від першого повідомлення до останнього, разом із файлами й артефактами. Якщо частина ранньої історії тобі недоступна або стиснута, прямо скажи, чого саме ти не бачиш.

ПРАВИЛА
- Лише конкретика з цього чату, без загальних порад і без вигадок.
- Біля рішень і фактів став позначку: [ВИРІШЕНО] — я підтвердив; [ПРОПОЗИЦІЯ] — ти пропонував, але я прямо не підтвердив; [ПЕРЕВІРИТИ] — є сумнів.
- Якщо щось змінювалося кілька разів, бери тільки останню погоджену версію.
- Готові тексти, шаблони, таблиці, код і промпти копіюй повністю, дослівно, без скорочень.
- Паролі, API-ключі й персональні дані клієнтів заміни на [ПРИХОВАНО].
- Пиши українською. Готові тексти, код і терміни лишай мовою оригіналу.

БЛОКИ ПАКЕТА
1. ПАСПОРТ: мета проєкту, контекст, обмеження, поточний стан, які інструменти й підключення ми використовували.
2. ІНСТРУКЦІЇ ПРОЄКТУ: те, що має діяти в кожному новому чаті (роль асистента, контекст, правила, тон, формат відповідей). Врахуй усі мої правки й зауваження з цього чату. Процедури сюди не пиши, бо вони йдуть у скіли. Обсяг до однієї сторінки, у вигляді, готовому до вставки.
3. СКІЛИ: кожну процедуру, яку ми повторювали або яку варто повторювати (як ми щось рахуємо, пишемо, перевіряємо, оформлюємо), опиши окремим файлом SKILL.md такого вигляду:
---
name: коротка назва латиницею, малими літерами, через дефіс
description: 1–2 речення про те, що робить скіл і коли його застосовувати (тими словами, якими я зазвичай про це прошу)
---
Далі йдуть покрокова інструкція, критерії якості, приклад «вхід → результат» і перелік шаблонів чи файлів, які треба покласти поруч.
4. БАЗА ЗНАНЬ: факти, цифри, параметри, джерела; рішення з обґрунтуванням, а також що ми відкинули і чому.
5. ГОТОВІ МАТЕРІАЛИ: фінальні версії всього, що ми створили, включно з промптами, які добре спрацювали.
6. УРОКИ: що не спрацювало, помилки й пастки, яких варто уникати.
7. ВІДКРИТІ ПИТАННЯ І НАСТУПНІ КРОКИ.
8. СТАРТОВЕ ПОВІДОМЛЕННЯ: короткий текст, який я вставлю першим у новий чат, щоб продовжити з того самого місця.

ФОРМАТ
Спершу дай зміст, тобто що знайшов по кожному блоку. Потім сам пакет. Якщо вмієш створювати файли, зроби кожен блок окремим .md, кожен скіл окремою папкою з SKILL.md і збери все в один zip. Якщо ні, дай кожен блок в окремому блоці коду. Якщо все не влазить в одну відповідь, зупинись на межі блоку і напиши: «Напиши ДАЛІ».
```
