"""Joint boxes in whole-head volumes: template registration baseline and automatic QA.

Decision 2026-11-03, item 6. The baseline maps two joint boxes, defined once in the space of a
whole-head template, into a volume by an affine registration of the volume to the template;
the crop of each box is what leaves the machine (IXI, decision 2026-11-01, item 1). The main
path planned for later (CT mandible mask of SynthRAD2025 -> condylar heads -> paired MRI ->
trained MRI localizer) produces the same centres and goes through the same QA.

Automatic QA, nothing waits for a person (decision 2026-11-03, items 4 and 6):
* ``inside``      - the box lies entirely inside the volume; otherwise that joint is excluded
                    (incomplete coverage);
* ``sides_kept``  - the mapping has no reflection and puts the right box on the patient's right
                    of the left box;
* ``cost``        - final registration metric <= ``registration_cost_max``;
* ``similarity``  - "bone in the box", by proxy on MRI: normalised cross-correlation of the
                    volume's box with the template's box >= ``box_similarity_min``;
* ``symmetry``    - normalised cross-correlation of the right box with the mirrored left box
                    >= ``lr_symmetry_min``.
The three thresholds are [PARAM]s still pending (``localizer.yaml``); while any is pending the
crop path refuses to run.

Coordinates are DICOM patient coordinates (LPS, mm) throughout; volumes come with LPS affines
(``datasets.imageio``). SimpleITK (optional extra ``localize``) does the registration.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from ..deid import crop as CR

SIDES = ("R", "L")
DEFINITION_SCHEMA = "tmjmri-joint-template/0.1"


class LocalizerUnavailable(RuntimeError):
    """The crop path cannot run (no template definition, pending thresholds, no SimpleITK)."""


# ------------------------------------------------------------------------------ config
def load_config() -> dict[str, Any]:
    text = resources.files("tmjmri.localize").joinpath("localizer.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def pending_qa_params(cfg: dict[str, Any]) -> list[str]:
    return sorted(name for name, spec in cfg["qa"].items() if spec.get("status") != "approved" or spec.get("value") is None)


def config_sha256() -> str:
    text = resources.files("tmjmri.localize").joinpath("localizer.yaml").read_bytes()
    return hashlib.sha256(text).hexdigest()


# ------------------------------------------------------------------------------ template
@dataclass(frozen=True)
class JointTemplate:
    """A whole-head template with the centres of its two joint boxes (LPS mm)."""

    path: Path
    sha256: str
    centers: dict[str, np.ndarray]
    name: str
    method: str
    defined_on: str

    def as_record(self) -> dict[str, Any]:
        return {"name": self.name, "sha256": self.sha256, "method": self.method, "defined_on": self.defined_on,
                "centers_lps_mm": {s: [round(float(v), 3) for v in c] for s, c in sorted(self.centers.items())}}


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def define_joint_template(template: str | Path, centers: dict[str, list[float]], out: str | Path, *,
                          name: str, method: str, today: str | None = None) -> Path:
    """Write a joint-template definition next to a whole-head template.

    The centres are the box centres on the temporal bone (decision 2026-11-05, item 1; placed by
    the decision of 2026-11-06, item 2): anterior-posterior midway between the fossa roof and
    the eminence apex, superior-inferior at the level of the apex (``crop.temporal_anchor``). ``method`` says how they were obtained (e.g. "mean of the
    temporal anchors of N SynthRAD2025 subjects mapped to the template"); it is recorded with
    the date and the template's SHA-256, so a different file can never be used with them."""
    t, o = Path(template), Path(out)
    if o.resolve().parent != t.resolve().parent:
        raise ValueError("keep the definition next to its template (the template is found by its file name)")
    if set(centers) != set(SIDES):
        raise ValueError("centres for both joints (R and L) are needed")
    c = {s: [float(v) for v in centers[s]] for s in SIDES}
    if not c["R"][0] < c["L"][0]:
        raise ValueError("in LPS the right joint has the smaller x")
    doc = {"schema": DEFINITION_SCHEMA, "template": {"name": name, "file": t.name, "sha256": _file_sha256(t)},
           "centers_lps_mm": c, "method": method, "defined_on": today or _dt.date.today().isoformat()}
    o.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return o


def load_joint_template(definition: str | Path) -> JointTemplate:
    d = Path(definition)
    doc = json.loads(d.read_text(encoding="utf-8"))
    if doc.get("schema") != DEFINITION_SCHEMA:
        raise LocalizerUnavailable("not a joint-template definition")
    path = d.parent / doc["template"]["file"]
    if not path.is_file():
        raise LocalizerUnavailable("the template file of the joint-template definition is missing")
    if _file_sha256(path) != doc["template"]["sha256"]:
        raise LocalizerUnavailable("the template file differs from the one the joint boxes were defined on")
    centers = {s: np.asarray(doc["centers_lps_mm"][s], dtype=float) for s in SIDES}
    return JointTemplate(path, doc["template"]["sha256"], centers, doc["template"]["name"], doc["method"],
                         doc["defined_on"])


# ------------------------------------------------------------------------------ SimpleITK glue
def _sitk():
    try:
        import SimpleITK as sitk
    except ImportError:  # pragma: no cover - environment dependent
        raise LocalizerUnavailable("SimpleITK is not installed (pip install -e '.[localize]')") from None
    return sitk


def to_sitk(data: np.ndarray, affine_lps: np.ndarray):
    """numpy (i, j, k) + LPS affine -> SimpleITK image (physical space = LPS, as ITK uses)."""
    sitk = _sitk()
    vol = np.asarray(data, dtype=np.float32)
    while vol.ndim > 3:
        vol = vol[..., 0]
    img = sitk.GetImageFromArray(np.ascontiguousarray(np.transpose(vol, (2, 1, 0))))
    a = np.asarray(affine_lps, dtype=float)
    spacing = np.linalg.norm(a[:3, :3], axis=0)
    img.SetSpacing(tuple(float(v) for v in spacing))
    img.SetOrigin(tuple(float(v) for v in a[:3, 3]))
    img.SetDirection(tuple(float(v) for v in (a[:3, :3] / spacing).flatten()))
    return img


def register_to_template(volume, affine_lps, template, template_affine_lps) -> tuple[Any, float]:
    """Affine registration (fixed = template, moving = volume). The returned transform maps a
    template point to the volume's physical space. Deterministic: regular sampling, one thread."""
    sitk = _sitk()
    fixed, moving = to_sitk(template, template_affine_lps), to_sitk(volume, affine_lps)
    threads = sitk.ProcessObject_GetGlobalDefaultNumberOfThreads()
    sitk.ProcessObject_SetGlobalDefaultNumberOfThreads(1)
    try:
        init = sitk.CenteredTransformInitializer(fixed, moving, sitk.AffineTransform(3),
                                                 sitk.CenteredTransformInitializerFilter.MOMENTS)
        reg = sitk.ImageRegistrationMethod()
        reg.SetMetricAsMattesMutualInformation(numberOfHistogramBins=32)
        reg.SetMetricSamplingStrategy(reg.REGULAR)
        reg.SetMetricSamplingPercentage(0.25, 20261103)
        reg.SetInterpolator(sitk.sitkLinear)
        reg.SetOptimizerAsRegularStepGradientDescent(learningRate=1.0, minStep=1e-4, numberOfIterations=300,
                                                     gradientMagnitudeTolerance=1e-8)
        reg.SetOptimizerScalesFromPhysicalShift()
        reg.SetShrinkFactorsPerLevel([4, 2, 1])
        reg.SetSmoothingSigmasPerLevel([2.0, 1.0, 0.0])
        reg.SmoothingSigmasAreSpecifiedInPhysicalUnitsOn()
        reg.SetInitialTransform(init, inPlace=False)
        tx = reg.Execute(fixed, moving)
        cost = float(reg.GetMetricValue())
    finally:
        sitk.ProcessObject_SetGlobalDefaultNumberOfThreads(threads)
    return tx, cost


def _box_grid(center: np.ndarray, mirror_x: bool = False, step_mm: float = 1.0):
    """Regular LPS grid over a joint box (1 mm), as a SimpleITK reference image."""
    sitk = _sitk()
    size = np.asarray(CR.TMJ_BOX_MM, dtype=float)
    n = [int(round(s / step_mm)) + 1 for s in size]
    ref = sitk.Image(n, sitk.sitkFloat32)
    ref.SetSpacing((step_mm, step_mm, step_mm))
    direction = np.eye(3)
    origin = np.asarray(center, dtype=float) - size / 2.0
    if mirror_x:                       # walk the left box from lateral to medial like the right one
        direction[0, 0] = -1.0
        origin[0] = float(center[0]) + size[0] / 2.0
    ref.SetDirection(tuple(direction.flatten()))
    ref.SetOrigin(tuple(origin))
    return ref


def _sample(img, ref, transform=None) -> np.ndarray:
    sitk = _sitk()
    tx = transform if transform is not None else sitk.Transform()
    return sitk.GetArrayFromImage(sitk.Resample(img, ref, tx, sitk.sitkLinear, 0.0, sitk.sitkFloat32))


def ncc(a: np.ndarray, b: np.ndarray) -> float:
    a, b = np.asarray(a, dtype=float).ravel(), np.asarray(b, dtype=float).ravel()
    a, b = a - a.mean(), b - b.mean()
    den = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / den) if den > 0 else 0.0


# ------------------------------------------------------------------------------ localize + QA
def localize(volume: np.ndarray, affine_lps: np.ndarray, jt: JointTemplate,
             template: np.ndarray | None = None, template_affine_lps: np.ndarray | None = None,
             cfg: dict[str, Any] | None = None, acquisition: str | None = "3D") -> dict[str, Any]:
    """Joint box centres in the volume and the automatic QA of each joint box. The centres are
    the template's temporal-bone anchors mapped into the volume (decision 2026-11-05, item 1);
    "inside the volume" is checked in 3D, or in-plane only for a 2D acquisition."""
    from ..datasets.imageio import load_nifti

    cfg = cfg or load_config()
    if template is None:
        template, template_affine_lps, _ = load_nifti(jt.path)
    tx, cost = register_to_template(volume, affine_lps, template, template_affine_lps)
    vimg, timg = to_sitk(volume, affine_lps), to_sitk(template, template_affine_lps)
    centers = {s: np.asarray(tx.TransformPoint(tuple(float(v) for v in jt.centers[s])), dtype=float) for s in SIDES}
    lin = _linear_part(tx, jt)
    sides_kept = bool(np.linalg.det(lin) > 0 and centers["R"][0] < centers["L"][0])
    shape = np.asarray(volume).shape
    per_side: dict[str, Any] = {}
    for s in SIDES:
        box = CR.joint_box(centers[s])
        sim = ncc(_sample(timg, _box_grid(jt.centers[s])), _sample(vimg, _box_grid(jt.centers[s]), tx))
        per_side[s] = {"center_lps_mm": [round(float(v), 2) for v in centers[s]],
                       "inside": CR.box_inside_volume(box, shape, affine_lps, acquisition),
                       "similarity": round(sim, 4)}
    sym = ncc(_sample(vimg, _box_grid(centers["R"])), _sample(vimg, _box_grid(centers["L"], mirror_x=True)))
    q = cfg["qa"]
    thresholds = {k: q[k]["value"] for k in ("registration_cost_max", "box_similarity_min", "lr_symmetry_min")}
    pending = pending_qa_params(cfg)
    cost_ok = None if "registration_cost_max" in pending else cost <= thresholds["registration_cost_max"]
    sym_ok = None if "lr_symmetry_min" in pending else sym >= thresholds["lr_symmetry_min"]
    for s in SIDES:
        sim_ok = None if "box_similarity_min" in pending else per_side[s]["similarity"] >= thresholds["box_similarity_min"]
        reasons = []
        if not per_side[s]["inside"]:
            reasons.append("box_not_inside_volume")
        if not sides_kept:
            reasons.append("sides_not_kept")
        for name, ok in (("registration_cost", cost_ok), ("box_similarity", sim_ok), ("lr_symmetry", sym_ok)):
            if ok is None:
                reasons.append(f"param_pending:{name}")
            elif not ok:
                reasons.append(f"{name}_out_of_limit")
        per_side[s]["passed"] = not reasons
        per_side[s]["reasons"] = reasons
    return {"centers_lps_mm": centers, "cost": round(cost, 5), "lr_symmetry": round(sym, 4),
            "sides_kept": sides_kept, "joints": per_side}


def _linear_part(tx, jt: JointTemplate) -> np.ndarray:
    """Jacobian of the mapping, from how it moves three unit steps around the template's
    joint midpoint (works for composite transforms too)."""
    mid = (jt.centers["R"] + jt.centers["L"]) / 2.0
    p0 = np.asarray(tx.TransformPoint(tuple(float(v) for v in mid)))
    cols = [np.asarray(tx.TransformPoint(tuple(float(v) for v in mid + e))) - p0 for e in np.eye(3)]
    return np.column_stack(cols)
