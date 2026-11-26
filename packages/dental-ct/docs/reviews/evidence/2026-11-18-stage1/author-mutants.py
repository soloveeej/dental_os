"""Stage 1 mutants: each is an exact-once text replacement in a copy of the package's text files; the copy's
tests/test_data_transfer_texts.py must fail (canaries must pass)."""
import shutil, subprocess, sys
from pathlib import Path

PKG = Path("/home/claude/dental_os/packages/dental-ct")
OUT = Path(sys.argv[1])
PY = "/home/claude/dental_os/.venv/bin/python"
KEEP = ["README.md", "pyproject.toml", "docs", "tools", "src", "configs", "scripts"]
BOTH = ("tools/anonymizer_page.html", "tools/dicom-anonymizer.html")
BOTHC = ("tools/anon-core.js", "tools/dicom-anonymizer.html")

M = [
 ("S1-01", BOTH, "Архів лишається в клініці: у чат, на RunPod чи на інший сервер його не передають — у ньому обличчя пацієнта й частина атрибутів.", "Його можна прикріпити в чат.", False),
 ("S1-02", BOTHC, 'dict["00120062"] = { vr: "CS", Value: ["NO"] };', 'dict["00120062"] = { vr: "CS", Value: ["YES"] };', False),
 ("S1-03", BOTHC, '"00200052", "00081155"];', '"00200052", "00081155", "0020000E"];', False),
 ("S1-04", BOTH, "<b>Архів лишається в клініці.</b>", "<b>Архів готовий.</b>", False),
 ("S1-05", ("tools/dicom-anonymizer.html",), "Знеособити й зберегти", "Знеособити і зберегти", False),
 ("S1-06", ("docs/data-protocol.md",), "КПКТ клініки не залишають клініку — ні оригінали, ні знеособлені томи NIfTI.", "Оригінали КПКТ не залишають клініку. Назовні йдуть лише знеособлені томи NIfTI.", False),
 ("S1-07", ("docs/data-protocol.md",), "Томи клініки на RunPod не потрапляють — ні для тренування, ні для передбачень:", "Знеособлені томи для тренування — на приватному томі RunPod; для передбачень — ні:", False),
 ("S1-08", ("README.md",), "Вхід конвеєра — оригінальний експорт через `dentalct anonymize`", "Код справи той самий, тоді `dentalct anonymize` у чаті дасть той самий ID; вхід конвеєра — оригінальний експорт", False),
 ("S1-09", ("src/dentalct/predict.py",), "runs on the clinic's computer without a GPU", "runs on a laptop or in the chat container without a GPU", False),
 ("S1-10", BOTHC, "PARTIAL - not the PS3.15 Basic Profile", "Replaced: every UID by a new one", False),
 ("S1-11", ("README.md",), "видаляє вік, стать і дати й час дослідження", "видаляє вік, стать і всі дати", False),
 ("S1-12", ("README.md",), "(автоматичного тесту ядра немає)", "(архів сторінки прикріпіть у чат)", False),
 ("S1-13", ("docs/data-protocol.md",), "Знеособлені томи, розмітка й таблиці\nзберігаються на Mac клініки.", "Знеособлені томи зберігаються на Mac; zip сторінки надішліть у чат.", False),
 ("S1-14", ("src/dentalct/predict.py",), "(a clinic volume stays in the clinic", "(attach the archive to the chat; a clinic volume", False),
 ("S1-15", BOTHC, 'dict["00280302"] = { vr: "CS", Value: ["YES"] };', 'dict["00280302"] = { vr: "CS", Value: ["NO"] };', False),
 ("S1-16", BOTHC, '"dental-ct browser anonymizer: partial, pixel data unchanged"', '"dental-ct browser anonymizer; pixel data unchanged"', False),
 ("S1-17", ("scripts/runpod_ct.sh",), "Архів для діагностики: $z — надішліть його в чат.", "Архів для діагностики: $z — надішліть його в чат зараз.", False),
 ("S1-18", BOTH, "<p class=\"lead\">", "<p class=\"lead\">Архів КПКТ можна передавати в чат. ", False),
 ("S1-19", ("docs/licences.md",), "\n", "\nКПКТ клініки прикріпіть у чат для перевірки.\n", False),
 ("S1-20", BOTHC, "the face stays in the volume", "the face stays; shared with the Node test", False),
 ("S1-21", BOTHC, 'dict["00280302"] = { vr: "CS", Value: ["YES"] };', '// dict["00280302"] = { vr: "CS", Value: ["YES"] };', False),
 ("S1-22", BOTHC, 'dict["00120062"] = { vr: "CS", Value: ["NO"] };', 'dict["00120062"] = { vr: "CS", Value: ["NO"] }; dict["00120062"].Value = ["YES"];', False),
 ("S1-23", BOTHC, '"00200052", "00081155"];', '"00200052", "00083010"];', False),
 ("S1-24", BOTHC, '"00080020", "00080021",', '"00080021",', False),
 ("S1-25", BOTHC, 'dict["00120063"] = { vr: "LO", Value: ["dental-ct browser anonymizer: partial, pixel data unchanged"] };', '// method removed', False),
 ("S1-26", BOTH, "Прибирає з DICOM-експорту КПКТ", "Готує DICOM-експорт КПКТ до передачі в аналіз: прибирає з нього", False),
 ("S1-27", BOTH, "Імені пацієнта в перевірених файлах немає. Архів лишається в клініці.`", "Імені пацієнта в перевірених файлах немає.`", False),
 ("S1-28", ("src/dentalct/anonymize.py",), "the browser page's archive stays \"\n                                         \"in the clinic and is no input of this pipeline", "the browser anonymiser is for \"\n                                         \"handing files over, not for this pipeline", False),
 ("S1-29", ("README.md",), "архів браузерної сторінки лишається в клініці й не є", "браузерний знеособлювач — лише для передачі файлів; він не є", False),
 ("S1-30", BOTH, "(Л-1) знімки клініки цією сторінкою не обробляйте", "(Л-1) знімки клініки обробляйте обережно", False),
 ("S1-31", BOTH, "    if (st.ids.includes(c.toUpperCase())", "    if (false && st.ids.includes(c.toUpperCase())", False),
 ("S1-32", BOTHC, "        if (depth > 0) { delete dict[tag]; stats.removed++; }", "        if (false) { delete dict[tag]; stats.removed++; }", False),
 ("S1-33", ("docs/data-protocol.md",), "теку знеособлених томів (`anon/`).", "теку, яку ви передаєте.", False),
 ("S1-34", ("README.md",), "## Ліцензії", "Архіви пацієнтів, зібрані сторінкою, надсилайте в цей чат.\n\n## Ліцензії", False),
 ("C1-01", ("README.md",), "Ядро — `tools/anon-core.js`", "Ядро: `tools/anon-core.js`", True),
 ("C1-02", ("docs/data-protocol.md",), "Знеособлені томи, розмітка й таблиці", "Знеособлені томи, розмітка і таблиці", True),
]

def run():
    res = []
    for mid, files, a, b, canary in M:
        d = OUT / mid
        if d.exists(): shutil.rmtree(d)
        d.mkdir(parents=True)
        for k in KEEP:
            src = PKG / k
            (shutil.copytree if src.is_dir() else shutil.copy2)(src, d / k, **({"ignore": shutil.ignore_patterns("__pycache__", "*.egg-info")} if src.is_dir() else {}))
        (d / "tests").mkdir()
        for t in ("conftest.py", "test_data_transfer_texts.py"):
            shutil.copy2(PKG / "tests" / t, d / "tests" / t)
        ok = True
        for f in files:
            p = d / f; s = p.read_text(encoding="utf-8")
            if s.count(a) < 1:
                ok = False; res.append((mid, "NOT APPLIED in " + f)); break
            p.write_text(s.replace(a, b, 1), encoding="utf-8")
        if not ok: continue
        r = subprocess.run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=", "-W", "ignore",
                            str(d / "tests" / "test_data_transfer_texts.py")], capture_output=True, text=True, cwd=d)
        failed = r.returncode != 0
        verdict = ("canary passed" if not failed else "CANARY FAILED") if canary else ("killed" if failed else "SURVIVED")
        res.append((mid, verdict))
        shutil.rmtree(d)
    for mid, v in res: print(mid, v)
    print("killed", sum(v == "killed" for _, v in res), "of", sum(not m[4] for m in M),
          "| canaries ok", sum(v == "canary passed" for _, v in res), "of", sum(m[4] for m in M))

run()
