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
  A benchmark whose official split itself holds the same scan under two names (Teeth3DS+: 23 groups among
  the 1756 accepted scans, 12 test scans with a copy in training; G-25) may allow these duplicates
  explicitly, with the reason recorded: they are then reported (``content_groups``, ``duplicate-labels``)
  rather than refused, and the patient-clean subset treats the IDs of one content as one patient
  (``clean_test_scans``). Training jobs and our own splits keep the hard check.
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


def _content_pairs(names, prints: dict):
    """(a, b, kind) for every pair of the given scans with the same content: "identical files" (equal sha256)
    or "same geometry" (pose-free descriptor equal within DESCRIPTOR_RTOL). a < b."""
    items = [(n, prints[n]) for n in sorted(names) if n in prints]
    by_sha = {}
    for n, sp in items:
        by_sha.setdefault(sp.sha256, []).append(n)
    for group in by_sha.values():
        for a, b in combinations(group, 2):
            yield a, b, "identical files"
    if items:
        D = np.stack([sp.descriptor() for _, sp in items])
        order = np.argsort(D[:, 0])
        for i_pos, i in enumerate(order):
            for j in order[i_pos + 1:]:
                if D[j, 0] > D[i, 0] * (1 + DESCRIPTOR_RTOL):
                    break
                (a, pa), (b, pb) = items[i], items[j]
                if pa.sha256 == pb.sha256:
                    continue
                if np.all(np.abs(D[i] - D[j]) <= DESCRIPTOR_RTOL * np.maximum(np.abs(D[i]), 1e-9)):
                    a, b = sorted([a, b])
                    yield a, b, "same geometry"


def _union_find():
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[max(rx, ry)] = min(rx, ry)
    return find, union


def content_groups(names, prints: dict) -> list[list[str]]:
    """Groups (two or more scans) of the same content under different names, each sorted, by first name."""
    find, union = _union_find()
    seen = set()
    for a, b, _ in _content_pairs(names, prints):
        union(a, b)
        seen.update((a, b))
    groups = {}
    for n in seen:
        groups.setdefault(find(n), []).append(n)
    return sorted(sorted(g) for g in groups.values())


def clean_test_scans(split: dict, prints: dict | None = None, train_subsets=("train",), test_subset="test") -> list[str]:
    """Test scans none of whose patient's scans is in training, where scans of the same content under other
    names make their IDs one patient (a patient re-published under a second ID is still the same patient)."""
    find, union = _union_find()
    names = [n for s in (*train_subsets, test_subset) for n in split.get(s, [])]
    if prints:
        for a, b, _ in _content_pairs(names, prints):
            union(patient_of(a), patient_of(b))
    trained = {find(patient_of(n)) for s in train_subsets for n in split.get(s, [])}
    return [n for n in split.get(test_subset, []) if find(patient_of(n)) not in trained]


def find_leakage(split: dict, prints: dict | None = None, subsets=("train", "val", "test"),
                 allow_patient_overlap: bool = False, allow_content_duplicates: bool = False) -> list[str]:
    """Problems that make ``split`` leak (empty list = clean). ``prints``: name -> ScanPrint.
    ``allow_patient_overlap``: only for a benchmark whose official split is per scan (D-34).
    ``allow_content_duplicates``: only for a benchmark whose official split itself holds the same scan under
    two names (Teeth3DS+, G-25); names stay a hard check, and the duplicates are reported, not hidden."""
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
    if prints and not allow_content_duplicates:
        for a, b, kind in _content_pairs(where, prints):
            if where[a] != where[b]:
                problems.append(f"{kind}: {a} ({where[a]}) and {b} ({where[b]})")
    return problems


def cross_subset_duplicates(split: dict, prints: dict, subsets=("train", "val", "test")) -> list[tuple]:
    """(a, subset of a, b, subset of b, kind) for every pair of the same content in different subsets."""
    where = {n: s for s in subsets for n in split.get(s, [])}
    return [(a, where[a], b, where[b], kind) for a, b, kind in _content_pairs(where, prints) if where[a] != where[b]]


def assert_no_leakage(split: dict, prints: dict | None = None, subsets=("train", "val", "test"),
                      allow_patient_overlap: bool = False, allow_content_duplicates: bool = False) -> None:
    problems = find_leakage(split, prints, subsets, allow_patient_overlap, allow_content_duplicates)
    if problems:
        raise LeakageError(f"{len(problems)} leakage problem(s): " + "; ".join(problems[:10]))


def load_split(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
