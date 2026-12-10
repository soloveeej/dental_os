"""Round 4 of the stages 2-3 texts (third recheck m-C, m-2, m-1, m-7): README, hazards H04/H35, the docstring of
fusion.handedness.  usage: s2r4_docs.py <package dir>"""
import csv
import io
import sys
from pathlib import Path

PKG = Path(sys.argv[1])


def patch(rel, pairs):
    p = PKG / rel
    s = p.read_text(encoding="utf-8")
    for a, b in pairs:
        assert s.count(a) == 1, (rel, a[:100], s.count(a))
        s = s.replace(a, b)
    p.write_text(s, encoding="utf-8")


patch("src/dentalct/fusion.py", [(
    '''    export of a mouth looks like - stays ``mirrored_copy_fits_better``.  Not told apart (hazards H04, H35; second
    recheck of stages 2-3, m-6): the CBCT lacks a tooth on one side and the scan as taken lacks its partner on the
    other (no 14 on the CBCT, no 24 in the scan), and every other CBCT tooth the scan lacks is missing from it on both
    sides - mirrored, such a scan lacks no CBCT tooth whose partner it holds, and its gap lies where the CBCT's does:
    it fits as given.  ``given_fits_better`` says there is no sign of mirroring, never that the side was verified."""''',
    '''    export of a mouth looks like - stays ``mirrored_copy_fits_better``.  Not told apart (hazards H04, H35; second and
    third recheck of stages 2-3, m-6, m-C): every tooth that both the CBCT and the scan as taken hold has its partner
    in the scan - mirrored, such a scan lacks no CBCT tooth whose partner it holds, so the sets say nothing - and the
    mirrored scan's gap lies where the CBCT's does (no 14 on the CBCT, no 24 in the scan): it fits as given.
    ``given_fits_better`` says there is no sign of mirroring, never that the side was verified."""''')])

patch("README.md", [(
    '''    експорт), — `possibly_mirrored`. Відоме обмеження: коли на КПКТ немає зуба з одного боку, а в скані — його пари з
    другого (на КПКТ немає 14, у скані — 24), і кожен інший зуб КПКТ, якого немає в скані, відсутній у скані з обох
    боків, дзеркальний скан перевірка від правильного не відрізняє — «ознак немає» (H04, H35; друга повторна перевірка,
    m-6); зміну номерів, підтверджену в щелепі, сторону якої перший прохід злиття (ще без аналізу) не визначив, звіт
    називає за журналом, навіть коли остаточне злиття ознак не бачить (m-2);''',
    '''    експорт), — `possibly_mirrored`. Відоме обмеження: коли кожен зуб, що є і на КПКТ, і в скані (як його знято), має
    в скані й пару з другого боку — правило наборів тоді мовчить, — а прогалина дзеркального скану лягає туди ж, де
    прогалина КПКТ (на КПКТ немає 14, у скані — 24), дзеркальний скан перевірка від правильного не відрізняє — «ознак
    немає» (H04, H35; друга й третя повторні перевірки, m-6, m-C); зміну номерів, підтверджену в щелепі, сторону якої
    перший прохід злиття (ще без аналізу) не визначив, звіт називає за журналом, навіть коли остаточне злиття ознак не
    бачить (m-2);'''), (
    '''    теці вона лишається, а консоль і `meshes` кажуть, чого запис не знає (друга повторна перевірка, S-1, m-1, m-3, m-4);''',
    '''    теці вона лишається, а консоль і `meshes` кажуть, чого запис не знає (друга повторна перевірка, S-1, m-1, m-3, m-4);
    кожна застосована перенумерація видаляє меші дослідження з номерами до неї (у теці виходу, перенумерованої карти й
    predict); тека тримає одну перенумерацію: перенумеровану карту не аналізують і не перенумеровують у теку, де лежить
    інша, а карту без журналу не перенумеровують далі — відмова з поясненням; ID лікаря в консоль не виходить (третя
    повторна перевірка, S-A, m-A, m-B, m-D);''')])

# hazards: the csv module's round trip of the file as it is gives the same bytes (CRLF, a BOM)
hz = PKG / "docs/ct-analysis/phase3-hazards.csv"
raw = hz.read_bytes()
bom = raw.startswith(b"\xef\xbb\xbf")
rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
buf = io.StringIO(newline="")
csv.writer(buf, lineterminator="\r\n").writerows(rows)
assert (("﻿" if bom else "") + buf.getvalue()).encode("utf-8") == raw
i = rows[0].index("residual_risk")
old4 = ("Залишковий випадок злиття: на КПКТ немає зуба з одного боку (14 — сегментація не знайшла чи коронку на "
        "імплантаті поставлено після КПКТ), а в скані — його пари з другого (24), і кожен інший зуб КПКТ, якого немає в "
        "скані, відсутній у скані з обох боків; дзеркальний скан тоді не має жодного зуба КПКТ, пару якого він має, а "
        "його прогалина лягає туди ж, де прогалина КПКТ, — перевірка не відрізняє його від правильного («ознак "
        "дзеркальності немає»); правило на наборах зубів цього не розрізнить (повторна перевірка етапів 2–3, N1; друга "
        "повторна перевірка, m-6)")
new4 = ("Залишковий випадок злиття: кожен зуб, що є і на КПКТ, і в скані (як його знято), має в скані й пару з другого "
        "боку — правило наборів тоді мовчить, — а прогалина дзеркального скану лягає туди ж, де прогалина КПКТ (на КПКТ "
        "немає 14 — сегментація не знайшла чи коронку на імплантаті поставлено після КПКТ, — а в скані немає 24): "
        "перевірка не відрізняє дзеркальний скан від правильного («ознак дзеркальності немає»); правило на наборах зубів "
        "цього не розрізнить (повторна перевірка етапів 2–3, N1; друга й третя, m-6, m-C)")
old35 = ("відомий залишковий випадок дзеркального скану — як у H04 (на КПКТ немає зуба з одного боку, у скані — його "
         "пари з другого, інші зуби КПКТ, яких немає в скані, відсутні в ньому з обох боків)")
new35 = ("відомий залишковий випадок дзеркального скану — як у H04 (кожен зуб, що є і на КПКТ, і в скані, має в скані "
         "пару, а прогалина дзеркального скану лягає на прогалину КПКТ)")
done = 0
for r in rows:
    if r and r[0] == "H04":
        assert r[i].count(old4) == 1
        r[i] = r[i].replace(old4, new4)
        done += 1
    elif r and r[0] == "H35":
        assert r[i].count(old35) == 1
        r[i] = r[i].replace(old35, new35)
        done += 1
assert done == 2
buf = io.StringIO(newline="")
csv.writer(buf, lineterminator="\r\n").writerows(rows)
hz.write_bytes((("﻿" if bom else "") + buf.getvalue()).encode("utf-8"))
print("ok")
