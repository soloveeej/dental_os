## Second recheck: dental-ct stage 4, fixes for F1–F7 (tip 5084a93)

**Verdict: ready for main once two shapes are added to `test_the_fill_in_boxes_is_the_whole_volume_s_and_adds_only_canal_voxels`.** This needs tests only; the code is right.
- F1–F7 are fixed or, for F4, accepted with the README instruction.
- My three surviving mutants from the first recheck (N03, N4567, N0910) are now killed.
- Two mutants of the new boxed fill still survive, and neither is equivalent:
  - **F1b** (the author's: closing box widened by R instead of 2R). The author found no shape that tells it apart; I found one.
  - **G5** (mine: the closing in one class's box adds every canal class, not only its own). It adds a canal stub outside the bone, which is exactly the "bump" the docstring says cannot happen.
- Severity: 0 critical, 0 serious, 1 minor (the two mutants), 1 nit.

**How I worked.** Read-only, on a `git archive 5084a93` snapshot. Each heavy process took the shared lock once, with `MALLOC_ARENA_MAX=2` and its own basetemp. My shape searches are pure numpy on arrays under 0.3 M voxels (no phantom, no pytest), so I ran them without the lock. The worktree is still at 5084a93 and clean. Snapshots and copies are deleted; logs and scripts are in `/tmp/claude-0/-home-claude/9e9987f4-7a20-5d1d-90aa-4f5c9e5b3b01/scratchpad/audit/review3c/` (`logs/`, `mutants.tsv`, `mut/*.log`, `scripts/`). The privacy guard returns 0 on the five changed files.

**Control run: 31 passed in 220 s.** That is the 21 stage tests plus my 10 related tests.

### Per finding

| # | Status | Test |
|---|---|---|
| F1 boxed fill | **Fixed, exact.** The C1 scenarios S0–S8 give exactly the af8e686 numbers. Memory and time are in the table below. | `test_the_fill_in_boxes_is_the_whole_volume_s_and_adds_only_canal_voxels`, `test_a_canal_whose_box_is_all_near_bone_is_filled`. **F1b and G5 are not pinned** (shapes below). |
| F2 | **Fixed.** N03, N4567 and N0910 all killed. | `test_the_fill_in_boxes…` (N03), `test_every_canal_class_is_filled_in_its_own_bone_and_only_there[*]` (N4567; with `-x` it first fails on [1-102]), `test_a_withdrawal_keeps_the_record_s_own_qa` (N0910) |
| F3 | **Fixed** in the stage-4 record: the hash is gone, and the evidence folder is described as arriving with the landing. | – (nit G2) |
| F4 | **Accepted.** The README says to delete 0.1.0's patient-named canal STL by hand; that is accurate, no command removes it. | – |
| F5 | **Fixed.** The docstring, README and record name the dimple, at most R − √(R² − r²), about 0.5 mm on the phantom. The bound holds with r = the canal's half-width. | – |
| F6 | **Fixed.** Extra keys are sorted with `key=repr`. | the new case in `test_an_export_that_says_more_than_v0_has_is_refused`. I did not re-run the author's F6 mutant (their log says killed). |
| F7 | **Fixed.** The README state section names Л-3. | – |

**Memory and time.** Synthetic 360³ map at 0.16 mm (46.7 M voxels):

| Case | Fill | Mesh of the bone (export) |
|---|---|---|
| Before the fix, whole-volume fill | 22 s, +2.3 GB | – |
| Bone meshed alone, no fill (old path) | – | 1.8 s, +517 MB |
| Straight canal (my earlier probe) | 0.5 s, +211 MB | 2.6 s, +611 MB (matches the record) |
| U-shaped class-92 canal, both sides one class, box 6.7 % of the map | 3.1 s, +577 MB | 6.8 s, +724 MB |

So the README claim ("memory near the bone's own") holds even for the largest box one class can make: about 1.4× the bone alone.

**The exactness argument is right.** I went through each part:
- **Half-width box.** Clamping a canal voxel's nearest non-canal voxel into the one-voxel rim never makes it farther away. Where the box meets the array edge there is no rim, and the whole-volume transform sees nothing beyond the edge either.
- **2R box.** The closing at a canal voxel depends on the dilation within R of it, which depends on bone within 2R. The +2-voxel margin covers rounding.
- **The guard.** The result is "all closed" exactly when every voxel of the box is within R of bone.
- **Two touching classes.** The closing depends on bone only, so touching classes do not interact.
- **One class in two pieces.** One box covers both pieces, so it still contains each piece's 2R neighbourhood.
- **A class box with no bone.** scipy's no-background quirk cannot close anything there.

Numerically, the code equals the whole-volume closing on over 1,000 lid shapes, 200 two-class shapes and 6 edge cases. The edge cases were: a canal at the first corner with no bone in its box, a canal cut by the array edges, class 92 in two pieces, classes 3 and 103 touching inside bone, a canal touching four faces of an all-bone map, and a canal under a thin soft-tissue layer at the first face.

### New findings

**G1 (minor): two mutants of the boxed fill that change behaviour survive the suite.**

**F1b**, closing box widened by R instead of 2R. It can be told apart. I applied the mutation to the module's own text (`scripts/f1b_real.py`):
- Shape, 0.3 mm voxels, array (40, 44, 24) in (z, y, x):
  - bone up to a surface row;
  - a canal of radius 4 voxels running along x, centred 3 rows under the surface, so the surface cuts it open on top;
  - 7 rows of soft tissue;
  - a 6-row lid of bone;
  - 12 rows of air.
- Result: the code fills all 1152 canal voxels, which equals the whole-volume closing. F1b fills only 1032.
- Why it works: the lid sits between R + 2 voxels and 2R from the canal's box, so only the 2R box sees it. The air beyond the lid means this result does not depend on the guard.
- More shapes are in `scripts/f1b_search.py`.

**G5**, `out[b] |= c[b] & closed` instead of `(arr[b] == v) & closed`. Survived: 21 passed (`mut/G5.log`). This is a plausible "simplification" for someone to make later.
- Shape, array (40, 40, 90): bone `[5:30, 5:35, 5:48]`; canal 3 at `[15:20, 18:23, 0:40]`, continuing as 103 at `[15:20, 18:23, 40:85]`, so the canal leaves the bone at x = 48.
- Result (`scripts/g5_real.py`): the code adds no 103 voxel outside the bone. G5 adds 50 of them, a canal stub, and differs from the code in 76 voxels.
- Why it works: inside class 3's box, the closing is exact only near class 3's own voxels. Class-103 voxels near the box's edge get judged closed.

**Fix for G1:** add both shapes to the equality test's list.

**G2 (nit):** `docs/reviews/2026-11-18-audit-stages2-3.md:167` still cites `eff43a6`, which no ref contains. That is the same problem F3 fixed in the stage-4 record.

### Mutants
Each mutant is one exact change on a fresh copy, run against `test_audit_17_11_outputs.py` plus the extras named, with `-x`, one lock per process.

| id | Mutation | Result | By |
|---|---|---|---|
| N03 | every voxel of the closing added | killed | `test_the_fill_in_boxes…` |
| N4567 | 101 (maxilla), 102, 104, 105 left out of the fill | killed | `test_every_canal_class…[1-102]` |
| N0910 | older record gains neither `validation` nor `checks_not_run` | killed | `test_a_withdrawal_keeps_the_record_s_own_qa` |
| M28 | `meshes` pre-check removed | survived (22 passed) | equivalent in practice: rule 3.6 refuses every such map later |
| M30 | no require() on the scan-frame planner | survived (21 passed) | redundant: its `validation` comes from the CBCT export that already passed require() |
| G5 | a class box adds every canal class | **survived** (21 passed) | G1 |
| F1b (author's) | closing box widened by R | not re-run on the suite (author: survived 3 times) | G1: the shape above leaves 120 of 1152 canal voxels open |

### Not checked
- The full suite, and the whole-file counts the record cites (`test_dentition` 41, `test_orientation` 25, `test_age_rules_11_11` 32, `test_fusion` 3). I ran only my 31-test control set.
- The author's F1a, F1c, F1d, F1e and F6 mutants: I read their logs but did not re-run them.
- Real CBCT data, macOS, the landing tree and stages 5–6, dental-case, and the project's notes.

Nothing new for memory.
