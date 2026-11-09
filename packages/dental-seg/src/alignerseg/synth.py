"""Synthetic dental arches for smoke tests and pipeline checks.

The geometry is a height field over a U-shaped band: a gum ridge plus one dome-shaped crown per
tooth. Crowns meet the gum and each other along sharp concave creases, which is enough to
exercise every step of the pipeline (orientation, decimation, training, graph cut, metrics).
It is NOT anatomy: never use these scans to judge real-world accuracy.
"""

from __future__ import annotations

import json
import string
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from .fdi import class_to_fdi, normalize_jaw
from .io import save_obj, write_labels_json

# mean crown dimensions (mm) for tooth 1..8: mesiodistal width, buccolingual depth, crown height
_DIMS = {
    "lower": dict(width=[5.4, 5.9, 6.9, 7.1, 7.2, 11.2, 10.5, 10.2],
                  depth=[6.0, 6.3, 7.5, 7.7, 8.2, 10.5, 10.2, 9.8],
                  height=[8.5, 9.0, 10.0, 8.5, 8.0, 7.5, 7.0, 6.5]),
    "upper": dict(width=[8.6, 6.6, 7.6, 7.1, 6.7, 10.2, 9.3, 8.6],
                  depth=[7.0, 6.2, 8.0, 9.2, 9.0, 11.0, 10.8, 10.5],
                  height=[10.5, 9.0, 10.0, 8.5, 7.8, 7.2, 6.8, 6.5]),
}


def random_rotation(rng: np.random.Generator) -> np.ndarray:
    q, r = np.linalg.qr(rng.normal(size=(3, 3)))
    q = q @ np.diag(np.sign(np.diag(r)))
    if np.linalg.det(q) < 0:
        q[:, 0] = -q[:, 0]
    return q


def rotation_about(axis, angle_rad: float) -> np.ndarray:
    a = np.asarray(axis, dtype=np.float64)
    a = a / np.linalg.norm(a)
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(angle_rad) * k + (1 - np.cos(angle_rad)) * (k @ k)


def _arch_curve(rng, length: float, step: float = 0.05):
    """Arc-length parametrised curve for the +x half of the arch, starting at the midline."""
    r_a = rng.uniform(16, 21)
    phi_a = np.deg2rad(rng.uniform(45, 55))
    r_b = rng.uniform(40, 65)
    phi_end = np.deg2rad(rng.uniform(76, 84))
    s1 = r_a * phi_a
    s2 = s1 + r_b * max(phi_end - phi_a, 0.0)
    s = np.arange(0.0, length + step, step)
    kappa = np.where(s < s1, 1.0 / r_a, np.where(s < s2, 1.0 / r_b, 0.0))
    psi = -np.concatenate([[0.0], np.cumsum(kappa[:-1] * step)])  # heading, 0 = +x
    x = np.concatenate([[0.0], np.cumsum(np.cos(psi[:-1]) * step)])
    y = np.concatenate([[0.0], np.cumsum(np.sin(psi[:-1]) * step)])
    return s, np.stack([x, y], 1), psi


def generate_jaw(jaw: str, rng: np.random.Generator, spacing: float = 0.4,
                 patient_scale: float = 1.0, missing_prob: float = 0.3,
                 third_molar_prob: float = 0.4):
    """Return (V, F, class_per_vertex) in the canonical frame (+z occlusal, +y anterior)."""
    jaw = normalize_jaw(jaw)
    dims = _DIMS[jaw]
    teeth = []  # (cls, centre(2), tangent(2), normal(2), a, b, H, posterior)
    present = {}
    for side in (+1, -1):
        cls_offset = 0 if side > 0 else 8
        widths = np.array(dims["width"]) * patient_scale * rng.uniform(0.95, 1.05, 8)
        gaps = np.clip(rng.normal(0.15, 0.25, 8), -0.4, 0.8)
        keep = np.ones(8, bool)
        keep[7] = rng.random() < third_molar_prob
        if rng.random() < missing_prob:
            keep[rng.integers(1, 7)] = False
        s_center = np.cumsum(widths + gaps) - widths / 2 - gaps / 2 + rng.uniform(0.0, 0.3)
        total = s_center[-1] + widths[-1]
        s, xy, psi = _arch_curve(rng, total + 5.0)
        for t in range(8):
            cls = cls_offset + t + 1
            present[cls] = bool(keep[t])
            if not keep[t]:
                continue
            i = int(np.searchsorted(s, s_center[t]))
            c = xy[i].copy()
            tang = np.array([np.cos(psi[i]), np.sin(psi[i])])
            norm = np.array([-np.sin(psi[i]), np.cos(psi[i])])
            if side < 0:
                c[0] = -c[0]
                tang = np.array([-tang[0], tang[1]])
                norm = np.array([-norm[0], norm[1]])
            rot = np.deg2rad(rng.normal(0, 6))
            cr, sr = np.cos(rot), np.sin(rot)
            tang, norm = cr * tang + sr * norm, -sr * tang + cr * norm
            a = widths[t] / 2 + 0.25
            b = dims["depth"][t] * patient_scale * rng.uniform(0.95, 1.05) / 2
            h = dims["height"][t] * patient_scale * rng.uniform(0.92, 1.08)
            teeth.append((cls, c, tang, norm, a, b, h, t >= 3))
        if side > 0:
            curve_pos = xy
    # arch centre line (both halves) for the gum ridge
    centre = np.concatenate([curve_pos, curve_pos[::-1] * np.array([-1.0, 1.0])])
    tree = cKDTree(centre)
    band = 11.0
    lo = centre.min(0) - band
    hi = centre.max(0) + band
    gx = np.arange(lo[0], hi[0], spacing)
    gy = np.arange(lo[1], hi[1], spacing)
    X, Y = np.meshgrid(gx, gy)  # shape (ny, nx)
    P = np.stack([X.ravel(), Y.ravel()], 1)
    dist, _ = tree.query(P)
    gum_top = 5.0
    z_gum = gum_top * (1.0 - (dist / band) ** 2)
    z = z_gum.copy()
    label = np.zeros(len(P), dtype=np.int64)
    for cls, c, tang, norm, a, b, h, posterior in teeth:
        d = P - c
        u = d @ tang
        v = d @ norm
        r = (np.abs(u / a) ** 2.5 + np.abs(v / b) ** 2.5) ** (1 / 2.5)
        inside = r < 1.0
        if not inside.any():
            continue
        rr = r[inside]
        crown = gum_top - 2.0 + h * np.cbrt(1.0 - rr**3)
        if posterior:  # central fissure and four cusps
            uu, vv = u[inside] / a, v[inside] / b
            crown -= 0.9 * np.exp(-((vv / 0.22) ** 2)) * (1 - rr**2)
            for cu, cv in ((-0.45, -0.45), (-0.45, 0.45), (0.45, -0.45), (0.45, 0.45)):
                crown += 0.5 * np.exp(-(((uu - cu) / 0.3) ** 2) - ((vv - cv) / 0.3) ** 2)
        idx = np.nonzero(inside)[0]
        better = crown > z[idx] + 1e-6
        z[idx[better]] = crown[better]
        label[idx[better]] = cls
    z = z + rng.normal(0, 0.01, len(z))
    ny, nx = X.shape
    keep_v = (dist < band).reshape(ny, nx)
    vid = -np.ones((ny, nx), dtype=np.int64)
    vid[keep_v] = np.arange(int(keep_v.sum()))
    v00, v10, v01, v11 = vid[:-1, :-1], vid[:-1, 1:], vid[1:, :-1], vid[1:, 1:]
    ok = (v00 >= 0) & (v10 >= 0) & (v01 >= 0) & (v11 >= 0)
    f1 = np.stack([v00[ok], v10[ok], v11[ok]], 1)
    f2 = np.stack([v00[ok], v11[ok], v01[ok]], 1)
    F = np.concatenate([f1, f2])
    V = np.stack([P[:, 0], P[:, 1], z], 1)[keep_v.ravel()]
    lab = label[keep_v.ravel()]
    used = np.unique(F)
    remap = -np.ones(len(V), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return V[used], remap[F], lab[used], present


def add_base(V: np.ndarray, F: np.ndarray, cls_v: np.ndarray, height: float):
    """Close an open canonical jaw surface into a printed model: vertical walls down from its
    boundary and a flat bottom ``height`` mm below the lowest point, as in Poseidon3D. The base
    is gingiva (class 0)."""
    n = len(V)
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    _, inv, cnt = np.unique(np.sort(e, axis=1), axis=0, return_inverse=True, return_counts=True)
    a, b = e[cnt[inv.ravel()] == 1].T  # boundary edges, directed as in their faces
    Vb = V.copy()
    Vb[:, 2] = V[:, 2].min() - height
    walls = np.concatenate([np.stack([b, a, a + n], 1), np.stack([b, a + n, b + n], 1)])
    bottom = F[:, [0, 2, 1]] + n
    return (np.concatenate([V, Vb]), np.concatenate([F, walls, bottom]),
            np.concatenate([cls_v, np.zeros(n, dtype=cls_v.dtype)]))


def to_scanner_frame(V: np.ndarray, jaw: str, rng: np.random.Generator,
                     orientation: str = "random"):
    """Canonical -> patient frame (upper jaw: crowns point down) -> arbitrary scanner frame."""
    jaw = normalize_jaw(jaw)
    R_patient = np.diag([-1.0, 1.0, -1.0]) if jaw == "upper" else np.eye(3)
    if orientation == "random":
        R_scan = random_rotation(rng)
    elif orientation == "mild":
        R_scan = rotation_about([0, 0, 1], rng.uniform(-np.pi, np.pi)) @ rotation_about(
            rng.normal(size=3), np.deg2rad(rng.uniform(0, 20)))
    else:
        R_scan = np.eye(3)
    R = R_scan @ R_patient
    t = rng.uniform(-30, 30, 3)
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = t
    return V @ R.T + t, T


def random_id(rng: np.random.Generator, n: int = 8) -> str:
    alphabet = np.array(list(string.ascii_uppercase + string.digits))
    return "".join(rng.choice(alphabet, n))


def write_dataset(out_dir, n_patients: int = 20, seed: int = 0, spacing: float = 0.4,
                  orientation: str = "random") -> list[str]:
    """Write a synthetic dataset in the Teeth3DS layout: <ID>/<ID>_<jaw>.obj/.json"""
    rng = np.random.default_rng(seed)
    out_dir = Path(out_dir)
    names = []
    for _ in range(n_patients):
        pid = random_id(rng)
        scale = rng.uniform(0.93, 1.07)
        for jaw in ("upper", "lower"):
            V, F, cls, present = generate_jaw(jaw, rng, spacing=spacing, patient_scale=scale)
            Vs, T = to_scanner_frame(V, jaw, rng, orientation)
            name = f"{pid}_{jaw}"
            save_obj(out_dir / pid / f"{name}.obj", Vs, F)
            write_labels_json(out_dir / pid / f"{name}.json", class_to_fdi(cls, jaw), jaw, pid)
            meta = {"canonical_to_scanner": T.tolist(), "jaw": jaw,
                    "present_classes": [int(c) for c, p in present.items() if p]}
            with open(out_dir / pid / f"{name}_synthetic.json", "w") as fh:
                json.dump(meta, fh)
            names.append(name)
    return names


POSEIDON_ENCODINGS = ("names", "names-mirrored", "arch-int16", "dict", "fdi", "poseidon", "poseidon-last",
                      "poseidon-jawflip")
# real Poseidon3D layout: per-face region index 0..K-1 (gingiva 17) + a 17-slot table
_SLOTS_FIRST = ["X"] + [f"R{i}" for i in range(8, 0, -1)] + [f"L{i}" for i in range(1, 9)]
_SLOTS_LAST = [f"R{i}" for i in range(8, 0, -1)] + [f"L{i}" for i in range(1, 9)] + ["X"]
# left/right read from each jaw's own occlusal view: the order is mirrored in the lower jaw
_SLOTS_FIRST_FLIP = ["X"] + [f"L{i}" for i in range(8, 0, -1)] + [f"R{i}" for i in range(1, 9)]


def _poseidon_slots(encoding: str, jaw: str) -> list[str]:
    if encoding == "poseidon-last":
        return _SLOTS_LAST
    if encoding == "poseidon-jawflip" and jaw == "lower":
        return _SLOTS_FIRST_FLIP
    return _SLOTS_FIRST


def _encode_poseidon(fdi_faces: np.ndarray, slots: list[str]):
    present = {_fdi_to_region(c) for c in np.unique(fdi_faces) if c}
    mapping, region_of, k = [], {}, 0
    for name in slots:
        if name in present:
            mapping.append(k)
            region_of[name] = k
            k += 1
        else:
            mapping.append(-1)
    lut = {c: (17 if c == 0 else region_of[_fdi_to_region(c)]) for c in np.unique(fdi_faces)}
    return [int(lut[c]) for c in fdi_faces.tolist()], tuple(mapping)


def _fdi_to_region(fdi: int, mirrored: bool = False) -> str:
    if fdi == 0:
        return "G"
    q, t = divmod(int(fdi), 10)
    side = "R" if q in (1, 4) else "L"
    if mirrored:
        side = "L" if side == "R" else "R"
    return f"{side}{t}"


def _encode_regions(fdi_faces: np.ndarray, encoding: str):
    if encoding in ("names", "names-mirrored"):
        lut = {c: _fdi_to_region(c, encoding == "names-mirrored") for c in np.unique(fdi_faces)}
        return [lut[c] for c in fdi_faces.tolist()]
    if encoding == "arch-int16":  # gingiva 0, R8..R1 -> 1..8, L1..L8 -> 9..16
        names = [f"R{i}" for i in range(8, 0, -1)] + [f"L{i}" for i in range(1, 9)]
        code = {n: k + 1 for k, n in enumerate(names)}
        return np.array([0 if c == 0 else code[_fdi_to_region(c)] for c in fdi_faces.tolist()], dtype=np.int16)
    if encoding == "dict":
        out = {}
        for c in np.unique(fdi_faces):
            if c:
                out[_fdi_to_region(c)] = np.nonzero(fdi_faces == c)[0].tolist()
        return out
    if encoding == "fdi":
        return np.asarray(fdi_faces, dtype=np.int64)
    raise ValueError(f"unknown encoding {encoding!r}; choose from {POSEIDON_ENCODINGS}")


def write_poseidon3d_zip(path, n_cases: int = 12, seed: int = 0, encoding: str = "names",
                         spacing: float = 0.6, orientation: str = "random", base: bool = True) -> list[str]:
    """Synthetic scans packed like the Poseidon3D archive (ASCII STL + pickled per-face regions),
    for testing the importer and the RunPod script without downloading the real dataset."""
    import pickle
    import zipfile

    from .geometry import vertex_to_face_labels
    from .io import stl_ascii_bytes

    rng = np.random.default_rng(seed)
    cases = [f"{int(c):06d}" for c in sorted(rng.choice(np.arange(100, 999999), n_cases, replace=False))]
    real_layout = encoding.startswith("poseidon")
    meta = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for k, case in enumerate(cases):
            jaws = ["maxilla", "mandible"] if rng.random() < 0.2 else (["maxilla"] if k % 2 else ["mandible"])
            entry = {"id": case, "root_path": "data/", "case_path": f"data/{case}",
                     "maxilla_paths": [], "mandible_paths": [],
                     "maxilla_region_mapping": None, "mandible_region_mapping": None}
            for jw in jaws:
                jaw = "upper" if jw == "maxilla" else "lower"
                V, F, cls_v, _ = generate_jaw(jaw, rng, spacing=spacing)
                if base:  # printed model: closed, with a flat base (as in the real archive)
                    V, F, cls_v = add_base(V, F, cls_v, float(rng.uniform(6.0, 30.0)))
                Vs, _ = to_scanner_frame(V, jaw, rng, orientation)
                fdi_faces = class_to_fdi(vertex_to_face_labels(F, cls_v), jaw)
                d = f"data/{case}/{case}"
                z.writestr(f"{d}_MODEL_{jw}.stl", stl_ascii_bytes(Vs, F, f"{case}_{jw}"))
                entry[f"{jw}_paths"].append(f"{d}_MODEL_{jw}.stl")
                if real_layout:
                    regions, mapping = _encode_poseidon(fdi_faces, _poseidon_slots(encoding, jaw))
                    short = f"data/{case}/{int(case):02d}_REGIONS_FACES"
                    z.writestr(f"{d}_REGIONS_FACES_{jw}.pkl", pickle.dumps(regions, protocol=4))
                    z.writestr(f"{short}_TRANSLATED_{int(case)}_{jw}.pkl", pickle.dumps(regions, protocol=4))
                    if encoding != "poseidon-jawflip":
                        # FDI codes (gingiva 0) with ~0.3% of the tooth faces moved to gingiva: a variant
                        # that is near-identical, not identical, to the main labels
                        quadrant = fdi_faces.astype(np.int64).copy()
                        teeth = np.nonzero(quadrant > 0)[0]
                        drop = np.random.default_rng(int(case)).choice(teeth, max(1, len(teeth) // 300), replace=False)
                        quadrant[drop] = 0
                        z.writestr(f"{short}_QUADRANT_NUMBERING_{int(case)}_{jw}.pkl",
                                   pickle.dumps([int(c) for c in quadrant.tolist()], protocol=4))
                    z.writestr(f"{d}_MAPPING_{jw}.pkl", pickle.dumps(mapping, protocol=4))
                    entry[f"{jw}_region_mapping"] = list(mapping)
                else:
                    z.writestr(f"{d}_REGIONS_FACES_{jw}.pkl",
                               pickle.dumps(_encode_regions(fdi_faces, encoding), protocol=4))
                    z.writestr(f"{d}_MAPPING_{jw}.pkl", pickle.dumps({"case": case}, protocol=4))
                z.writestr(f"{d}_MARKERS_{jw}.pkl", pickle.dumps(np.zeros((32, 3)), protocol=4))
                z.writestr(f"__MACOSX/{d.rsplit('/', 1)[0]}/._{case}_MODEL_{jw}.stl", b"\x00\x05\x16\x07")
            meta.append(entry)
        n_test = max(1, len(cases) // 5)
        z.writestr("data/metadata.json", json.dumps(meta))
        z.writestr("data/split.txt", f"test-complex:{','.join(cases[:n_test])}\n"
                   f"train:{','.join(cases[n_test:])}\n")
        z.writestr("data/.DS_Store", b"\x00")
    return cases


def write_teeth3ds_archives(out_dir, n_patients: int = 8, seed: int = 0, spacing: float = 0.6,
                            orientation: str = "random", parts: int = 2, mislabel_test: int = 0) -> list[str]:
    """Synthetic scans packed like the Teeth3DS+ download: ``zips/data_part_<k>.zip`` holding
    ``<jaw>/<ID>/<ID>_<jaw>.obj`` (vertex colours, a few unreferenced vertices) + ``.json`` with
    FDI labels per vertex, and ``split/training_*.txt`` / ``testing_*.txt`` like the official split.

    ``mislabel_test``: so many test scans get labels mirrored left to right, which the import's quality check
    rejects ("on the wrong side of the midline"), like the real test scans the import excludes: they stay in the
    official test list and live only in the zips (pod run 2-2, D-55)."""
    import zipfile

    out_dir = Path(out_dir)
    (out_dir / "zips").mkdir(parents=True, exist_ok=True)
    (out_dir / "split").mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    zfs = [zipfile.ZipFile(out_dir / "zips" / f"data_part_{k + 1}.zip", "w", zipfile.ZIP_DEFLATED)
           for k in range(parts)]
    names, split = [], {f: [] for f in ("training_upper", "training_lower", "testing_upper", "testing_lower")}
    try:
        for p in range(n_patients):
            pid = random_id(rng)
            for jaw in ("upper", "lower"):
                V, F, cls_v, _ = generate_jaw(jaw, rng, spacing=spacing)
                Vs, _ = to_scanner_frame(V, jaw, rng, orientation)
                labels = class_to_fdi(cls_v, jaw)
                if p % 3 == 2 and mislabel_test > 0:                         # a test scan the import will reject
                    q = labels // 10
                    q = np.select([q == 1, q == 2, q == 3, q == 4], [2, 1, 4, 3], q)   # left <-> right
                    labels = np.where(labels > 0, q * 10 + labels % 10, 0).astype(labels.dtype)
                    mislabel_test -= 1
                extra = rng.uniform(-20, 20, (int(rng.integers(3, 12)), 3))  # unreferenced, like the real files
                Vall = np.concatenate([Vs, extra])
                lab_all = np.concatenate([labels, np.zeros(len(extra), dtype=labels.dtype)])
                lines = [f"# {jaw}"] + [f"v {x:.8f} {y:.8f} {z:.8f} 0.50196078 0.50196078 0.50196078"
                                        for x, y, z in Vall]
                lines += [f"f {a + 1} {b + 1} {c + 1}" for a, b, c in F]
                name = f"{pid}_{jaw}"
                base = f"{jaw}/{pid}/{name}"
                zf = zfs[p % parts]
                zf.writestr(base + ".obj", "\n".join(lines) + "\n")
                zf.writestr(base + ".json", json.dumps({"id_patient": pid, "jaw": jaw,
                                                        "labels": lab_all.tolist(),
                                                        "instances": lab_all.tolist()}))
                names.append(name)
                split[("testing_" if p % 3 == 2 else "training_") + jaw].append(name)
    finally:
        for z in zfs:
            z.close()
    for f, lst in split.items():
        (out_dir / "split" / f"{f}.txt").write_text("\n".join(lst) + "\n")
    return names


def write_tsinghua_dataset(out_dir, n_cases: int = 6, seed: int = 0, spacing: float = 0.6,
                           orientation: str = "mild", with_final: bool = True) -> list[str]:
    """Synthetic cases in the Tsinghua pre/post layout (see tsinghua.py): ``<case>/ori/U_Ori.stl`` +
    ``U_Ori.json`` = ``{"segmentation": {"11": {"vertices": [[x, y, z], ...]}, ...}}``, ``L_Ori.*``, and
    the same under ``final/`` (another synthetic arch standing in for the planned setup)."""
    from .io import save_stl

    rng = np.random.default_rng(seed)
    out = Path(out_dir)
    stages = (("ori", "Ori"), ("final", "Final")) if with_final else (("ori", "Ori"),)
    cases = []
    for k in range(n_cases):
        case = f"{k + 1:04d}"
        for stage, tag in stages:
            for jaw, letter in (("upper", "U"), ("lower", "L")):
                V, F, cls, _ = generate_jaw(jaw, rng, spacing=spacing)
                Vs, _ = to_scanner_frame(V, jaw, rng, orientation)
                Vs = Vs.astype(np.float32).astype(np.float64)        # what a binary STL keeps
                fdi = class_to_fdi(cls, jaw)
                d = out / case / stage
                save_stl(d / f"{letter}_{tag}.stl", Vs, F)
                seg = {str(int(c)): {"vertices": np.round(Vs[fdi == c], 6).tolist()}
                       for c in np.unique(fdi) if c}
                (d / f"{letter}_{tag}.json").write_text(json.dumps({"segmentation": seg}))
        cases.append(case)
    return cases


# ----------------------------------------------------------------------------------------------
# scans without tooth labels (self-training sources) and ProsthoObjects3D
# ----------------------------------------------------------------------------------------------

UNLABELED_LAYOUTS = ("bite2text", "bits2bites", "nojaw")


def occlusion_pair(rng: np.random.Generator, spacing: float = 0.7, gap_mm: float = 8.0) -> dict:
    """Upper and lower jaw of one patient in a shared frame as Bite2Text / Bits2Bites ship them:
    z up, the upper jaw above with its crowns pointing down. {jaw: (V, F, classes)}."""
    scale = rng.uniform(0.93, 1.07)
    out = {}
    for jaw in ("upper", "lower"):
        V, F, cls, _ = generate_jaw(jaw, rng, spacing=spacing, patient_scale=scale)
        if jaw == "upper":
            V = V @ np.diag([-1.0, 1.0, -1.0]).T + np.array([0.0, 0.0, gap_mm])
        out[jaw] = (V.astype(np.float32).astype(np.float64), F, cls)
    return out


def write_unlabeled_dataset(out_dir, layout: str = "bite2text", n_cases: int = 4, seed: int = 0,
                            spacing: float = 0.7) -> list[str]:
    """Synthetic releases without tooth labels, laid out like the real ones:

    bite2text   <case>/ios/2026-02-25_<id>_UpperJaw.stl + _LowerJaw.stl, photos and reports beside
    bits2bites  Bits2Bites/<nnn>/upper.stl + lower.stl, Annotations.csv
    nojaw       IOS/<nnn>_a.stl, <nnn>_b.stl (the jaw is nowhere in the names), an aligner mesh
    """
    from .io import save_stl

    if layout not in UNLABELED_LAYOUTS:
        raise ValueError(f"layout: one of {UNLABELED_LAYOUTS}")
    rng = np.random.default_rng(seed)
    out = Path(out_dir)
    cases = []
    for k in range(n_cases):
        pair = occlusion_pair(rng, spacing)
        if layout == "bite2text":
            cid = str(int(rng.integers(10 ** 8, 10 ** 9)))
            d = out / f"case_{k + 1:04d}"
            for jaw, word in (("upper", "UpperJaw"), ("lower", "LowerJaw")):
                save_stl(d / "ios" / f"2026-02-25_{cid}_{word}.stl", *pair[jaw][:2])
            (d / "intraoral-photo").mkdir(parents=True, exist_ok=True)
            (d / "intraoral-photo" / "frontal.jpg").write_bytes(b"\xff\xd8\xff\xd9")
            (d / "reports_ios_en").mkdir(parents=True, exist_ok=True)
            (d / "reports_ios_en" / f"{cid}.txt").write_text("Class I molar relationship, mild crowding.\n")
            cases.append(cid)
        elif layout == "bits2bites":
            d = out / "Bits2Bites" / f"{k + 1:03d}"
            save_stl(d / "upper.stl", *pair["upper"][:2])
            save_stl(d / "lower.stl", *pair["lower"][:2])
            cases.append(f"{k + 1:03d}")
        else:
            d = out / "IOS"
            save_stl(d / f"{k + 1:03d}_a.stl", *pair["upper"][:2])
            save_stl(d / f"{k + 1:03d}_b.stl", *pair["lower"][:2])
            cases.append(f"{k + 1:03d}")
    if layout == "bits2bites":
        rows = ["case,right class,left class,vertical,transverse,midline"]
        rows += [f"{c},Class I,Class I,Normal,Normal,Centered" for c in cases]
        (out / "Bits2Bites" / "Annotations.csv").write_text("\n".join(rows) + "\n")
    if layout == "nojaw":
        V, F, _ = pair["lower"]
        save_stl(out / "IOS" / "aligner_001.stl", V + np.array([0.0, 0.0, 0.5]), F)   # not a scan
    return cases


def write_prostho_release(out_dir, n_scans: int = 6, seed: int = 0, spacing: float = 0.8,
                          part_size: int = 50) -> Path:
    """Synthetic ProsthoObjects3D release: ``1-50.zip`` ... (``<id>.stl`` + ``<id>.json`` with the
    boxes: centroid, dimensions, min, max) and ``MetaData.csv`` (scan ID, restoration ID, class,
    tooth type, quadrant, tooth number). Each scan has a scan body on a first molar (the 'tooth'
    there stands for the construction) and a crown on a second premolar."""
    import csv
    import zipfile

    from .io import stl_ascii_bytes

    rng = np.random.default_rng(seed)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    meta = [["Scan ID", "Restoration ID", "Class label", "Tooth type", "Arch quadrant", "Tooth number"]]
    parts: dict[str, list] = {}
    for scan in range(1, n_scans + 1):
        jaw = "lower" if scan % 2 else "upper"
        V, F, cls, _ = generate_jaw(jaw, rng, spacing=spacing, missing_prob=0.0, third_molar_prob=0.0)
        Vs, _ = to_scanner_frame(V, jaw, rng, "mild")
        Vs = Vs.astype(np.float32).astype(np.float64)
        fdi = class_to_fdi(cls, jaw)
        q = {"lower": (3, 4), "upper": (2, 1)}[jaw]           # quadrant on the +x / -x side
        objs = []
        rid = 0                                              # restoration numbers start at 1 in every scan
        for label, ttype, tooth, quadrant in (("Scan body", "Molar", 6, q[0]), ("Crown", "Premolar", 5, q[1])):
            code = quadrant * 10 + tooth
            m = fdi == code
            if not m.any():
                continue
            rid += 1
            lo, hi = Vs[m].min(0), Vs[m].max(0)
            xyz = lambda a, suffix="": {f"{k}{suffix}": float(v) for k, v in zip("xyz", a)}  # noqa: E731
            objs.append({"restoration_number": rid, "location_mm": xyz((lo + hi) / 2),     # the released layout
                         "dimensions_mm": xyz(hi - lo), "min_mm": xyz(lo, "_min"), "max_mm": xyz(hi, "_max")})
            qname = {1: "UR", 2: "UL", 3: "LL", 4: "LR"}[quadrant]
            meta.append([str(scan), str(rid), label, ttype, qname, str(tooth)])
        first = (scan - 1) // part_size * part_size + 1
        key = f"{first}-{first + part_size - 1}"
        parts.setdefault(key, []).append((f"{scan}.stl", stl_ascii_bytes(Vs, F, f"scan{scan}")))
        parts[key].append((f"{scan}.json", json.dumps({"scan_id": str(scan), "restorations": objs}).encode()))
    for key, files in parts.items():
        with zipfile.ZipFile(out / f"{key}.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in files:
                z.writestr(name, data)
    with open(out / "MetaData.csv", "w", newline="") as fh:
        csv.writer(fh).writerows(meta)
    return out
