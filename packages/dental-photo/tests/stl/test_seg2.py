"""Reading dental-seg's output (photo audit P2-02; the platform's request ЗК-11): PLY meshes, the 2.0 document with
its codes (objects, regions, supernumerary teeth, unknown), what dental-seg withholds, the mesh the labels belong to,
and an object over the gingival margin. The repository test tests/test_seg_photo_contract.py runs dental-seg itself."""
import hashlib
import json
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stl_synthetic import build_jaw  # noqa: E402
from test_stl_teeth import scallop  # noqa: E402

from photoanalysis.pipeline.scan_facts import scan_input_from_files  # noqa: E402
from photoanalysis.stl import (OTHER, JawMesh, ScanNotUsable, anatomical_frame, clinical_crown,  # noqa: E402
                               incisor_widths, load_jaw, read_ply, write_stl)
from photoanalysis.stl.io import _stl_corners  # noqa: E402
from photoanalysis.stl.seg2 import DRAFTS, code_roles, weld_like_dental_seg  # noqa: E402


# --- writers like dental-seg's --------------------------------------------------------------------------------------
def write_ply(path, V, F, *, props=None, fmt="binary_little_endian", quads=False):
    """alignerseg.io.save_ply's layout (float x, y, z, then int properties; uchar count + int indices); ASCII and
    big-endian for the reader's other branches; ``quads`` writes the first two triangles as one quad."""
    props = props or {}
    header = ["ply", f"format {fmt} 1.0", "comment synthetic", f"element vertex {len(V)}",
              "property float x", "property float y", "property float z"]
    header += [f"property int {n}" for n in props]
    faces = [list(f) for f in np.asarray(F)]
    if quads and len(faces) >= 2 and faces[0][0] == faces[1][0] and faces[0][2] == faces[1][1]:
        faces = [[faces[0][0], faces[0][1], faces[0][2], faces[1][2]]] + faces[2:]
    header += [f"element face {len(faces)}", "property list uchar int vertex_indices", "end_header"]
    with open(path, "wb") as fh:
        fh.write(("\n".join(header) + "\n").encode("ascii"))
        if fmt == "ascii":
            for i, v in enumerate(np.asarray(V, dtype=np.float32)):
                fh.write((" ".join(f"{x!r}" for x in v.tolist()) + "".join(f" {int(p[i])}" for p in props.values())
                          + "\n").encode())
            for f in faces:
                fh.write((f"{len(f)} " + " ".join(str(int(i)) for i in f) + "\n").encode())
            return
        e = "<" if fmt == "binary_little_endian" else ">"
        for i, v in enumerate(np.asarray(V, dtype=np.float32)):
            fh.write(struct.pack(e + "3f", *v) + b"".join(struct.pack(e + "i", int(p[i])) for p in props.values()))
        for f in faces:
            fh.write(struct.pack(e + "B", len(f)) + struct.pack(e + f"{len(f)}i", *[int(i) for i in f]))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def doc(path, codes, mesh_path, *, jaw="upper", n_vertices=None, status="auto", flags=(), deferred=None, scale=1.0,
        draft=DRAFTS[0], scan_id="SYNTH01_upper"):
    """The fields of a dental-seg 2.0 document this reader relies on (the full document comes from dental-seg itself
    in the repository test)."""
    d = {"schema": "dental-seg/2.0", "schema_draft": draft, "scan_id": scan_id, "id_patient": scan_id.split("_")[0],
         "jaw": jaw, "labels": [int(c) for c in codes],
         "meta": {"status": status, "prosthesis_code": 99, "deferred_reason": deferred},
         "mesh": {"format": Path(mesh_path).suffix.lstrip("."), "scale_to_mm": scale,
                  "n_vertices": len(codes) if n_vertices is None else n_vertices},
         "quality": {"flags": [{"code": c, "target": "scan", "severity": s, "reason": "-"} for c, s in flags]},
         "provenance": {"input_sha256": sha(mesh_path)}}
    Path(path).write_text(json.dumps(d), encoding="utf-8")
    return Path(path)


def coded(jaw: JawMesh) -> np.ndarray:
    """dental-seg 2.0 codes on a synthetic upper jaw: an attachment (99) in the middle of the labial face of 11,
    soft tissue (102) and palate (101) on two gingiva boxes, an artifact (103) and unknown (255) on a few gingiva
    vertices, and 17 labelled a supernumerary tooth near 17 (217)."""
    codes = jaw.labels.copy()
    v = jaw.vertices
    i11 = jaw.tooth_indices(11)
    c = v[i11].mean(axis=0)
    face = i11[(v[i11, 1] > v[i11, 1].max() - 1e-6) & (np.abs(v[i11, 0] - c[0]) < 1.0) & (v[i11, 2] > 2.5)
               & (v[i11, 2] < 4.5)]
    codes[face] = 99
    ging = np.flatnonzero(jaw.labels == 0)
    codes[ging[:40]] = 102
    codes[ging[40:80]] = 101
    codes[ging[80:83]] = 103
    codes[ging[83:85]] = 255
    codes[jaw.tooth_indices(17)] = 217
    return codes


UP = build_jaw("upper")


def test_the_table_has_a_role_for_every_code_and_reads_them_as_dental_seg_v1_does():
    roles = code_roles()
    assert roles[0] == roles[100] == roles[101] == roles[102] == roles[104] == "gingiva"
    assert roles[99] == roles[103] == roles[255] == "other"
    assert {roles[c] for c in range(211, 249) if c % 10 and c % 10 < 9} == {"supernumerary"}
    assert {roles[c] for c in (11, 18, 21, 28, 31, 38, 41, 48, 51, 55, 85)} == {"tooth"}
    assert 150 not in roles and 19 not in roles


def test_a_document_with_objects_regions_and_a_supernumerary_tooth_is_read(tmp_path):
    codes = coded(UP)
    write_ply(tmp_path / "SYNTH01_upper.ply", UP.vertices, UP.faces)
    jaw = load_jaw(tmp_path / "SYNTH01_upper.ply", doc(tmp_path / "SYNTH01_upper.json", codes,
                                                         tmp_path / "SYNTH01_upper.ply"))
    assert jaw.source["format"] == "dental-seg/2.0" and jaw.source["mesh_mode"] == "input"
    assert jaw.source["supernumerary_near"] == [17] and jaw.source["label_status"] == "auto"
    assert jaw.source["other_codes"] == [99, 103, 217, 255]
    assert 17 not in jaw.present_teeth() and OTHER not in jaw.present_teeth() and jaw.has_tooth(11)
    assert (jaw.labels[codes == 99] == OTHER).all() and (jaw.labels[np.isin(codes, (101, 102))] == 0).all()
    assert (jaw.labels[codes == 217] == OTHER).all() and (jaw.labels[np.isin(codes, (103, 255))] == OTHER).all()
    assert jaw.instances[jaw.labels == OTHER].max() == 0
    assert np.abs(jaw.vertices - UP.vertices).max() < 1e-5          # float32 in the PLY
    # an attachment in the middle of the face changes neither width nor the frame
    frame0, frame1 = anatomical_frame(UP), anatomical_frame(jaw)
    w0, w1 = incisor_widths(UP, frame0), incisor_widths(jaw, frame1)
    for f in (11, 21):
        assert w1[f].projected_width == pytest.approx(w0[f].projected_width, abs=1e-4)


def test_the_teeth3ds_style_v1_export_with_objects_is_read(tmp_path):
    """dental-seg's <scan_id>.v1.json: 99 for objects, artifacts, supernumerary teeth and unknown (audit P2-02: such
    a file used to stop the analysis)."""
    codes = coded(UP)
    v1 = np.where(np.isin(codes, (101, 102)), 0, np.where(np.isin(codes, (99, 103, 217, 255)), 99, codes))
    write_ply(tmp_path / "u.ply", UP.vertices, UP.faces)
    (tmp_path / "u.v1.json").write_text(json.dumps({"jaw": "upper", "labels": [int(c) for c in v1]}))
    jaw = load_jaw(tmp_path / "u.ply", tmp_path / "u.v1.json")
    assert 17 not in jaw.present_teeth() and (jaw.labels == OTHER).sum() == (v1 == 99).sum()


def test_the_labels_must_be_of_this_mesh_and_of_known_codes(tmp_path):
    codes = coded(UP)
    write_ply(tmp_path / "a.ply", UP.vertices, UP.faces)
    write_ply(tmp_path / "b.ply", UP.vertices + 0.5, UP.faces)
    d = doc(tmp_path / "a.json", codes, tmp_path / "a.ply")
    with pytest.raises(ValueError, match="neither the file this document labels"):
        load_jaw(tmp_path / "b.ply", d)
    with pytest.raises(ValueError, match="labels and n_vertices"):
        load_jaw(tmp_path / "a.ply", doc(tmp_path / "c.json", codes[:-1], tmp_path / "a.ply"))
    with pytest.raises(ValueError, match="n_vertices"):
        load_jaw(tmp_path / "a.ply", doc(tmp_path / "c.json", codes, tmp_path / "a.ply", n_vertices=len(codes) + 1))
    bad = codes.copy()
    bad[0] = 150
    with pytest.raises(ValueError, match=r"codes \[150\] are not in dental-seg's label table"):
        load_jaw(tmp_path / "a.ply", doc(tmp_path / "c.json", bad, tmp_path / "a.ply"))
    bad[0] = 31                                                     # a lower tooth in an upper document
    with pytest.raises(ValueError, match="not valid for the upper jaw"):
        load_jaw(tmp_path / "a.ply", doc(tmp_path / "c.json", bad, tmp_path / "a.ply"))
    with pytest.raises(ValueError, match="the contract changed"):
        load_jaw(tmp_path / "a.ply", doc(tmp_path / "c.json", codes, tmp_path / "a.ply", draft="2.0.0-draft.99"))
    with pytest.raises(ValueError, match="meta.status"):
        load_jaw(tmp_path / "a.ply", doc(tmp_path / "c.json", codes, tmp_path / "a.ply", status="approved"))
    try:                                                            # messages carry the file name, not its folder
        load_jaw(tmp_path / "b.ply", d)
    except ValueError as exc:
        assert str(tmp_path) not in str(exc) and "a.json" in str(exc)


@pytest.mark.parametrize("kw, reason", [
    ({"flags": [("primary_permanent_ambiguous", "refuse")]}, "refused: primary_permanent_ambiguous"),
    ({"deferred": "orientation_uncertain"}, "deferred: orientation_uncertain"),
    ({"scale": None}, "units: not determined")])
def test_what_dental_seg_withheld_is_not_used(tmp_path, kw, reason):
    lo = build_jaw("lower")
    write_ply(tmp_path / "u.ply", UP.vertices, UP.faces)
    write_ply(tmp_path / "l.ply", lo.vertices, lo.faces)
    withheld = doc(tmp_path / "u.json", UP.labels, tmp_path / "u.ply", **kw)
    with pytest.raises(ScanNotUsable) as exc:
        load_jaw(tmp_path / "u.ply", withheld)
    assert exc.value.reasons == [reason]
    scan, audit = scan_input_from_files(tmp_path / "u.ply", withheld, tmp_path / "l.ply",
                                        doc(tmp_path / "l.json", lo.labels, tmp_path / "l.ply", jaw="lower",
                                            scan_id="SYNTH01_lower"), scan_id="SYNTH01")
    assert scan.widths is None and scan.crowns == {} and scan.facts.not_usable == [f"upper {reason}"]
    assert not scan.facts.usable and scan.facts.lower_to_upper_midline_mm is None
    # the lower scan withheld: the upper is measured, the occlusion is not checked and says why
    scan, audit = scan_input_from_files(tmp_path / "u.ply", doc(tmp_path / "u2.json", UP.labels, tmp_path / "u.ply"),
                                        tmp_path / "l.ply",
                                        doc(tmp_path / "l2.json", lo.labels, tmp_path / "l.ply", jaw="lower",
                                            scan_id="SYNTH01_lower", **kw), scan_id="SYNTH01")
    assert scan.widths is not None and scan.facts.usable
    assert scan.facts.occlusion_verified is None and scan.facts.occlusion_reason == f"lower {reason}"


def test_an_stl_is_welded_as_dental_seg_welds_it(tmp_path):
    """A triangle soup: dental-seg's labels follow its weld (rounding to 1e-6 mm, first appearance). Teeth a little
    apart, so that no two teeth share a vertex an STL would weld into one."""
    up = build_jaw("upper", gap=0.2)
    write_stl(tmp_path / "u.stl", up.vertices, up.faces)
    corners, _ = _stl_corners((tmp_path / "u.stl").read_bytes(), "u.stl")
    welded, faces = weld_like_dental_seg(corners)
    from scipy.spatial import cKDTree
    _, nearest = cKDTree(up.vertices).query(welded)
    codes = up.labels[nearest]
    jaw = load_jaw(tmp_path / "u.stl", doc(tmp_path / "u.json", codes, tmp_path / "u.stl"))
    assert len(jaw.vertices) == len(welded) == up.n_vertices and np.array_equal(jaw.labels, codes)
    w0, w1 = incisor_widths(up, anatomical_frame(up)), incisor_widths(jaw, anatomical_frame(jaw))
    for f in (11, 21):
        assert w1[f].projected_width == pytest.approx(w0[f].projected_width, abs=1e-4)


def test_units_and_the_labelled_export(tmp_path):
    """Coordinates in cm (dental-seg scaled them by 10) are read in mm; the labelled export <scan_id>_segmented.ply
    is in mm already and carries the codes."""
    write_ply(tmp_path / "cm.ply", UP.vertices / 10.0, UP.faces)
    jaw = load_jaw(tmp_path / "cm.ply", doc(tmp_path / "cm.json", UP.labels, tmp_path / "cm.ply", scale=10.0))
    assert np.abs(jaw.vertices - UP.vertices).max() < 1e-4
    codes = coded(UP)
    d = doc(tmp_path / "x.json", codes, tmp_path / "cm.ply", scale=10.0)
    write_ply(tmp_path / "x_segmented.ply", UP.vertices, UP.faces, props={"label": UP.labels, "code": codes})
    jaw = load_jaw(tmp_path / "x_segmented.ply", d)
    assert jaw.source["mesh_mode"] == "segmented_export" and np.abs(jaw.vertices - UP.vertices).max() < 1e-5
    bad = codes.copy()
    bad[0] = 0 if codes[0] else 11
    write_ply(tmp_path / "y_segmented.ply", UP.vertices, UP.faces, props={"code": bad})
    with pytest.raises(ValueError, match="neither the file"):
        load_jaw(tmp_path / "y_segmented.ply", d)


@pytest.mark.parametrize("fmt", ["ascii", "binary_little_endian", "binary_big_endian"])
def test_ply_formats(tmp_path, fmt):
    lab = UP.labels
    write_ply(tmp_path / "m.ply", UP.vertices, UP.faces, props={"label": lab}, fmt=fmt, quads=True)
    V, F, props = read_ply(tmp_path / "m.ply")
    assert np.abs(V - UP.vertices).max() < 1e-5 and np.array_equal(props["label"], lab)
    assert props["label"].dtype.kind == "i" and len(F) == len(UP.faces)
    assert {tuple(sorted(f)) for f in F[:2].tolist()} == {tuple(sorted(f)) for f in UP.faces[:2].tolist()}
    (tmp_path / "bad.ply").write_bytes(b"ply\nformat binary_little_endian 1.0\nelement vertex 3\nproperty float x\n"
                                       b"property float y\nproperty float z\nend_header\n" + b"\x00" * 10)
    with pytest.raises(ValueError, match="does not match its header"):
        read_ply(tmp_path / "bad.ply")
    (tmp_path / "bad2.ply").write_bytes(b"solid x\n")
    with pytest.raises(ValueError, match="not a PLY file"):
        read_ply(tmp_path / "bad2.ply")


def test_an_object_over_the_gingival_margin_drops_that_crown_height():
    """A bracket or attachment that reaches the gingiva hides part of the margin: the crown height is flagged and
    not used; an object in the middle of the face changes nothing; the edge of an object is never a margin."""
    base = scallop(build_jaw("upper", spacing=0.25), 11)
    frame = anatomical_frame(build_jaw("upper", spacing=0.25))
    ref = clinical_crown(base, frame, 11, labial_only=True)
    v, i11 = base.vertices, base.tooth_indices(11)
    c = v[i11].mean(axis=0)
    labial = v[i11, 1] > v[i11, 1].max() - 1e-6

    def with_object(z0, z1):
        lab = base.labels.copy()
        lab[i11[labial & (np.abs(v[i11, 0] - c[0]) < 1.0) & (v[i11, 2] > z0) & (v[i11, 2] < z1)]] = OTHER
        return JawMesh(base.vertices, base.faces, lab, base.instances, "upper")

    middle = clinical_crown(with_object(2.5, 4.5), frame, 11, labial_only=True)
    assert middle.flags == ref.flags == () and middle.crown_height_mm == pytest.approx(ref.crown_height_mm)
    assert middle.n_margin_vertices == ref.n_margin_vertices
    over = clinical_crown(with_object(5.5, 7.6), frame, 11, labial_only=True)
    assert "MARGIN_COVERED_BY_OBJECT" in over.flags
    from photoanalysis.pipeline.scan_facts import CROWN_NOT_USED
    assert "MARGIN_COVERED_BY_OBJECT" in CROWN_NOT_USED
