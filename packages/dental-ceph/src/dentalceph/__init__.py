"""dental-ceph — lateral cephalogram analysis for Treatment planning OS.

Decision support only: every landmark and every conclusion is shown to the clinician, who can
correct it; confirmations are logged.  Clinical content (landmark definitions, analyses, norms,
interpretation rules) lives in the YAML files of ``configs/``, never in code.
"""

__version__ = "0.11.0.dev29"
SCHEMA_VERSION = "1.21"

DISCLAIMER_UK = (
    "Результат для підтвердження лікарем. Модуль — підтримка рішень: кожну точку й кожен висновок "
    "лікар бачить і може виправити; без підтвердження результат має статус «автоматично, не перевірено»."
)
