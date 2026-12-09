description: Independent second implementation of doubling
run_in_background: True
subagent_type: general-purpose

---- prompt ----
You are writing an INDEPENDENT second implementation of a small piece of geometry for a cephalometry package, from a written specification only. Independence is the whole point: a test will later compare your implementation with the package's main implementation on 10 000+ inputs, and any disagreement will be investigated. If you copy or peek at the main implementation, the check becomes worthless.

Repository: /home/claude/dental_os (monorepo). Package: /home/claude/dental_os/packages/dental-ceph.

STRICT RULES ON WHAT YOU MAY READ:
- You MAY read: packages/dental-ceph/reference/spec/doubling.md (THE specification — your only source of truth), packages/dental-ceph/reference/README.md, packages/dental-ceph/reference/ref_measures.py and packages/dental-ceph/reference/test_ref_selfcheck.py (an earlier independent implementation of other formulas — use only as a style example).
- You MUST NOT read, grep, list or open anything under packages/dental-ceph/src/, packages/dental-ceph/tests/, packages/dental-ceph/docs/, packages/dental-ceph/configs/, or any other package. Do not search the repository for function names. Do not import dentalceph.
- Do not modify any existing file. Create only the two new files below.

WHAT TO WRITE:
1. packages/dental-ceph/reference/ref_doubling.py — implements EXACTLY the interface in section 7 of the spec (function names, argument names and order, return structures and key names as written there). Python standard library only (math); no numpy. Vectors are tuples (x, y) of floats; angles in degrees; "no value" is None. Keep each formula next to a short quotation (Ukrainian is fine) of the spec line it implements, like ref_measures.py does. Module docstring: say it was written from reference/spec/doubling.md only.
2. packages/dental-ceph/reference/test_ref_doubling_selfcheck.py — at least 20 hand-derived test cases (pytest), each with its derivation in a comment, computed by hand from the spec (not by calling the implementation and pasting its output). Cover: pixel <-> model conversion with and without mirroring; rotate; horizontal_deg for FH, HP_SN_minus_7 (S–N minus 7°) and image fallbacks; central ray from Po and from ear-rod marks (and rho <= 1 -> ValueError); geometric and predicted doubling (g on one axis only, rotation only, with alpha != 0); single_midpoints; oblique projection (and the degenerate parallel case); pair() orientation rule (independent of contour order; the tie-break by the first non-zero component; explicit orient), residual, psi from one pair (psi >= 0), inconsistent when sin psi > 1, h None; the Ar pair (oblique expected, psi from the residual along v — including a geometry where the ramus direction u points DOWN, i.e. u_h,y < 0, where psi must still be >= 0, and an inconsistent case); ar_pair_directions reasons; ar_directions with each fallback and the 20 degree rule; ar_shift with u and with rp_mid; the K4 case (ar_u_other_side, RP on the other side's contour); ar_sides: both sides' shifts and midpoints, names (posterior / anterior with Ba, without Ba, and the plus/minus tie), the Ba limit flags, the weights of the likelihood model (0, 1, q/2) and of the reject model, probabilities, and the deterministic side for each of its outcomes; rp_midpoint for the same contour and for the other side's contour.
   A numeric self-consistency check is also welcome (e.g. verify by direct line intersection that the true Ar m_s lies on the base line through A with direction v AND on the line through A − s·w with direction u), but it must be in addition to the hand-derived cases.

Run your tests with:
  cd /home/claude/dental_os/packages/dental-ceph && uv run pytest reference/test_ref_doubling_selfcheck.py -q -p no:cacheprovider -o addopts=""
(They must pass. Ignore a warning about UV_NATIVE_TLS.)

If the specification is ambiguous, contradictory or incomplete anywhere, DO NOT guess silently: choose the most literal reading, implement it, mark it in a comment "SPEC AMBIGUITY: ...", and list every such point in your final report. Also list anything in the spec you believe is mathematically wrong (with your derivation).

Do not commit, do not push, do not run git commands that change anything.

FINAL REPORT (your last message): (1) the two file paths and their line counts; (2) the test command and its full summary line; (3) the numbered list of spec ambiguities / suspected errors, each with the reading you implemented; (4) a confirmation that you did not read src/, tests/, docs/ or configs/ (say honestly if you did).
