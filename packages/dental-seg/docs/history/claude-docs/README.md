# The chat's Claude Docs documents, exported to Markdown (10.12.2026)

The development chat wrote three documents in Claude Docs for the owner to read and follow. They lived outside
the repository. Each was opened through the docs connector on 10.12.2026 and exported to Markdown; a file here is
a comment with the document's link, revision and export date, then the export byte for byte.

| File | Document | Revision | What the package holds on the same subject |
|---|---|---|---|
| `plan-phase2-rev18-2026-12-10_uk.md` | «dental-seg — план фази 2», the plan agreed on 5.11.2026 (G-32…G-35) | 18 | `../../phase2/PLAN_uk.md` |
| `runpod-phase2-run1-rev6-2026-12-10_uk.md` | «dental-seg — запуск пода 2-1», the instruction the owner followed on 5.11.2026 | 6 | `../../runpod_phase2_run1.md` |
| `runpod-phase1-gate-rev25-2026-12-10_uk.md` | «Гейт фази 1 на RunPod», the instruction for the gate runs of 3–5.11.2026 | 25 | `../../runpod_phase1_gate.md` |

Nothing was merged. The package's files are the ones the work follows; these exports are the record of what the
owner was shown.

## What the comparison of 10.12.2026 found

Each export was compared with the package's file line by line. With the spaces at the ends of lines removed, 67 of
126, 21 of 41 and 11 of 86 non-empty lines of the exports stand somewhere in the package's files as they are. The
package's files are wrapped at a fixed width and the documents are not, so a paragraph counts as different even
when its words are the same; the differing lines were read.

- **The plan stopped on 6.11.2026, and two of its decision numbers are the old ones.** Its note «Рішення
  6.11.2026» calls the jaw check with the two-cue rule G-36 and the hook-shaped arches G-37. In `../../decisions.md`
  these are **G-38 and G-39**; G-36 and G-37 there are two other decisions, of 8.11.2026 (the anchor date in the
  shared ID table, the brief). The numbers were shifted on 8.11.2026, when the package moved into the monorepo
  (`../project-note-2026-11-25_uk.md`: "G-38…G-41 (раніше G-36…G-39)"); the document was not edited after that.
  Every other G number of the three documents names the same decision as the log, and their K numbers are all
  below K-28, where the same shift began.
- **The plan knows nothing after 6.11.2026.** `PLAN_uk.md` records pod runs 2-2…2-4, G-40…G-50 and the answer to
  K-26 (G-41: the checkpoints are gone); the document still says that K-26 awaits an answer. In the parts both
  hold, the numbers are the same: every number that stands only in the document's differing lines belongs to its
  two notes of 6.11.2026 or to the layout.
- **The instruction for run 2-1:** the same commands and the same table of steps; the package's file says at more
  length what the run does.
- **The instruction for the Phase 1 gate is a different text about the same runs.** The document is the
  step-by-step instruction the owner followed for the second run: the pod, the files, one command, and a table of
  the log's messages with what to do on each. The package's file describes the script in full: the checks before
  and after the training, the time estimates, what the results hold. The table of the log's messages is in no
  other file of the package.

After the export, the same day, the owner chose a note at the top of the plan (G-62). The document is now revision
19: its first block under the byline says that it was not updated after 6.11.2026, that the plan in force is
`docs/phase2/PLAN_uk.md` and that its G-36 and G-37 are G-38 and G-39. The export here is revision 18, the document
before the note. The two instructions were not touched.

Not done: the two instructions were not checked statement by statement beyond the line comparison.

## About the export

- It writes the date chip and the author chip as plain text. In the plan it replaces the one embedded diagram with
  a text placeholder; the diagram exists only in the document.
- The revision is the document's own counter at the moment of export. A later edit of a document is not here.
