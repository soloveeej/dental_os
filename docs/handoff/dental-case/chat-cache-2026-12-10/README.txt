dental-case-chat-cache-2026-12-10

What the session of the chat "Промт: 3D-аватар пацієнта" (the platform «Цифровий пацієнт»: packages/dental-case,
packages/dental-face, apps/patient-viewer of soloveeej/dental_os) still held on 10.12.2026 and what could be rebuilt
from the chat's history. Synthetic data only: this chat never read a clinic's data.

scratch/                the session's temporary folders as they lay (/tmp/p4scratch, /tmp/rc5g, /tmp/tools7):
                        reviewers' prompts and reports, run logs, scripts, drafts of notes, specifications, gate
                        records and commit messages, and copies of repository files made before a change.
                        The reviews, logs and scripts are also in the repository:
                        packages/dental-case/docs/evidence/session-2026-12-10/ . The drafts, the commit messages and
                        the copies of repository files are ONLY here: their final versions are the committed ones.
rebuilt-from-history/   233 files the chat wrote into folders that are gone, rebuilt from the chat's history by
                        skills/dental-os-handover/scripts/replay_files.py (index.tsv says how each was rebuilt;
                        a file changed by a shell command afterwards may be older than its last version).
history-extract/        the user's messages, what the assistant said, the prompts given to agents, the list of
                        commits and of written files - laid out by extract_all.py of the same skill.
cache-files.tsv         every file of the session's folders: kind, bytes, sha256, where it went.

Left out: /tmp/p4scratch/fresh_c0 (a copy of the repository tree: git has it); /tmp/p4scratch/second_face (a second
synthetic head made by dental-face's phantom for a test of another face: made again by the saved scripts);
/tmp/p4scratch/test_faces_with_queue_test.py (a copy of the repository's tests/test_faces.py with one test added
that is in main since 5fbd444; the secret scan reads one of its reason codes, written as reason-at-path, as an address);
/tmp/p5cache (189 MB: the scans and cases the tests make from dental-ct's phantom, made again by the tests);
the raw turns of the chat and its shell commands (they stay in the chat itself).
