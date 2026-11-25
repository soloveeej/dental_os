"""Case-level parity (direct / mirrored) and side decision (spec 4.4).

Independent pieces of evidence are log-likelihood ratios L = log P(data | mirrored) / P(data | direct):
per-image ("absolute") evidence such as mirror artifacts, the STL match or in-frame text, pairwise
evidence ("these two images have opposite parity"), and the set prior (one right and one left buccal is
expected). Images that are coupled by pairwise evidence or by the set prior are decided jointly by
enumerating parity assignments. A decision needs posterior >= threshold in either direction
(0.98 by default); otherwise the parity is `undetermined` and everything side-dependent on that image is
blocked downstream. The uploader prior is never sufficient on its own.

Evidence from the scan (`stl_match`, `stl_incisal_pattern`) counts only when the scan's own side is known from
something other than its tooth labels (`ParityEvidence.scan_side_verified`: the doctor's check of the export, a
CBCT fusion, an earlier verified scan). The scan's side comes from its labels, and the labels of a scan mirrored
before segmentation agree with its geometry: photo and scan would vouch for each other (audit P2-03; the platform's
request ЗК-12, "side evidence does not go in circles"). Nothing sets it yet, so scan evidence is ignored.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

from ...core.types import ImageState, ParityDecision

THRESHOLD = 0.98
MAX_JOINT = 12
# Set prior for buccal views: true sides {right, left} expected (starting value; calibrate).
P_BUCCAL_PAIR_OK = 0.98

ABSOLUTE_KINDS = ("mirror_artifacts", "stl_match", "stl_incisal_pattern", "frontal_match", "in_frame_text",
                  "uploader_prior")
SCAN_KINDS = ("stl_match", "stl_incisal_pattern")
PAIRWISE_KINDS = ("session_face_consistency", "frontal_match")


@dataclass
class ParityEvidence:
    absolute: dict[str, dict[str, float]] = field(default_factory=dict)       # image_id -> kind -> LLR
    pairwise: list[tuple[str, str, str, float]] = field(default_factory=list)  # (a, b, kind, LLR opposite-vs-same)
    doctor: dict[str, str] = field(default_factory=dict)                       # image_id -> direct|mirrored
    scan_side_verified: bool = False   # the scan's side known from something other than its labels (module doc)

    def usable(self, image_id: str) -> dict[str, float]:
        """The absolute evidence of an image that counts: scan kinds only with a scan side verified elsewhere."""
        return {k: v for k, v in self.absolute.get(image_id, {}).items()
                if self.scan_side_verified or k not in SCAN_KINDS}

    def add(self, image_id: str, kind: str, llr: float) -> None:
        if kind not in ABSOLUTE_KINDS:
            raise ValueError(f"unknown absolute evidence kind {kind}")
        if llr:
            self.absolute.setdefault(image_id, {})[kind] = self.absolute.get(image_id, {}).get(kind, 0.0) + float(llr)

    def add_pair(self, a: str, b: str, kind: str, llr_opposite: float) -> None:
        if kind not in PAIRWISE_KINDS:
            raise ValueError(f"unknown pairwise evidence kind {kind}")
        if llr_opposite:
            self.pairwise.append((a, b, kind, float(llr_opposite)))


def _logsumexp(xs: list[float]) -> float:
    m = max(xs)
    return m + math.log(sum(math.exp(x - m) for x in xs))


def _components(ids: list[str], edges: list[tuple[str, str]]) -> list[list[str]]:
    parent = {i: i for i in ids}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        if a in parent and b in parent:
            parent[find(a)] = find(b)
    groups: dict[str, list[str]] = {}
    for i in ids:
        groups.setdefault(find(i), []).append(i)
    return list(groups.values())


def decide_parity(states: list[ImageState], evidence: ParityEvidence, side_dependent_views: set[str],
                  threshold: float = THRESHOLD) -> dict[str, ParityDecision]:
    """Parity for every image. Views that are not side-dependent (profiles, oblique) stay
    `undetermined` unless the doctor confirmed them; nothing downstream depends on them."""
    out: dict[str, ParityDecision] = {}
    candidates = [s for s in states if s.view_type in side_dependent_views and s.status == "analyzed"]
    for s in states:
        if s.image_id in evidence.doctor:
            out[s.image_id] = ParityDecision(evidence.doctor[s.image_id], 1.0, ["doctor"], threshold)
    free = [s for s in candidates if s.image_id not in out]
    ids = [s.image_id for s in free]
    buccal = [s.image_id for s in free if s.view_type == "io_buccal"]
    edges = [(a, b) for a, b, _, _ in evidence.pairwise]
    if len(buccal) >= 2:
        edges += list(zip(buccal, buccal[1:]))
    by_id = {s.image_id: s for s in free}

    for comp in _components(ids, edges):
        if len(comp) > MAX_JOINT:  # pragma: no cover - a case never has that many coupled views
            comp_groups = [[c] for c in comp]
        else:
            comp_groups = [comp]
        for group in comp_groups:
            _decide_group(group, by_id, evidence, threshold, out)
    for s in states:
        if s.image_id not in out:
            out[s.image_id] = ParityDecision("undetermined", 0.5, [], threshold)
    return out


def _decide_group(group: list[str], by_id: dict[str, ImageState], ev: ParityEvidence, threshold: float,
                  out: dict[str, ParityDecision]) -> None:
    pairs = [(a, b, k, l) for a, b, k, l in ev.pairwise if a in group and b in group]
    buccal = [i for i in group if by_id[i].view_type == "io_buccal"]
    seen_side = {i: by_id[i].view.visible_side if by_id[i].view else "undetermined" for i in buccal}

    def log_joint(assign: dict[str, int], with_prior: bool) -> float:
        total = 0.0
        for i in group:
            for kind, llr in ev.usable(i).items():
                if kind == "uploader_prior" and not with_prior:
                    continue
                total += llr if assign[i] else 0.0
        for a, b, _, llr in pairs:
            total += llr if assign[a] != assign[b] else 0.0
        if len(buccal) >= 2 and all(seen_side[i] in ("right", "left") for i in buccal):
            true_sides = [seen_side[i] if not assign[i] else ("left" if seen_side[i] == "right" else "right")
                          for i in buccal]
            ok = sorted(true_sides) == ["left", "right"] if len(buccal) == 2 else len(set(true_sides)) == 2
            total += math.log(P_BUCCAL_PAIR_OK if ok else 1 - P_BUCCAL_PAIR_OK)
        return total

    assignments = [dict(zip(group, bits)) for bits in itertools.product((0, 1), repeat=len(group))]

    def marginals(with_prior: bool) -> dict[str, float]:
        scores = [log_joint(a, with_prior) for a in assignments]
        z = _logsumexp(scores)
        return {i: sum(math.exp(s - z) for s, a in zip(scores, assignments) if a[i]) for i in group}

    with_prior, without_prior = marginals(True), marginals(False)
    for i in group:
        p_mirror = with_prior[i]
        kinds = sorted(k for k, v in ev.usable(i).items() if v)
        coupled = bool(pairs) or (len(buccal) >= 2 and i in buccal)
        evidence = kinds + (["case_consistency"] if coupled else [])
        # The account prior never decides on its own (spec 4.4): the other evidence must already point the
        # same way. A right+left buccal pair alone does not - it is equally consistent with both photos
        # being mirrored, so without absolute evidence its marginal stays at 0.5.
        p_free = without_prior[i]
        if p_mirror >= threshold and p_free > 0.5:
            out[i] = ParityDecision("mirrored", p_mirror, evidence, threshold, math.log(p_mirror / max(1 - p_mirror, 1e-12)))
        elif 1 - p_mirror >= threshold and p_free < 0.5:
            out[i] = ParityDecision("direct", 1 - p_mirror, evidence, threshold, math.log(max(p_mirror, 1e-12) / (1 - p_mirror)))
        else:
            out[i] = ParityDecision("undetermined", max(p_mirror, 1 - p_mirror), evidence, threshold, 0.0)


def resolve_side(state: ImageState) -> str:
    """True side after the parity decision: mirroring swaps the visible side of side-bearing views."""
    seen = state.view.visible_side if state.view else "undetermined"
    if seen not in ("right", "left"):
        return seen
    if state.parity is None or state.parity.value == "undetermined":
        return "undetermined" if state.view_type in ("io_buccal", "io_overjet") else seen
    if state.parity.value == "mirrored":
        return "left" if seen == "right" else "right"
    return seen
