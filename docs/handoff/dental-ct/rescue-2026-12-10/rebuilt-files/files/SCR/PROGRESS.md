
## 09.12 ~21:45 UTC — skill scripts started (scratchpad/skills/dental-os-chat-rescue/scripts/)
- extract_pages.py, condense.py, replay.py, sandbox_replay.py, cache_inventory.py, secret_scan.py: generalized
  (arguments instead of session paths) and each RUN here with the same result as the rescue/ originals.
  From now on use THESE (rescue/*.py are the first versions):
    cd <scratchpad>/rescue
    python3 -I ../skills/dental-os-chat-rescue/scripts/extract_pages.py --out history/raw
    python3 -I ../skills/dental-os-chat-rescue/scripts/condense.py --raw history/raw
    python3 -I ../skills/dental-os-chat-rescue/scripts/replay.py --raw history/raw --out replay
- Build tree for the repo: rescue/planbuild/ (81 files, 1.6 MB; README.md in Ukrainian written; verify_build.py copies
  tools/schemas/coverage_rows.py into p1). Pruned duplicates and one-off patch scripts: rescue/planbuild-pruned/.
- Full dental-ct per-file run on main a2b0697 is going in the background: rescue/run/ct-main-a2b0697.log (lock
  rescue/run/pytest.lock). After adding files to the package run it again into a NEW log.
- No torch / nnunetv2 in this container (system Python and .venv): torch-only tests skip; torch_pytest.sh cannot be
  verified unless `uv pip install torch` works.
- Skill set decided: dental-os-ct-module, dental-os-stage-gate, dental-os-independent-review, dental-os-chat-rescue.
  Sources of content: the 04.12 package skills (read again 09.12: audit-stage-gate, independent-review,
  author-mutants, land-stage-branches, per-file-test-runs, phantom-outputs-compare) + 06-uroky.md (22 lessons) +
  real review prompts from history/agents/.
