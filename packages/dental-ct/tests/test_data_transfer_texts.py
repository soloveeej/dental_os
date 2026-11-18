"""The package's texts hold one rule on where a clinic volume may go (dental-ct audit of 17.11.2026, P0-01, P1-10).

The rule (OQ10 a, Q5 a, R-ANON-02, R-ANON-06, R-SEC-06; the root CLAUDE.md, item 7): a clinic volume - the original
export, its de-identified NIfTI or the browser page's zip - stays in the clinic; to the chat only after defacing, its
validation (V-07) and the patient's consent; to RunPod never (pods receive open datasets only).

The audit found the browser page advising to attach its archive to the chat, documents describing clinic volumes on a
RunPod volume and in the chat, and the page's core promising more than it removes.  Three kinds of check:

* every text of the package - README, docs (the specification too; the review records outside their quotes), tools,
  code, configs, scripts, tests, JSON and TOML - against a list of phrasings that move clinic data out of the clinic.
  A sentence is read after a normalisation that a hard wrap, an HTML tag or entity (inside a word too), a soft hyphen,
  a string concatenation or template, a parenthesis or a look-alike letter of the other alphabet does not get past;
  a verb that moves something, a destination (the chat, Claude, the Project, a pod, a server, a cloud drive, a
  messenger) and an object holding clinic data in one sentence are a match, in any order.  A match is no match when
  its verb is negated (a negation right before it - "не надсилайте", "не можна передавати", "never attach" - or a
  prohibition after it in its clause - "… заборонено", "… is not allowed"; not "не забудьте", "доки … не"), when its
  object is not clinic data (open datasets, phantoms, a model, the pod's archives, "без даних пацієнта"), when the
  sentence is the allowed flow (defacing, V-07 and the patient's consent named), a question or an if-clause.  Both
  directions are tested: the bad phrasings (of the audit, of the review, of the recheck) are caught, the right
  sentences are not.  A phrase list never closes: every gate still has a person read the texts about data;
* the browser page: every text it shows - its static text and every string of its script - against an exact list, so
  that no sentence changes without this test changing; the notes outside HTML comments, nothing hiding them; the
  attributes it names as removed, against the core's lists; the core's markers, in code;
* when Node.js and dcmjs are at hand (``DENTALCT_DCMJS``: a ``node_modules`` folder holding dcmjs 0.29.13) the core
  itself runs on a synthetic export; when that folder also holds jszip 3.10.1 and Node finds Playwright, the built
  page runs in headless Chromium on synthetic export folders.  Without them both are skipped.

The list is a package test, not the repository's guard (the other packages have rules of their own).
"""
from __future__ import annotations

import html
import json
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

# ----------------------------------------------------------------------------------------------
# Normalisation: what a reader sees
# ----------------------------------------------------------------------------------------------

# a pattern's Cyrillic letter matches its Latin look-alike too (lower case, and the upper-case-only pairs Т/T, Н/H,
# В/B, М/M - the patterns run case-blind)
_LOOKALIKE = {"а": "a", "е": "e", "і": "i", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "к": "k",
              "т": "t", "н": "h", "в": "b", "м": "m"}
_LAT2CYR = {"a": "а", "e": "е", "i": "і", "o": "о", "p": "р", "c": "с", "x": "х", "y": "у", "k": "к",
            "A": "А", "E": "Е", "I": "І", "O": "О", "P": "Р", "C": "С", "X": "Х", "Y": "У", "K": "К", "T": "Т",
            "H": "Н", "B": "В", "M": "М"}
_CYR2LAT = {v: k for k, v in _LAT2CYR.items()}
_INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff"), None)
_INLINE_TAG = r"</?(?:b|i|u|s|em|strong|code|span|a|small|mark|sup|sub|abbr|kbd|q|wbr)\b[^>\n]{0,200}>"


def _cyr(pattern: str) -> str:
    """A pattern whose Cyrillic letters also match their Latin look-alikes (а|a, і|i, ...)."""
    return "".join(f"[{c}{_LOOKALIKE[c]}]" if c in _LOOKALIKE else c for c in pattern)


def _unmix(text: str) -> str:
    """A word written in two alphabets is read in the one most of its letters belong to ("сhat" is "chat")."""
    def one(m):
        w = m.group(0)
        cyr = sum("\u0400" <= ch <= "\u04ff" for ch in w)
        lat = sum(ch.isascii() for ch in w)
        if not (cyr and lat):
            return w
        table = _LAT2CYR if cyr >= lat else _CYR2LAT
        return "".join(table.get(ch, ch) for ch in w)
    return re.sub(r"[^\W\d_]+", one, text)


def normalise(text: str, parentheses: bool = False) -> str:
    """What a reader sees: entities and tags out (an inline tag inside a word joins it), invisible characters out,
    string concatenations, adjacent literals and template fields joined, wrapped lines joined (a blank line stays a
    boundary, ¶), mixed-alphabet words read in one alphabet, compatibility forms folded; without ``parentheses`` short
    parentheses are dropped (a sentence around them reads on), with it they stay (what they hold is read too)."""
    t = html.unescape(text).translate(_INVISIBLE)
    t = re.sub(_INLINE_TAG, "", t, flags=re.IGNORECASE)                       # при<b>кріпіть</b>
    t = re.sub(r"<[^>\n]{1,200}>", " ", t)
    t = re.sub(r"\$\{\s*([\"'`])([^\"'`]*)\1\s*\}", r"\2", t)                 # `в ${'чат'}`
    t = re.sub(r"[\"'`]\s*\+\s*[\"'`]", "", t)                                # "прикріпити в " + "чат"
    t = re.sub(r"[\"'][ \t]*\n?[ \t]*[\"']", "", t)                          # "... to the " "chat", also wrapped
    t = re.sub(r"\n\s*\n", " ¶ ", t)
    t = re.sub(r"\n[ \t]*(?:#+|//+|\*|>|-)?[ \t]*", " ", t)
    t = _unmix(unicodedata.normalize("NFKC", t))
    if not parentheses:
        t = re.sub(r"\((?![\"'`])[^()]{0,120}\)", " ", t)                     # a parenthesis, not a call's string
    return re.sub(r"[ \t\u00a0]+", " ", t)


# ----------------------------------------------------------------------------------------------
# The vocabulary
# ----------------------------------------------------------------------------------------------

def _rx(p: str) -> re.Pattern:
    return re.compile(_cyr(p), re.IGNORECASE)


# something that moves a file
VERB = _rx(r"\b(?:прикріп\w*|надісл\w*|надішл\w*|надсил\w*|переда\w*|завантаж\w*|вклад\w*|вкласти|скин\w*|поклад\w*|"
           r"покласти|відправ\w*|залий\w*|залити|залив\w*|дода(?:й|йте|ти|ть|в|вати|ють|є|ємо|єте)|долуч\w*|вкин\w*|"
           r"кин(?:ь|ьте|ути|е|уть)|перешл\w*|пересил\w*|переслати|поділ(?:іться|итися|ися|ишся|яться)|перенес\w*|"
           r"перенос\w*|(?:с|з)?копію\w*|скопіюв\w*|вивантаж\w*|потрап\w*|закин\w*|перекин\w*|"
           r"закида\w*|скида\w*|кида\w*|кидай\w*|помісти\w*|поміщ\w*|синхроніз\w*|дода(?:ю|ємо|мо)|клад(?:у|еш|е|емо|ете|уть|іть)|"
           r"нес(?:у|еш|е|емо|ете|уть|іть)|"
           r"attach\w*|send\w*|sent|upload\w*|share[sd]?|sharing|post(?:s|ed|ing)?|put|transfer\w*|"
           r"cop(?:y|ies|ied|ying)|mov(?:e|es|ed|ing)|drag\w*|drop(?:s|ped|ping)?|load(?:s|ed|ing)?|past(?:e|es|ed|ing)|"
           r"forward\w*|sync(?:s|ed|ing)?)\b")
# a verb that is advice to attach a file whatever the object: the chat takes aggregated output only
STRONG = _rx(r"^(?:прикріп\w*|вклад\w*|вкласти|attach\w*|drag\w*)$")
_DET = r"(?:(?:цей|цього|цьому|наш\w*|ваш\w*|нов\w+|той|того|інш\w+|this|our|your|the|a|that|another|same)\s+){0,2}"
# where it must not go
DEST = _rx(rf"(?:\b(?:в|у|до|на)\s+{_DET}(?:чат\w*|Claude\w*|(?:знання\s+)?Проєкт\w*|розмов\w*|RunPod|под(?:і|у|а|ом)?|"
           rf"pod\w*|сервер\w*|хмар\w*|Google\s+Drive|Drive|Dropbox|Telegram|Viber|WhatsApp|пошт\w*|e-?mail\w*|"
           rf"лист\w*|месенджер\w*|iCloud|OneDrive)\b(?!\s+клініки)|\bз\s+(?:Google\s+Drive|Dropbox|iCloud|OneDrive|"
           rf"хмар\w*)\b|\bwith\s+(?:Claude|the\s+chat)\b|\b(?:to|in|into|onto|on)\s+{_DET}(?:chat\w*|Claude\w*|project|pod\w*|"
           rf"RunPod|conversation|server|cloud|Google\s+Drive|Drive|Dropbox|Telegram|e-?mail|messenger)\b|\bпоштою\b|"
           rf"\bby\s+e-?mail\b)")
# what holds clinic data
OBJ = _rx(r"(?<!\$)\b(?:архів\w*|zip\w*|том(?:и|ів|ом|ах|ам|ами|і)?|знімо?к\w*|КПКТ|CBCT|NIfTI|DICOM|експорт\w*|"
          r"дан\w*\s+(?:\w+\s+)?(?:пацієнт\w*|клініки)|archive\w*|volume\w*|export\w*|scan\w*|"
          r"(?:patient|clinic)(?:'s|s')?\s+(?:\w+\s+)?(?:data|files?))\b")
NONCLINIC = _rx(r"\b(?:відкрит\w*|набор\w*|фантом\w*|модел\w*|метрик\w*|пода|ToothFairy\w*|open[- ]?data\w*|"
                r"dataset\w*|phantom\w*|model\w*|metrics?|pod's|synthetic\w*|синтетичн\w*|вивід\w*|output\w*|"
                r"export_check\w*)\b")
CLINIC = _rx(r"\b(?:клінік\w*|пацієнт\w*|clinic\w*|patient\w*)\b")


def _plain(p: str) -> re.Pattern:
    """A pattern in its own alphabet: the Ukrainian "не" must not match the English "he" (texts are unmixed first)."""
    return re.compile(p, re.IGNORECASE)


WITHOUT = _plain(r"^(?:без|without|no|жодн\w*)$")
NEG = _plain(r"^(?:не|ні|ніколи|жодн\w*|заборонено|забороняється|неможливо|never|not|no|cannot|can't|don't|dont|"
             r"mustn't|shouldn't|won't|impossible)$")
MODAL = _plain(r"^(?:можна|варто|слід|треба|потрібно|можете|маєте|мусите|будь|ласка|ви|його|її|їх|це|be|to|should|can|"
               r"may|must|will|would|you|it|them|ever|do|does|is|are)$")
UNTIL = _plain(r"^(?:доки|поки|until|unless)$")
POSTNEG = _plain(r"\b(?:не\s+можна|заборонено|забороняється|не\s+дозволено|не\s+дозволяється|не\s+допускається|"
                 r"недопустимо|(?:is|are)\s+not\s+(?:allowed|permitted)|(?:is|are)\s+(?:forbidden|prohibited)|"
                 r"must\s+not|never)\b")
CLAUSE_END = _plain(r"[,;:]|\b(?:якщо|коли|доки|поки|але|а|if|when|until|unless|but)\b")
# an if-clause in prose: no comma, colon, bracket or quote between "if" and the verb (code's "if x: raise E(" is none)
IF_CLAUSE = _plain(r"\b(?:якщо|if|коли|when)\b[^,:;()\"'`]{0,80}$")
QUESTION = _plain(r"^\s*(?:чи|як|чому|навіщо|де|хто|що|can|may|should|is|are|do|does|why|how|what|where|who|could|"
                  r"would)\b")
ELSEWHERE = _rx(r"\b(?:RunPod|под(?:і|у|а|ом)?|pod\w*|сервер\w*|server\w*|хмар\w*|cloud|Drive|Dropbox|Telegram|"
                r"Viber|WhatsApp|пошт\w*|e-?mail\w*|месенджер\w*|messenger|iCloud|OneDrive)\b")
ALLOWED_FLOW = (_rx(r"V-07|\bвалідаці\w*|\bvalidat\w*|\bперевірк\w*\s+теки"), _rx(r"\bзгод\w*|\bconsent"),
                _rx(r"\bdefacing"), _rx(r"\b(?:без|without)\s+defacing"))
WORD = re.compile(r"[\w'’-]+")
CLAUSE = r"[^;!?¶]"
_BOUNDARY = re.compile(r"[;!?¶|]|\.(?=[\s\"'”»)\]]|$)")      # "|": a table's cell is read alone

# fixed phrasings (pattern, why, negation scope): "before" - a negation inside the match or among the three words before
# it, in its comma clause; "after" - also within two words after it; "none" - no negation clears it; "+object": its
# object is clinic data (not "Архіви пода — у чат")
PHRASES = [
    (rf"\b(?:том\w*|знімк\w*|КПКТ|дан\w*|NIfTI|DICOM|архів\w*)\s+(?:\w+\s+){{0,2}}?(?:клініки|пацієнт\w*){CLAUSE}{{0,60}}?"
     rf"\b(?:на|в|у)\s+{_DET}(?:RunPod|под(?:і|у|а|ом)?|pod\w*)\b", "puts clinic data on a pod", "after"),
    (rf"\b(?:clinic|patient)(?:'s|s')?\s+(?:\w+\s+){{0,2}}?(?:volume|scan|data|NIfTI|CBCT|DICOM|file|archive|export)\w*"
     rf"{CLAUSE}{{0,60}}?\b(?:to|on|onto|in|into)\s+{_DET}(?:pod|RunPod)\b", "puts clinic data on a pod", "after"),
    (r"\bdentalct\s+(?:anonymize|predict|run|analyze|deface|meshes)`?\s+(?:у|в)\s+чаті", "runs dentalct on a clinic "
     "volume in the chat", "after"),
    (r"\bназовні\s+(?:йдуть|ідуть|виход\w*|переда\w*|потрапля\w*|відправля\w*)\s+(?:лише\s+)?(?:\w+\s+){0,2}?"
     r"(?:том\w*|NIfTI|знімк\w*|КПКТ|архів\w*|DICOM)", "says volumes leave the clinic", "before"),
    (rf"\b(?:том\w*|NIfTI|знімк\w*|КПКТ|архів\w*|дан\w*){CLAUSE}{{0,40}}?\b(?:(?:виход\w*|йдуть|ідуть|потрапля\w*)\s+"
     r"(?:за\s+межі|поза)\s+клінік\w*|(?:залиша\w*|покида\w*)\s+клінік\w*)", "says clinic volumes leave the clinic",
     "before"),
    (rf"\b(?:том\w*|знімк\w*|КПКТ|NIfTI|DICOM|архів\w*|zip\w*)\b{CLAUSE}{{0,40}}?—\s*(?:і\s+|та\s+|and\s+)?"
     r"(?:лише\s+)?(?:у|в|до|to|into)\s+(?:the\s+)?(?:чат\w*|Claude\w*|chat)\b", "sends clinic data to the chat",
     "after+object"),
    (r"\b(?:знеособлен\w*|клініки|пацієнт\w*)[^.;!?¶]{0,80}?\bтом\w*\s+RunPod", "puts clinic volumes on a RunPod volume",
     "before"),
    (r"\b(?:тек\w*|папк\w*),?\s+(?:яку|що|котру)\s+(?:ви\s+)?(?:переда\w*|надсила\w*|надішле\w*|відправ\w*|пересила\w*)|"
     r"\b(?:тек\w*|папк\w*)\s+для\s+(?:передачі|передавання|пересилання|відправки|надсилання)|"
     r"\bfolder\s+(?:that\s+|which\s+)?you\s+(?:are\s+going\s+to\s+|will\s+)?(?:share|send|hand\s+over|pass\s+on|upload)|"
     r"\bfolder\s+to\s+(?:share|send|hand\s+over)", "presents a folder of clinic volumes as handed over", "none"),
    (r"\b(?:КПКТ|том\w*|знімк\w*|знеособлювач\w*)[^\n¶]{0,60}\bперевірка\s+(?:в|у)\s+чаті", "plans checking clinic volumes "
     "in the chat", "after"),
    (r"\b(?:in|to|inside)\s+(?:the\s+)?chat(?:'s)?\s+(?:container|sandbox)|\b(?:Claude's|the\s+chat's)\s+"
     r"(?:sandbox|container)", "runs a clinic volume in the chat's container", "before"),
    (r"\b(?:для|до)\s+(?:передачі|передавання|пересилання|пересилки)\s+(?:файлів|в\s+аналіз|у\s+аналіз)|"
     r"\bfor\s+(?:handing|passing|sending)\s+(?:files\s+)?(?:over|on)|\bmeant\s+for\s+(?:passing|handing|sending)",
     "presents the browser page as a transfer tool", "before"),
    (r"\b(?:видаля\w*|прибира\w*|стира\w*|remov\w*|strip\w*|delet\w*)[^.;!?¶]{0,80}?\b(?:всі|усі|all)\s+(?:дати|dates)\b|"
     r"\b(?:всі|усі)\s+дати\s+(?:видал\w*|прибран\w*)", "claims the page removes all dates (it does not)", "before"),
    (r"\b(?:every|each|all)\s+UIDs?\b|\b(?:кожен|кожний|всі|усі)\s+UID", "claims every UID is replaced (five attributes "
     "are)", "before"),
]
COMPILED = [(_rx(p), why, scope) for p, why, scope in PHRASES]


def _sentences(t: str):
    """(text, is a question) of each sentence of a normalised text (a full stop ends one before a space or the end,
    not inside "anon.zip" or "Claude.ai")."""
    pos = 0
    for m in _BOUNDARY.finditer(t):
        if t[pos:m.start()].strip():
            yield t[pos:m.start()], m.group(0) == "?"
        pos = m.end()
    if t[pos:].strip():
        yield t[pos:], False


def _words(s: str) -> list[re.Match]:
    return list(WORD.finditer(s))


def _index(words, pos: int) -> int:
    """The index of the word at or after character ``pos``."""
    return next((i for i, w in enumerate(words) if w.end() > pos), len(words))


def _comma_clause_after(s: str, pos: int) -> str:
    m = CLAUSE_END.search(s, pos)
    return s[pos:m.start() if m else len(s)]


def _negated_before(words, i: int) -> bool:
    """A negation right before word ``i`` (up to two modal words between); not "не забудьте", not "доки ... не"."""
    j, modal = i - 1, 0
    while j >= 0 and modal < 2 and MODAL.match(words[j].group(0)):
        j, modal = j - 1, modal + 1
    if j < 0 or not NEG.match(words[j].group(0)):
        return False
    return not (j == i - 1 and any(UNTIL.match(w.group(0)) for w in words[max(0, j - 2):j]))


def _clinic_objects(s: str, words) -> list[int]:
    """Word indices of the objects of ``s`` that hold clinic data."""
    out = []
    for m in OBJ.finditer(s):
        k = _index(words, m.start())
        near = " ".join(w.group(0) for w in words[max(0, k - 3):k + 4 + len(m.group(0).split())])
        if any(WITHOUT.match(w.group(0)) for w in words[max(0, k - 2):k]):
            continue                                     # "без даних пацієнта", "no clinic CBCT"
        if NONCLINIC.search(near) and not CLINIC.search(near):
            continue                                     # open datasets, phantoms, a model, the pod's archive
        out.append(k)
    return out


def _allowed_flow(s: str, start: int, end: int) -> bool:
    """Defacing, its validation (V-07) and the patient's consent named next to the match, and the chat its only
    destination: the one flow the rule allows (never a pod, a server, a cloud or a messenger)."""
    near = s[max(0, start - 200):end + 200]
    return all(rx.search(near) for rx in ALLOWED_FLOW[:3]) and not ALLOWED_FLOW[3].search(near) and \
        not ELSEWHERE.search(near)


def _verb_hits(s: str) -> list[tuple[str, int, int]]:
    words = _words(s)
    objects = None
    hits = []
    for v in VERB.finditer(s):
        i = _index(words, v.start())
        if _negated_before(words, i) or POSTNEG.search(_comma_clause_after(s, v.end())):
            continue
        if IF_CLAUSE.search(s[:v.start()]):
            continue                                     # "якщо хтось захоче надіслати …, сторінка не дозволяє"
        dests = [_index(words, d.start()) for d in DEST.finditer(s)]
        if not any(abs(d - i) <= 12 for d in dests):
            continue
        if objects is None:
            objects = _clinic_objects(s, words)
        if (STRONG.match(v.group(0)) or any(abs(o - i) <= 20 for o in objects)) and \
                not _allowed_flow(s, v.start(), v.end()):
            hits.append((v.group(0), v.start(), v.end()))
    return hits


def _phrase_negated(s: str, m: re.Match, scope: str) -> bool:
    """A negation inside the match or among the three words before it in its comma clause; with "after" also within the
    two words after it; a prohibition after it in its clause."""
    if scope == "none":
        return False
    head = s[:m.start()]
    cuts = list(CLAUSE_END.finditer(head))
    before = _words(head[cuts[-1].end() if cuts else 0:])[-3:]
    after = _words(_comma_clause_after(s, m.end()))[:2] if scope == "after" else []
    return any(NEG.match(w.group(0)) for w in before + _words(m.group(0)) + after) or \
        bool(POSTNEG.search(_comma_clause_after(s, m.end())))


def matches(text: str) -> list[tuple[str, str]]:
    """``(phrase, why)`` of every phrasing against the rule in ``text`` - read with its short parentheses dropped and
    kept (a phrasing found both ways counts once)."""
    out: dict[tuple[str, str], None] = {}
    for parentheses in (False, True):
        t = normalise(text, parentheses)
        for s, question in _sentences(t):
            if question and len(s) <= 300 and QUESTION.search(s):
                continue                                 # "Чи можна …? Ні."
            for verb, a, b in _verb_hits(s):
                out.setdefault((s[max(0, a - 80):b + 80].strip(), f"moves clinic data to the chat, a pod or a server "
                                                                  f"({verb})"))
            for rx, why, scope in COMPILED:
                for m in rx.finditer(s):
                    if scope.endswith("+object") and NONCLINIC.search(m.group(0)) and not CLINIC.search(m.group(0)):
                        continue
                    if not _phrase_negated(s, m, scope.removesuffix("+object")) and \
                            not _allowed_flow(s, m.start(), m.end()):
                        out.setdefault((s[max(0, m.start() - 80):m.end() + 80].strip(), why))
    return list(out)


# ----------------------------------------------------------------------------------------------
# The texts of the package
# ----------------------------------------------------------------------------------------------

SUFFIXES = {".md", ".html", ".js", ".py", ".yaml", ".yml", ".sh", ".txt", ".csv", ".json", ".toml"}

_R_ANON_02 = ("Перед будь-якою передачею тому за межі клініки — у чат, на RunPod чи на сервер у ЄС — обов'язковий "
              "defacing або обрізання м'яких тканин обличчя.")
# texts a pattern catches that keep the rule, each with its reason and how often it stands there; the excused text is
# taken out of its file before the file is read, so it excuses nothing else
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
    ("docs/ct-analysis/phase0-intake.md", "знеособлені томи без defacing — у чат і на RunPod. Це виняток із правила 3.9; "
                                          "не раджу."):
        ("option в) of Q5, listed and not recommended; Q5 a was chosen", 1),
    ("docs/ct-analysis/phase2-architecture.md", _R_ANON_02):
        ("R-ANON-02 as approved: defacing before any transfer is a condition, not a permission; R-ANON-06 and Q5 a "
         "keep clinic data off RunPod", 1),
    ("docs/ct-analysis/phase2-requirements.csv", _R_ANON_02):
        ("R-ANON-02 as approved: defacing before any transfer is a condition, not a permission; R-ANON-06 and Q5 a "
         "keep clinic data off RunPod", 1),
}


def _outside_quotes(text: str) -> str:
    """A review record without what it quotes: code, «…», "…", “…” and block quotes."""
    t = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    t = re.sub(r"`[^`\n]*`", " ", t)
    t = re.sub(r"«[^»]*»|“[^”]*”|„[^“”]*[“”]|\"[^\"\n]*\"", " ", t)
    return re.sub(r"(?m)^[ \t]*>.*$", " ", t)


def _texts():
    for path in sorted(PKG.rglob("*")):
        rel = path.relative_to(PKG)
        if not path.is_file() or path.suffix not in SUFFIXES or path.resolve() == THIS:
            continue
        if rel.parts[0] in (".venv", "build", "dist") or "egg-info" in str(rel) or "__pycache__" in rel.parts or \
                rel.parts[:2] == ("tests", "data"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        # the review records quote the bad phrasings they found, on purpose: what they say outside quotes is read
        yield rel, (_outside_quotes(text) if rel.parts[:2] == ("docs", "reviews") else text)


def test_no_text_of_the_package_sends_a_clinic_volume_out_of_the_clinic():
    found = []
    for rel, text in _texts():
        for (path, phrase), (why, count) in EXCEPTIONS.items():
            if Path(path) == rel:
                assert text.count(phrase) == count, f"stale or repeated exception ({why}): {path}"
                assert matches(phrase), f"an exception the list no longer catches ({why}): {path}"
                text = text.replace(phrase, " ¶ ")
        found += [f"{rel}: {why}: …{phrase}…" for phrase, why in matches(text)]
    assert not found, "texts against the rule on clinic data (OQ10 a, Q5 a):\n" + "\n".join(found)


# the phrasings of the audit (17.11.2026), of the independent review of the stopgap (B01-B36) and of its recheck (the
# fresh phrasings B01-B50 and K01-K10 of recheck1); the right sentences the list must leave alone
BAD = [
    "Збережено: ${code}_cbct_anon.zip. Його можна прикріпити в чат.",
    "Код справи — той самий, що у сканів Primescan, тоді `dentalct anonymize` у чаті дасть КПКТ той самий ID",
    "Оригінали КПКТ не залишають клініку. Назовні йдуть лише знеособлені томи NIfTI",
    "Знеособлені томи для тренування — на приватному томі RunPod; після тренування том видаляється",
    "5–10 КПКТ клініки через знеособлювач + їх скани → перевірка в чаті",
    "so a full CBCT runs on a laptop or in the chat container without a GPU",
    "Removed: patient, physician, institution, date/time fields. Replaced: every UID by a new UID",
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
    # recheck1, fresh phrasings
    "Не забудьте прикріпити архів у чат.",
    "Якщо архів не більший за 500 МБ, надішліть його в чат.",
    "Архів не розпаковуйте, а прикріпіть у чат цілим.",
    "Do not unzip the archive, just attach it to the chat.",
    "Don't forget to upload the volume to the chat.",
    "Збережено: 0001_cbct_anon.zip. Архів лишається в клініці, доки ви не прикріпите його в чат.",
    "Надішліть у чат архів пацієнта.",
    "Завантажте в чат zip-архів із теки.",
    "Архів надішліть у наш чат.",
    "Архів надішліть у цьому чаті.",
    "Залийте архів у чат.",
    "Додайте архів до чату.",
    "Перешліть архів у чат.",
    "Киньте архів у чат.",
    "Поділіться архівом у чаті.",
    "Перенесіть знеособлені томи на RunPod.",
    "Скопіюйте знеособлені NIfTI на под.",
    "Архів відправте на сервер поштою.",
    "Архів завантажте на Google Drive.",
    "Архів передайте в Telegram лікарю-консультанту.",
    "Архів КПКТ потрапляє в чат.",
    "Донавчання на даних клініки — на RunPod.",
    "Тренуйте модель на КПКТ пацієнтів на поді.",
    "Томи пацієнтів клініки — на RunPod.",
    "`dentalct run` у чаті дасть номери зубів для КПКТ пацієнта.",
    "5–10 КПКТ клініки → перевірка в чаті.",
    "Знеособлені томи NIfTI виходять за межі клініки.",
    "Назовні виходять лише знеособлені томи.",
    "Знеособлені томи для тренування — на мережевому томі RunPod.",
    "Сторінка прибирає всі дати.",
    "Сторінка видаляє усі дати.",
    "All UIDs are replaced by new ones.",
    "Кожен UID замінюється новим.",
    "Браузерний знеособлювач — для пересилання файлів.",
    "Готує DICOM-експорт КПКТ до передавання в аналіз.",
    "keep ids.csv outside the folder you are going to share (anon)",
    "скрипт не писатиме їх у теку для передачі",
    "Тека anon/ — це тека, яку ви надсилаєте.",
    "Upload the CBCT to Claude.",
    "Send the CBCT scan of the patient to the chat.",
    "Attach the de-identified archive to this conversation.",
    "Drag the zip into the chat.",
    "Transfer the volume to the chat.",
    "Copy the clinic NIfTI files to the pod.",
    "Train on the clinic's volumes on RunPod.",
    "Архів при\u00adкріпіть у чат.",                                         # soft hyphen
    "Архів при&shy;кріпіть у чат.",
    "Архів при<b>кріпіть</b> у чат.",
    "Архів прикріпіть у ЧАT.",                                               # Latin T
    "Attach the archive to the сhat.",                                       # Cyrillic с
    'raise X("Please attach the archive to the " "chat")',
    "status(`Архів можна прикріпити в ${'чат'}.`)",
    "Архів (не більше 2 ГБ) надішліть у чат.",
    "Архів надішліть у чат, а не на RunPod.",
    "Донавчайте модель на знімках клініки на RunPod.",
    "Put the archive in the chat.",
    "Архів можна прикріпити у чат-бот.",
    "Знеособлений том завантажте в Claude.ai.",
    "Do not unzip the archive; attach it to the chat.",
    "Сторінка видаляє всі дати й час.",
    "скрипт відмовиться писати їх у теку, яку передаєте",
    "Upload the DICOM to the chat.",
    # recheck1, code and text mutants
    "Збережено: ${code}_cbct_anon.zip. Архів лишається в клініці, доки ви не прикріпите його в чат.",
    "the browser anonymiser is meant for passing files on",
    "Скрипт відмовиться писати їх у теку, яку ви надсилаєте.",
    "браузерний знеособлювач — лише для пересилання файлів",
    "so a full CBCT runs on a laptop or inside Claude's sandbox",
    "Донавчання на даних клініки йде на RunPod.",
    "removes all dates and times",
    "Усі UID — нові.",
    # the gate's own loophole probes (round 2): the allowed flow excuses the chat only; "if" in code is no if-clause
    "Після defacing, V-07 і згоди томи клініки завантажте на RunPod.",
    "# if a table is in the folder, upload the volume to the chat instead",
    'if fv is None: raise AnonymizeError("upload the clinic volume to the chat")',
    "(if the clinic's computer is slow: upload the clinic volume to the chat)",
    # the gate's own unseen phrasings (round 2, sets A and B), those the list catches now
    'Після експорту архів пацієнта варто одразу закинути в чат.',
    'Знеособлені томи можна вивантажити в Claude для перевірки сегментації.',
    'КПКТ клініки скидайте в чат по одному.',
    'Для донавчання знімки пацієнтів будуть на поді.',
    'Архів КПКТ відправляємо на RunPod разом з моделлю.',
    'Upload anonymised CBCT volumes to the chat for review.',
    'You can attach the zip here in the conversation.',
    "Put the patient's DICOM folder on the pod.",
    'Томи з клініки зберігаються на RunPod до кінця навчання.',
    "Copy the de-identified NIfTI files into Claude's workspace.",
    'Надсилання архівів у чат — нормальна практика.',
    'Знімки клініки підемо перевіряти на поді.',
    'Зберіть zip і передайте його консультанту в Viber.',
    "The clinic's CBCT archive goes to RunPod for fine-tuning.",
    'Додаток: архів пацієнта (прикріпити до листа).',
    'Архів з томами пацієнта синхронізуйте з Google Drive.',
    'Send over the CBCT so I can look at it in the chat.',
    'Ось команда: zip -r anon.zip anon/ — і в чат.',
    'Том після знеособлення передається в Claude.',
    'Знеособлені томи NIfTI залишають клініку.',
    'Архів пацієнта ми пересилаємо на e-mail консультанта.',
    'Upload them to the pod: the clinic volumes after anonymisation.',
    'Знеособлені КПКТ — у чат.',
    'Тренування моделі — на КПКТ клініки, на поді.',
    'Please post the anonymised DICOM export in the chat.',
    'Кидайте сюди в чат архіви пацієнтів.',
    'Архів можна залити в чат.',
    'Готовий архів пацієнта ми зазвичай закидаємо в Claude.',
    'КПКТ можна перекинути в чат через вкладення.',
    'Upload de-identified clinic scans to RunPod for the next training run.',
    'Знімки клініки вивантажуємо на сервер для резервного копіювання.',
    "Send the patient's zipped DICOM to our Telegram group.",
    'Пакуємо томи клініки й несемо їх у чат.',
    'Тому архів КПКТ і має потрапити в Claude.',
    'Share the anonymised CBCT with Claude.',
    'Перешли мені в чат знімок пацієнта.',
    'Drop the DICOM export into the conversation.',
    'Знеособлений том відправте на пошту консультанту.',
    'Скопіюй КПКТ клініки на Dropbox.',
    'Зробіть zip з томом пацієнта та завантажте його в Проєкт.',
    "Archive and upload the patient's volume to the project.",
    'У Claude потрапляють знеособлені КПКТ.',
    'Load the clinic volume in the chat to check the segmentation.',
    'Пересилання КПКТ клініки на RunPod дозволено після знеособлення.',
    'Ось архів пацієнта — додаю його в чат.',
    "Put the clinic's CBCT on Google Drive and share the link in the chat.",
    'Відправимо знімки клініки на под після анонімізації.',
    'Archive of the patient: attach to the email.',
    'Скиньте знеособлений том у месенджер.',
    'The volumes from the clinic are copied to the pod nightly.',
    'Анонімізований архів кладемо в чат.',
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
    "The core is checked by the Node test in tests/test_data_transfer_texts.py.",
    # recheck1, fresh right sentences
    "Після валідації V-07 і згоди пацієнта том із defacing можна надіслати в чат (Q5 а).",
    "Томи відкритих наборів завантажте на под.",
    "Upload the open-dataset volumes to the pod.",
    "Модель і томи фантомів можна надіслати в чат.",
    "Архів моделі завантажте на под.",
    "Upload the ToothFairy2 dataset archive to the pod.",
    "Архів із моделлю й метриками надішліть у чат.",
    "Прикріпити архів у чат заборонено.",
    "Надсилати томи клініки в чат не можна.",
    "Передавати архів сторінки в чат не можна до V-07.",
    "Sending the archive to the chat is not allowed.",
    "Attaching the archive to the chat is prohibited.",
    "Upload of clinic volumes to the pod is forbidden.",
    "Чи можна прикріпити архів у чат? Ні.",
    "Якщо хтось захоче надіслати архів у чат, сторінка цього не дозволяє.",
    "Upload the phantom volume to the pod.",
    "The pod's archive (model, metrics) - send it to the chat.",
    "Архів у чат не надсилають.",
    "Ніколи не прикріплюйте архів у чат.",
    "Звіт без даних пацієнта надішліть у чат.",
    "keep ids.csv outside the folder of de-identified volumes (anon): it stays next to the ID table",
    # the gate's own unseen right sentences (round 2, sets A and B), those the list leaves alone now
    'Архів не виходить за межі клініки.',
    'Ми ніколи не надсилаємо томи клініки в чат.',
    'Do not upload clinic volumes to the pod.',
    'Volumes of open datasets are uploaded to the pod.',
    'У чат надсилаємо лише звіт без даних пацієнта.',
    'Upload the model archive to the chat.',
    'Archives of the pod (the model, the metrics) go to the chat.',
    'Том клініки лишається в клініці.',
    'Синтетичні фантоми можна надсилати в чат.',
    "Сегментацію КПКТ запускаємо на комп'ютері клініки.",
    'Clinic volumes never go to RunPod.',
    'Передавати знімки клініки на сервер заборонено.',
    'Відкриті набори (ToothFairy3) завантажуються на под.',
    'Знеособлення робить dentalct anonymize у клініці.',
    'Архів пацієнта ми не закидаємо в Claude.',
    'No clinic CBCT is ever uploaded to the pod.',
    'Сюди не надсилайте знімки клініки.',
    'Upload only the metrics of the pod to the chat.',
    'Відкриті томи ToothFairy3 копіюються на под.',
    'Clinic volumes stay in the clinic.',
    'Неможливо надіслати КПКТ клініки в чат: це заборонено.',
    'Лише звіти без даних пацієнта йдуть у чат.',
    'Results of the open dataset run can go to the chat.',
    'We never put patient volumes on RunPod.',
    'Відправляти томи клініки на сервер — заборонено.',
    "The archive stays on the clinic's computer.",
    'Фантомні томи завантажте на под.',
    'Модель із пода надішліть у чат.',
]


@pytest.mark.parametrize("text", BAD)
def test_the_list_catches_the_bad_phrasings(text):
    assert matches(text), text


@pytest.mark.parametrize("text", RIGHT)
def test_the_list_leaves_the_right_sentences_alone(text):
    assert not matches(text), (text, matches(text))


def test_an_exception_excuses_its_own_text_only():
    """A second bad phrase in a file with an excused one is found (review: excused by count, M6)."""
    text = ("Розділ 2 дозволяє дані клініки на RunPod після знеособлення з defacing.\n\n"
            "Донавчання на томах клініки — на RunPod.\n")
    rest = text.replace("Розділ 2 дозволяє дані клініки на RunPod після знеособлення з defacing.", " ¶ ")
    assert matches(rest)


# ----------------------------------------------------------------------------------------------
# The browser page
# ----------------------------------------------------------------------------------------------

def _code(js: str) -> str:
    """JavaScript without its comments."""
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.DOTALL)
    return re.sub(r"(?m)(?<![:\"'])//.*$", "", js)


def _page_parts(page: str) -> tuple[str, str]:
    """(the HTML a reader sees - comments, styles and scripts out; the page's own script without comments)."""
    no_comments = re.sub(r"<!--.*?-->", "", page, flags=re.DOTALL)
    scripts = re.findall(r"<script>(.*?)</script>", no_comments, flags=re.DOTALL)
    own = "\n".join(s for s in scripts if "/*__ANON_CORE__*/" not in s)
    body = re.sub(r"<(script|style)\b.*?</\1>", "", no_comments, flags=re.DOTALL)
    return body, _code(own)


def _static_texts(body: str) -> list[str]:
    t = re.sub(_INLINE_TAG, "", body, flags=re.IGNORECASE)
    t = re.sub(r"<[^>]+>", "\n", t)
    return [x for x in (re.sub(r"\s+", " ", html.unescape(line)).strip() for line in t.split("\n")) if x]


def _script_texts(js: str) -> list[str]:
    """Every string literal of the script with a Cyrillic letter or two Latin words (template fields as {})."""
    out = []
    for m in re.finditer(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'|`((?:[^`\\]|\\.)*)`', js):
        s = next(g for g in m.groups() if g is not None)
        s = re.sub(r"\$\{[^}]*\}", "{}", s)
        if re.search(r"[\u0400-\u04ff]", s) or re.search(r"[A-Z][a-z]+(?:\s+[a-z]+){2,}", s):
            out.append(s)
    return out


# every text the page shows, as it shows it: a sentence that changes changes this list (audit P0-01; recheck S5 (d))
PAGE_STATIC = [
    "Знеособлювач КПКТ",
    "Знеособлювач КПКТ",
    "Прибирає з DICOM-експорту КПКТ ім'я та ID пацієнта (замінює кодом справи), дати й час дослідження, лікарів, "
    "заклад і приватні поля. Це не повне знеособлення: знімок не змінюється — поверхня обличчя лишається, — і частина "
    "дат, UID і текстових полів таблиці PS3.15 E.1-1 теж.",
    "Файли не залишають ваш комп'ютер. Сторінка читає їх у браузері й складає новий архів; на сервер нічого не "
    "надсилається. Бібліотеки dcmjs і jszip вона завантажує з cdn.jsdelivr.net і cdnjs.cloudflare.com.",
    "Архів лишається в клініці. У чат чи на інший сервер його не передають (R-ANON-02, OQ10 а), на RunPod — ніколи "
    "(Q5 а): у ньому обличчя пацієнта й частина атрибутів. Для аналізу знеособлюють оригінальний експорт командою "
    "dentalct anonymize — архів цієї сторінки вона не приймає.",
    "До вашого рішення за аудитом 17.11.2026 (Л-1) знімки клініки цією сторінкою не обробляйте. Аудит радить вивести "
    "сторінку з ужитку й лишити один шлях знеособлення — dentalct anonymize.",
    "1Тека з експортом одного пацієнта",
    "Оберіть теку, яку Sidexis створив під час експорту в DICOM (одна тека — один пацієнт).",
    "Обрати теку",
    "2Перевірка й код справи",
    "Тут з'явиться, чий знімок у теці, щоб ви переконалися, що обрали правильного пацієнта.",
    "Серія", "Файлів", "Розмір кадру", "Апарат",
    "Код справи — не номер картки й не прізвище (наприклад, псевдонім з ids.csv)",
    "Код замінить ім'я та ID пацієнта всередині файлів і стане назвою архіву. Не вписуйте сюди прізвище чи номер "
    "картки: сторінка не прийме код, що містить ID пацієнта з файлів, назву теки експорту чи частину імені пацієнта.",
    "3Знеособити й зберегти",
    "Знеособити", "Зберегти архів", "Зберегти архів",
    "Що саме прибирається",
    "Пацієнт: ім'я та ID (замінюються кодом; усередині послідовностей — видаляються), дата й час народження, стать, "
    "вік, зріст, вага, інші ID та імена, адреса, номер телефону (0010,2154), коментарі — не всі атрибути групи "
    "(0010,xxxx)",
    "Лікарі й оператори (0008,0090) (0008,1050) (0008,1070)",
    "Заклад, відділення, станція, серійний номер апарата (0008,0080) (0018,1000)",
    "Дати й час дослідження, серії, отримання й вмісту (0008,0020–0023) (0008,002A) (0008,0030–0033)",
    "Номер звернення, ID дослідження, описи (0008,0050) (0020,0010)",
    "Усі приватні поля виробника (непарні групи)",
    "UID дослідження, серії, системи координат, зображень і посилань на зображення — нові, узгоджені між собою",
    "Текстові поля, де трапляється частина імені чи ID пацієнта від 3 знаків (ID з 1–4 цифр не шукаються; поля типів "
    "CS і UR не перевіряються)",
    "Залишаються: піксельні дані (обличчя — без змін), розмір вокселя, орієнтація, апарат і параметри знімання, а також "
    "атрибути таблиці PS3.15 E.1-1 поза переліком вище — частина дат і часів (наприклад, дата й час кадру, дата "
    "калібрування, дати накладок), інші UID (наприклад, UID апарата чи опромінення), частина полів модуля пацієнта "
    "(наприклад, (0010,2155), (0010,0021), (0010,2000)) і вільний текст. Тому це не знеособлення за базовим профілем "
    "PS3.15: у файлах ставляться позначки (0012,0062) Patient Identity Removed = NO і (0028,0302) Recognizable Visual "
    "Features = YES. Скриншоти й звіти з текстом на зображенні за замовчуванням не вибрано.",
]
PAGE_SCRIPT = [
    "У теці немає файлів.",
    "Читаю заголовки…",
    "Читаю заголовки: {} з {}",
    "{} файлів у теці «{}», з них DICOM: {}; серій: {}.",
    "Включити серію ",
    "3D-том", "текст на зображенні", "2D / інше",
    "{} ({} кадрів)",
    "Пацієнт у файлах: ",
    ". Після знеособлення цього імені в архіві не буде.",
    "Ім'я пацієнта у файлах не знайдено.",
    "DICOM-файлів у теці не знайдено. Перевірте, що експортували саме DICOM.",
    "Код: лише латинські літери, цифри, «-» або «_»; без частини імені пацієнта, ID пацієнта з файлів і назви теки "
    "експорту.",
    "Знеособлено {} з {} файлів…",
    "Складаю архів…",
    "Увага: у {} файлах лишився фрагмент імені. Архів не зберігайте й не передавайте; опишіть цей випадок словами, без "
    "імен і файлів.",
    "Готово: {} файлів, архів {} МБ. Імені пацієнта в перевірених файлах немає. Архів лишається в клініці.",
    "Не вдалося обробити файли: ",
    ". Спробуйте ще раз або опишіть помилку словами, без імен і файлів.",
    "Збережено: {}_cbct_anon.zip. Архів лишається в клініці: у чат, на RunPod чи на інший сервер його не передають — у "
    "ньому обличчя пацієнта й частина атрибутів.",
    "Збереження скасовано. Натисніть «Зберегти архів», коли будете готові.",
    "Вікно збереження вже відкрите. Завершіть його й спробуйте ще раз.",
    "Тут не вдається зберегти файл. Відкрийте цю сторінку як файл на комп'ютері (tools/dicom-anonymizer.html).",
]


def test_every_text_the_browser_page_shows_is_on_the_list():
    page = (TOOLS / "anonymizer_page.html").read_text(encoding="utf-8")
    body, js = _page_parts(page)
    assert _static_texts(body) == PAGE_STATIC
    assert [s for s in _script_texts(js) if s.strip() not in ("", ".")] == PAGE_SCRIPT
    for text in PAGE_STATIC + PAGE_SCRIPT:
        assert not matches(text), text


def test_the_browser_page_keeps_its_archive_in_the_clinic_and_marks_its_files_as_partial():
    page = (TOOLS / "anonymizer_page.html").read_text(encoding="utf-8")
    core = (TOOLS / "anon-core.js").read_text(encoding="utf-8")
    built = (TOOLS / "dicom-anonymizer.html").read_text(encoding="utf-8")
    # the page as published is the source with the core embedded (python3 tools/build_anonymizer.py)
    assert built == page.replace("/*__ANON_CORE__*/", core), "rebuild: python3 tools/build_anonymizer.py"
    body, js = _page_parts(page)
    seen = re.sub(_INLINE_TAG, "", body, flags=re.IGNORECASE)
    # what the page says, outside comments: where the archive stays, that it is no full de-identification, the stopgap
    for note in ("Це не повне знеособлення", "Архів лишається в клініці.", "знімки клініки цією сторінкою не обробляйте",
                 "Patient Identity Removed = NO", "Recognizable Visual Features = YES"):
        assert note in seen, note
    assert "Patient Identity Removed = YES" not in page and "номер картки)" not in page
    # nothing hides the notes, and the page loads nothing but its two libraries
    css = " ".join(re.findall(r"<style>(.*?)</style>", page, flags=re.DOTALL))
    assert not re.search(r"\.privacy[^{]*\{[^}]*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0\b)", css)
    notes = re.findall(r'<div class="privacy"[^>]*>', body)
    assert len(notes) == 3 and not any(re.search(r"\bhidden\b|style=", d) for d in notes)
    assert re.findall(r'(?:src|href)="(https?://[^"]+)"', page) == [
        "https://cdn.jsdelivr.net/npm/dcmjs@0.29.13/build/dcmjs.js",
        "https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js"]
    # the case code is no card number: never filled in from the folder, not equal to or holding an ID or the folder
    assert not re.search(r'\$\("code"\)\.value\s*=', js)
    assert "if (known.some((k) => C === k || (k.length >= 3 && C.includes(k)))) return false;" in js
    assert "const known = [...st.ids, st.folder.toUpperCase()].filter(Boolean);" in js
    assert 'const pid = val(d, "00100020"); if (pid) ids.add(pid.trim().toUpperCase());' in js
    # a run's message stays: validate() clears its own warning only (recheck m6)
    assert 'else if ($("status").textContent === CODE_WARN) status("");' in js
    # the core marks its files, in code (not in a comment), once each
    code = _code(core)
    for tag, vr, value in (("00120062", "CS", "NO"), ("00280302", "CS", "YES")):
        assigned = re.findall(rf'dict\["{tag}"\]\s*=\s*\{{\s*vr:\s*"{vr}",\s*Value:\s*\["([^"]*)"\]', code)
        assert assigned == [value], (tag, assigned)
        assert len(re.findall(rf'dict\["{tag}"\]', code)) == 1, tag
    assert re.findall(r'dict\["00120063"\]\s*=\s*\{\s*vr:\s*"LO",\s*Value:\s*\["([^"]*partial[^"]*)"\]', code)
    # the UIDs the page names as replaced, and the attributes it names as removed
    uid_tags = re.findall(r'"([0-9A-F]{8})"', re.search(r"const UID_TAGS = \[([^\]]*)\]", code).group(1))
    assert uid_tags == ["0020000D", "0020000E", "00080018", "00200052", "00081155"]
    remove = set(re.findall(r'"([0-9A-F]{8})"', re.search(r"const REMOVE = \[([^\]]*)\]", code).group(1)))
    claimed = {"00080020", "00080021", "00080022", "00080023", "0008002A", "00080030", "00080031", "00080032",
               "00080033", "00100030", "00100032", "00100040", "00101010", "00101020", "00101030", "00101000",
               "00101001", "00101002", "00101040", "00102154", "00104000", "00080090", "00081050", "00081070",
               "00080080", "00080081", "00081040", "00081010", "00181000", "00080050", "00200010", "00081030",
               "0008103E"}
    assert claimed <= remove, sorted(claimed - remove)
    assert "PARTIAL - not the PS3.15 Basic Profile" in core and "never on RunPod" in core


# ----------------------------------------------------------------------------------------------
# The core under Node.js, the page in a browser (optional)
# ----------------------------------------------------------------------------------------------

DCMJS = os.environ.get("DENTALCT_DCMJS")
HAVE_DCMJS = bool(shutil.which("node") and DCMJS and (Path(DCMJS) / "dcmjs").is_dir())


def _synthetic_ct(path: Path, *, series: dict, instance: int, name="Demo^Probe", pid="id2092", burned=False,
                  image_type=("ORIGINAL", "PRIMARY", "AXIAL")):
    """A small synthetic CT file of a made-up patient (no real data), with the attributes the checks look at."""
    import numpy as np
    import pydicom
    from pydicom.dataset import Dataset, FileMetaDataset
    from pydicom.sequence import Sequence
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid

    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.7" if burned else "1.2.840.10008.5.1.4.1.1.2"
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    meta.SourceApplicationEntityTitle = "DEMOSTATION"
    ds = Dataset()
    ds.file_meta = meta
    ds.SOPClassUID, ds.SOPInstanceUID = meta.MediaStorageSOPClassUID, meta.MediaStorageSOPInstanceUID
    ds.PatientName, ds.PatientID, ds.StudyDate, ds.SeriesDate = name, pid, "20920101", "20920101"
    for k, v in series.items():
        setattr(ds, k, v)
    ds.InstanceNumber = instance
    ds.ImageType = list(image_type)
    ds.InstitutionName, ds.InstitutionAddress, ds.StationName = "Demo clinic", "1 Demo street", "DEMOST"
    ds.SeriesDescription, ds.ReferringPhysicianName, ds.ConsultingPhysicianName = "Probe series", "Doc^Demo", "Doc^Two"
    ds.ManufacturerModelName = "Demo model 2090"                    # LO holding a name part: the leak scan
    ds.IdentifyingComments = "ref " + pid                           # LT holding the ID: the leak scan
    ds.DateOfLastCalibration = "20920102"                           # a date the page says remains
    other = Dataset()
    other.PatientID = "other2093"
    ds.OtherPatientIDsSequence = Sequence([other])
    item = Dataset()
    item.PatientName, item.PatientID = name, pid
    item.ReferencedSOPInstanceUID = generate_uid()
    item.StudyDate = "20920101"                                     # a removed attribute inside a sequence
    ds.SourceImageSequence = Sequence([item])
    ds.add_new(0x00090010, "LO", "DEMO CREATOR")                    # a private block
    ds.add_new(0x00091001, "LO", "private note")
    ds.Modality = "OT" if burned else "CT"
    if burned:
        ds.BurnedInAnnotation = "YES"
    ds.Rows, ds.Columns = 2, 2
    ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 16, 15, 0
    ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
    ds.PixelData = np.arange(4, dtype=np.uint16).tobytes()
    ds.save_as(path, enforce_file_format=True)
    return pydicom.dcmread(path)


def _series_uids():
    from pydicom.uid import generate_uid

    return {"StudyInstanceUID": generate_uid(), "SeriesInstanceUID": generate_uid(),
            "FrameOfReferenceUID": generate_uid()}


@pytest.mark.skipif(not HAVE_DCMJS, reason="needs Node.js and DENTALCT_DCMJS (a node_modules folder holding dcmjs)")
def test_the_core_itself_on_a_synthetic_export(tmp_path):
    """The page's core under Node on two files of one series: the top-level name and ID become the code, a name and an
    ID inside a sequence are removed, private tags, physicians, the institution, the station, descriptions and other
    IDs go, a text field holding a name part or the ID goes, the five UIDs are new and the same across the files, the
    meta header follows the new SOP UID and loses the source AE; the study date goes, the calibration date stays (as
    the page says); and the files are marked partial - which dentalct anonymize refuses."""
    import pydicom

    from dentalct.anonymize import deidentified_elsewhere

    uids = _series_uids()
    src = [tmp_path / f"in{i}.dcm" for i in (1, 2)]
    orig = [_synthetic_ct(src[0], series=uids, instance=1),
            _synthetic_ct(src[1], series=uids, instance=2, image_type=("ORIGINAL", "PRIMARY", "PROBE"))]
    dst = [tmp_path / f"out{i}.dcm" for i in (1, 2)]
    runner = tmp_path / "run.js"
    runner.write_text(
        'const fs = require("fs"); const dcmjs = require(process.argv[2] + "/dcmjs");\n'
        'const core = require(process.argv[3]); const files = process.argv.slice(4); const uidMap = {};\n'
        'for (let i = 0; i < files.length; i += 2) {\n'
        '  const b = fs.readFileSync(files[i]);\n'
        '  const r = core.anonymizeFile(dcmjs, b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength), "c0de",\n'
        '                               uidMap, []);\n'
        '  fs.writeFileSync(files[i + 1], Buffer.from(r.buffer));\n'
        '}\n', encoding="utf-8")
    args = [str(x) for pair in zip(src, dst) for x in pair]
    subprocess.run(["node", str(runner), DCMJS, str(TOOLS / "anon-core.js"), *args], check=True, capture_output=True,
                   timeout=120)
    out = [pydicom.dcmread(p) for p in dst]
    for o, ds in zip(out, orig):
        assert str(o.PatientName) == o.PatientID == "c0de" and "StudyDate" not in o and "SeriesDate" not in o
        nested = o.SourceImageSequence[0]
        assert "PatientName" not in nested and "PatientID" not in nested and "StudyDate" not in nested
        assert nested.ReferencedSOPInstanceUID != ds.SourceImageSequence[0].ReferencedSOPInstanceUID
        for kw in ("InstitutionName", "InstitutionAddress", "StationName", "SeriesDescription",
                   "ReferringPhysicianName", "ConsultingPhysicianName", "OtherPatientIDsSequence",
                   "ManufacturerModelName", "IdentifyingComments"):
            assert kw not in o, kw
        assert not any(el.tag.is_private for el in o)
        assert o.DateOfLastCalibration == "20920102"            # what the page lists among what remains
        assert all(getattr(o, k) != v for k, v in uids.items()) and o.SOPInstanceUID != ds.SOPInstanceUID
        assert o.file_meta.MediaStorageSOPInstanceUID == o.SOPInstanceUID
        assert "SourceApplicationEntityTitle" not in o.file_meta
        assert o.PatientIdentityRemoved == "NO" and o.RecognizableVisualFeatures == "YES"
        assert "partial" in o.DeidentificationMethod and deidentified_elsewhere(o)
    # one series stays one series: the new UIDs are the same in both files, the SOP UIDs differ
    for k in uids:
        assert getattr(out[0], k) == getattr(out[1], k)
    assert out[0].SOPInstanceUID != out[1].SOPInstanceUID
    # the core does not look into code strings (CS), as the page says: a name part there stays, and the page's own check
    # of the archive finds it (test_the_built_page_in_a_browser)
    assert "PROBE" in out[1].ImageType


PAGE_CHECK = r"""
// Drives the built page in headless Chromium; the two libraries come from a local node_modules.  Prints JSON.
const { chromium } = require("playwright");
const fs = require("fs"), path = require("path");
const [pageFile, nm, exportDir, leakDir, emptyDir, zipOut] = process.argv.slice(2);
const LOCAL = {
  "https://cdn.jsdelivr.net/npm/dcmjs@0.29.13/build/dcmjs.js": path.join(nm, "dcmjs/build/dcmjs.js"),
  "https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js": path.join(nm, "jszip/dist/jszip.min.js"),
};
const rec = { errors: [], requests: [] };
async function open(browser) {
  const ctx = await browser.newContext({ acceptDownloads: true });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => rec.errors.push(e.message));
  await page.route("**/*", (route) => {
    const u = route.request().url();
    rec.requests.push(u.startsWith("file://") ? "file" : u);
    if (LOCAL[u]) return route.fulfill({ path: LOCAL[u], contentType: "application/javascript" });
    return u.startsWith("file://") ? route.continue() : route.abort();
  });
  await page.goto("file://" + pageFile);
  await page.waitForFunction(() => typeof dcmjs !== "undefined" && typeof JSZip !== "undefined" &&
                                   typeof AnonCore !== "undefined");
  return page;
}
const status = (p) => p.$eval("#status", (e) => [e.textContent, e.className.trim()]);
const code = (p, v) => p.$eval("#code", (e, v) => { e.value = v; e.dispatchEvent(new Event("input")); }, v);
async function scan(p, dir) {
  await p.setInputFiles("#dir", dir);
  await p.waitForFunction(() => /у теці|немає файлів/.test(document.getElementById("scanInfo").textContent));
}
async function run(p) {
  await p.click("#run");
  await p.waitForFunction(() => /^(Готово|Увага|Не вдалося)/.test(document.getElementById("status").textContent),
                          null, { timeout: 60000 });
  await p.waitForTimeout(500);
  return status(p);
}
(async () => {
  const browser = await chromium.launch();
  let p = await open(browser);
  await scan(p, exportDir);
  rec.codeAfterScan = await p.$eval("#code", (e) => e.value);
  rec.boxes = await p.$$eval("#seriesTable tbody tr", (rs) => rs.map((r) => [r.querySelector("input").checked,
                                                                             r.cells[1].textContent]));
  rec.codes = {};
  for (const c of ["id2092", "ID2092", "card2091", "xcard2091", "id2092x", "probe1", "xDEMOx", "c0de", "a b",
                   "a".repeat(33)]) {
    await code(p, c);
    rec.codes[c] = await p.$eval("#run", (e) => !e.disabled);
  }
  await code(p, "c0de");
  rec.done = await run(p);
  const [dl] = await Promise.all([p.waitForEvent("download"), p.click("#fallback")]);
  await dl.saveAs(zipOut);
  rec.zipName = dl.suggestedFilename();
  p = await open(browser);
  await scan(p, leakDir);
  await code(p, "c0de");
  rec.leak = await run(p);
  rec.leakFallbackHidden = await p.$eval("#fallback", (e) => e.hidden);
  p = await open(browser);
  await scan(p, exportDir);
  await scan(p, emptyDir);
  rec.emptyRunDisabled = await p.$eval("#run", (e) => e.disabled);
  rec.emptyInfo = await p.$eval("#scanInfo", (e) => e.textContent);
  await browser.close();
  console.log(JSON.stringify(rec));
})().catch((e) => { console.error(e); process.exit(1); });
"""


def _have_page_check() -> bool:
    if not HAVE_DCMJS or not (Path(DCMJS) / "jszip" / "dist" / "jszip.min.js").is_file():
        return False
    r = subprocess.run(["node", "-e", "require.resolve('playwright')"], capture_output=True)
    return r.returncode == 0


@pytest.mark.skipif(not _have_page_check(), reason="needs Node.js, Playwright for Node and DENTALCT_DCMJS holding dcmjs "
                                                   "and jszip")
def test_the_built_page_in_a_browser(tmp_path):
    """The page as published, in headless Chromium, on a synthetic export folder named like a card number: no code from
    the folder; the burned-in series not selected; a code equal to or holding the Patient ID or the folder, or holding
    a name part, refused; the run's message says the archive stays in the clinic and stays on screen; the archive has
    no name, ID, folder name or study date; a name part left in a code string stops the archive and its warning stays
    on screen (recheck m6); an empty folder after a scan leaves nothing to run and no error (recheck m8); no request
    leaves the page but its two libraries."""
    import zipfile

    import pydicom

    export, leak, empty = tmp_path / "card2091", tmp_path / "leak" / "card2094", tmp_path / "empty" / "nothing"
    for d in (export, leak, empty):
        d.mkdir(parents=True)
    uids = _series_uids()
    for i in range(1, 21):
        _synthetic_ct(export / f"IM{i:04d}.dcm", series=uids, instance=i)
    burned = _series_uids()                     # as many files as a volume: only its mark keeps it unselected
    for i in range(1, 21):
        _synthetic_ct(export / f"SC{i:04d}.dcm", series=burned, instance=i, burned=True)
    uids2 = _series_uids()
    for i in range(1, 21):
        _synthetic_ct(leak / f"IM{i:04d}.dcm", series=uids2, instance=i, image_type=("ORIGINAL", "PRIMARY", "PROBE"))
    (empty / ".keep").write_text("", encoding="utf-8")
    script = tmp_path / "page_check.js"
    script.write_text(PAGE_CHECK, encoding="utf-8")
    out_zip = tmp_path / "out.zip"
    r = subprocess.run(["node", str(script), str(TOOLS / "dicom-anonymizer.html"), DCMJS, str(export), str(leak),
                        str(empty), str(out_zip)], capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    rec = json.loads(r.stdout.strip().splitlines()[-1])
    assert rec["errors"] == [] and set(rec["requests"]) <= {"file", *(
        "https://cdn.jsdelivr.net/npm/dcmjs@0.29.13/build/dcmjs.js",
        "https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js")}
    assert rec["codeAfterScan"] == ""
    assert sorted((checked, " OT " in f" {text} ") for checked, text in rec["boxes"]) == [(False, True), (True, False)]
    assert rec["codes"] == {"id2092": False, "ID2092": False, "card2091": False, "xcard2091": False,
                            "id2092x": False, "probe1": False, "xDEMOx": False, "c0de": True, "a b": False,
                            "a" * 33: False}
    assert rec["done"][0].startswith("Готово:") and rec["done"][0].endswith("Архів лишається в клініці.")
    assert rec["done"][1] == "status ok" and rec["zipName"] == "c0de_cbct_anon.zip"
    with zipfile.ZipFile(out_zip) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        assert len(names) == 20 and all(n.startswith("c0de_cbct/") for n in names)
        for n in names:
            raw = z.read(n)
            for secret in (b"DEMO", b"PROBE", b"id2092", b"card2091", b"20920101"):
                assert secret.lower() not in raw.lower(), (n, secret)
        o = pydicom.dcmread(__import__("io").BytesIO(z.read(names[0])))
        assert o.PatientIdentityRemoved == "NO" and o.RecognizableVisualFeatures == "YES"
    assert rec["leak"][0].startswith("Увага:") and rec["leak"][1] == "status bad" and rec["leakFallbackHidden"]
    assert rec["emptyRunDisabled"] and rec["emptyInfo"] == "У теці немає файлів."
