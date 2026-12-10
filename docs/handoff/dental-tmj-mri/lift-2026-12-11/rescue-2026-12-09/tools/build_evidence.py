"""Assemble packages/dental-tmj-mri/docs/evidence from the session cache (rescue of 2026-12-09)."""
import re, shutil, sys
from pathlib import Path

S = Path('/tmp/claude-0/-home-claude/b6ec9c8d-1b6d-562c-9d57-a2c65995a0bf/scratchpad')
PKG = Path('/home/claude/dental_os/packages/dental-tmj-mri')
EV = PKG / 'docs' / 'evidence'

# 1. the auditor's evidence, without the two scripts that hold made-up names and dates
src = S / 'unpacked/audit-evidence/audit-evidence-dental-tmj-mri-2026-11-18'
dst = EV / 'audit-2026-11-18'
skip = {'scripts/exp_phi_make.py', 'scripts/exp_phi_nested.py'}
n = 0
for p in sorted(src.rglob('*')):
    if p.is_file() and p.relative_to(src).as_posix() not in skip:
        q = dst / p.relative_to(src); q.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(p, q); n += 1
print('audit evidence files:', n)

# 2. the prompts given to the review and research agents
meta = {  # file of the recovered prompt -> (number, date as the gate records name it, slug, what cites it)
 'turn03-1': ('01', '2026-10-30', 'verify-literature-facts', 'docs/literature-check-2026-10-30.md'),
 'turn03-2': ('02', '2026-10-30', 'verify-dataset-licences', 'docs/data-licenses.md'),
 'turn05-1': ('03', '2026-10-30', 'review-stage-0-compliance', 'docs/gates/stage-0.md'),
 'turn08-1': ('04', '2026-10-31', 'shaefer-2012-method', 'ADR-0008, docs/clinical-definitions.md section 4.2'),
 'turn15-1': ('05', '2026-11-01', 'review-stage-1-import', 'docs/gates/stage-1.md (first review: 11 problems)'),
 'turn19-1': ('06', '2026-11-01', 'review-decisions-of-2026-11-01', 'docs/gates/stage-1.md (second review: 13 problems)'),
 'turn24-1': ('07', '2026-11-05', 'review-changes-of-2026-11-05', 'docs/gates/stage-1.md (review of 2026-11-05)'),
 'turn60-1': ('09', '2026-11-18', 'review-adr-0012-0015', 'docs/gates/review-2026-11-18.md (findings A-..)'),
 'turn60-2': ('10', '2026-11-18', 'review-adr-0016-0019', 'docs/gates/review-2026-11-18.md (findings B-..)'),
 'turn60-3': ('11', '2026-11-18', 'review-adr-0020-0022', 'docs/gates/review-2026-11-18.md (findings C-..)'),
 'turn60-4': ('12', '2026-11-18', 'review-adr-0023-0024', 'docs/gates/review-2026-11-18.md (findings D-..)'),
 'turn61-1': ('13', '2026-11-18', 'review-adr-0012-0015-resumed', 'docs/gates/review-2026-11-18.md (findings A-..)'),
 'turn61-2': ('14', '2026-11-18', 'review-adr-0016-0019-resumed', 'docs/gates/review-2026-11-18.md (findings B-..)'),
 'turn61-3': ('15', '2026-11-18', 'review-adr-0020-0022-resumed', 'docs/gates/review-2026-11-18.md (findings C-..)'),
 'turn61-4': ('16', '2026-11-18', 'review-adr-0023-0024-resumed', 'docs/gates/review-2026-11-18.md (findings D-..)'),
}
out = EV / 'review-prompts'; out.mkdir(parents=True, exist_ok=True)
for f in sorted((S / 'rescue/agent-prompts').glob('turn*-*.txt')):
    key = f.name[:8]
    if key not in meta:
        continue
    num, date, slug, cited = meta[key]
    head, prompt = f.read_text(encoding='utf-8').split('\n\n', 1)
    h = dict(line.split(': ', 1) for line in head.splitlines())
    model = '' if h['model'] == '-' else f", model `{h['model']}`"
    text = (f"# {h['description']}\n\n"
            f"- Given on {date} in the development chat to a `{h['subagent_type']}` agent{model}; the text below is the prompt as sent.\n"
            f"- Cited by: {cited}.\n"
            f"- Recovered on 2026-12-09 from the chat history, which keeps the inputs of tool calls and not their results: "
            f"the agent's report is not kept.\n\n---\n\n{prompt.rstrip()}\n")
    (out / f"{num}-{date}-{slug}.md").write_text(text, encoding='utf-8')
brief = (S / 'rescue/agent-prompts/turn60-BRIEF-1.md').read_text(encoding='utf-8')
(out / '08-2026-11-18-brief-for-the-four-reviewers.md').write_text(
    "<!-- The brief the four reviewers of 2026-11-18 read first (prompts 09-16 point to it as BRIEF.md). "
    "Recovered on 2026-12-09 from the chat history; not edited. -->\n\n" + brief.rstrip() + "\n", encoding='utf-8')
print('review prompts:', len(list(out.glob('*.md'))))

# 3. the long project note as it stood before it was shortened
shutil.copyfile(S / 'tmj-mri-paket-2026-12-04/dodatky/claude-tmj-mri-2026-11-25.md', EV / 'project-note-2026-11-25.uk.md')

# 4. the record of this rescue
ses = EV / 'session-2026-12-09'; ses.mkdir(parents=True, exist_ok=True)
shutil.copyfile(S / 'rescue/inventory.uk.md', ses / 'inventory.uk.md')
shutil.copyfile(S / 'rescue/runs/inputs-vs-attachments.txt', ses / 'inputs-vs-attachments.txt')
rows = []
for line in (S / 'rescue/cache-files.tsv').read_text(encoding='utf-8').splitlines():
    h, size, path = line.split('\t')
    path = path.replace('/mnt/user-data/', '').replace('b6ec9c8d-1b6d-562c-9d57-a2c65995a0bf/', '')
    path = re.sub(r'^/tmp/claude-0/-home-claude/scratchpad/', 'scratchpad/', path)
    path = re.sub(r'^/root/\.claude/projects/-home-claude/tool-results/', 'chat-history/', path)
    rows.append(f"{h}  {int(size):>9}  {path}")
(ses / 'cache-files.sha256.txt').write_text('\n'.join(rows) + '\n', encoding='utf-8')
print('cache list rows:', len(rows))
