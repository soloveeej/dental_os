"""The one table from dental-seg 2.0 label codes down to aligner-seg v1 labels (OUT-06; audit P1-07).

``dentalseg.document`` uses it for every v1 view (``v1_code``, ``to_v1_labels``) and
``docs/phase0/tools/build_schema.py`` writes the ``v1_code`` column of ``schemas/label_codes.csv`` from it, so the code
and the table cannot drift apart; ``tests/dentalseg/test_ds_v1map.py`` checks every code of the CSV against it and
pins the rule itself. Pure Python: the build tool imports it without the package's dependencies.

v1 knows gingiva (0), the teeth by their FDI code and 99, which never trains (IGNORE). The 2.0 regions base, palate,
soft tissue and torus become gingiva, as main_v1 was trained (base -> gingiva); the artifact, the
supernumerary teeth (200 + the nearest permanent position) and unknown vertices (255) become 99, so that none of
them ever trains - an artifact must never train as gingiva (OUT-06).
"""

from __future__ import annotations

V1_IGNORE = 99
V1_DOWN = {100: 0, 101: 0, 102: 0, 104: 0, 103: V1_IGNORE, 255: V1_IGNORE}
SUPERNUMERARY = range(200, 255)          # 200 + permanent position; 255 is "unknown"


def v1_code(code: int) -> int:
    """The v1 label of one 2.0 code; teeth, gingiva and 99 keep their code."""
    code = int(code)
    if code in V1_DOWN:
        return V1_DOWN[code]
    return V1_IGNORE if code in SUPERNUMERARY else code
