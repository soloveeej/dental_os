description: Independent reference implementation
subagent_type: general-purpose

---- prompt ----
Write an INDEPENDENT reference implementation of cephalometric measurement formulas, working ONLY from a text specification. This implementation will be compared against another implementation that you must NOT look at.

Strict isolation rules:
- Read ONLY files inside /home/claude/refimpl/spec/ (landmarks.yaml, analyses/*.yaml, primitives.md — primitives.md is in Ukrainian; it defines every formula, the coordinate system, constructs and edge cases).
- Do NOT open, list, grep or import anything under /home/claude/dental-ceph/ or any other project folder. Do not search the web for implementations.
- Write your code only to /home/claude/refimpl/ref_measures.py (and optionally /home/claude/refimpl/test_ref_selfcheck.py).

What to build (Python 3.10+, standard library + numpy + pyyaml only; plain scalar math is fine — readability and literal faithfulness to the spec matter more than speed):
1. `load_spec(spec_dir: str) -> dict` — parses landmarks.yaml (section `computed` holds constructed points with `construct.op` in {midpoint, intersection, projection}) and every analyses/*.yaml (`measurements` mapping id -> definition).
2. `compute_all(points: dict[str, tuple[float, float]], spec: dict) -> dict[str, float | None]` — given landmark coordinates in mm (x forward, y up) keyed by the codes in landmarks.yaml, first build all computed points (respecting dependencies, e.g. AO needs M6c and PMc), then return a value for EVERY measurement id in all analyses files. Implement every `kind` exactly as primitives.md defines: angle3, line_angle (with norm180 to (-180, 180]), axis_angle, vector_angle, tilt (both `line` and `perpendicular_to` variants, sign rule exactly as specified), dist, sdist, proj_dist, perp_dist, ratio (nested num/den), sum, difference, signed_supplement; `fallback` (use the substitute point when the primary is missing); missing points -> None, and dependent sum/difference/ratio -> None. Angles in degrees.
3. A tiny self-check in test_ref_selfcheck.py using hand-computed cases (e.g. a right angle, a point 2 mm above a horizontal line, a tooth axis tilted 10 degrees forward) that you verify by hand from the spec — run it with `python3 -I`.

When done, reply with: the path of the file, the list of measurement ids you implemented, and — importantly — every place where the specification was ambiguous or underspecified and which interpretation you chose (quote the spec line). Do not guess silently.
