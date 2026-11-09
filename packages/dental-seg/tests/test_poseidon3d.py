import json
import os
import pickle
import re

import numpy as np
import pytest

from alignerseg import safe_pickle
from alignerseg.poseidon3d import (decode, face_tokens, import_poseidon3d, label_groups,
                                   name_to_fdi_or_none, parse_split)
from alignerseg.synth import POSEIDON_ENCODINGS, write_poseidon3d_zip


class _Evil:
    def __reduce__(self):
        return (os.system, ("echo pwned",))


def test_safe_pickle_blocks_code_but_reads_data():
    with pytest.raises(pickle.UnpicklingError, match="blocked global"):
        safe_pickle.loads(pickle.dumps(_Evil()))
    arr = np.arange(10, dtype=np.int16)
    for proto in (2, 4, 5):
        assert np.array_equal(safe_pickle.loads(pickle.dumps(arr, protocol=proto)), arr)
    data = {"L1": [1, 2, 3], "R2": np.array([4, 5]), "meta": ("a", 1.5, None)}
    out = safe_pickle.loads(pickle.dumps(data))
    assert out["L1"] == [1, 2, 3] and out["R2"].tolist() == [4, 5]


def test_face_tokens_layouts():
    n = 6
    assert face_tokens(["G", "L1", "L1", "R2", "G", b"R8"], n).tolist() == ["G", "L1", "L1", "R2", "G", "R8"]
    assert face_tokens(np.array([0, 1, 1, 9, 0, 16], dtype=np.int16), n).tolist() == [0, 1, 1, 9, 0, 16]
    d = face_tokens({"L1": [1, 2], "R2": np.array([3]), "R3": []}, n)
    assert d.tolist() == [None, "L1", "L1", "R2", None, None]
    one_hot = np.eye(17)[[0, 1, 1, 9, 0, 16]]
    assert face_tokens(one_hot, n).tolist() == [0, 1, 1, 9, 0, 16]
    assert face_tokens({"labels": [0] * n}, n).tolist() == [0] * n


def test_region_names_to_fdi():
    assert name_to_fdi_or_none("R1", "upper") == 11 and name_to_fdi_or_none("L8", "upper") == 28
    assert name_to_fdi_or_none("L3", "lower") == 33 and name_to_fdi_or_none("r6", "lower") == 46
    assert name_to_fdi_or_none("R1", "upper", swap=True) == 21
    assert name_to_fdi_or_none("UR1", "upper") == 11 and name_to_fdi_or_none("tooth_36", "lower") == 36
    assert name_to_fdi_or_none("G", "lower") == 0 and name_to_fdi_or_none("xyz", "lower") == -1
    # arch-ordered integers: 1..8 = R8..R1, 9..16 = L1..L8, gingiva 0
    spec = ("order", "R8-R1,L1-L8", 1, 0)
    assert [decode(spec, t, "lower") for t in (0, 1, 8, 9, 16, 99)] == [0, 48, 41, 31, 38, -1]


def test_region_index_with_slot_table():
    # real Poseidon3D: regions 0..K-1 per scan, gingiva 17, 17-slot table (region index or -1)
    mapping = (-1, -1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, -1)
    spec = ("slots", "R8-R1,L1-L8", "first")  # slots: [X] + R8..R1 + L1..L8
    assert decode(spec, 0, "upper", mapping) == 17      # slot 2 = R7
    assert decode(spec, 6, "upper", mapping) == 11      # slot 8 = R1
    assert decode(spec, 7, "upper", mapping) == 21      # slot 9 = L1
    assert decode(spec, 13, "upper", mapping) == 27     # slot 15 = L7
    assert decode(spec, 17, "upper", mapping) == 0      # not in the table: gingiva
    assert decode(spec, 0, "upper", None) == -1         # no table, no decoding


def test_parse_split_formats():
    cases = ["000113", "000114", "000122", "000125"]
    assert parse_split("train:\n000113\n000114\n000122\n\ntest:\n000125\n", cases) == {
        "000113": "train", "000114": "train", "000122": "train", "000125": "test"}
    assert parse_split("000113,train\n000114 train\n122 training\n125\ttest\n", cases)["000125"] == "test"
    assert parse_split("TRAIN: 000113 000114 000122\nTEST: 000125", cases)["000114"] == "train"
    assert parse_split("000113\n000114\n", cases) is None


def test_label_groups_near_identical():
    areas = np.ones(1000)
    base = np.zeros(1000, dtype=np.int16)
    base[:300], base[300:600] = 11, 21
    boundary = base.copy()
    boundary[295:300] = 0                     # a few boundary faces differ: same labels
    swapped = base.copy()
    swapped[:300], swapped[300:600] = 21, 11  # tooth identity differs: different labels
    assert label_groups([base, boundary, swapped, base.copy()], areas) == [0, 0, 1, 0]


def test_import_recognises_every_encoding(tmp_path):
    labels = {}
    for enc in [e for e in POSEIDON_ENCODINGS if e != "poseidon-jawflip"]:
        z = tmp_path / f"{enc}.zip"
        write_poseidon3d_zip(z, n_cases=4, seed=11, encoding=enc, spacing=0.9)
        s = import_poseidon3d(z, tmp_path / f"out_{enc}", tmp_path / f"rep_{enc}", workers=1,
                              calib_scans=8, render=False)
        assert s["accepted"] == s["labeled"] and s["excluded"] == 0, (enc, s)
        assert ("SWAPPED" in s["decoding"]) == (enc == "names-mirrored"), (enc, s["decoding"])
        if enc.startswith("poseidon"):  # the slot table decides, and the right slot layout wins
            want = "[X] + R8-R1,L1-L8" if enc == "poseidon" else "R8-R1,L1-L8 + [X]"
            assert "slot table" in s["decoding"] and want in s["decoding"], s["decoding"]
        labels[enc] = {p.name: json.loads(p.read_text())["labels"]
                       for p in (tmp_path / f"out_{enc}").rglob("*.json")}
        split = json.loads((tmp_path / f"rep_{enc}" / "split.json").read_text())
        assert sum(len(v) for v in split.values()) == s["accepted"]
        # no date in the report (dental-seg D-06: reports carry no dates)
        assert not re.search(r"(19|20)\d{2}-\d{2}-\d{2}", (tmp_path / f"rep_{enc}" / "format_report.txt").read_text())
    ref = labels["names"]
    for enc, lab in labels.items():
        assert lab.keys() == ref.keys()
        assert all(lab[k] == ref[k] for k in ref), enc


def test_import_slot_order_mirrored_between_jaws(tmp_path):
    # left/right read from each jaw's own occlusal view: each jaw is calibrated on its own
    labels, summary = {}, {}
    for enc in ("names", "poseidon-jawflip"):
        z = tmp_path / f"{enc}.zip"
        write_poseidon3d_zip(z, n_cases=10, seed=5, encoding=enc, spacing=0.9)
        s = import_poseidon3d(z, tmp_path / f"out_{enc}", tmp_path / f"rep_{enc}", workers=2,
                              calib_scans=24, render=False)
        assert s["accepted"] == s["labeled"] and s["excluded"] == 0, (enc, s)
        assert not s["warnings"], s
        labels[enc] = {p.name: json.loads(p.read_text())["labels"]
                       for p in (tmp_path / f"out_{enc}").rglob("*.json")}
        summary[enc] = s
    dec = summary["poseidon-jawflip"]["decoding"]
    assert "upper: primary: region index + slot table, slots = [X] + R8-R1,L1-L8" in dec, dec
    assert "lower: primary: region index + slot table, slots = [X] + L8-L1,R1-R8" in dec, dec
    assert labels["names"] == labels["poseidon-jawflip"]
