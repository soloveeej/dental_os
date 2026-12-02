"""The two registrations on the synthetic head, against what was planted."""
import hashlib
import json

import numpy as np
import pytest

from conftest import make, make_exact, states, teeth, worst
from dentalface import fit as FIT
from dentalface import meshio, register, scan, synthetic


def rebound(path, **hashes):
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc.update(hashes)
    return json.dumps(doc).encode("utf-8")


# ----------------------------------------------------------------------------------------------- with the teeth
def test_the_exact_head_is_registered_exactly(exact, exact_teeth):
    """The teeth of this head lie exactly on the scan (conftest.make_exact): the planted transform has no residual,
    and the fit finds it."""
    made, doc = exact[1], exact_teeth
    assert made["teeth_sampling"] == "vertices_moved_within_the_scan_surface"
    assert not list(scan.validator("face_registration.v1.schema.json").iter_errors(doc))
    assert doc["registered"] is True and doc["kind"] == "face_to_scan" and doc["fixed"]["jaw"] == "upper"
    assert doc["scale_moving_to_fixed"] == pytest.approx(1.0, abs=1e-6) and doc["scale_estimated"] is True
    kp = made["known_points"]
    assert worst(doc, kp["teeth"]["retractor_file"], kp["teeth"]["scan"]) < 1e-3
    assert worst(doc, kp["upper_face"]["retractor_file"], kp["upper_face"]["scan"]) < 1e-3
    truth = np.array(made["face_to_scan"]["matrix"])
    assert np.abs(np.array(doc["transform_moving_to_fixed"]) - truth).max() < 1e-4
    assert doc["fit"]["residual_p95"] < 1e-4 and doc["fit"]["converged"] and doc["fit"]["stability"] > 0.1
    assert doc["mirror"]["verdict"] == "given_fits_better"
    assert doc["moving"]["surface_sha256"] == made["states"]["retractor"]["surface_sha256"]
    assert doc["fixed"]["mesh_sha256"] == made["scan_sha256"]
    assert doc["start"]["kind"] == "picked_pairs" and doc["start"]["pairs"] == 4


def test_the_head_sampled_as_another_scanner_would_is_registered_within_the_sampling(clean, clean_teeth):
    """The package's own head (review R4-12): the face scan holds a second tessellation of the crowns, so its
    vertices lie off the scan's facets by the facets' chords - the fit has a residual of that size, a scale a
    little under 1, and still lands the planted points within a tenth of a millimetre."""
    made, doc = clean[1], clean_teeth
    assert made["teeth_sampling"] == "second_tessellation_of_the_crowns"
    assert doc["registered"] is True and doc["fit"]["converged"]
    assert 0.01 < doc["fit"]["residual_median"] < 0.06 and doc["fit"]["residual_p95"] < 0.12
    assert abs(doc["scale_moving_to_fixed"] - 1.0) < 0.003
    kp = made["known_points"]
    assert worst(doc, kp["teeth"]["retractor_file"], kp["teeth"]["scan"]) < 0.1
    assert worst(doc, kp["upper_face"]["retractor_file"], kp["upper_face"]["scan"]) < 0.5
    assert doc["mirror"]["verdict"] == "given_fits_better" and doc["fit"]["stability"] > 0.1
    assert doc["mirror"]["cost_given"] > 0.01           # no cost of zero that any other cost would lose to


def test_a_noisy_head_is_registered_within_its_noise(noisy):
    root, made = noisy
    doc = teeth(root)
    kp = made["known_points"]
    assert worst(doc, kp["teeth"]["retractor_file"], kp["teeth"]["scan"]) < 0.1
    assert worst(doc, kp["upper_face"]["retractor_file"], kp["upper_face"]["scan"]) < 0.5
    assert abs(doc["scale_moving_to_fixed"] - 1.0) < 0.005
    assert 0.02 < doc["fit"]["residual_median"] < 0.2
    assert doc["mirror"]["verdict"] == "given_fits_better"


@pytest.mark.parametrize("scale,factor", [(1.05, 1 / 1.05), (0.1, 10.0), (25.4 ** -1, 25.4)])
def test_a_head_exported_at_another_scale_gives_that_factor(tmp_path, scale, factor):
    root, made = make_exact(tmp_path / "exact", scale=scale)
    doc = teeth(root)
    assert doc["registered"] and doc["scale_moving_to_fixed"] == pytest.approx(factor, rel=1e-5)
    kp = made["known_points"]
    assert worst(doc, kp["teeth"]["retractor_file"], kp["teeth"]["scan"]) < 1e-3
    # and of the head another scanner sampled: the same factor within the sampling's own effect on the scale
    root, made = make(tmp_path / "sampled", scale=scale)
    doc = teeth(root)
    assert doc["registered"] and doc["scale_moving_to_fixed"] == pytest.approx(factor, rel=3e-3)
    assert worst(doc, made["known_points"]["teeth"]["retractor_file"], made["known_points"]["teeth"]["scan"]) < 0.1


def test_a_mirrored_head_is_found_by_its_mirrored_copy(tmp_path):
    root, _ = make(tmp_path, mirrored=True, noise=0.05)
    doc = teeth(root)
    assert doc["mirror"]["verdict"] == "mirrored_copy_fits_better" and doc["mirror"]["mirrored_registered"] is True
    assert doc["mirror"]["cost_mirrored"] < 0.8 * doc["mirror"]["cost_given"]


@pytest.mark.parametrize("noise", [0.0, 0.01, 0.05, 0.3])
def test_a_symmetric_arch_cannot_tell_the_side(tmp_path, noise):
    """At every noise, none included (review R4-12: with the scan's own vertices in the face scan the given copy
    fitted to zero, and a symmetric arch read «given fits better»)."""
    root, _ = make(tmp_path, symmetric_arch=True, noise=noise)
    doc = teeth(root)
    assert doc["registered"] and doc["mirror"]["verdict"] == "undetermined"
    assert doc["mirror"]["cost_given"] > 0.01 and doc["mirror"]["cost_mirrored"] > 0.01


@pytest.mark.parametrize("noise,verdict", [(0.0, "given_fits_better"), (0.05, "given_fits_better"),
                                           (0.1, "given_fits_better"), (0.3, "undetermined")])
def test_the_arch_as_given_tells_the_side_until_the_noise_hides_it(tmp_path, noise, verdict):
    """The package's own arch (a tooth missing, a canine turned): its mirrored copy fits worse at the noise of a
    good scan; at 0.3 mm the two costs are too close to say - `undetermined`, and the platform asks the clinician."""
    root, _ = make(tmp_path, noise=noise)
    assert teeth(root)["mirror"]["verdict"] == verdict


def test_files_the_scanners_software_aligned_need_no_pairs(exact, tmp_path):
    root, made = exact
    V, F = meshio.read_own((root / "retractor" / scan.SURFACE_FILE).read_bytes())
    T = np.array(made["face_to_scan"]["matrix"])
    aligned = made["face_to_scan"]["scale"] * V @ T[:3, :3].T + T[:3, 3]
    doc, ply = scan.import_scan(synthetic._obj(aligned, F), state="retractor", source="other", case_id="SYNTHFC1",
                                study_id="face-aligned", synthetic=True)
    scan.write(tmp_path / "aligned", doc, ply)
    reg = register.register_teeth(tmp_path / "aligned", (root / "teeth_upper.ply").read_bytes(), already_aligned=True)
    assert reg["registered"] and reg["start"] == {"kind": "already_aligned", "pairs": None, "pairs_sha256": None,
                                                  "pairs_rms_after_fit": None}
    assert np.abs(np.array(reg["transform_moving_to_fixed"]) - np.eye(4)).max() < 1e-4
    assert reg["scale_moving_to_fixed"] == pytest.approx(1.0, abs=1e-6)


def test_what_is_no_registration_with_the_teeth(clean, tmp_path):
    root, made = clean
    scan_raw, pairs = (root / "teeth_upper.ply").read_bytes(), (root / "pairs_teeth.json").read_bytes()

    def refused(code, *a, **kw):
        with pytest.raises(register.RegistrationRefused) as e:
            register.register_teeth(*a, **kw)
        assert e.value.code == code

    refused("state_without_teeth", root / "rest", scan_raw, pairs_raw=pairs)
    refused("start", root / "retractor", scan_raw)
    refused("start", root / "retractor", scan_raw, pairs_raw=pairs, already_aligned=True)
    refused("pairs_of_other_files", root / "retractor", scan_raw, pairs_raw=(root / "pairs_rest.json").read_bytes())
    refused("pairs_of_other_files", root / "retractor", scan_raw + b"", pairs_raw=rebound(
        root / "pairs_teeth.json", fixed_sha256="0" * 64))
    refused("pairs_file", root / "retractor", scan_raw, pairs_raw=b"{}")
    refused("pairs_file", root / "retractor", scan_raw, pairs_raw=b"not json")
    refused("scan_type_unknown", root / "retractor", b"no mesh", pairs_raw=pairs)
    refused("not_an_import_folder", tmp_path, scan_raw, pairs_raw=pairs)
    doc = json.loads(pairs)
    doc["pairs"] = doc["pairs"][:2]
    refused("too_few_pairs", root / "retractor", scan_raw, pairs_raw=json.dumps(doc).encode())
    doc = json.loads(pairs)
    a, b = np.array(doc["pairs"][0]["moving"]), np.array(doc["pairs"][1]["moving"])
    c, d = np.array(doc["pairs"][0]["fixed"]), np.array(doc["pairs"][1]["fixed"])
    doc["pairs"] = [{"moving": (a + k * (b - a)).tolist(), "fixed": (c + k * (d - c)).tolist()} for k in (0, 0.5, 1, 2)]
    refused("pairs_collinear", root / "retractor", scan_raw, pairs_raw=json.dumps(doc).encode())


def test_pairs_that_put_the_scan_nowhere_near_give_no_transform(clean):
    root, _ = clean
    doc = json.loads((root / "pairs_teeth.json").read_text())
    for p in doc["pairs"]:
        p["fixed"] = [p["fixed"][0] + 300.0, p["fixed"][1], p["fixed"][2]]
    reg = register.register_teeth(root / "retractor", (root / "teeth_upper.ply").read_bytes(),
                                  pairs_raw=json.dumps(doc).encode())
    assert reg["registered"] is False and reg["reason"] == "too_few_points"
    assert reg["transform_moving_to_fixed"] is None and reg["scale_moving_to_fixed"] is None
    assert not list(scan.validator("face_registration.v1.schema.json").iter_errors(reg))


def test_the_teeth_of_another_arch_fit_worse_but_not_by_much(clean, clean_teeth):
    """Another arch of the same form, its crowns a few per cent other (another seed): it registers, and its
    residual is only two to four times the right arch's. A surface fit alone does not tell a similar arch from the
    right one - which is why the platform never concludes from a fit whose teeth these are (review R4-01, R4-12:
    with the scan's own vertices in the face scan the right arch fitted to zero and any other looked far worse)."""
    root, made = clean
    other_V, other_F, _, _ = synthetic.arch(seed=77)
    assert not np.allclose(other_V, meshio.read((root / "teeth_upper.ply").read_bytes())[0][:len(other_V)])
    other = meshio.write_own(other_V, other_F)
    pairs = rebound(root / "pairs_teeth.json", fixed_sha256=hashlib.sha256(other).hexdigest())
    reg = register.register_teeth(root / "retractor", other, pairs_raw=pairs)
    right = clean_teeth
    assert reg["registered"] and reg["fit"]["used_fraction"] > 0.95
    assert 1.5 * right["fit"]["residual_median"] < reg["fit"]["residual_median"] < 5 * right["fit"]["residual_median"]
    assert 2.0 * right["fit"]["residual_p95"] < reg["fit"]["residual_p95"] < 8 * right["fit"]["residual_p95"]
    assert abs(reg["scale_moving_to_fixed"] - 1.0) < 0.01          # nor does its scale give it away


def test_the_same_inputs_give_the_same_document(clean, clean_teeth):
    assert json.dumps(teeth(clean[0]), sort_keys=True) == json.dumps(clean_teeth, sort_keys=True)
    text = json.dumps(clean_teeth)
    assert str(clean[0]) not in text and synthetic.PLANTED_TEXT not in text


# ------------------------------------------------------------------------------------------------ between states
def test_a_state_is_registered_within_the_named_region(clean):
    root, made = clean
    for state in ("rest", "smile"):
        doc = states(root, state)
        assert not list(scan.validator("face_registration.v1.schema.json").iter_errors(doc))
        assert doc["registered"] and doc["kind"] == "face_to_face" and doc["method"] == "stable_region"
        assert doc["region"]["name"] == "forehead_glabella" and "10.1016/j.jdent.2022.104123" in doc["region"]["source"]
        assert doc["scale_moving_to_fixed"] == 1.0 and doc["scale_estimated"] is False
        kp = made["known_points"]["upper_face"]
        assert worst(doc, kp[f"{state}_file"], kp["retractor_file"]) < 0.05
        assert doc["fit"]["stability"] is not None and doc["fit"]["stability"] < 0.1     # a smooth region: said so
        assert doc["fixed"]["surface_sha256"] == made["states"]["retractor"]["surface_sha256"]


def test_a_registration_says_how_large_the_marked_region_is(clean):
    """The review's R4-03: the package takes any spheres as the region they are named, so it says how much of the
    surface they cover - the triangles beside the whole surface's and the share of its area. Spheres ten times too
    large (a slip of the unit) cover the whole face, registered all the same: the share says so."""
    root, _ = clean
    doc = states(root, "smile")
    whole = scan.load(root / "retractor")[0]["surface"]["triangles"]
    r = doc["region"]
    assert r["surface_triangles"] == whole and 0 < r["triangles"] < whole
    assert 0.03 < r["area_share"] < 0.15 and abs(r["area_share"] - r["triangles"] / whole) < 0.05
    assert register.NOTICES["region_share"][0] in doc["notices"]["uk"]
    region = json.loads((root / "region.json").read_text())
    # the share is of the surface's area, counted here again from the file itself: the triangles all of whose
    # vertices lie within a sphere, their area beside the whole surface's - not the share of the triangles' number
    # (a scan's triangles are not of one size: here the two differ in the third decimal)
    V, F = meshio.read_own(scan.load(root / "retractor")[1])
    inside = np.zeros(len(V), dtype=bool)
    for sphere in region["spheres"]:
        inside |= np.linalg.norm(V - np.array(sphere["centre"]), axis=1) <= sphere["radius"]
    within = inside[F].all(axis=1)
    area = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1)
    assert int(within.sum()) == r["triangles"]
    assert abs(r["area_share"] - area[within].sum() / area.sum()) < 1e-8
    assert abs(r["area_share"] - r["triangles"] / whole) > 1e-4
    for s in region["spheres"]:
        s["radius"] *= 10.0
    big = register.register_states(root / "smile", root / "retractor", json.dumps(region).encode(),
                                   pairs_raw=(root / "pairs_smile.json").read_bytes())
    assert big["registered"] and big["region"]["triangles"] == whole and big["region"]["area_share"] == 1.0
    assert not list(scan.validator("face_registration.v1.schema.json").iter_errors(big))


def test_nothing_outside_the_region_enters_the_fit(clean, tmp_path):
    """Two fixed scans equal within the region and different everywhere else give the same registration."""
    root, _ = clean
    f_doc, f_ply = scan.load(root / "retractor")
    V, F = meshio.read_own(f_ply)
    region = json.loads((root / "region.json").read_text())
    centres = np.array([s["centre"] for s in region["spheres"]])
    radii = np.array([s["radius"] for s in region["spheres"]])
    inside = (np.linalg.norm(V[:, None] - centres[None], axis=2) <= radii[None]).any(axis=1)
    moved = V.copy()
    moved[~inside] += np.random.default_rng(4).normal(scale=3.0, size=((~inside).sum(), 3))
    entered = (np.linalg.norm(moved[:, None] - centres[None], axis=2) <= radii[None]).any(axis=1) & ~inside
    moved[entered] = V[entered]                               # what would move into the region stays where it was
    assert not np.allclose(moved[~inside], V[~inside]) and np.array_equal(moved[inside], V[inside])
    doc2, ply2 = scan.import_scan(synthetic._obj(moved, F), state="retractor", source="other", case_id="SYNTHFC1",
                                  study_id="face-retractor-2", synthetic=True)
    scan.write(tmp_path / "other", doc2, ply2)
    sha2 = doc2["surface"]["sha256"]
    a = states(root, "smile")
    b = register.register_states(root / "smile", tmp_path / "other",
                                 rebound(root / "region.json", surface_sha256=sha2),
                                 pairs_raw=rebound(root / "pairs_smile.json", fixed_sha256=sha2))
    assert b["registered"] and b["region"]["triangles"] == a["region"]["triangles"]
    assert np.abs(np.array(a["transform_moving_to_fixed"]) - np.array(b["transform_moving_to_fixed"])).max() < 1e-5
    assert b["fit"]["points_used"] == a["fit"]["points_used"]


def test_what_is_no_registration_between_states(clean, tmp_path):
    root, _ = clean
    region, pairs = (root / "region.json").read_bytes(), (root / "pairs_smile.json").read_bytes()

    def refused(code, *a, **kw):
        with pytest.raises(register.RegistrationRefused) as e:
            register.register_states(*a, **kw)
        assert e.value.code == code

    refused("region_not_named_from_a_source", root / "smile", root / "retractor",
            rebound(root / "region.json", name="whole_face"), pairs_raw=pairs)
    refused("region_of_another_surface", root / "smile", root / "retractor",
            rebound(root / "region.json", surface_sha256="1" * 64), pairs_raw=pairs)
    refused("region_file", root / "smile", root / "retractor", b"{}", pairs_raw=pairs)
    tiny = json.loads(region)
    tiny["spheres"] = [{"centre": s["centre"], "radius": 0.5} for s in tiny["spheres"]]
    refused("region_empty", root / "smile", root / "retractor", json.dumps(tiny).encode(), pairs_raw=pairs)
    refused("one_scan_twice", root / "retractor", root / "retractor", region, pairs_raw=pairs)
    refused("start", root / "smile", root / "retractor", region)
    refused("pairs_of_other_files", root / "smile", root / "retractor", region,
            pairs_raw=(root / "pairs_rest.json").read_bytes())
    doc, ply = scan.load(root / "smile")
    scan.write(tmp_path / "elsewhere", dict(doc, case_id="SYNTHFC2"), ply)
    refused("scans_of_two_cases", tmp_path / "elsewhere", root / "retractor", region, pairs_raw=pairs)


def test_a_mirror_start_reflects_the_pose_across_the_regions_own_plane():
    """The mirrored copy of a point set symmetric about a plane, placed by `_mirrored_start`, lands on the set."""
    from dentalface import params as P
    from dentalface.mesh import Surface
    from test_mesh import grid
    V, F = grid(40, 12)
    V = V * [1.0, 1.0, 1.0] + [0.0, 0.0, 0.0]
    V[:, 1] = 0.02 * (V[:, 0] - 20.0) ** 2 + 0.3 * np.sin(V[:, 2])       # symmetric about the plane x = 20
    surface = Surface(V, F)
    starts = register._mirrored_starts(V, surface, FIT.IDENTITY, P.load())
    assert len(starts) == 3 and all(np.linalg.det(s.R) == pytest.approx(1.0) for s in starts)
    landed = starts[0].apply(V @ FIT.MIRROR)                 # across the widest axis: the set's own plane
    _, d, _ = surface.closest(landed)
    assert np.percentile(d, 95) < 0.05
