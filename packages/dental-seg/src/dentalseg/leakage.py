"""Leakage assertion (NFR-02): train / val / test must be disjoint by patient and by content.

Run before every training and evaluation job; the job refuses to start when this reports anything.

* patient: ``alignerseg.splits.patient_of`` (both jaws and every visit of a patient share one subset).
  The official Teeth3DS+ split is per scan by design (a patient's upper jaw can be in training and the
  lower in testing); a benchmark on it may allow patient overlap explicitly, with the reason recorded
  (D-34) - names and content must still be disjoint;
* names: one scan name in two subsets;
* content: the same scan stored under another name (a dataset that re-publishes another's scans, a
  copy in another format). Two scans match when their file bytes are identical (sha256) or when their
  pose-free geometric descriptor - surface area and the three principal extents - agrees within a
  relative tolerance of 1e-4 (about 0.5 mm2 of area and 0.01 mm of extent on an arch). Re-meshed or
  decimated copies are not caught by this; that needs shape matching (KNOWN_ISSUES).
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import numpy as np

from alignerseg.io import MESH_EXTS, load_mesh
from alignerseg.splits import patient_of

DESCRIPTOR_RTOL = 1e-4


class LeakageError(RuntimeError):
    """Train and test overlap: the job must not start."""


@dataclass
class ScanPrint:
    name: str
    sha256: str
    area: float
    extents: tuple

    def descriptor(self) -> np.ndarray:
        return np.array([self.area, *self.extents], dtype=np.float64)


def print_from_mesh(name: str, V, F, sha256: str) -> ScanPrint:
    """Fingerprint of a mesh already in memory (``sha256``: of the bytes it was read from)."""
    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    a = float(0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1).sum())
    C = V - V.mean(0)
    _, vecs = np.linalg.eigh(C.T @ C)                 # all vertices: independent of the vertex order
    ext = tuple(float(np.ptp(C @ vecs[:, k])) for k in (2, 1, 0))
    return ScanPrint(name, sha256, a, ext)


def scan_print(path, name: str | None = None) -> ScanPrint:
    from .document import sha256_file

    path = Path(path)
    m = load_mesh(path)
    return print_from_mesh(name or path.stem, m.vertices, m.faces, sha256_file(path))


def prints_for(names, sources: dict, prints: dict | None = None) -> dict:
    """Fingerprints for ``names``: taken from ``prints`` (an index) where present, otherwise computed from
    ``sources`` (``bench.scan_sources``: import folders or dataset zips). Names found nowhere are skipped."""
    import hashlib

    from .bench import load_scan

    out = dict(prints or {})
    for n in names:
        if n in out or n not in sources:
            continue
        src = sources[n]
        if src[0] == "pair":
            from .document import sha256_file

            sha = sha256_file(src[1])
        else:
            from alignerseg.teeth3ds import read_member

            sha = hashlib.sha256(read_member(src[1])).hexdigest()
        V, F, _, _ = load_scan(src)
        out[n] = print_from_mesh(n, V, F, sha)
    return out


def build_index(data_root, names, out_csv=None) -> dict:
    """Fingerprints of the named scans found anywhere under ``data_root`` (first match per name)."""
    want = set(names)
    found = {}
    for p in sorted(Path(data_root).rglob("*")):
        if p.suffix.lower() in MESH_EXTS and p.stem in want and p.stem not in found:
            found[p.stem] = scan_print(p)
    if out_csv:
        write_index(found, out_csv)
    return found


def write_index(prints: dict, out_csv) -> None:
    with open(out_csv, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "sha256", "area_mm2", "e1", "e2", "e3"])
        for n, sp in sorted(prints.items()):
            w.writerow([n, sp.sha256, f"{sp.area:.9g}", *(f"{e:.9g}" for e in sp.extents)])


def read_index(path) -> dict:
    out = {}
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            out[r["name"]] = ScanPrint(r["name"], r["sha256"], float(r["area_mm2"]),
                                       (float(r["e1"]), float(r["e2"]), float(r["e3"])))
    return out


def patient_overlaps(split: dict, subsets=("train", "val", "test")) -> dict:
    """{patient: sorted subsets} for every patient that has scans in more than one subset."""
    pat = {}
    for s in subsets:
        for n in split.get(s, []):
            pat.setdefault(patient_of(n), set()).add(s)
    return {p: sorted(ss) for p, ss in sorted(pat.items()) if len(ss) > 1}


def find_leakage(split: dict, prints: dict | None = None, subsets=("train", "val", "test"),
                 allow_patient_overlap: bool = False) -> list[str]:
    """Problems that make ``split`` leak (empty list = clean). ``prints``: name -> ScanPrint.
    ``allow_patient_overlap``: only for a benchmark whose official split is per scan (D-34)."""
    subsets = [s for s in subsets if s in split]
    where = {}
    problems = []
    for s in subsets:
        for n in split[s]:
            if n in where and where[n] != s:
                problems.append(f"scan {n} is in both {where[n]} and {s}")
            where.setdefault(n, s)
    if not allow_patient_overlap:
        for p, ss in patient_overlaps(split, subsets).items():
            problems.append(f"patient {p} is in {' and '.join(ss)}")
    if prints:
        items = [(n, where[n], prints[n]) for n in sorted(where) if n in prints]
        by_sha = {}
        for n, s, sp in items:
            by_sha.setdefault(sp.sha256, []).append((n, s))
        for group in by_sha.values():
            for (a, sa), (b, sb) in combinations(group, 2):
                if sa != sb:
                    problems.append(f"identical files: {a} ({sa}) and {b} ({sb})")
        if items:
            D = np.stack([sp.descriptor() for _, _, sp in items])
            order = np.argsort(D[:, 0])
            for i_pos, i in enumerate(order):
                for j in order[i_pos + 1:]:
                    if D[j, 0] > D[i, 0] * (1 + DESCRIPTOR_RTOL):
                        break
                    (a, sa, pa), (b, sb, pb) = items[i], items[j]
                    if sa == sb or pa.sha256 == pb.sha256:
                        continue
                    if np.all(np.abs(D[i] - D[j]) <= DESCRIPTOR_RTOL * np.maximum(np.abs(D[i]), 1e-9)):
                        (a, sa), (b, sb) = sorted([(a, sa), (b, sb)])
                        problems.append(f"same geometry: {a} ({sa}) and {b} ({sb})")
    return problems


def assert_no_leakage(split: dict, prints: dict | None = None, subsets=("train", "val", "test"),
                      allow_patient_overlap: bool = False) -> None:
    problems = find_leakage(split, prints, subsets, allow_patient_overlap)
    if problems:
        raise LeakageError(f"{len(problems)} leakage problem(s): " + "; ".join(problems[:10]))


def load_split(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
