"""Reason-code dictionary (section 2.4). The assembly script checks it against the schema regex both ways.

Each entry: code -> (when it is used, requirement, report text uk, report text en).
Prefixed codes end with ':' and take a suffix (parameter name, input id, structure, check, kind, plugin).
"""
REASONS = {
    "below_resolution": (
        "товщина чи відстань менша за межу роздільності", "R-MEAS-02",
        "не визначено (нижче межі роздільності)", "not determined (below resolution limit)"),
    "cej_not_found": (
        "ЕЦМ за емаллю не знайдено, впевненість низька або ЕЦМ закрито; також у запасного ЕЦМ", "R-LMK-01",
        "не визначено (ЕЦМ не знайдено)", "not determined (CEJ not found)"),
    "restoration_covers_cej": (
        "коронка чи реставрація закриває ЕЦМ; іде разом із `cej_not_found`", "R-LMK-01, R-PER-01",
        "не визначено (ЕЦМ під реставрацією)", "not determined (CEJ covered by a restoration)"),
    "mixed_dentition": (
        "тимчасовий чи змінний прикус: блок за правилом 3.6", "R-QA-08",
        "не оцінено (модель без тимчасових класів)", "not assessed (model has no primary-tooth classes)"),
    "out_of_fov": (
        "структура чи ділянка поза полем зору", "R-QA-06",
        "не оцінено (поза полем зору)", "not assessed (outside the field of view)"),
    "truncated": (
        "структуру обрізано краєм поля зору", "R-QA-06",
        "обмежено (обрізано краєм поля зору)", "limited (cut by the edge of the field of view)"),
    "metal_artifact": (
        "ділянка з металевим артефактом", "R-QA-05",
        "обмежено або не оцінено (металевий артефакт)", "limited or not assessed (metal artefact)"),
    "qa_rejected": (
        "знімок відхилено QA-брамою", "R-QA-14",
        "не оцінено (знімок відхилено контролем якості)", "not assessed (scan rejected by quality control)"),
    "modality_mdct": (
        "МСКТ у v1: без claims", "R-QA-13",
        "обмежено (МСКТ: у цій версії без клінічних тверджень)", "limited (MDCT: no clinical claims in this version)"),
    "low_confidence": (
        "впевненість моделі чи алгоритму нижча за поріг (поріг — захисний параметр) або інтервал виміру перетинає поріг вердикту",
        "R-GEN-02, R-FND-06",
        "обмежено або не оцінено (низька впевненість)", "limited or not assessed (low confidence)"),
    "uncertainty_uncalibrated": (
        "інтервал чи ймовірність не калібровано: у клінічному режимі значення не показується, у режимі `research` — з позначкою",
        "R-MEAS-03, R-FND-06",
        "не оцінено (невизначеність ще не калібровано)", "not assessed (uncertainty not yet calibrated)"),
    "review_rejected": (
        "лікар відхилив значення чи знахідку", "R-REV-01",
        "відхилено лікарем", "rejected by the reviewing clinician"),
    "migrated_from_v0": (
        "значення перенесено з виходу v0 (`limited`): воно не має інтервалу й перевірки v1", "R-EXP-07",
        "обмежено (перенесено з v0)", "limited (migrated from v0)"),
    "no_v3_counterpart": (
        "ключ v0 не має відповідника у v3 (`not_assessed`)", "R-EXP-07",
        "не оцінено (немає відповідника у v1)", "not assessed (no counterpart in v1)"),
    "awaiting_review": (
        "етап перевірки лікарем ще не відбувся (маніфест запуску)", "R-REV-01",
        "очікує перевірки лікарем", "awaiting review by the clinician"),
    "research_only": (
        "функція працює лише в режимі `research`", "R-GEN-10",
        "лише для дослідження", "research use only"),
    "orientation_unconfirmed": (
        "анатомічна орієнтація суперечить заголовку; до підтвердження лікарем", "R-QA-04",
        "не оцінено (орієнтацію знімка не підтверджено)", "not assessed (scan orientation not confirmed)"),
    "ray_limit": (
        "промінь товщини кістки закінчився в кістці: значення — нижня межа (аудит 17.11.2026, P3-01)", "R-MEAS-01",
        "обмежено (не менше — промінь закінчився в кістці)", "limited (at least - the ray ended inside bone)"),
    "possibly_mirrored": (
        "дзеркальна копія скану IOS (ліво-право, номери на другий бік) лягає на КПКТ краще, ніж сам скан, на більше "
        "за власну похибку коронок, або dental-seg позначив скан можливо дзеркальним (аудит 17.11.2026, P1-03; "
        "небезпеки H04, H35)", "R-FUS-05",
        "обмежено (скан може бути дзеркальним — його дзеркальна копія лягає краще або так каже dental-seg)",
        "limited (the scan may be mirrored - its mirrored copy fits better, or dental-seg says so)"),
    "handedness_undetermined": (
        "скан і його дзеркальна копія лягають на КПКТ однаково в межах власної похибки коронок (майже симетрична "
        "дуга), копія не реєструється чи немає коронки, яку можна порівняти: не визначено, чи скан не дзеркальний "
        "(огляд етапів 2-3 аудиту 17.11.2026)",
        "R-FUS-05", "обмежено (не визначено, чи скан не дзеркальний)",
        "limited (whether the scan is mirrored cannot be told)"),
    "contact_in_bone": (
        "точка контакту двох коронок лежить у кістці: гребеня під нею немає (повний прогін етапу 6 аудиту "
        "17.11.2026)", "R-PER-03",
        "не визначено (контакт коронок лежить у кістці)", "not determined (the crowns' contact lies in bone)"),
    "crest_not_found": (
        "на шляху від контакту до коренів (walk_mm) кістки немає: відстань до гребеня не визначено (повний прогін "
        "етапу 6 аудиту 17.11.2026)", "R-PER-03",
        "не визначено (міжзубного гребеня під контактом не знайдено)",
        "not determined (no interdental crest found below the contact)"),
    "walk_in_root": (
        "шлях від контакту до коренів (уздовж нормалі до оклюзійної площини) знову входить у зуб, не дійшовши кістки: "
        "він іде коренем, а не міжзубною перегородкою (огляд етапу 6 аудиту 17.11.2026, M4)", "R-PER-03",
        "не визначено (шлях від контакту до гребеня проходить коренем)",
        "not determined (the walk from the contact to the crest runs through a root)"),
    "other_tooth_between": (
        "між двома коронками пари лежить інший зуб (напр. затриманий молочний): контакту цієї пари немає, проміжок, "
        "відстань до гребеня й ризик сосочка не визначено (огляд етапу 6 аудиту 17.11.2026, S1)", "R-PER-03",
        "не визначено (між коронками інший зуб)", "not determined (another tooth lies between the crowns)"),
    "no_contact": (
        "між коронками двох сусідніх зубів за цієї роздільності видно проміжок (не нижче межі розрізнення), тож "
        "точки контакту немає - відстані від контакту до гребеня (Tarnow - для зубів у контакті) і ризику сосочка не "
        "оцінено (повторна перевірка етапу 6 аудиту 17.11.2026, N1; друга - формулювання)", "R-PER-03",
        "не оцінено (між коронками за цієї роздільності видно проміжок — точки контакту немає)",
        "not assessed (a gap between the crowns is seen at this resolution - no contact point)"),
    "no_scan": (
        "функція потребує скану IOS, а його немає", "R-FUS-01, R-LMK-05",
        "не оцінено (немає внутрішньоротового скану)", "not assessed (no intra-oral scan)"),
    "not_in_release": (
        "функцію не реалізовано в цьому випуску (Tier 2 чи 3)", "R-RAD-02",
        "не оцінюється в цій версії", "not assessed in this version"),
    "not_in_request": (
        "розділ не відповідає клінічному питанню (статус `not_requested`)", "R-REP-03",
        "не запитано", "not requested"),
    "param_pending:": (
        "параметр (поріг, норма, запас) не затверджено; суфікс — назва параметра. Наслідок — за видом (розділ 2.5): "
        "вердикт вимкнено; захисний параметр діє зі стартовим значенням; оцінка моделі — `limited`", "R-GEN-03",
        "параметр «…» ще не затверджено", "parameter '…' not yet approved"),
    "dependency:": (
        "вхід виміру не оцінено чи обмежено; суфікс — ID входу", "R-MEAS-08",
        "не оцінено (залежить від «…»)", "not assessed (depends on '…')"),
    "no_class:": (
        "у моделі немає класу структури; суфікс — структура", "R-QA-06, R-SEG-05",
        "не оцінено (модель не має класу «…»)", "not assessed (model has no class for '…')"),
    "not_found:": (
        "клас є в моделі, але структури немає в сегментації цього знімка (канал, пазуха); суфікс — структура "
        "(аудит 17.11.2026, P1-05; небезпека H01)", "R-QA-06, R-SEG-05",
        "не оцінено («…» не знайдено в сегментації)", "not assessed ('…' not found in the segmentation)"),
    "qa_limited:": (
        "обмеження QA; суфікс — ID перевірки (QA05 тощо)", "R-QA-14",
        "обмежено (контроль якості: …)", "limited (quality control: …)"),
    "ood:": (
        "поза навчальним розподілом; суфікс — device, voxel, age, edentulous, metal, modality", "R-QA-15",
        "обмежено або не оцінено (поза навчальними даними: …)", "limited or not assessed (outside training data: …)"),
    "plugin_error:": (
        "помилка плагіна; суфікс — назва плагіна", "R-PLG-01",
        "не оцінено (помилка модуля «…»)", "not assessed (module '…' failed)"),
}
