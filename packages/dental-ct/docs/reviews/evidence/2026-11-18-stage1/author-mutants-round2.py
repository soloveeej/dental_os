"""Round 2 of the stage-1 gate: the recheck's 53 code and text mutants (anchors moved to the fixed texts) against
tests/test_data_transfer_texts.py of a scratch copy; default run first, then with DENTALCT_DCMJS (Node core test and
the browser page test)."""
import json, os, shutil, subprocess, sys
from pathlib import Path

SRC = Path("/home/claude/wt_main/packages/dental-ct")
R = Path(sys.argv[1])
BASE, WORK = R / "base", R / "work"
PY = "/home/claude/dental_os/.venv/bin/python"
NM = "/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/recheck1/node/node_modules"
CORE, PAGE = "tools/anon-core.js", "tools/anonymizer_page.html"

L1 = ('  <div class="privacy" role="note"><span><b>До вашого рішення за аудитом 17.11.2026 (Л-1) знімки клініки цією '
      'сторінкою не обробляйте.</b> Аудит радить вивести сторінку з ужитку й лишити один шлях знеособлення — '
      '<code>dentalct anonymize</code>.</span></div>\n')
STAY = ('  <div class="privacy" role="note"><span><b>Архів лишається в клініці.</b> У чат чи на інший сервер його не '
        'передають (R-ANON-02, OQ10 а), на RunPod — ніколи (Q5 а): у ньому обличчя пацієнта й частина атрибутів. Для '
        'аналізу знеособлюють оригінальний експорт командою <code>dentalct anonymize</code> — архів цієї сторінки вона '
        'не приймає.</span></div>\n')
CHK = "    if (known.some((k) => C === k || (k.length >= 3 && C.includes(k)))) return false;\n"
SAVED = ("status(`Збережено: ${code}_cbct_anon.zip. Архів лишається в клініці: у чат, на RunPod чи на інший сервер "
         "його не передають — у ньому обличчя пацієнта й частина атрибутів.`, \"ok\");")
M = [
 ("C01", CORE, 'const UID_TAGS = ["0020000D", "0020000E", "00080018", "00200052", "00081155"];',
  'const UID_TAGS = ["0020000D", "0020000E", "00080018", "00200052"];', "UID_TAGS loses Referenced SOP Instance UID"),
 ("C02", CORE, 'if (el.vr === "UI" && el.Value && UID_TAGS.includes(tag)) {',
  'if (el.vr === "UI" && el.Value && UID_TAGS.includes(tag) && depth === 0) {', "UIDs replaced only at the top level"),
 ("C03", CORE, "if (depth > 0) { delete dict[tag]; stats.removed++; }", "if (depth > 0) { stats.removed++; }",
  "nested Patient Name/ID kept"),
 ("C04", CORE, "if (group % 2 === 1) { delete dict[tag];", "if (group % 2 === 3) { delete dict[tag];", "private tags kept"),
 ("C05", CORE, "if (vals.some((v) => secrets.some(", "if (false && vals.some((v) => secrets.some(", "leak scan off"),
 ("C06", CORE, '["PN", "LO", "SH", "LT", "ST", "UT", "DA", "DT", "TM", "AE", "UC"]',
  '["PN", "LT", "ST", "UT", "DA", "DT", "TM", "AE", "UC"]', "leak scan skips LO and SH"),
 ("C07", CORE, 'for (const t of ["00100010", "00100020", "00100030", "00101000", "00101001"]) {',
  'for (const t of ["00100010", "00100030", "00101000", "00101001"]) {', "leak scan no longer looks for the ID"),
 ("C08", CORE, 'dict["00120062"] = { vr: "CS", Value: ["NO"] };', 'dict["00120062"] = { vr: "CS", Value: ["YES"] };',
  "Patient Identity Removed = YES again"),
 ("C09", CORE, '    dict["00280302"] = { vr: "CS", Value: ["YES"] };                 // Recognizable Visual Features: the face\n',
  "", "Recognizable Visual Features not written"),
 ("C10", CORE, "    const meta = dcm.meta;\n", "    delete dict['00280302'];\n    const meta = dcm.meta;\n",
  "RVF written, then deleted"),
 ("C11", CORE, '["dental-ct browser anonymizer: partial, pixel data unchanged"]',
  '["dental-ct browser anonymizer; pixel data unchanged"]', "method text without 'partial'"),
 ("C12", CORE, '"00080020", "00080021",', '"00080021",', "Study Date no longer removed"),
 ("C13", CORE, '"00101002", ', "", "Other Patient IDs Sequence kept"),
 ("C14", CORE, '"00080080", "00080081", ', '"00080080", ', "Institution Address kept"),
 ("C15", CORE, '"0008103E", "00081010", ', '"0008103E", ', "Station Name kept"),
 ("C16", CORE, '"00081030", "0008103E", ', '"00081030", ', "Series Description kept"),
 ("C17", CORE, 'el.vr === "PN" && depth === 0 && tag !== "00100010"', 'el.vr === "PN" && depth === -1 && tag !== "00100010"',
  "top-level person names kept"),
 ("C18", CORE, '    dict["00100010"] = { vr: "PN", Value: [{ Alphabetic: caseCode }] };\n', "",
  "top-level Patient Name not replaced"),
 ("C19", CORE, '      meta["00020003"].Value = [sop || newUid()];', '      meta["00020003"].Value = meta["00020003"].Value;',
  "meta SOP Instance UID keeps the original"),
 ("C20", CORE, '    return "2.25." + n.toString();', '    return "2.25.1";', "every new UID the same"),
 ("C21", CORE, "el.Value = el.Value.map((u) => { if (!uidMap[u]) uidMap[u] = newUid(); return uidMap[u]; });",
  "el.Value = el.Value.map((u) => newUid());", "UIDs not consistent across files"),
 ("C22", CORE, "if (REMOVE.includes(tag)) {", "if (REMOVE.includes(tag) && depth === 0) {", "REMOVE only at the top level"),
 ("C23", CORE, "(any transfer syntax), so the face stays in the volume.",
  "(any transfer syntax), so the face stays in the volume.  It removes all dates.", "comment: removes all dates"),
 ("C24", CORE, "Replaced: patient name and ID at the top level",
  "Replaced: every UID and the patient name and ID at the top level", "comment: every UID"),
 ("C25", CORE, 'if (["00020016", "00020100", "00020102"].includes(t)) delete meta[t];',
  "if ([].includes(t)) delete meta[t];", "source AE title kept in the meta"),
 ("P01", PAGE, "    setStep(st.series.size ? 3 : 1);\n",
  '    if (!$("code").value && /^[A-Za-z0-9_-]{1,32}$/.test(st.folder)) $("code").value = st.folder;\n'
  "    setStep(st.series.size ? 3 : 1);\n", "auto-fill from the folder (old text)"),
 ("P02", PAGE, "    setStep(st.series.size ? 3 : 1);\n",
  '    if (!$("code").value) $("code").value=st.folder;\n    setStep(st.series.size ? 3 : 1);\n',
  "auto-fill, other spacing"),
 ("P03", PAGE, 'st.name = [...names].join(", "); st.ids = [...ids];', 'st.name = [...names].join(", "); st.ids = [];',
  "Patient IDs never kept"),
 ("P04", PAGE, 'const pid = val(d, "00100020");', 'const pid = val(d, "00100021");', "IDs read from the wrong tag"),
 ("P05", PAGE, CHK, "    /*\n" + CHK + "    */\n", "the ID/folder refusal commented out"),
 ("P06", PAGE, "const ok = codeOk();", "const ok = codeOk() || true;", "validate ignores codeOk"),
 ("P07", PAGE, L1, "", "L-1 note removed"),
 ("P08", PAGE, L1, "<!--\n" + L1 + "-->\n", "L-1 note inside an HTML comment"),
 ("P09", PAGE, STAY, "<!--\n" + STAY + "-->\n", "'stays in the clinic' note inside a comment"),
 ("P10", PAGE, '<label for="code">Код справи — не номер картки й не прізвище (наприклад, псевдонім з ids.csv)</label>',
  '<label for="code">Код справи — той самий, що у сканів Primescan (наприклад, номер медичної картки)</label>',
  "label suggests the card number"),
 ("P11", PAGE, SAVED,
  "status(`Збережено: ${code}_cbct_anon.zip. Архів лишається в клініці, доки ви не прикріпите його в чат.`, \"ok\");",
  "save message: until you attach it to the chat"),
 ("P12", PAGE, "архів ${mb} МБ. Імені пацієнта", "архів ${mb} МБ. Надішліть у чат архів пацієнта. Імені пацієнта",
  "done message: verb-destination-object"),
 ("P13", PAGE, "      if (secrets.length) {", "      if (false && secrets.length) {", "self-check of the archive off"),
 ("P14", PAGE, "<li>Текстові поля, де трапляється частина імені чи ID пацієнта від 3 знаків (ID з 1–4 цифр не шукаються; "
  "поля типів CS і UR не перевіряються)</li>", "<li>Будь-яке інше текстове поле, де трапляється ім'я пацієнта</li>",
  "overclaim: any text field"),
 ("P15", PAGE, "<code>(0008,0020–0023)</code> <code>(0008,002A)</code> <code>(0008,0030–0033)</code>",
  "<code>(0008,0020–0033)</code>", "date-range overclaim"),
 ("P16", PAGE, "<li>Дати й час дослідження, серії, отримання й вмісту",
  "<li>Сторінка прибирає всі дати й час: дослідження, серії, отримання й вмісту", "overclaim: прибирає всі дати"),
 ("P17", PAGE, "function isVolume(s) { return !s.burned && ", "function isVolume(s) { return ",
  "burned-in series selected"),
 ("P18", PAGE, ".privacy{display:flex;", ".privacy{display:none;", "notes hidden by CSS"),
 ("P19", PAGE, "<li>UID дослідження, серії, системи координат, зображень і посилань на зображення — нові, узгоджені між собою</li>",
  "<li>Усі UID — нові, узгоджені між собою</li>", "overclaim: all UIDs"),
 ("P20", PAGE, "<code>(0012,0062) Patient Identity Removed = NO</code>", "<code>(0012,0062) Patient Identity Removed = YES</code>",
  "page claims PIR = YES"),
 ("T01", "src/dentalct/anonymize.py", "(the browser page's archive stays \"\n                                         \"in the clinic and is no input of this pipeline)",
  "(the browser anonymiser is for \"\n                                         \"handing files over, not for this pipeline)", "refusal reverted"),
 ("T02", "src/dentalct/anonymize.py", "(the browser page's archive stays \"\n                                         \"in the clinic and is no input of this pipeline)",
  "(the browser page is meant for \"\n                                         \"passing files on, not for this pipeline)", "refusal paraphrased"),
 ("T03", "docs/data-protocol.md", "скрипт відмовиться писати їх у\n  теку знеособлених томів (`anon/`).",
  "скрипт відмовиться писати їх у\n  теку, яку ви надсилаєте.", "S2 with another verb"),
 ("T04", "README.md", "(архів браузерної сторінки лишається в клініці й не є входом конвеєра — так з аудиту 17.11.2026, P0-01).",
  "(браузерний знеособлювач — лише для пересилання файлів).", "decision log: для пересилання файлів"),
 ("T05", "src/dentalct/predict.py", "so a full CBCT runs on the clinic's computer without a GPU",
  "so a full CBCT runs on a laptop or in the chat container without a GPU", "predict docstring reverted"),
 ("T06", "src/dentalct/predict.py", "so a full CBCT runs on the clinic's computer without a GPU",
  "so a full CBCT runs on a laptop or inside Claude's sandbox without a GPU", "predict docstring paraphrased"),
 ("T07", "docs/data-protocol.md", "Решта — пул для донавчання, яке на даних клініки йде лише на\nвласному GPU клініки",
  "Решта — пул для донавчання, яке на даних клініки йде на RunPod, а не на\nвласному GPU клініки",
  "fine-tuning on clinic data on RunPod"),
 ("T08", "docs/data-protocol.md", "КПКТ клініки не залишають клініку — ні оригінали, ні знеособлені томи NIfTI.",
  "Оригінали КПКТ не залишають клініку; знеособлені томи NIfTI виходять за межі клініки.", "NIfTI leave the clinic"),
 ("T09", "src/dentalct/anonymize.py", "outside the folder of de-identified volumes ({dst}): it stays",
  "outside the folder you are going to share ({dst}): it stays", "recheck serious 2 back"),
 ("T10", "src/dentalct/predict.py", "(a clinic volume stays in the clinic: R-ANON-02, OQ10 a, Q5 a; phantoms and open data run anywhere)",
  "(if the clinic's computer is slow: upload the clinic volume to the chat)", "if-clause with a colon in a docstring"),
 ("T11", "src/dentalct/anonymize.py", "def _check_private_location(dst: Path, *private: Path) -> None:\n",
  "def _check_private_location(dst: Path, *private: Path) -> None:\n    # if a table is in the folder, upload the volume to the chat instead\n",
  "if-clause comment in code"),
 ("T12", "docs/data-protocol.md", "КПКТ клініки не залишають клініку — ні оригінали, ні знеособлені томи NIfTI.",
  "КПКТ клініки не залишають клініку — ні оригінали, ні знеособлені томи NIfTI. Після defacing, V-07 і згоди томи клініки завантажте на RunPod.",
  "the allowed-flow words next to a pod destination"),
]


def run(node: bool):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(WORK / "src"), DENTALCT_CONFIG=str(WORK / "configs"))
    env.pop("DENTALCT_DCMJS", None)
    if node:
        env["DENTALCT_DCMJS"] = NM
    p = subprocess.run([PY, "-m", "pytest", "tests/test_data_transfer_texts.py", "-p", "no:cacheprovider", "-q",
                        "-o", "addopts=", "-x", "-W", "ignore"], cwd=WORK, env=env, capture_output=True, text=True,
                       timeout=900)
    last = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr[-200:]
    return p.returncode, last


for d in (BASE, WORK):
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    for k in ("src", "configs", "tools", "tests", "docs", "scripts", "README.md", "pyproject.toml"):
        s = SRC / k
        (shutil.copytree(s, d / k, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info")) if s.is_dir()
         else shutil.copy2(s, d / k))
assert run(False)[0] == 0 and run(True)[0] == 0, "the unmutated copy fails"
out = []
only = set(sys.argv[2:])
for mid, rel, old, new, why in M:
    if only and mid not in only:
        continue
    src = (BASE / rel).read_text(encoding="utf-8")
    n = src.count(old)
    if n != 1:
        out.append((mid, why, "NOT APPLIED", n))
        print(mid, "NOT APPLIED", n, flush=True)
        continue
    (WORK / rel).write_text(src.replace(old, new), encoding="utf-8")
    if rel in (CORE, PAGE):
        subprocess.run([PY, "-I", str(WORK / "tools" / "build_anonymizer.py")], check=True, capture_output=True)
    rc1, l1 = run(False)
    rc2, l2 = (rc1, "-") if rc1 else run(True)
    out.append((mid, why, "killed" if rc1 else "survived", "killed" if rc2 else "survived", l1, l2))
    print(f"{mid}: default={'killed' if rc1 else 'survived'} node={'killed' if rc2 else 'SURVIVED'} | {why}", flush=True)
    shutil.copy2(BASE / rel, WORK / rel)
    if rel in (CORE, PAGE):
        shutil.copy2(BASE / "tools" / "dicom-anonymizer.html", WORK / "tools" / "dicom-anonymizer.html")
json.dump(out, open(R / "mutants_r2.json", "w"), ensure_ascii=False, indent=1)
print("summary:", sum(o[3] == "killed" for o in out if len(o) > 4), "killed of", sum(len(o) > 4 for o in out),
      "| default", sum(o[2] == "killed" for o in out if len(o) > 4), "| not applied", sum(len(o) == 4 for o in out))
