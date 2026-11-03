import numpy as np
import pytest

from dentalct import labels as L


@pytest.mark.parametrize("name,v1,v2", [
    ("Lower Jawbone", 1, 1), ("Upper Jawbone", 2, 2),
    ("Left Inferior Alveolar Canal", 3, 3), ("Right Inferior Alveolar Canal", 4, 4),
    ("Left Maxillary Sinus", 5, 5), ("Right Maxillary Sinus", 6, 6), ("Pharynx", 7, 7),
    ("Bridge", 8, 8), ("Crown", 9, 9), ("Implant", 10, 10),
    ("Upper Right Central Incisor", 11, 11), ("Upper Left Third Molar (Wisdom Tooth)", 28, 28),
    ("Lower Left Second Premolar", 35, 35), ("Lower Right First Molar", 46, 46),
    ("Upper Right Central Incisor Pulp", 11, 111), ("Pulp 36", 36, 136),
    ("Left Incisive Canal", 1, 103), ("Right Incisive Canal", 1, 104), ("Lingual Canal", 1, 105),
    ("Upper Teeth", 90, 90), ("Lower Teeth", 91, 91), ("Mandibular canal", 92, 92),
    ("Maxilla & Upper Skull", 2, 2), ("tooth_36", 36, 36), ("NA", None, None), ("NA_19", None, None),
])
def test_parse_names(name, v1, v2):
    assert L.parse_label_name(name) == v1
    assert L.parse_label_name(name, v2=True) == v2


def test_unknown_name_raises():
    with pytest.raises(ValueError):
        L.parse_label_name("something odd")
    with pytest.raises(ValueError):
        L.parse_label_name("Upper Central Incisor")       # no side


def test_schema_roundtrip():
    s = L.SCHEMA_V1
    assert s.n_classes == 42 and L.SCHEMA_V2_TF3.n_classes == 77
    fdi = np.array([0, 1, 2, 11, 48, 10, 255], dtype=np.uint8)
    idx = s.to_index(fdi, ignore_value=255)
    assert idx[-1] == s.ignore_index and idx.max() == s.ignore_index
    back = s.to_fdi(idx)
    assert list(back[:-1]) == [0, 1, 2, 11, 48, 10] and back[-1] == 0
    labels = s.nnunet_labels(with_ignore=True)
    vals = sorted(labels.values())
    assert vals == list(range(len(vals)))          # nnU-Net needs consecutive values
    assert labels["ignore"] == max(vals)


def test_mapping_merges_pulp_but_not_duplicates():
    m = L.mapping_from_dataset_json({"background": 0, "Upper Right Central Incisor": 11,
                                     "Upper Right Central Incisor Pulp": 111, "Lingual Canal": 105,
                                     "Lower Jawbone": 1})
    assert m[111] == 11 and m[105] == 1
    with pytest.raises(ValueError):
        L.mapping_from_dataset_json({"Lower Jawbone": 1, "Mandible": 2})


def test_fdi_helpers():
    assert L.mirror_fdi(11) == 21 and L.mirror_fdi(36) == 46
    assert L.side_of(36) == "left" and L.side_of(46) == "right" and L.jaw_of(36) == "lower"
    assert L.arch_order("upper")[7:9] == [11, 21]
    assert "ікло" in L.fdi_name(13)
    table = L.slicer_color_table()
    assert "tooth_36" in table and table.startswith("#")


def test_v1_view_and_renumbering_keep_pulp_with_its_tooth():
    a = np.array([0, 1, 36, 136, 103, 104, 105, 101, 102, 3, 148], dtype=np.uint8)
    assert L.to_v1(a).tolist() == [0, 1, 36, 36, 1, 1, 1, 2, 1, 3, 48]
    assert L.has_v2_classes(a) and not L.has_v2_classes(L.to_v1(a))
    swapped = L.renumber_teeth(np.array([12, 112, 13, 113, 1], dtype=np.uint8), {12: 13, 13: 12})
    assert swapped.tolist() == [13, 113, 12, 112, 1]
    table = L.slicer_color_table()
    assert "136 pulp_36" in table and "103 incisive_canal_left" in table
