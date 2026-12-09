"""Audit: independent check of the clock geometry (ADR-0001) on random oblique-sagittal slices:
own 2D implementation vs tmjmri.rules.geometry; mirror invariance (left vs right joint); sign."""
import math, numpy as np
from tmjmri.rules import geometry as G
rng = np.random.default_rng(20261117)
worst = 0.0; mirror_worst = 0.0; sign_bad = 0; n = 0; sec_worst = 0.0; sec_n = 0
for _ in range(5000):
    t = math.radians(rng.uniform(-40, 40)); u = math.radians(rng.uniform(-15, 15))
    normal = np.array([math.cos(t) * math.cos(u), math.sin(t) * math.cos(u), math.sin(u)])
    if rng.random() < 0.5: normal = -normal
    # own in-plane basis
    z = np.array([0, 0, 1.0]); up = z - (z @ normal) * normal; up /= np.linalg.norm(up)
    ant = np.cross(normal, up); ant = ant if ant[1] < 0 else -ant          # anterior = -y
    c = rng.uniform(-60, 60, 3)
    r = rng.uniform(4, 12); th = math.radians(rng.uniform(-170, 170))
    p = c + r * (math.sin(th) * ant + math.cos(th) * up)                    # point at clock angle th (anterior +)
    up_m, ant_m = G.frame_condyle_centre_vertical(normal)
    got = G.clock_angle_deg(c, p, up_m, ant_m)
    worst = max(worst, abs(got - math.degrees(th)))
    # mirror through the sagittal plane (x -> -x): the other joint, same anatomy
    M = np.diag([-1.0, 1.0, 1.0])
    up2, ant2 = G.frame_condyle_centre_vertical(M @ normal)
    got2 = G.clock_angle_deg(M @ c, M @ p, up2, ant2)
    mirror_worst = max(mirror_worst, abs(got2 - got))
    if (p - c) @ np.array([0, -1.0, 0]) > 1e-6 and 0 < math.degrees(th) < 180 and got <= 0: sign_bad += 1
    n += 1
    # secondary (Shaefer): own computation of the angle between the perpendicular to the fossa->eminence line and centre->p
    fossa = c + rng.uniform(6, 9) * up + rng.uniform(-2, 2) * ant
    base = fossa + rng.uniform(5, 12) * ant - rng.uniform(3, 9) * up
    a = base - fossa; a2 = np.array([a @ ant, a @ up]); perp = np.array([-a2[1], a2[0]]); perp = perp if perp[1] > 0 else -perp
    d2 = np.array([(p - c) @ ant, (p - c) @ up])
    own = math.degrees(math.atan2(perp[1] * d2[0] - perp[0] * d2[1], perp[0] * d2[0] + perp[1] * d2[1]))   # + = anterior of perp
    fr = G.frame_eminence_slope_perpendicular(normal, fossa, base, c, r)
    sec = fr.angle_deg(p)
    dd = abs((sec - own + 180) % 360 - 180)
    sec_worst = max(sec_worst, dd); sec_n += 1
print(f"cases {n}: primary max |module - own| = {worst:.2e} deg; mirror (R vs L) max diff = {mirror_worst:.2e} deg; sign errors = {sign_bad}")
print(f"secondary (Shaefer direction) cases {sec_n}: max |module - own| = {sec_worst:.2e} deg")
for th, clock in [(15, "11:30"), (0, "12:00"), (-15, "12:30"), (90, "9:00"), (-90, "3:00"), (30, "11:00")]:
    print(f"  angle_to_clock({th:+d}) = {G.angle_to_clock(th)} (expected {clock}); clock_to_angle('{clock}') = {G.clock_to_angle(clock)}")
