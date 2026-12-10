# Lens specification — implantology and augmentation: the diagnostic inputs of an implant site

One page, before code (brief 6; `docs/phase5.md`, section 11). Recorded as decision Д-211 under the user's standing
instruction of 2026-11-30; the user may change any line. Brief 6: «Імплантологія. Ділянки відсутніх зубів: висота й
ширина кістки, відстань до нижньощелепного каналу й дна пазухи, сусідні корені (КПКТ); простір, антагоністи, слизова
(скан; товщина м'яких тканин — скан + КПКТ); положення майбутньої коронки з цільового стану як орієнтир протетичного
простору. Осі, діаметра й довжини імплантата платформа не пропонує. Чого лінза не оцінює, вона називає прямо (наприклад,
щільність кістки: КПКТ не дає одиниць Гаунсфілда). Запаси й вердикти — лише після затвердження порогів.» and «Аугментація.
Геометрія дефекту гребеня відносно протетично обґрунтованого положення коронки, анатомія пазухи, об'єм дефіциту, м'які
тканини. Класифікації й пороги — [PARAM] з джерелом; без них лінза дає лише виміри.» Р-5 makes them one step: one lens.

The lens gives these as the modules give them: it proposes no implant, axis, diameter or length, no graft and no
classification of a ridge or a defect, and recommends no treatment; it measures nothing and compares nothing with a
number of its own. A site's point, its crest point, a root's closest point and a ridge's crest line are a planner's
input, never a value a clinician reads: said as given or not. Its draft problem list holds what `docs/phase5.md`,
section 3 allows - today «немає затверджених правил». Its layers of the scene: the bone, the teeth with their roots, the
canal and the sinus where the scene has them.

| No. | Question (brief 6) | Findings that answer it (module: its keys) | Not assessed when | Norm and its source |
| --- | --- | --- | --- | --- |
| I-1 | Sites of missing teeth: bone height and width, distance to the canal and the sinus floor | dental-ct, per site of a missing tooth (`structures.implant_sites`, its number the missing tooth's, in its numbering): its state as dental-ct writes it (a site, an implant present, no bone found under it), the space between its neighbours' crowns (`mesiodistal_space_mm`: none at the end of a row), the bone's height (`bone_height_mm`), the ridge's width at each of its levels below the crest (`ridge_width_mm.<level>`), the distance from the crest to the canal (lower) or the sinus floor (upper) with its own reasons and suspicion, its verdict `available_length_mm` as it stands with what limits it and the margin it took; a tooth dental-ct says is missing with no site in its table said (its own two tables compared); a site's points never read | no CBCT, or no analysis; a jaw outside the CBCT (said, Д-200); the result withheld or blocked; the study's stage or age not declared; a site with a number dental-ct withholds; dental-ct's own reasons (the canal or the sinus not found: `not_found:…`); a gap below its `implant_min_space_mm` it takes as no site, a third molar's place outside its scope (`implant_site_to_position`) - its own technical parameters | dental-ct's parameters, pending (`implant_canal_margin_mm`, `implant_sinus_margin_mm`; technical: `ridge_width_levels_mm`, `implant_min_space_mm`) |
| I-2 | Neighbouring roots | dental-ct, per tooth: its angulation, inclination and tilt and its root's distance to the canal or the sinus of its side with its apex's (`structures.sinus_canal`: `min_root_distance_mm`, `apex_distance_mm`, its suspicion, its verdict `relation` as it stands) - the clinician reads a site's neighbours by their numbers: dental-ct does not name the teeth a site lies between (request ЗК-32) | as I-1; dental-ct's scope (upper teeth from its `sinus_from_position`, lower from its `canal_from_position`) | dental-ct's, pending (`sinus_contact_mm`, `sinus_close_mm`, `canal_contact_mm`, `canal_close_mm`) |
| I-3 | Space, antagonists, mucosa (scan) | dental-seg, per arch: whether it is edentulous (none, partial, complete) and its saddles - each edentulous span from site to site with its length as it measures it; per tooth its restoration (an implant crown, a pontic…) and the objects on it by type (a scan body, a healing abutment, an implant abutment…); its occlusion as it gives it (none from a document of one arch: its own reason) - an antagonist is never read from a tooth number alone; the mucosa's thickness: no module measures it (a value from the scan and the CBCT together would be a new requirement: not in v1) | no scan of the jaw (said once, Д-200), or no result of dental-seg for it; the study's stage or age not declared; dental-seg's own null reasons | none |
| I-4 | The future crown's position from the target state | not in v1: the target state is not in the case (brief 7: block 3 of `dental-plan`) | - | - |
| I-5 | Ridge defect and deficit (augmentation) | not in v1: the defect's geometry relative to a prosthetically driven crown position needs that position (the target state), and no module measures a defect's volume; the ridge's measurements the modules give are I-1's and I-3's - without classifications and thresholds with their sources, the lens gives measurements only | - | - |
| I-6 | Sinus anatomy (augmentation) | dental-ct: the residual bone below the sinus at each upper site (I-1's `crest_to_sinus_floor_mm`), the upper roots' distance to the sinus (I-2's), whether its segmentation found each sinus (`not_found:sinus_<side>`); the sinus's septa, membrane and volume: no module gives them (not in v1); bone density in Hounsfield units: a CBCT gives none (not in v1, said) | as I-1 | as I-1 and I-2 |

Everywhere, as lenses 1-3: a value shown carries its module's words, its review state, its study's day and link level
and «не валідовано — не для клінічних рішень»; a block of a module stays a block; a value held back is counted, never
shown; a tooth, a site or a pair of teeth is shown by its numbers only with the declarations of its study and never by a
number dental-ct withholds. A verdict enters the draft list only with a result dental-ct's own flags raise (`flagged`,
Д-199): a root's relation `contact` or a possible contact (its flags `sinus_contact`, `canal_contact`,
`*_possible_contact`); an implant site's available length none (no flag of its own). One lens is shown at a time: an
entry is taken only on the lens shown to that person.
