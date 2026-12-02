"""The two registrations of a face scan (decisions Д-91, Д-92 of the platform).

`register_teeth`: a retractor scan with the upper jaw's intraoral scan, by the teeth both show. The fit is a
similarity, so it also says by what factor the face file's units become the scan's millimetres - the teeth as an
independent reference of the scale (PLT-FACE-01). The platform decides what that factor means.

`register_states`: a face scan with a face scan of another state, only within the region the person marks on the
fixed scan and names; the name must be one this package knows with its source (PLT-FACE-02). The package cannot
tell whether the marks are that region - any spheres are taken as what they are named - so it says how large the
marked region is: its triangles beside the whole surface's, and its share of the surface's area. What share is still
a forehead is the platform's parameter, not a number of this package.

Both start from pairs of points a person picked on the two surfaces (bound to the two files by their sha256), or from
the files as they are when the scanner's software aligned them. Both also fit the mirrored copy of the moving scan and
say which fits better: the mirrored copy is started from the fitted pose reflected across a plane perpendicular to
each principal axis of the matched region (shifted along it), fitted from each start like the given one, and its best
fit is taken. A registration that does not hold is written too, with `registered: false` and the reason.
"""
from __future__ import annotations

import hashlib
import json

import numpy as np

from . import INTENDED_USE, __version__, fit as FIT, meshio, scan
from . import params as P
from .mesh import Surface, areas

TEETH_FILE = "face_registration_teeth.json"
STATES_FILE = "face_registration_states.json"
# the stable regions the package knows, each named from a source (brief 8; PLT-FACE-02)
REGIONS = {
    "forehead_glabella": {
        "source": "Raffone C, Gianfreda F, Pompeo MG, Antonacci D, Bollero P, Canullo L. Chairside virtual patient "
                  "protocol. Part 2: Management of multiple face scans and alignment predictability. J Dent "
                  "2022;122:104123. doi:10.1016/j.jdent.2022.104123",
        "uk": "Стабільна ділянка — лоб і глабела (Raffone et al., J Dent 2022): у тому дослідженні суміщали за "
              "наклеєними орієнтирами на лобі й глабелі; модуль суміщає за поверхнею позначеної ділянки.",
        "en": "The stable region is the forehead and glabella (Raffone et al., J Dent 2022): that study aligned by "
              "adhesive references on the forehead and glabella; the module aligns by the surface of the marked "
              "region.",
    },
}
NOTICES = {
    "teeth": ("Суміщення скану обличчя з ретракторами зі сканом верхньої щелепи за зубами, які видно на обох. "
              "Точність на людях не валідовано.",
              "The retractor face scan joined with the upper jaw's scan by the teeth both show. Its accuracy on "
              "people is not validated."),
    "scale": ("Масштаб у результаті — оцінка за зубами; чи підтверджує вона міліметри, вирішує платформа за своїм "
              "параметром.",
              "The scale in the result is an estimate from the teeth; whether it confirms millimetres is the "
              "platform's decision by its own parameter."),
    "rigid": ("Масштаб між двома сканами обличчя не оцінюється: суміщення жорстке, обидва файли беруться в одних "
              "одиницях.",
              "No scale is estimated between two face scans: the fit is rigid, both files are taken in one unit."),
    "stability": ("«stability» близько нуля означає, що ділянка дозволяє поверхням ковзати одна по одній (пласка чи "
                  "кругла): тоді малий залишок не свідчить про правильне положення.",
                  "A «stability» near zero means that the region lets the surfaces slide on each other (flat or "
                  "round): a small residual then does not show that the position is right."),
    "mirror": ("«given_fits_better» означає лише, що ознак дзеркалення не знайдено, а не що бік перевірено.",
               "«given_fits_better» says only that no sign of mirroring was found, never that the side was "
               "verified."),
    "region_share": ("Модуль не перевіряє, чи позначена ділянка справді є названою: він бере позначені сфери як є й "
                     "називає частку поверхні, яку вони охопили («area_share»). Чи це ще лоб і глабела, вирішує "
                     "платформа за своїм параметром.",
                     "The module does not check that the marked region is the one it is named: it takes the marked "
                     "spheres as they are and says what share of the surface they cover («area_share»). Whether "
                     "that is still the forehead and glabella is the platform's decision by its own parameter."),
}


class RegistrationRefused(ValueError):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _points(v, where: str) -> np.ndarray:
    try:
        a = np.array(v, dtype=np.float64)
    except (TypeError, ValueError):
        raise RegistrationRefused(where, "numbers") from None
    if a.ndim != 2 or a.shape[1] != 3 or not np.all(np.isfinite(a)) or not meshio.squares_finite(a):
        raise RegistrationRefused(where, "finite x, y, z")
    return a


def read_pairs(raw: bytes, moving_sha: str, fixed_sha: str):
    """(moving points, fixed points) of a `face_pairs.v1` file picked on exactly these two files."""
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RegistrationRefused("pairs_file") from None
    if not isinstance(doc, dict) or list(scan.validator("face_pairs.v1.schema.json").iter_errors(doc)):
        raise RegistrationRefused("pairs_file")
    if doc["moving_sha256"] != moving_sha or doc["fixed_sha256"] != fixed_sha:
        raise RegistrationRefused("pairs_of_other_files")
    return (_points([p["moving"] for p in doc["pairs"]], "pairs_file"),
            _points([p["fixed"] for p in doc["pairs"]], "pairs_file"))


def read_region(raw: bytes, fixed_sha: str):
    """(name, sphere centres, radii) of a `face_region.v1` file marked on exactly this surface."""
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RegistrationRefused("region_file") from None
    if not isinstance(doc, dict) or list(scan.validator("face_region.v1.schema.json").iter_errors(doc)):
        raise RegistrationRefused("region_file")
    if doc["name"] not in REGIONS:
        raise RegistrationRefused("region_not_named_from_a_source", str(doc["name"])[:40])
    if doc["surface_sha256"] != fixed_sha:
        raise RegistrationRefused("region_of_another_surface")
    centres = _points([s["centre"] for s in doc["spheres"]], "region_file")
    radii = np.array([s["radius"] for s in doc["spheres"]], dtype=np.float64)
    return doc["name"], centres, radii


def _used(V: np.ndarray, F: np.ndarray) -> np.ndarray:
    return V[np.unique(F)]


def _mirrored_starts(P: np.ndarray, surface: Surface, pose: FIT.Similarity, params) -> list[FIT.Similarity]:
    """The starts of the mirrored copy's fit: the pose reflected across a plane perpendicular to each of the three
    principal axes of the matched region, shifted along the axis to where the reflected points lie closest to the
    surface. One of them is near the plane that maps the region onto itself (for a dental arch, the one across its
    widest axis); which one, the fits themselves decide - a thin region reflected through its own thickness may
    start closer and end worse. `P`: the moving points as given; a start acts on their mirrored copy
    (`P @ MIRROR`). Empty when no point of the pose lies near the surface."""
    X = pose.apply(P)
    band0 = params.band_start_fraction * surface.rms_radius
    band1 = params.band_final_fraction * surface.rms_radius
    Q, d, _ = surface.closest(X, upper=2 * band0)
    near = np.isfinite(d)
    if near.sum() < params.min_points:
        return []
    pts = Q[near]
    c = pts.mean(axis=0)
    _, _, axes = np.linalg.svd(pts - c, full_matrices=False)
    sub = X[near]
    if len(sub) > 5000:
        sub = sub[np.random.default_rng(int(params.seed)).choice(len(sub), 5000, replace=False)]
    starts = []
    for e in axes:
        along = (pts - c) @ e
        half = params.mirror_shift_range * (along.max() - along.min())
        best = None
        for delta in np.linspace(-half, half, int(params.mirror_shift_steps)):
            origin = c + delta * e
            Y = sub - 2.0 * np.outer((sub - origin) @ e, e)
            _, dd, _ = surface.closest(Y, upper=band0)
            cost = float(np.sqrt((np.minimum(np.where(np.isfinite(dd), dd, band0), band1) ** 2).mean()))
            if best is None or cost < best[0]:
                best = (cost, origin)
        H = np.eye(3) - 2.0 * np.outer(e, e)
        # x' = H·(s·R·p + t) + 2·e·(e·origin), and p = MIRROR·p' for the mirrored copy p'
        starts.append(FIT.Similarity(pose.scale, H @ pose.R @ FIT.MIRROR,
                                     H @ pose.t + 2.0 * e * float(e @ best[1])))
    return starts


def _run(moving: np.ndarray, surface: Surface, start: FIT.Similarity, params,
         with_scale: bool) -> tuple[dict, dict, str]:
    """(the given copy's fit, the mirrored copy's best fit, the verdict)."""
    given = FIT.fit(moving, surface, start, params, with_scale)
    pose = given["similarity"] if given["registered"] else start
    fits = [FIT.fit(moving @ FIT.MIRROR, surface, s, params, with_scale)
            for s in _mirrored_starts(moving, surface, pose, params)]
    held = [f for f in fits if f["registered"]]
    if held:
        mirrored = min(held, key=lambda f: f["cost"])
    else:       # none held: one that did not settle says nothing (the verdict is then `undetermined`)
        mirrored = {"registered": False, "cost": None,
                    "reason": "not_converged" if any(f["reason"] != "too_few_points" for f in fits)
                    else "too_few_points"}
    return given, mirrored, FIT.verdict(given, mirrored, params.mirror_ratio)


def _round_matrix(S: FIT.Similarity) -> list[list[float]]:
    return [[round(float(x), 6) for x in row] for row in S.matrix()]


def _document(kind: str, method: str, face_doc: dict, moving: dict, fixed: dict, region, start_kind: str, pairs,
              given: dict, mirrored: dict, how: str, params, notices: list[tuple[str, str]],
              scale_estimated: bool) -> dict:
    S = given["similarity"] if given["registered"] else None
    pairs_rms = None
    if S is not None and pairs is not None:
        pairs_rms = round(float(np.sqrt(((S.apply(pairs[0]) - pairs[1]) ** 2).sum(axis=1).mean())), 6)
    r6 = lambda x: None if x is None else round(float(x), 6)  # noqa: E731
    doc = {
        "format": "face_registration.v1",
        "module": {"name": "dental-face", "version": __version__},
        "research_use_only": True,
        "intended_use": INTENDED_USE,
        "kind": kind,
        "method": method,
        "case_id": face_doc["case_id"],
        "synthetic": face_doc["synthetic"],
        "moving": moving,
        "fixed": fixed,
        "region": region,
        "start": {"kind": start_kind, "pairs": None if pairs is None else int(len(pairs[0])),
                  "pairs_sha256": None if pairs is None else pairs[2], "pairs_rms_after_fit": pairs_rms},
        "registered": bool(given["registered"]),
        "reason": given["reason"],
        "formula": "p_fixed = scale_moving_to_fixed * R * p_moving + t, with [R|t] the 4x4 transform_moving_to_fixed",
        "transform_moving_to_fixed": _round_matrix(S) if S is not None else None,
        "scale_moving_to_fixed": round(S.scale, 8) if S is not None else None,
        "scale_estimated": bool(scale_estimated),
        "fit": {"points_used": given["points_used"], "near_points": given["near_points"],
                "used_fraction": r6(given["used_fraction"]), "residual_median": r6(given["residual_median"]),
                "residual_p95": r6(given["residual_p95"]), "residual_rms": r6(given["residual_rms"]),
                "extent_rms": r6(given["extent_rms"]), "stability": r6(given["stability"]),
                "band_start": r6(given["band_start"]),
                "band_final": r6(given["band_final"]), "iterations": int(given["iterations"]),
                "converged": bool(given["converged"]), "units": "fixed_surface"},
        "mirror": {"verdict": how, "cost_given": r6(given["cost"]), "cost_mirrored": r6(mirrored["cost"]),
                   "mirrored_registered": bool(mirrored["registered"]), "ratio": float(params.mirror_ratio)},
        "notices": {"uk": [n[0] for n in notices], "en": [n[1] for n in notices]},
        "params_sha256": params.sha256,
    }
    return scan.check("face_registration.v1.schema.json", doc)


def register_teeth(face_folder, scan_raw: bytes, *, pairs_raw: bytes | None = None, already_aligned: bool = False,
                   params=None) -> dict:
    """The `face_registration.v1` document (`face_to_scan`) of a retractor scan's folder and the bytes of the upper
    jaw's intraoral scan (a mesh in millimetres, as its own module writes it)."""
    params = params or P.load()
    if (pairs_raw is None) == (not already_aligned):
        raise RegistrationRefused("start", "picked pairs, or the files as the scanner's software aligned them")
    try:
        face_doc, ply = scan.load(face_folder)
    except scan.ImportRefused as e:
        raise RegistrationRefused(e.code, e.detail) from None
    if face_doc["state"] != "retractor":
        raise RegistrationRefused("state_without_teeth", face_doc["state"])
    Vf, Ff = meshio.read_own(ply)
    try:
        Vs, Fs, _ = meshio.read(scan_raw, int(params.max_vertices), int(params.max_triangles))
    except meshio.MeshError as e:
        raise RegistrationRefused("scan_" + e.code, e.detail) from None
    face_sha, scan_sha = face_doc["surface"]["sha256"], _sha(scan_raw)
    surface = Surface(Vs, Fs, int(params.closest_k))
    pairs = None
    try:
        if pairs_raw is not None:
            pm, pf = read_pairs(pairs_raw, face_sha, scan_sha)
            pairs = (pm, pf, _sha(pairs_raw))
            start = FIT.start_from_pairs(pm, pf, params)
        else:
            start = FIT.IDENTITY
    except FIT.FitError as e:
        raise RegistrationRefused(e.code, e.detail) from None
    given, mirrored, how = _run(_used(Vf, Ff), surface, start, params, with_scale=True)
    return _document(
        "face_to_scan", "retracted_face_scan_teeth", face_doc,
        {"study_id": face_doc["study_id"], "state": face_doc["state"], "surface_sha256": face_sha},
        {"kind": "intraoral_scan", "jaw": "upper", "mesh_sha256": scan_sha, "units": "mm"}, None,
        "picked_pairs" if pairs is not None else "already_aligned", pairs, given, mirrored, how, params,
        [scan.NOTICES["research"], NOTICES["teeth"], NOTICES["scale"], NOTICES["stability"], NOTICES["mirror"]],
        scale_estimated=True)


def register_states(moving_folder, fixed_folder, region_raw: bytes, *, pairs_raw: bytes | None = None,
                    already_aligned: bool = False, params=None) -> dict:
    """The `face_registration.v1` document (`face_to_face`) of two face scans' folders, fitted within the region
    marked on the fixed one."""
    params = params or P.load()
    if (pairs_raw is None) == (not already_aligned):
        raise RegistrationRefused("start", "picked pairs, or the files as the scanner's software aligned them")
    try:
        m_doc, m_ply = scan.load(moving_folder)
        f_doc, f_ply = scan.load(fixed_folder)
    except scan.ImportRefused as e:
        raise RegistrationRefused(e.code, e.detail) from None
    if m_doc["case_id"] != f_doc["case_id"]:
        raise RegistrationRefused("scans_of_two_cases")
    if m_doc["surface"]["sha256"] == f_doc["surface"]["sha256"] or m_doc["study_id"] == f_doc["study_id"]:
        raise RegistrationRefused("one_scan_twice")
    m_sha, f_sha = m_doc["surface"]["sha256"], f_doc["surface"]["sha256"]
    name, centres, radii = read_region(region_raw, f_sha)
    Vm, Fm = meshio.read_own(m_ply)
    Vf, Ff = meshio.read_own(f_ply)
    inside = (np.linalg.norm(Vf[:, None, :] - centres[None, :, :], axis=2) <= radii[None, :]).any(axis=1)
    F_region = Ff[inside[Ff].all(axis=1)]            # nothing of the surface outside the region enters the fit
    if len(F_region) < params.min_points:
        raise RegistrationRefused("region_empty", f"triangles={len(F_region)}")
    try:
        surface = Surface(Vf, F_region, int(params.closest_k))
    except ValueError:
        raise RegistrationRefused("region_empty") from None
    pairs = None
    try:
        if pairs_raw is not None:
            pm, pf = read_pairs(pairs_raw, m_sha, f_sha)
            pairs = (pm, pf, _sha(pairs_raw))
            start = FIT.start_from_pairs(pm, pf, params, with_scale=False)
        else:
            start = FIT.IDENTITY
    except FIT.FitError as e:
        raise RegistrationRefused(e.code, e.detail) from None
    # a smooth forehead says little about scale: the fit is rigid, both files taken in one unit (their scales are
    # each scan's own matter)
    given, mirrored, how = _run(_used(Vm, Fm), surface, start, params, with_scale=False)
    region = REGIONS[name]
    whole = float(areas(Vf, Ff).sum())
    share = round(min(1.0, float(areas(Vf, F_region).sum()) / whole), 9)   # `whole` > 0: the region has area
    if share <= 0.0:
        raise RegistrationRefused("region_empty", "area")
    return _document(
        "face_to_face", "stable_region", m_doc,
        {"study_id": m_doc["study_id"], "state": m_doc["state"], "surface_sha256": m_sha},
        {"kind": "face_scan", "study_id": f_doc["study_id"], "state": f_doc["state"], "surface_sha256": f_sha},
        {"name": name, "source": region["source"], "spheres": int(len(radii)), "sha256": _sha(region_raw),
         "triangles": int(len(F_region)), "surface_triangles": int(len(Ff)),
         "area_share": share},
        "picked_pairs" if pairs is not None else "already_aligned", pairs, given, mirrored, how, params,
        [scan.NOTICES["research"], (region["uk"], region["en"]), NOTICES["region_share"], NOTICES["rigid"],
         NOTICES["stability"], NOTICES["mirror"]], scale_estimated=False)
