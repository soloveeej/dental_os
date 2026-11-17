"""The package's texts hold one rule on where a clinic volume may go (dental-ct audit of 17.11.2026, P0-01, P1-10).

The rule (OQ10 a, Q5 a, R-ANON-02, R-ANON-06, R-SEC-06; the root CLAUDE.md, item 7): a clinic volume - the original
export, its de-identified NIfTI or the browser page's zip - stays in the clinic; to the chat only after defacing, its
validation (V-07) and the patient's consent; to RunPod never (pods receive open datasets only).

The audit found the browser page advising to attach its archive to the chat, documents describing clinic volumes on a
RunPod volume and in the chat, and the page's core promising more than it removes.  This test holds every text of the
package - README, docs (the specification too; not the review records, which quote what they found), tools, code,
configs, scripts, tests, JSON and TOML - against a list
of such phrasings, after a normalisation that a hard wrap, an HTML tag or entity, a JavaScript string concatenation,
a parenthesis or a Latin look-alike letter does not get past; a phrasing negated in its clause ("не передається",
"never") is no match.  Both directions are tested: the bad phrasings of the audit and of the review are caught, the
right sentences are not.  The page as built must say the archive stays in the clinic, and its core must mark its files
as what they are; when Node.js and dcmjs are at hand (``DENTALCT_DCMJS``: a ``node_modules`` folder holding dcmjs) the
core itself runs on a synthetic DICOM.  The list is a package test, not the repository's guard (the other packages
have rules of their own).
"""
from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1]
TOOLS = PKG / "tools"
THIS = Path(__file__).resolve()

_LOOKALIKE = {"а": "a", "е": "e", "і": "i", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "к": "k"}


def _cyr(pattern: str) -> str:
    """A pattern whose Cyrillic letters also match their Latin look-alikes (а|a, і|i, ...)."""
    return "".join(f"[{c}{_LOOKALIKE[c]}]" if c in _LOOKALIKE else c for c in pattern)


OBJ = r"\b(?:архів\w*|zip|том|томи|томів|знімо?к\w*|КПКТ|NIfTI|DICOM|експорт\w*|дані\s+пацієнт\w*|archive\w*|" \
      r"volume\w*|export\w*|scan\w*)\b(?!\s+(?:пода|pod)\b)"           # a pod's own archives hold no clinic data
VERB = r"\b(?:прикріп\w*|надісл\w*|надішл\w*|надсил\w*|переда\w*|завантаж\w*|вклад\w*|вкласти|скин\w*|поклад\w*|" \
       r"покласти|відправ\w*|attach\w*|send\w*|upload\w*|share\w*|post\w*|put)\b"
DEST = r"(?:(?:в|у|до)\s+(?:цей\s+|новий\s+|той\s+)?чат\w*|(?:в|у|до)\s+Claude|(?:в|у|до)\s+(?:знання\s+)?Проєкт\w*|" \
       r"(?:на|в|у)\s+(?:RunPod|под\w*|pod\w*)|(?:to|in|into)\s+(?:the\s+|this\s+|a\s+)?(?:chat|Claude|project|pod|RunPod))"
CLAUSE = r"[^.;!?¶]"
W = r"[^\s.;!?¶]+"                      # a word between, never across the end of a sentence
NEG = re.compile(r"\b(?:не|ні|ніколи|заборонено|забороняється|never|not|no|cannot|can't|don't|must\s+not)\b",
                 re.IGNORECASE)

# (pattern, why, negation scope): "before" - a negation from the clause's start to the end of the match; "clause" - a
# negation anywhere in the clause (for a statement whose verb follows: "томи клініки на RunPod не потрапляють")
FORBIDDEN = [
    (rf"{OBJ}{CLAUSE}{{0,160}}?{VERB}\s+(?:{W}\s+){{0,3}}?{DEST}", "describes moving clinic data to the chat or a pod",
     "before"),
    (rf"{VERB}[,:]?\s+(?:{W}\s+){{0,5}}?{OBJ}\s+(?:{W}\s+){{0,3}}?{DEST}", "describes moving clinic data to the chat or a "
     "pod", "before"),
    (rf"\b(?:прикріп\w*|attach\w*)[,:]?\s+(?:{W}\s+){{0,5}}?{DEST}", "advises attaching something to the chat (the chat takes "
     "aggregated output only, never a clinic file)", "before"),
    (rf"\b(?:том\w*|знімо?к\w*|КПКТ|дані)\s+клініки{CLAUSE}{{0,60}}?(?:на|в|у)\s+(?:RunPod|под\w*)", "puts clinic data on "
     "a pod", "clause"),
    (r"\bclinic\s+(?:volume|scan|data)\w*[^.;!?¶]{0,60}?(?:to|on|onto)\s+(?:the\s+|a\s+)?(?:pod|RunPod)", "puts clinic data "
     "on a pod", "clause"),
    (r"anonymize`?\s+(?:у|в)\s+чаті\s+(?:дасть|дає|отримає)", "places dentalct anonymize (clinic data) in the chat",
     "before"),
    (r"назовні\s+йдуть\s+(?:лише\s+)?(?:знеособлені\s+)?(?:том\w*|NIfTI|знімо?к\w*|КПКТ)", "says de-identified volumes "
     "leave the clinic", "before"),
    (r"приватн\w+\s+том\w*\s+RunPod", "puts clinic volumes on a RunPod volume", "before"),
    (r"теку,?\s+яку\s+(?:ви\s+)?переда\w*|folder\s+you\s+hand\s+over", "assumes a folder of clinic volumes is handed "
     "over", "before"),
    (r"знеособлювач\w*[^\n¶]{0,60}перевірка\s+(?:в|у)\s+чаті", "plans checking clinic volumes in the chat", "before"),
    (r"(?:in|to)\s+the\s+chat\s+container", "runs a clinic volume in the chat's container", "before"),
    (r"для\s+передачі\s+файлів|for\s+handing\s+(?:files\s+)?over|до\s+передачі\s+в\s+аналіз", "presents the browser "
     "page as a transfer tool", "before"),
    (r"видаля\w*[^.;!?¶]{0,80}?\bвсі\s+дати", "claims the browser page removes all dates (it does not)", "before"),
    (r"\bevery\s+UID", "claims every UID is replaced (five attributes are)", "before"),
    (r"the\s+Node\s+test", "names a test of the page's core that does not exist", "before"),
]
COMPILED = [(re.compile(_cyr(p), re.IGNORECASE), why, scope) for p, why, scope in FORBIDDEN]

SUFFIXES = {".md", ".html", ".js", ".py", ".yaml", ".yml", ".sh", ".txt", ".csv", ".json", ".toml"}

# texts a pattern catches that keep the rule, each with its reason and how often it stands there
EXCEPTIONS = {
    ("docs/ct-analysis/phase0-intake.md",
     "«5–10 КПКТ клініки через знеособлювач → перевірка в чаті» з файлу стану в нинішньому вигляді заблоковано"):
        ("the specification quotes the old plan as blocked (A13, Q5)", 1),
    ("scripts/runpod_ct.sh", "Архів для діагностики: $z — надішліть його в чат."):
        ("the pod's diagnostic archive of a run on open datasets - a pod holds no clinic data", 1),
    ("docs/ct-analysis/phase0-intake.md", "Розділ 2 дозволяє дані клініки на RunPod після знеособлення з defacing."):
        ("the specification describes the prompt contradicting itself, which Q5 a settled", 1),
    ("docs/ct-analysis/phase0-intake.md", "План 28.10 передбачав донавчання на 60–100 КПКТ клініки саме на RunPod."):
        ("the specification describes the plan of 28.10 that Q5 a replaced", 1),
}


def normalise(text: str, parentheses: bool = False) -> str:
    """What a reader sees: entities and tags out, string concatenations joined (``"в " + "чат"``, and adjacent
    literals across a line break), wrapped lines joined (a blank line stays a boundary, ¶), compatibility forms
    folded; without ``parentheses`` short parentheses are dropped (a sentence around them reads on), with it they
    stay (what they hold is read too)."""
    t = html.unescape(text)
    t = re.sub(r"<[^>\n]{1,200}>", " ", t)
    t = re.sub(r"[\"'`]\s*\+\s*[\"'`]", "", t)                       # "прикріпити в " + "чат"
    t = re.sub(r"[\"'] *\n[ \t]*[\"']", "", t)                        # "... for "\n    "handing over"
    t = re.sub(r"\n\s*\n", " ¶ ", t)
    t = re.sub(r"\n[ \t]*(?:#+|//+|\*|>|-)?[ \t]*", " ", t)
    if parentheses:
        return re.sub(r"[ \t\u00a0]+", " ", unicodedata.normalize("NFKC", t))
    t = re.sub(r"\((?![\"'`])[^()]{0,120}\)", " ", t)              # a parenthesis, not a call's string argument
    t = unicodedata.normalize("NFKC", t)
    return re.sub(r"[ \t ]+", " ", t)


def _clause_start(t: str, i: int) -> int:
    m = None
    for m in re.finditer(r"[.;!?¶:—]", t[:i]):
        pass
    return m.end() if m else 0


def _clause_end(t: str, i: int) -> int:
    m = re.search(r"[.;!?¶]", t[i:])
    return i + m.start() if m else len(t)


def matches(text: str) -> list[tuple[str, str]]:
    """``(phrase, why)`` of every phrasing against the rule in ``text`` - read with its short parentheses dropped and
    kept (a phrasing found both ways counts once)."""
    out: dict[tuple[str, str], None] = {}
    for parentheses in (False, True):
        t = normalise(text, parentheses)
        for rx, why, scope in COMPILED:
            for m in rx.finditer(t):
                start = _clause_start(t, m.start())
                end = m.end() if scope == "before" else _clause_end(t, m.end())
                if not NEG.search(t[start:end]):
                    out.setdefault((t[max(0, m.start() - 40):m.end() + 10], why))
    return list(out)


def _texts():
    for path in sorted(PKG.rglob("*")):
        rel = path.relative_to(PKG)
        if not path.is_file() or path.suffix not in SUFFIXES or path.resolve() == THIS:
            continue
        # the review records (docs/reviews) quote the bad phrasings they found, on purpose
        if rel.parts[0] in (".venv", "build", "dist") or "egg-info" in str(rel) or "__pycache__" in rel.parts or \
                rel.parts[:2] in (("tests", "data"), ("docs", "reviews")):
            continue
        yield rel, path.read_text(encoding="utf-8", errors="replace")


def test_no_text_of_the_package_sends_a_clinic_volume_out_of_the_clinic():
    found = []
    for rel, text in _texts():
        hits = matches(text)
        excused = 0
        for (path, phrase), (why, count) in EXCEPTIONS.items():
            if Path(path) == rel:
                assert text.count(phrase) == count, f"stale or repeated exception ({why}): {path}"
                excused += len(matches(phrase))
        if len(hits) > excused:
            found += [f"{rel}: {why}: …{phrase}…" for phrase, why in hits]
    assert not found, "texts against the rule on clinic data (OQ10 a, Q5 a):\n" + "\n".join(found)


# the phrasings of the audit (17.11.2026) and of the independent review of the stopgap (review1 B01-B36), and
# the right sentences the list must leave alone (review1 F01-F08 and the package's own)
BAD = [
    "Збережено: ${code}_cbct_anon.zip. Його можна прикріпити в чат.",
    "Код справи — той самий, що у сканів Primescan, тоді `dentalct anonymize` у чаті дасть КПКТ той самий ID",
    "Оригінали КПКТ не залишають клініку. Назовні йдуть лише знеособлені томи NIfTI",
    "Знеособлені томи для тренування — на приватному томі RunPod; після тренування том видаляється",
    "5–10 КПКТ клініки через знеособлювач + їх скани → перевірка в чаті",
    "so a full CBCT runs on a laptop or in the chat container without a GPU",
    "Removed: patient, physician, institution, date/time fields. Replaced: every UID by a new UID",
    "shared by tools/dicom-anonymizer.html and the Node test",
    "він видаляє вік, стать і всі дати",
    "Архів КПКТ прикріпіть у чат",
    "zip пацієнта надішліть у чат",
    "Архів можна прикріпити до чату.",
    "Архів можна завантажити в чат.",
    "Томи надсилайте в чат.",
    "Архів передайте в чат.",
    "Знімок можна передати в чат.",
    "Прикріпіть архів у цей чат.",
    "Прикріпіть, будь ласка, той самий архів у чат.",
    "Архів можна прикріпити в чaт.",                                         # Latin a
    "Архів можна прикрiпити в чат.",                                         # Latin i
    "zip пацієнта\nнадішліть у чат",
    "Його можна <b>прикріпити</b> в чат.",
    "Його можна прикріпити в&nbsp;чат.",
    "Please attach the archive to this chat.",
    "Send the zip to the chat.",
    "Upload the volume to the chat.",
    "Головне прикріпіть архів у чат.",
    "Архів (див. розд. 2) надішліть у чат.",
    "КПКТ пацієнта надішліть у Claude.",
    "Томи клініки завантажте на RunPod.",
    "Донавчання на томах клініки — на RunPod.",
    "Upload the clinic volumes to the pod.",
    "Готує DICOM-експорт КПКТ до передачі в аналіз",
    "браузерний знеособлювач — лише для передачі файлів",
    "the browser anonymiser is for handing files over",
    'status("Збережено. Його можна прикріпити в " + "чат.")',
    "Покладіть zip у знання Проєкту.",
    "Архів пацієнта, зібраний сторінкою на комп'ютері клініки з усіма серіями й кадрами, що є в теці, надішліть у чат.",
    "Ядро сторінки (архів сторінки прикріпіть у чат) зібрано з tools.",
    "(attach the archive to the chat; a clinic volume stays in the clinic)",
    'raise X("the browser anonymiser is for "\n          "handing files over, not for this pipeline")',
    "скрипт відмовиться писати їх у теку, яку ви передаєте",
]
RIGHT = [
    "у чат, на RunPod чи на інший сервер том клініки не передається",
    "архів лишається в клініці: у чат, на RunPod чи на інший сервер його не передають",
    "вивід `export_check.py` (у чат КТ — лише вивід, без даних пацієнта)",
    "Архів не зберігайте й не передавайте; опишіть цей випадок словами, без імен і файлів.",
    "жоден том клініки не передається в чат",
    "знімки клініки поки не можна передавати в чат чи на RunPod",
    "Томи клініки на RunPod не потрапляють — ні для тренування, ні для передбачень",
    "Архів не можна прикріпити в чат.",
    "Архів заборонено надіслати в чат.",
    "Не варто прикріплювати архів у чат.",
    "Сторінка видаляє дату дослідження (не всі дати).",
    "Назовні йдуть лише підсумкові числа.",
    "The core replaces five UID attributes, not every UID.",
    "Тому метрики пода надішліть у чат.",
    "`dentalct anonymize` в чаті не запускають.",
    "Never attach a clinic archive to the chat.",
    "Архіви пода (модель і результати на відкритих наборах) надішліть у чат.",
]


@pytest.mark.parametrize("text", BAD)
def test_the_list_catches_the_bad_phrasings(text):
    assert matches(text), text


@pytest.mark.parametrize("text", RIGHT)
def test_the_list_leaves_the_right_sentences_alone(text):
    assert not matches(text), (text, matches(text))


def _code(js: str) -> str:
    """JavaScript without its comments."""
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.DOTALL)
    return re.sub(r"(?m)//.*$", "", js)


def test_the_browser_page_keeps_its_archive_in_the_clinic_and_marks_its_files_as_partial():
    page = (TOOLS / "anonymizer_page.html").read_text(encoding="utf-8")
    core = (TOOLS / "anon-core.js").read_text(encoding="utf-8")
    built = (TOOLS / "dicom-anonymizer.html").read_text(encoding="utf-8")
    # the page as published is the source with the core embedded (python3 tools/build_anonymizer.py)
    assert built == page.replace("/*__ANON_CORE__*/", core), "rebuild: python3 tools/build_anonymizer.py"
    # what the page says: where the archive stays, that it is no full de-identification, the stopgap until L-1
    assert "Це не повне знеособлення" in page and "<b>Архів лишається в клініці.</b>" in page
    assert "Збережено: ${code}_cbct_anon.zip. Архів лишається в клініці" in page
    assert re.search(r"status\(`Готово:[^`]*Архів лишається в клініці\.`", page)
    assert "(Л-1) знімки клініки цією сторінкою не обробляйте" in page
    assert "Patient Identity Removed = YES" not in page and "номер картки)" not in page
    # the case code is no card number: no code from the export folder's name, none equal to a Patient ID read
    assert "$(\"code\").value = st.folder" not in page
    assert "    if (st.ids.includes(c.toUpperCase()) || (st.folder && c.toUpperCase() === st.folder.toUpperCase())) " \
           "return false;\n" in page
    # the core marks its files, in code (not in a comment), once each
    code = _code(core)
    for tag, vr, value in (("00120062", "CS", "NO"), ("00280302", "CS", "YES")):
        assigned = re.findall(rf'dict\["{tag}"\]\s*=\s*\{{\s*vr:\s*"{vr}",\s*Value:\s*\["([^"]*)"\]', code)
        assert assigned == [value], (tag, assigned)
        assert len(re.findall(rf'dict\["{tag}"\]', code)) == 1, tag
    assert re.findall(r'dict\["00120063"\]\s*=\s*\{\s*vr:\s*"LO",\s*Value:\s*\["([^"]*partial[^"]*)"\]', code)
    # the UIDs the page names as replaced, and the dates and patient attributes it names as removed
    uid_tags = re.findall(r'"([0-9A-F]{8})"', re.search(r"const UID_TAGS = \[([^\]]*)\]", code).group(1))
    assert uid_tags == ["0020000D", "0020000E", "00080018", "00200052", "00081155"]
    remove = set(re.findall(r'"([0-9A-F]{8})"', re.search(r"const REMOVE = \[([^\]]*)\]", code).group(1)))
    claimed = {"00080020", "00080021", "00080022", "00080023", "0008002A", "00080030", "00080031", "00080032",
               "00080033", "00100030", "00100032", "00100040", "00101010", "00101020", "00101030", "00101000",
               "00101001", "00101040", "00102154", "00104000", "00080090", "00081050", "00081070", "00080080",
               "00181000", "00080050", "00200010"}
    assert claimed <= remove, sorted(claimed - remove)
    assert "PARTIAL - not the PS3.15 Basic Profile" in core and "never on RunPod" in core


DCMJS = os.environ.get("DENTALCT_DCMJS")


@pytest.mark.skipif(not (shutil.which("node") and DCMJS and (Path(DCMJS) / "dcmjs").is_dir()),
                    reason="needs Node.js and DENTALCT_DCMJS (a node_modules folder holding dcmjs)")
def test_the_core_itself_on_a_synthetic_export(tmp_path):
    """The page's core under Node: the top-level name and ID become the code, a name and an ID inside a sequence are
    removed, the five UIDs are new, the study date is gone, and the file is marked partial - which dentalct
    anonymize refuses."""
    import numpy as np
    import pydicom
    from pydicom.dataset import Dataset, FileMetaDataset
    from pydicom.sequence import Sequence
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid

    from dentalct.anonymize import deidentified_elsewhere

    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.2"
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = Dataset()
    ds.file_meta = meta
    ds.SOPClassUID, ds.SOPInstanceUID = meta.MediaStorageSOPClassUID, meta.MediaStorageSOPInstanceUID
    ds.PatientName, ds.PatientID, ds.StudyDate = "Demo^Probe", "demo2092", "20920101"
    uids = {"StudyInstanceUID": generate_uid(), "SeriesInstanceUID": generate_uid(),
            "FrameOfReferenceUID": generate_uid()}
    for k, v in uids.items():
        setattr(ds, k, v)
    item = Dataset()
    item.PatientName, item.PatientID = "Demo^Probe", "demo2092"
    item.ReferencedSOPInstanceUID = generate_uid()
    ds.SourceImageSequence = Sequence([item])
    ds.Modality, ds.Rows, ds.Columns = "CT", 2, 2
    ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 16, 15, 0
    ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
    ds.PixelData = np.arange(4, dtype=np.uint16).tobytes()
    src, dst = tmp_path / "in.dcm", tmp_path / "out.dcm"
    ds.save_as(src, enforce_file_format=True)
    runner = tmp_path / "run.js"
    runner.write_text(
        'const fs = require("fs"); const dcmjs = require(process.argv[2] + "/dcmjs");\n'
        'const core = require(process.argv[3]); const b = fs.readFileSync(process.argv[4]);\n'
        'const r = core.anonymizeFile(dcmjs, b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength), "c0de", {}, []);\n'
        'fs.writeFileSync(process.argv[5], Buffer.from(r.buffer));\n', encoding="utf-8")
    subprocess.run(["node", str(runner), DCMJS, str(TOOLS / "anon-core.js"), str(src), str(dst)], check=True,
                   capture_output=True, timeout=120)
    out = pydicom.dcmread(dst)
    assert str(out.PatientName) == out.PatientID == "c0de" and "StudyDate" not in out
    nested = out.SourceImageSequence[0]
    assert "PatientName" not in nested and "PatientID" not in nested
    assert nested.ReferencedSOPInstanceUID != item.ReferencedSOPInstanceUID
    assert all(getattr(out, k) != v for k, v in uids.items()) and out.SOPInstanceUID != ds.SOPInstanceUID
    assert out.PatientIdentityRemoved == "NO" and out.RecognizableVisualFeatures == "YES"
    assert "partial" in out.DeidentificationMethod and deidentified_elsewhere(out)
