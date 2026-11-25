"""dental-tmj-mri: TMJ MRI analysis for clinical decision support (research use only).

The module never makes a diagnosis: every output is a structured finding with its
evidence, confidence and the rule that produced it, for the clinician to accept or reject.
"""

# 0.<newest ADR>.<release since it>: the minor number is the newest ADR of docs/adr, raised with
# the commit that adds an ADR; the last number counts the releases since that ADR that change
# what the module writes or reads (audit of 2026-11-18, P3-09: 0.1.0 from stage 0 to ADR-0024
# could not tell the states of the code apart). The commit itself is software.git_sha.
__version__ = "0.24.1"

INTENDED_USE = "Research use only — not for clinical decision-making"
DISCLAIMER_UK = "Результат автоматичного аналізу. Висновок формує лікар."
DISCLAIMER_EN = "Automated analysis result. The conclusion is made by the clinician."
# Fixed block on every report (decision 2026-10-31, item 7): static text, not a computed trigger.
OUT_OF_SCOPE_UK = ("Поза межами оцінки модуля: пухлини, інфекція, переломи, синовіальний хондроматоз, "
                   "запальні артропатії, позасуглобові знахідки — потрібне читання всього дослідження "
                   "рентгенологом.")
# Fixed block on every report (decision 2026-11-09, residual risk of H3): the side comes from the
# image headers, and a mirror the same for the whole study is seen by no check.
LATERALITY_NOTICE_UK = "Бік визначено за заголовками зображень."
LATERALITY_NOTICE_EN = "The side is determined from the image headers."
OUT_OF_SCOPE_EN = ("Outside the module's assessment: tumours, infection, fractures, synovial chondromatosis, "
                   "inflammatory arthropathies, extra-articular findings — the whole study must be read by a "
                   "radiologist.")
