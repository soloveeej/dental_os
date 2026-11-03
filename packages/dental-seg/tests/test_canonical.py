import numpy as np

from alignerseg.canonical import estimate_frame
from alignerseg.synth import add_base, generate_jaw, to_scanner_frame


def test_orientation_recovered_from_random_poses(jaws):
    for jaw, V, F, cls, Vs, T in jaws:
        fr = estimate_frame(Vs, F)
        Rerr = fr.R @ T[:3, :3]  # canonical(true) -> canonical(estimated)
        z_err = np.degrees(np.arccos(np.clip(Rerr[2, 2], -1, 1)))
        yaw = np.degrees(np.arctan2(Rerr[1, 0], Rerr[1, 1]))
        assert z_err < 12.0, (jaw, z_err)   # occlusal plane vs generator's z (crown heights differ)
        assert abs(yaw) < 5.0, (jaw, yaw)
        Vc = fr.apply(Vs)
        assert Vc[(cls >= 1) & (cls <= 8), 0].mean() > 0      # classes 1..8 on +x
        assert Vc[cls >= 9, 0].mean() < 0
        incisors = Vc[np.isin(cls, [1, 9]), 1].mean()
        molars = Vc[np.isin(cls, [6, 14]), 1].mean()
        assert incisors > molars                               # +y is anterior
        assert np.isclose(np.linalg.det(fr.R), 1.0)


def test_apply_invert_round_trip(jaws):
    _, _, F, _, Vs, _ = jaws[0]
    fr = estimate_frame(Vs, F)
    assert np.allclose(fr.invert(fr.apply(Vs)), Vs, atol=1e-8)


def test_orientation_of_printed_models_with_a_base():
    # closed models with a flat base (Poseidon3D): the normals cancel out, so the occlusal side
    # must come from the crowns' roughness, also for tall bases in any pose
    rng = np.random.default_rng(42)
    for k, height in enumerate((6.0, 14.0, 22.0, 30.0, 10.0, 26.0)):
        jaw = ("lower", "upper")[k % 2]
        V, F, cls, _ = generate_jaw(jaw, rng, spacing=0.6)
        V, F, cls = add_base(V, F, cls, height)
        Vs, T = to_scanner_frame(V, jaw, rng, "random")
        fr = estimate_frame(Vs, F)
        assert fr.quality["occlusal_method"] == "base" and not fr.quality.get("occlusal_uncertain")
        z_err = np.degrees(np.arccos(np.clip((fr.R @ T[:3, :3])[2, 2], -1, 1)))
        assert z_err < 12.0, (jaw, height, z_err)
        Vc = fr.apply(Vs)
        assert Vc[(cls >= 1) & (cls <= 8), 0].mean() > 0 and Vc[cls >= 9, 0].mean() < 0, (jaw, height)


def test_front_found_without_incisors():
    # no points near the symmetry axis (anterior segment missing): the front must come from the
    # arch shape (closed in front, open between the molars), not from an arbitrary sign
    from alignerseg.geometry import submesh

    rng = np.random.default_rng(7)
    for k in range(8):
        jaw = ("lower", "upper")[k % 2]
        V, F, cls, _ = generate_jaw(jaw, rng, spacing=0.55, missing_prob=0.0)
        keep = np.abs(V[F].mean(1)[:, 0]) > 10.0
        Vk, Fk, used = submesh(V, F, keep)
        ck = cls[used]
        Vs, T = to_scanner_frame(Vk, jaw, rng, "random")
        fr = estimate_frame(Vs, Fk)
        Vc = fr.apply(Vs)
        canines = Vc[np.isin(ck, [3, 11]), 1].mean()
        molars = Vc[np.isin(ck, [6, 14]), 1].mean()
        assert canines > molars, (k, jaw)
        assert Vc[(ck >= 1) & (ck <= 8), 0].mean() > 0 and Vc[ck >= 9, 0].mean() < 0, (k, jaw)
        assert fr.quality["front_checks_agree"]
