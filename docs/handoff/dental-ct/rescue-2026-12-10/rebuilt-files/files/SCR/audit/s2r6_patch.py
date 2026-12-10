"""Round 6 of stages 2-3 (fifth recheck - ready for main; its minor items): a three-step chain's intermediate maps
(ME1, ME2), the console of a renumbering with no meshes (MF2), the later-renumbering refusal's wording, texts that
claimed more than the code (the three folders, the empty folder), m-G and m-H in what is open.
usage: s2r6_patch.py <package dir>"""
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


patch("src/dentalct/cli.py", [
    ('''        raise SystemExit(f"error: this folder holds a later renumbering of this map (event {other}, "
                         "<ID>_renumbering.json): its renumbered map and journal would go - analyse the later "
                         "renumbered map, or this one into a folder of its own (fourth recheck of stages 2-3, m-E)")''',
     '''        raise SystemExit(f"error: this folder holds a later renumbering of this map (event {other}, "
                         "<ID>_renumbering.json): an analysis of this map here would lie beside it with other numbers "
                         "- analyse the later renumbered map, or this one into a folder of its own (fourth recheck of "
                         "stages 2-3, m-E)")'''),
    ('''    out.mkdir(parents=True, exist_ok=True)        # after the refusals: a refused run leaves no folder behind
''', '''    # after the refusals of a renumbered map (m-A, m-B, m-E): they leave no folder behind; a confirmed renumbering
    # refused after its first pass (one that would merge two teeth, say) leaves this folder, empty (fifth recheck)
    out.mkdir(parents=True, exist_ok=True)
'''),
])
patch("README.md", [(
    '''    повторна перевірка, S-A, m-A, m-B, m-D); проміжна карта ланцюжка (копія, знята між двома перенумераціями) — теж
    перенумерована: запис — ланцюжок до неї, а в теку ланцюжка її не аналізують; консоль каже, з яких тек прибрано
    меші і що меші, записані деінде, мають номери до перенумерації; відмовлений прогін теки виходу не створює
    (четверта повторна перевірка, m-E, m-F);''',
    '''    повторна перевірка, S-A, m-A, m-B, m-D); проміжна карта ланцюжка (копія, знята між двома перенумераціями) — теж
    перенумерована, коли журнал ланцюжка лежить у теці виходу, теці карти чи теці predict: запис — ланцюжок до неї, а
    в теку ланцюжка її не аналізують; консоль каже, з яких тек прибрано меші і що меші, записані деінде, мають номери
    до перенумерації; відмови m-A, m-B і m-E теки виходу не створюють (четверта й п'ята повторні перевірки, m-E, m-F,
    m-G);''')])

section = """
## П'ята повторна перевірка (той самий агент, лише читання)

Перевірка виправлень на `0221639`: обидві умови посадки виконано (m-E — зонд R5, обидві половини; MJ3 — крок
перенумерації Q2 у тесті); m-F, тека відмовленого прогону й шість вцілілих мутантів четвертої перевірки — виправлено й
закріплено; нові дрібні m-G і m-H, два косметичні, три прогалини тестів (ME1, ME2, MF2); висновок — **«готово до
main»**. Звіт — у доказах (`recheck-5.md`), мутанти рецензента — `reviewer-mutants-recheck-5.*`.

| № | Зауваження п'ятої повторної перевірки | Що зроблено |
|---|---|---|
| m-G | Проміжну карту впізнають, лише коли журнал ланцюжка лежить в одній із трьох тек (виходу, копії, predict): ланцюжок, зроблений у q, і копія його проміжної карти в c — у c вона «не перенумерована»; README каже ширше | README каже точну умову; випадок — у «Відкритому» (поруч із перейменованою копією після блоку). Зберігати в позначці predict кожен дайджест ланцюжка — ні (рішення разом із m-H) |
| m-H | Гілка з проміжної копії стає невидимою, коли основний ланцюжок прибрано (аналізом карти predict у p): позначку predict знято, хоча карта гілки її досі заступає; `meshes` бере карту predict, аналіз карти predict деінде попередження N8 не дає | у «Відкритому»: записувати події гілок у позначці predict чи відмовляти дальшій перенумерації проміжної копії — рішення |
| косметичне | Відмова «пізніша перенумерація» казала, що карта й журнал теки «зникнуть» (після m-E вони лишились би поруч з аналізом інших номерів); перенумерація, відмовлена після першого проходу (напр. злиття двох зубів), лишає порожню нову теку — README казав ширше | повідомлення: «аналіз цієї карти тут лежав би поруч з нею з іншими номерами»; README і коментар кажуть, які відмови теки не створюють (m-A, m-B, m-E) |
| мутанти | Вижили ME1 (збіг лише з найновішим записом `earlier`), ME2 (ланцюжок до карти без старших записів) — важать для ланцюжків із трьох і більше перенумерацій; MF2 (консоль каже про прибрані меші, коли їх не було) | тест із трьох перенумерацій і копіями обох проміжних карт; перша перенумерація без мешів — консоль не каже, що щось прибрано (`test_each_intermediate_map_of_a_three_step_chain_carries_the_chain_up_to_it`) |
"""
patch("docs/reviews/2026-11-18-audit-stages2-3.md", [
    ("\n## Мутанти автора\n", section + "\n## Мутанти автора\n"),
    ('''- Копія проміжної карти ланцюжка, перенумерована в іншій теці, починає свою гілку: журнал тієї теки тримає зміни до
  неї, а позначка predict лишається на пізнішій перенумерації ланцюжка (четверта повторна перевірка, m-E).''',
     '''- Копія проміжної карти ланцюжка, перенумерована в іншій теці, починає свою гілку: журнал тієї теки тримає зміни до
  неї, а позначка predict лишається на пізнішій перенумерації ланцюжка (четверта повторна перевірка, m-E). Коли
  основний ланцюжок прибрано (аналізом карти predict у її теці), позначку знято, хоча карта гілки досі заступає карту
  predict: `meshes` бере карту predict, а аналіз її деінде попередження N8 не дає (п'ята, m-H). Записувати події гілок
  у позначці predict чи відмовляти дальшій перенумерації проміжної копії — рішення.
- Проміжну карту впізнають лише тоді, коли журнал її ланцюжка лежить у теці виходу, теці самої карти чи теці predict:
  копія проміжної карти ланцюжка, зробленого в іншій теці (q), проаналізована в третю, — «не перенумерована» (п'ята
  повторна перевірка, m-G; разом із m-H).
- Перенумерація, відмовлена після першого проходу злиття (зміна, що злила б два зуби), лишає нову теку виходу
  порожньою (п'ята повторна перевірка, косметичне).'''),
])

t = PKG / "tests/test_audit_17_11_recheck.py"
s = t.read_text(encoding="utf-8")
s = s.rstrip("\n") + '''


def test_each_intermediate_map_of_a_three_step_chain_carries_the_chain_up_to_it(tmp_path, monkeypatch, permanent,
                                                                                 capsys):
    """Fifth recheck, mutants ME1, ME2, MF2: three renumberings in p (12:13,13:12, 22:23,23:22, 32:33,33:32), a copy of
    the map after the first and one after the second.  The first copy is the first renumbering, matched with the older
    of the journal's earlier entries; the second is the second renumbering with the first as its earlier one.  The
    first renumbering, with no meshes anywhere, says that meshes written elsewhere keep the old numbers - and claims no
    removal."""
    from dentalct import cli

    table = {12: 13, 13: 12, 22: 23, 23: 22, 32: 33, 33: 32}

    class Ph:
        hu, labels = permanent.hu, _relabel(permanent.labels, lambda a: np.vectorize(
            lambda v: table.get(int(v), int(v)), otypes=[a.dtype])(a))

    _fake_model(Ph, monkeypatch)
    (tmp_path / "in").mkdir()
    inp = _write_input(permanent, tmp_path / "in", "040Y")
    write_ios_crowns(ios_crowns(permanent), tmp_path / "scans", "ABCDEFGH")
    p = tmp_path / "p"
    assert cli.main(["predict", str(inp), "--model", "x", "--out", str(p), "--no-postprocess"]) == 0
    image = p / "ABCDEFGH_cbct_image.nii.gz"
    ren, journal = p / "ABCDEFGH_cbct_labels_scan_numbering.nii.gz", p / "ABCDEFGH_cbct_renumbering.json"
    base = ["analyze", "--image", str(image), "--out", str(p), "--no-figures", "--scan", str(tmp_path / "scans")]
    events, copies = [], []
    for k, (change, by) in enumerate((("12:13,13:12", "DOCTORONE"), ("22:23,23:22", "DOCTORTWO"),
                                      ("32:33,33:32", "DOCTORTHREE"))):
        capsys.readouterr()
        assert cli.main(base + ["--labels", str(ren if k else p / "ABCDEFGH_cbct_labels.nii.gz"),
                                "--confirm-renumbering", change, "--by", by]) == 0
        console = capsys.readouterr().out
        if k == 0:                                           # no meshes yet: nothing removed, and none claimed (MF2)
            assert "removed from meshes/" not in console and "meshes written anywhere else keep" in console
        events.append(json.loads(journal.read_text(encoding="utf-8"))["event_id"])
        if k < 2:
            copies.append(tmp_path / f"copy{k + 1}")
            copies[-1].mkdir()
            shutil.copy(ren, copies[-1] / "ABCDEFGH_cbct_labels.nii.gz")
    assert [e["event_id"] for e in json.loads(journal.read_text(encoding="utf-8"))["earlier"]] == events[1::-1]
    records = []
    for c in copies:
        assert cli.main(["analyze", "--image", str(image), "--labels", str(c / "ABCDEFGH_cbct_labels.nii.gz"), "--out",
                         str(c), "--no-figures"]) == 0
        inputs = _analysis(c)["provenance"]["inputs"]
        assert inputs["labels_renumbered_from_scan"] is True, c.name
        records.append(inputs["renumbering"])
    first, second = records
    assert first["event_id"] == events[0] and first["changes"] == [[12, 13], [13, 12]] and "earlier" not in first
    assert second["event_id"] == events[1] and second["changes"] == [[22, 23], [23, 22]]        # ME1: the older one
    assert [e["event_id"] for e in second["earlier"]] == [events[0]]                             # ME2: its prefix
    assert "DOCTORONE" not in json.dumps(records) and "DOCTORTWO" not in json.dumps(records)
'''
t.write_text(s + "\n", encoding="utf-8")
print("ok")
