"""Parse (never import) the v0 sources and print numeric literals of selected functions / module constants."""
import ast, sys
from pathlib import Path
root = Path(sys.argv[1])
targets = {
 "analysis/findings.py": ["collect_flags", "root_filling", "periapical_lucency", "restorations", "inventory", "pulp_info"],
 "analysis/structures.py": ["relation_to", "winter_class", "eruption_status", "implant_sites", "tad_sites", "airway", "transverse"],
 "analysis/teeth.py": ["surface_profile", "crest_heights", "cej_from_enamel", "measure_tooth", "root_proximity", "raw_geometry"],
 "analysis/bone.py": ["dehiscence_fenestration", "envelope", "analyse_bone", "interdental", "thickness_at", "_ray", "thickness_profile"],
 "analysis/pipeline.py": ["analyze_case"],
 "analysis/frame.py": ["build_jaw_frame"],
 "fusion.py": ["cbct_teeth", "export_scan_frame"],
 "report.py": [],
}
for rel, fns in targets.items():
    p = root / rel
    lines = p.read_text().splitlines()
    t = ast.parse("\n".join(lines))
    print(f"=== {rel}: module constants")
    for n in t.body:
        if isinstance(n, (ast.Assign, ast.AnnAssign)) and n.value is not None:
            cs = [c.value for c in ast.walk(n.value) if isinstance(c, ast.Constant) and isinstance(c.value, (int, float)) and not isinstance(c.value, bool)]
            if cs:
                print(f"  L{n.lineno}: {lines[n.lineno-1].strip()[:150]}")
    for n in t.body:
        if isinstance(n, ast.FunctionDef) and (n.name in fns or (rel == "report.py")):
            seen = set()
            for c in ast.walk(n):
                if isinstance(c, ast.Constant) and isinstance(c.value, (int, float)) and not isinstance(c.value, bool):
                    if c.value in (0, 1, -1, 0.0, 1.0, 2, 1e-6, 1e-9) and rel != "report.py":
                        pass
                    seen.add(c.lineno)
            if seen:
                print(f"--- {rel}:{n.name}")
                for ln in sorted(seen):
                    print(f"  L{ln}: {lines[ln-1].strip()[:160]}")
