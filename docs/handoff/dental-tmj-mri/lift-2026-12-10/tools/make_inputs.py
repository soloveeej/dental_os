"""Write the two Claude Docs exports into docs/inputs/ under a header comment; the export bytes are appended unchanged."""
import hashlib, pathlib, sys
scratch, inputs = map(pathlib.Path, sys.argv[1:3])
jobs = {
    "answers-claude-docs-rev56-2026-12-10.md": (scratch / "answers-export.md", (
        "<!-- Markdown export of the Claude Docs document «Відповіді на 7 питань — модуль МРТ СНЩС» "
        "(https://claude.ai/artifact/GFwae1AQKN8gu9511Nrxp2), revision 56, exported on 2026-12-10 with the connector's own "
        "export (its notes: one date chip and one mention chip kept as text). It is the document of `answers-2026-11-03.md` "
        "at a later revision: after «Уточнення 3» it holds «Уточнення 4» … «Уточнення 11» (2026-11-05 … 2026-11-09). The module "
        "was built from the clinician's chat messages of those days (`decisions-2026-11-05b.md` … `decisions-2026-11-10.md`), "
        "which give the same answers in fewer words; the fuller wording here has NOT been compared with what was implemented, "
        "except one section of eight read side by side (Уточнення 7 against `decisions-2026-11-08b.md`: the same decisions) - "
        "`docs/open-questions.uk.md`, section 6. The part before «Уточнення 4» was not compared word by word with "
        "`answers-2026-11-03.md` (a text export in another layout). The clinician's text; not edited: the last {size} bytes of "
        "this file are the export, sha256 {sha}. -->\n\n")),
    "plan-claude-docs-rev12-2026-12-10.md": (scratch / "plan-export.md", (
        "<!-- OBSOLETE SINCE 2026-10-31. NOT THE PLAN OF THIS PACKAGE: the plan is `docs/plan.md`, and its section «Change from "
        "the plan of 2026-10-29» says what changed. Nothing here is a requirement, a threshold or a rule of the module. "
        "Markdown export of the Claude Docs document «МРТ СНЩС — план розробки системи аналізу (DC/TMD)» "
        "(https://claude.ai/artifact/9gzGkLqFTnZ4C9NXL5ygDh), revision 12, exported on 2026-12-10 with the connector's own "
        "export (its notes: one date chip and one mention chip kept as text; one embedded diagram replaced by a text "
        "placeholder). The document was written on 2026-10-29, before this package existed, and carries its own notice that "
        "it is obsolete; it is kept only as the record `docs/plan.md` refers to. Not edited: the last {size} bytes of this "
        "file are the export, sha256 {sha}. -->\n\n")),
}
for name, (src, head) in jobs.items():
    data = src.read_bytes()
    assert data.endswith(b"\n") and not data.endswith(b"\n\n"), (name, data[-5:])
    out = inputs / name
    assert not out.exists(), out
    out.write_bytes(head.format(size=len(data), sha=hashlib.sha256(data).hexdigest()).encode("utf-8") + data)
    back = out.read_bytes()
    assert hashlib.sha256(back[-len(data):]).hexdigest() == hashlib.sha256(data).hexdigest()
    print(f"{out}: {len(back)} bytes; export part {len(data)} bytes sha256 {hashlib.sha256(data).hexdigest()}")
