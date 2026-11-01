import numpy as np

from alignerseg.geometry import barycenters, clean_mesh, face_adjacency, vertex_to_face_labels
from alignerseg.preprocess import PrepConfig, prepare_mesh, transfer_labels


def test_prepare_mesh_decimates_and_transfers_labels(jaws):
    jaw, V, F, cls, Vs, T = jaws[0]
    prep = prepare_mesh(Vs, F, PrepConfig(target_faces=2000), vertex_classes=cls)
    assert abs(len(prep["faces"]) - 2000) <= 5
    lab = prep["labels"]
    assert (lab >= 0).all()
    # every tooth present in the full mesh survives decimation
    assert set(np.unique(lab)) == set(np.unique(cls))
    # 5-NN voting agrees with the single nearest original face except along boundaries
    Vc = prep["frame"].apply(Vs)
    ref = transfer_labels(barycenters(Vc, F), vertex_to_face_labels(F, cls),
                          barycenters(prep["vertices"].astype(float), prep["faces"]), k=1)
    assert (ref == lab).mean() > 0.95
    # and the area share of every class is preserved
    from alignerseg.geometry import face_areas

    a_full = np.bincount(vertex_to_face_labels(F, cls), weights=face_areas(Vc, F), minlength=17)
    a_dec = np.bincount(lab, weights=face_areas(prep["vertices"].astype(float), prep["faces"]),
                        minlength=17)
    assert np.abs(a_full / a_full.sum() - a_dec / a_dec.sum()).max() < 0.02


def test_clean_mesh_removes_debris_and_keeps_maps():
    rng = np.random.default_rng(0)
    from alignerseg.synth import generate_jaw

    V, F, cls, _ = generate_jaw("lower", rng, spacing=0.8)
    debris_v = np.array([[200.0, 0, 0], [201.0, 0, 0], [200.0, 1.0, 0]])
    V2 = np.concatenate([V, debris_v])
    F2 = np.concatenate([F, [[len(V), len(V) + 1, len(V) + 2], [0, 0, 1]]])
    Vc, Fc, vmap, fmap = clean_mesh(V2, F2)
    assert len(Fc) == len(F)
    assert np.allclose(Vc, V2[vmap])
    assert (fmap < len(F)).all()


def test_face_adjacency_on_grid():
    F = np.array([[0, 1, 2], [1, 3, 2]])
    pairs, ev = face_adjacency(F)
    assert pairs.tolist() == [[0, 1]]
    assert sorted(ev[0].tolist()) == [1, 2]


def test_mirror_augmentation_swaps_sides():
    from alignerseg.dataset import mirror_x
    from alignerseg.geometry import face_normals, vertex_to_face_labels
    from alignerseg.synth import generate_jaw

    V, F, cls_v, _ = generate_jaw("upper", np.random.default_rng(3), spacing=0.7)
    y = vertex_to_face_labels(F, cls_v)
    V2, F2, y2 = mirror_x(V, F, y)
    c2 = V2[F2].mean(1)
    assert c2[(y2 >= 1) & (y2 <= 8), 0].mean() > 0 and c2[y2 >= 9, 0].mean() < 0
    assert np.allclose(face_normals(V2, F2)[:, 2], face_normals(V, F)[:, 2])  # still outward
    assert np.array_equal(y == 0, y2 == 0)
    assert np.array_equal(mirror_x(*mirror_x(V, F, y))[2], y)


def test_unreviewed_and_deferred_labels_are_skipped(tmp_path):
    import csv

    from alignerseg.fdi import class_to_fdi
    from alignerseg.io import save_ply, write_labels_json
    from alignerseg.preprocess import preprocess_dataset
    from alignerseg.synth import generate_jaw

    rng = np.random.default_rng(5)
    raw = tmp_path / "raw"
    for name, meta, tags in [("AAAAAAAA_lower", {"status": "auto"}, None),
                             ("BBBBBBBB_lower", {"status": "labeled"}, []),
                             ("CCCCCCCC_lower", {"status": "reviewed"}, ["deferred"]),
                             ("DDDDDDDD_lower", None, None)]:
        V, F, cls, _ = generate_jaw("lower", rng, spacing=0.8)
        save_ply(raw / name / f"{name}.ply", V, F)
        write_labels_json(raw / name / f"{name}.json", class_to_fdi(cls, "lower"), "lower", name,
                          tags=tags, meta=meta)
    rows = preprocess_dataset(raw, tmp_path / "p", PrepConfig(target_faces=1500), workers=1)
    assert sorted(r["name"] for r in rows) == ["BBBBBBBB_lower", "DDDDDDDD_lower"]
    with open(tmp_path / "p" / "skipped.csv") as fh:
        reasons = {r["name"]: r["reason"] for r in csv.DictReader(fh)}
    assert "auto" in reasons["AAAAAAAA_lower"] and "deferred" in reasons["CCCCCCCC_lower"]
    rows = preprocess_dataset(raw, tmp_path / "p2", PrepConfig(target_faces=1500), workers=1,
                              include_unreviewed=True)
    assert len(rows) == 3
