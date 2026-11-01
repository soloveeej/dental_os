import numpy as np

from alignerseg.fdi import class_to_fdi
from alignerseg.io import load_mesh, read_labels_json, save_obj, write_labels_json
from alignerseg.labeltools import import_face_labels, labels_to_ply, name_to_fdi, ply_to_labels


def test_colour_round_trip(tmp_path, jaws):
    jaw, V, F, cls, Vs, T = jaws[1]
    fdi = class_to_fdi(cls, jaw)
    save_obj(tmp_path / "s.obj", Vs, F)
    write_labels_json(tmp_path / "s.json", fdi, jaw, "s")
    labels_to_ply(tmp_path / "s.obj", tmp_path / "s.json", tmp_path / "s.ply")
    ply_to_labels(tmp_path / "s.ply", jaw, tmp_path / "back.json", reference_mesh=tmp_path / "s.obj")
    assert (read_labels_json(tmp_path / "back.json")["labels"] == fdi).all()


def test_name_to_fdi_convention():
    assert name_to_fdi("R1", "upper") == 11 and name_to_fdi("L8", "upper") == 28
    assert name_to_fdi("L3", "lower") == 33 and name_to_fdi("R6", "lower") == 46
    assert name_to_fdi("gingiva", "lower") == 0


def test_import_face_labels(tmp_path, jaws):
    jaw, V, F, cls, Vs, T = jaws[0]
    from alignerseg.geometry import vertex_to_face_labels

    fcls = vertex_to_face_labels(F, cls)
    names = []
    for c in fcls:
        if c == 0:
            names.append("G")
        else:
            side = "R" if (c <= 8) == (jaw == "lower") else "L"
            names.append(f"{side}{c if c <= 8 else c - 8}")
    (tmp_path / "labels.txt").write_text("\n".join(names))
    save_obj(tmp_path / "m.obj", Vs, F)
    out = import_face_labels(tmp_path / "m.obj", tmp_path / "labels.txt", jaw, tmp_path / "out", "case_lower")
    lab = read_labels_json(out / "case_lower.json")
    assert len(lab["labels"]) == len(load_mesh(out / "case_lower.obj").vertices)
    agree = (lab["labels"] == class_to_fdi(cls, jaw)).mean()
    assert agree > 0.97
