"""Stage R, part 3 (ADR-0023): key images — the key slice on its own pixels, in one display
convention for every joint, with the overlay of its evidence mapped through the slice's
geometry, the side on every image; the key-images command; the images in the report and the
review page.

SYNTHETIC data only (prompt section 14): invented slices and DICOM series generated here or
by tests/synthetic_dicom.py; every image of synthetic findings says SYNTHETIC.
"""

from __future__ import annotations

import copy
import json
import re
import struct

import numpy as np
import pytest
from PIL import Image

from tmjmri import examples as EX
from tmjmri.cli import main as cli_main
from tmjmri.report import build_document, findings_digest, load_glossary, report_html
from tmjmri.report.keyimage import (Display, KeyImageError, KeyImagesRefused, SideConflict, SliceGeometry,
                                    check_side, content_sha256, dicom_stack_slice, make_key_images,
                                    png_content_sha256, render_key_image)
from tmjmri.report.review import apply_review
from tmjmri.report.review_page import build_review_page, review_page
from tmjmri.schemas import load_schema, validation_errors

from synthetic_dicom import SeriesSpec, StudySpec, write_study

GLOSSARY = load_glossary()
DOCS, IMAGES = EX.build_examples(with_images=True)
EXAMPLE = DOCS["tmj_findings"]
FRONT, BACK, UP, DOWN = np.array([0.0, -1.0, 0.0]), np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0]), \
    np.array([0.0, 0.0, -1.0])
RIGHT, LEFT = np.array([-1.0, 0.0, 0.0]), np.array([1.0, 0.0, 0.0])


def _slice(row_dir, col_dir, n=65, px=1.0, centre=(0.0, 0.0, 0.0), bright_at=None, tol=1.5):
    """An invented slice: uniform grey, one bright pixel at the patient point ``bright_at``
    (an odd ``n`` puts the voxel centres on whole millimetres, so a point is never on a corner)."""
    row_dir, col_dir = np.asarray(row_dir, float), np.asarray(col_dir, float)
    ipp = np.asarray(centre, float) - row_dir * px * (n - 1) / 2 - col_dir * px * (n - 1) / 2
    geom = SliceGeometry(ipp=ipp, row_dir=row_dir, col_dir=col_dir, spacing=(px, px), plane_tolerance_mm=tol)
    a = np.full((n, n), 100.0)
    if bright_at is not None:
        r, c, _ = geom.to_pixel(bright_at)
        a[int(round(r)), int(round(c))] = 1000.0
    return a, geom


def _bright_centroid(png: bytes) -> tuple[float, float, int, int]:
    """Centroid of the pure-white pixels in the middle of the image (the corners and edges hold
    the side badge, the letters and the scale)."""
    img = np.asarray(Image.open(__import__("io").BytesIO(png)).convert("L"))
    h, w = img.shape
    ys, xs = np.nonzero(img[int(0.2 * h):int(0.8 * h), int(0.2 * w):int(0.8 * w)] == 255)
    assert len(xs), "no bright block found"
    return float(xs.mean() + int(0.2 * w)), float(ys.mean() + int(0.2 * h)), w, h


# ---------------------------------------------------------------- the display convention

@pytest.mark.parametrize("row_dir, col_dir", [
    (FRONT, DOWN),            # rows run anterior, columns inferior (the synthetic series)
    (BACK, DOWN),             # rows run posterior
    (DOWN, FRONT),            # transposed: rows run inferior, columns anterior
    (UP, BACK),               # rows run superior, columns posterior
])
def test_sagittal_slices_show_the_front_left_and_the_top_up(row_dir, col_dir):
    """ADR-0001: «with the face to the left, 11:30 is anterior» — whatever way the slice was
    stored, a point in front of and above the centre is shown up and to the left."""
    a, geom = _slice(row_dir, col_dir, bright_at=(0.0, -12.0, 12.0))
    img = render_key_image(a, geom, None, "R")
    x, y, w, h = _bright_centroid(img.png)
    assert img.plane == "sagittal" and x < w / 2 and y < h / 2


@pytest.mark.parametrize("plane, row_dir, col_dir, point", [
    ("coronal", LEFT, DOWN, (-12.0, 0.0, 12.0)),     # the patient's right and up: up-left
    ("coronal", RIGHT, UP, (-12.0, 0.0, 12.0)),
    ("axial", LEFT, BACK, (-12.0, -12.0, 0.0)),      # the patient's right and front: up-left
    ("axial", BACK, RIGHT, (-12.0, -12.0, 0.0)),
])
def test_coronal_and_axial_slices_follow_the_radiological_convention(plane, row_dir, col_dir, point):
    a, geom = _slice(row_dir, col_dir, bright_at=point)
    img = render_key_image(a, geom, None, "L")
    x, y, w, h = _bright_centroid(img.png)
    assert img.plane == plane and x < w / 2 and y < h / 2


def test_a_point_is_drawn_on_the_pixel_it_was_measured_on():
    """The whole slice (a point that does not anchor the crop) and the joint box (the condylar
    centre anchors it): the marker lands on the voxel its point is in."""
    a, geom = _slice(FRONT, DOWN, n=161, px=0.5, bright_at=(0.0, -7.0, 9.0))      # 80 mm of 0.5 mm voxels
    plain = render_key_image(a, geom, None, "R")
    marked = render_key_image(a, geom, {"points": [{"name": "pb_junction", "lps_mm": [0.0, -7.0, 9.0]}]}, "R")
    bx, by, w, _ = _bright_centroid(plain.png)
    [(mx, my)] = marked.marks["pb_junction"]
    assert marked.width == w == 161 * 3                               # the whole slice, 3 screen pixels a voxel
    assert abs(mx - bx) <= 0.5 and abs(my - by) <= 0.5               # the marker sits on the bright voxel
    assert marked.drawn == ["pb_junction"] and marked.not_drawn == []
    # the joint box around the condylar centre, 5 mm in front of and 4 mm above the bright voxel
    box = render_key_image(a, geom, {"points": [{"name": "condyle_centre", "lps_mm": [0.0, -12.0, 13.0]}]}, "R")
    bx, by, w, _ = _bright_centroid(box.png)
    [(mx, my)] = box.marks["condyle_centre"]
    k = 5                                                            # 50 mm of 0.5 mm voxels: about 512 / 101
    assert w // k in (100, 101, 102)
    assert abs(bx - (mx + 10 * k)) <= 0.5 and abs(by - (my + 8 * k)) <= 0.5


def test_an_element_off_the_slice_or_outside_it_is_never_drawn():
    a, geom = _slice(FRONT, DOWN, tol=1.5)
    near = {"points": [{"name": "fossa_roof", "lps_mm": [1.4, 0.0, 6.0]}]}            # within half the spacing
    far = {"points": [{"name": "fossa_roof", "lps_mm": [1.6, 0.0, 6.0]}]}             # another slice's point
    out = {"points": [{"name": "eminence_apex", "lps_mm": [0.0, -200.0, 0.0]}]}       # beyond the image
    line = {"lines": [{"name": "reference_12", "method": "condyle_centre_vertical", "from_lps_mm": [0.0, 0.0, 0.0],
                       "to_lps_mm": [5.0, 0.0, 10.0]}]}                               # one end off the slice
    assert render_key_image(a, geom, near, "R").drawn == ["fossa_roof"]
    assert render_key_image(a, geom, far, "R").not_drawn == [("fossa_roof", "off_slice")]
    assert render_key_image(a, geom, out, "R").not_drawn == [("eminence_apex", "outside_image")]
    assert render_key_image(a, geom, line, "R").not_drawn == [("reference_12:condyle_centre_vertical", "off_slice")]
    unknown = SliceGeometry(geom.ipp, geom.row_dir, geom.col_dir, None, None)
    img = render_key_image(a, unknown, near, "R")
    assert img.not_drawn == [("fossa_roof", "pixel_size_unknown")] and img.drawn == []
    no_tolerance = SliceGeometry(geom.ipp, geom.row_dir, geom.col_dir, geom.spacing, None)
    # nothing says how far the slice reaches: named so, not "off the slice" (review of 2026-11-18, D-12)
    assert render_key_image(a, no_tolerance, near, "R").not_drawn == [("fossa_roof", "plane_tolerance_unknown")]


def test_every_kind_of_element_is_drawn_and_named():
    a, geom = _slice(FRONT, DOWN, n=128, px=0.5)
    overlay = {
        "points": [{"name": n, "lps_mm": [0.0, -2.0 * i + 6, 2.0]} for i, n in enumerate(
            ("condyle_centre", "condyle_apex", "fossa_roof", "eminence_apex", "eminence_base", "pb_junction",
             "shaefer_reference_point"))],
        "lines": [{"name": "reference_12", "method": m, "from_lps_mm": [0.0, 0.0, 0.0], "to_lps_mm": [0.0, 0.0, 8.0]}
                  for m in ("condyle_centre_vertical", "eminence_slope_perpendicular", "frankfort_perpendicular")]
        + [{"name": "pb_line", "from_lps_mm": [0.0, 0.0, 0.0], "to_lps_mm": [0.0, -5.0, 5.0]}],
        "contours": [{"name": n, "lps_mm": [[0.0, -3.0, -3.0], [0.0, 3.0, -3.0], [0.0, 0.0, 3.0]]}
                     for n in ("condyle", "disc", "effusion", "temporal_bone")],
    }
    img = render_key_image(a, geom, overlay, "L")
    assert img.not_drawn == [] and len(img.drawn) == 7 + 4 + 4
    schema = load_schema("findings")["$defs"]["evidence_item"]["properties"]["overlay"]["properties"]
    for kind in ("points", "lines", "contours"):
        assert {el["name"] for el in overlay[kind]} == set(schema[kind]["items"]["properties"]["name"]["enum"])


# ---------------------------------------------------------------- what every image carries

def test_the_side_the_scale_and_the_synthetic_label():
    a, geom = _slice(FRONT, DOWN)
    r = np.asarray(Image.open(__import__("io").BytesIO(render_key_image(a, geom, None, "R").png)).convert("RGB"))
    left = np.asarray(Image.open(__import__("io").BytesIO(render_key_image(a, geom, None, "L").png)).convert("RGB"))
    diff = np.argwhere(np.any(r != left, axis=2))
    assert len(diff) and diff[:, 0].max() < 60 and diff[:, 1].max() < 60        # only the corner badge differs
    synth = np.asarray(Image.open(__import__("io").BytesIO(
        render_key_image(a, geom, None, "R", synthetic=True).png)).convert("RGB"))
    diff = np.argwhere(np.any(r != synth, axis=2))
    assert len(diff) and diff[:, 0].max() < 40 and diff[:, 1].min() > r.shape[1] / 2   # only the label, top right
    unknown = SliceGeometry(geom.ipp, geom.row_dir, geom.col_dir, None, None)
    no_scale = np.asarray(Image.open(__import__("io").BytesIO(render_key_image(a, unknown, None, "R").png)).convert("RGB"))
    diff = np.argwhere(np.any(r != no_scale, axis=2))
    assert len(diff) and diff[:, 0].min() > r.shape[0] - 40 and diff[:, 1].min() > r.shape[1] / 2   # the 10 mm bar
    with pytest.raises(KeyImageError, match="side"):
        render_key_image(a, geom, None, "X")


def test_the_crop_is_the_joint_box_around_the_temporal_bone():
    a, geom = _slice(FRONT, DOWN, n=256, px=0.5)
    whole = render_key_image(a, geom, None, "R")
    box = render_key_image(a, geom, {"points": [{"name": "fossa_roof", "lps_mm": [0.0, 0.0, 6.0]},
                                                {"name": "eminence_apex", "lps_mm": [0.0, -10.0, 0.0]}]}, "R")
    k_whole, k_box = whole.width / 256, None
    assert k_whole == 2                                              # 256 voxels, about 512 shown
    k_box = 5                                                        # 50 mm of 0.5 mm voxels: about 100
    assert box.width == box.height and box.width // k_box in (100, 101, 102)
    centre = render_key_image(a, geom, {"points": [{"name": "condyle_centre", "lps_mm": [0.0, 0.0, 0.0]}]}, "R")
    assert centre.width // 5 in (100, 101, 102)                     # without the temporal bone: the condyle


def test_an_image_is_its_pixels_and_carries_nothing_else():
    a, geom = _slice(FRONT, DOWN)
    one, two = render_key_image(a, geom, None, "R"), render_key_image(a, geom, None, "R")
    assert one.png == two.png and one.content_sha256 == png_content_sha256(one.png)
    assert one.file_name == f"{one.content_sha256}.png"
    chunks, i = [], 8
    while i < len(one.png):
        n, kind = struct.unpack(">I4s", one.png[i:i + 8])
        chunks.append(kind.decode())
        i += 12 + n
    assert set(chunks) == {"IHDR", "IDAT", "IEND"}                   # no text, no time, no metadata
    img = Image.open(__import__("io").BytesIO(one.png))
    assert content_sha256(img) == one.content_sha256


# ---------------------------------------------------------------- slices of a DICOM series

def _dataset(sop_class):
    """A SYNTHETIC MR image header: 8 x 8 pixels, 16-bit greyscale."""
    from pydicom.dataset import FileDataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid

    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = sop_class
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = FileDataset(None, {}, file_meta=meta, preamble=b"\0" * 128)
    ds.SOPClassUID, ds.SOPInstanceUID = meta.MediaStorageSOPClassUID, meta.MediaStorageSOPInstanceUID
    ds.Modality = "MR"
    ds.Rows = ds.Columns = 8
    ds.SamplesPerPixel, ds.PhotometricInterpretation = 1, "MONOCHROME2"
    ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 16, 15, 0
    return ds


SAG = [0.0, -1.0, 0.0, 0.0, 0.0, -1.0]


def _position(k, gap=3.0):
    return [-50.0 + gap * (k - 2), 8.0, 8.0]


def _series(tmp_path, order=(2, 0, 4, 1, 3), gap=3.0, iop=None, frames=1, lat=None, series_lat=None):
    """SYNTHETIC classic images along x, written in a shuffled order; each slice's pixels hold
    its position along the normal (100 + k); ``lat``: ImageLaterality of some slices,
    ``series_lat``: Laterality of every slice."""
    import pydicom
    from pydicom.uid import generate_uid

    series_uid, paths = generate_uid(), []
    tmp_path.mkdir(parents=True, exist_ok=True)
    for k in order:
        ds = _dataset("1.2.840.10008.5.1.4.1.1.4")
        ds.SeriesInstanceUID, ds.InstanceNumber = series_uid, 10 - k
        ds.ImageOrientationPatient = list(iop[k]) if iop else SAG
        ds.ImagePositionPatient = _position(k, gap)
        ds.PixelSpacing, ds.SliceThickness = [0.5, 0.5], 3.0
        if lat and k in lat:
            ds.ImageLaterality = lat[k]
        if series_lat:
            ds.Laterality = series_lat
        if frames > 1:
            ds.NumberOfFrames = frames
        ds.PixelData = np.full((frames, 8, 8) if frames > 1 else (8, 8), 100 + k, dtype=np.uint16).tobytes()
        p = tmp_path / f"f{k}.dcm"
        pydicom.dcmwrite(p, ds, enforce_file_format=True)
        paths.append(p)
    return paths


def _enhanced(path, order=(2, 0, 4, 1, 3), gap=3.0, per_frame=False, slopes=None, lat=None, iop=None,
              no_position=None, photometric="MONOCHROME2"):
    """One SYNTHETIC Enhanced MR image whose frames lie along x in a shuffled order; each frame's
    pixels hold its position along the normal (100 + k). Geometry in the shared functional
    groups, or per frame (``per_frame``, needed for ``iop``); a rescale of slope 1 shared and
    the ``slopes`` of some frames in their own groups; ``lat``: FrameLaterality of some frames;
    ``no_position``: a frame without one."""
    import pydicom
    from pydicom.dataset import Dataset
    from pydicom.sequence import Sequence

    def item(**kw):
        d = Dataset()
        for k, v in kw.items():
            setattr(d, k, v)
        return Sequence([d])

    ds = _dataset("1.2.840.10008.5.1.4.1.1.4.1")
    ds.InstanceNumber, ds.NumberOfFrames, ds.PhotometricInterpretation = 1, len(order), photometric
    shared = Dataset()
    shared.PixelValueTransformationSequence = item(RescaleSlope=1.0, RescaleIntercept=0.0, RescaleType="US")
    if not per_frame:
        shared.PixelMeasuresSequence = item(PixelSpacing=[0.5, 0.5], SliceThickness=3.0)
        shared.PlaneOrientationSequence = item(ImageOrientationPatient=SAG)
    ds.SharedFunctionalGroupsSequence = Sequence([shared])
    per = []
    for k in order:
        fg = Dataset()
        if k != no_position:
            fg.PlanePositionSequence = item(ImagePositionPatient=_position(k, gap))
        if per_frame:
            fg.PixelMeasuresSequence = item(PixelSpacing=[0.5, 0.5], SliceThickness=3.0)
            fg.PlaneOrientationSequence = item(ImageOrientationPatient=list(iop[k]) if iop and k in iop else SAG)
        if slopes and k in slopes:
            fg.PixelValueTransformationSequence = item(RescaleSlope=slopes[k], RescaleIntercept=0.0, RescaleType="US")
        if lat and k in lat:
            fg.FrameAnatomySequence = item(FrameLaterality=lat[k])
        per.append(fg)
    ds.PerFrameFunctionalGroupsSequence = Sequence(per)
    ds.PixelData = b"".join(np.full((8, 8), 100 + k, dtype=np.uint16).tobytes() for k in order)
    path.parent.mkdir(parents=True, exist_ok=True)
    pydicom.dcmwrite(path, ds, enforce_file_format=True)
    return [path]


def test_slice_index_counts_along_the_slice_normal(tmp_path):
    paths = _series(tmp_path)
    for index in range(5):
        sl = dicom_stack_slice(paths, index)
        assert sl.pixels[0, 0] == 100 + index                       # the files were written shuffled
        assert sl.geom.ipp[0] == pytest.approx(-50.0 + 3.0 * (index - 2))
        assert sl.geom.plane_tolerance_mm == pytest.approx(1.5) and sl.geom.spacing == (0.5, 0.5)
        assert sl.laterality is None
    with pytest.raises(KeyImageError, match="does not exist"):
        dicom_stack_slice(paths, 5)


@pytest.mark.parametrize("per_frame", [False, True])
def test_the_frames_of_an_enhanced_image_are_its_slices(tmp_path, per_frame):
    """ADR-0024: a frame of an enhanced MR image is a slice like any other, with the geometry of
    its own functional groups (else the shared ones), in the order along the normal."""
    paths = _enhanced(tmp_path / "enh.dcm", per_frame=per_frame)
    for index in range(5):
        sl = dicom_stack_slice(paths, index)
        assert sl.pixels.shape == (8, 8) and sl.pixels[0, 0] == 100 + index    # stored shuffled
        assert sl.geom.ipp[0] == pytest.approx(-50.0 + 3.0 * (index - 2))
        assert sl.geom.plane_tolerance_mm == pytest.approx(1.5) and sl.geom.spacing == (0.5, 0.5)
        assert sl.geom.plane == "sagittal"
    with pytest.raises(KeyImageError, match="does not exist"):
        dicom_stack_slice(paths, 5)


def test_each_frame_keeps_its_own_rescale_and_laterality(tmp_path):
    paths = _enhanced(tmp_path / "enh.dcm", slopes={3: 2.0}, lat={1: "L", 4: "U"})
    assert [dicom_stack_slice(paths, i).pixels[0, 0] for i in range(5)] == [100, 101, 102, 206, 104]
    assert [dicom_stack_slice(paths, i).laterality for i in range(5)] == [None, "L", None, None, None]
    classic = _series(tmp_path / "c", lat={1: "R", 3: "B"})
    assert [dicom_stack_slice(classic, i).laterality for i in range(5)] == [None, "R", None, None, None]
    both = _series(tmp_path / "d", lat={1: "R", 3: "L"}, series_lat="L")    # the image's two tags disagree on 1
    assert [dicom_stack_slice(both, i).laterality for i in range(5)] == ["L", "RL", "L", "L", "L"]


def test_the_frames_of_several_files_are_one_stack(tmp_path):
    """Frames of an enhanced image and classic images of one series: one stack, one order."""
    paths = _enhanced(tmp_path / "enh.dcm", order=(4, 0, 2)) + _series(tmp_path / "c", order=(3, 1))
    assert [dicom_stack_slice(paths, i).pixels[0, 0] for i in range(5)] == [100, 101, 102, 103, 104]


def test_a_stack_names_one_slice_per_index(tmp_path):
    with pytest.raises(KeyImageError, match="orientation"):
        dicom_stack_slice(_series(tmp_path / "a", iop={k: SAG if k != 3 else [0.0, -0.9, 0.1, 0.0, 0.0, -1.0]
                                                        for k in range(5)}), 0)
    with pytest.raises(KeyImageError, match="orientation"):
        dicom_stack_slice(_enhanced(tmp_path / "b.dcm", per_frame=True,
                                    iop={3: [0.0, -0.9, 0.1, 0.0, 0.0, -1.0]}), 0)
    with pytest.raises(KeyImageError, match="without functional groups"):
        dicom_stack_slice(_series(tmp_path / "c", frames=2), 0)        # frames without a geometry of their own
    import pydicom

    lost = _dataset("1.2.840.10008.5.1.4.1.1.4")
    lost.ImageOrientationPatient, lost.PixelSpacing = SAG, [0.5, 0.5]
    lost.PixelData = np.zeros((8, 8), dtype=np.uint16).tobytes()
    pydicom.dcmwrite(tmp_path / "lost.dcm", lost, enforce_file_format=True)
    with pytest.raises(KeyImageError, match="without its position"):
        dicom_stack_slice([tmp_path / "lost.dcm"], 0)                   # a classic image without a position
    with pytest.raises(KeyImageError, match="frame 3 of a multi-frame image has no position"):
        dicom_stack_slice(_enhanced(tmp_path / "d.dcm", no_position=4), 0)   # the third frame stored is k = 4
    with pytest.raises(KeyImageError, match="repeats slice positions"):
        dicom_stack_slice(_series(tmp_path / "e", gap=0.0), 0)        # five images at one position
    with pytest.raises(KeyImageError, match="repeats slice positions"):
        dicom_stack_slice(_enhanced(tmp_path / "f.dcm", gap=0.0), 0)  # a cine: five frames at one position


def test_a_monochrome1_slice_is_shown_as_stored(tmp_path):
    """MONOCHROME1: the lowest value is white; negated, the display window shows it so."""
    paths = _enhanced(tmp_path / "enh.dcm", photometric="MONOCHROME1")
    assert [dicom_stack_slice(paths, i).pixels[0, 0] for i in range(5)] == [-100, -101, -102, -103, -104]


def test_pixels_that_cannot_be_decoded_are_refused_without_naming_the_file(tmp_path):
    import pydicom
    from pydicom.encaps import encapsulate
    from pydicom.uid import JPEGLossless

    ds = _dataset("1.2.840.10008.5.1.4.1.1.4")
    ds.file_meta.TransferSyntaxUID = JPEGLossless
    ds.ImageOrientationPatient, ds.ImagePositionPatient, ds.PixelSpacing = SAG, _position(2), [0.5, 0.5]
    ds.PixelData = encapsulate([b"\xff\xd8 not a JPEG stream \xff\xd9"])
    ds["PixelData"].VR = "OB"
    path = tmp_path / "secret-name" / "f.dcm"
    path.parent.mkdir()
    pydicom.dcmwrite(path, ds, enforce_file_format=True)
    with pytest.raises(KeyImageError, match="cannot be decoded") as err:
        dicom_stack_slice([path], 0)
    assert "secret-name" not in str(err.value) and JPEGLossless in str(err.value)
    rgb = _dataset("1.2.840.10008.5.1.4.1.1.4")
    rgb.ImageOrientationPatient, rgb.ImagePositionPatient, rgb.PixelSpacing = SAG, _position(2), [0.5, 0.5]
    rgb.SamplesPerPixel, rgb.PhotometricInterpretation, rgb.PlanarConfiguration = 3, "RGB", 0
    rgb.BitsAllocated, rgb.BitsStored, rgb.HighBit = 8, 8, 7
    rgb.PixelData = np.zeros((8, 8, 3), dtype=np.uint8).tobytes()
    pydicom.dcmwrite(tmp_path / "rgb.dcm", rgb, enforce_file_format=True)
    # refused by its photometric interpretation before any pixel is decoded (review of 2026-11-18, D-13)
    with pytest.raises(KeyImageError, match="not a greyscale image .PhotometricInterpretation RGB"):
        dicom_stack_slice([tmp_path / "rgb.dcm"], 0)
    rgb.PhotometricInterpretation = "MONOCHROME2"           # three samples under a greyscale name: malformed
    pydicom.dcmwrite(tmp_path / "mono3.dcm", rgb, enforce_file_format=True)
    with pytest.raises(KeyImageError, match="not one greyscale image"):
        dicom_stack_slice([tmp_path / "mono3.dcm"], 0)


# ---------------------------------------------------------------- the command

def _overlay(x):
    """Landmarks on the central slice of a joint at x (the synthetic slices are centred at
    y = 0, z = -20)."""
    return {"points": [{"name": "condyle_centre", "lps_mm": [x, 0.0, -20.0]},
                       {"name": "fossa_roof", "lps_mm": [x, 0.0, -14.0]},
                       {"name": "eminence_apex", "lps_mm": [x, -10.0, -20.0]}]}


def _study(tmp_path):
    """A SYNTHETIC study (sagittal, 5 slices 3 mm apart, 256 x 256 of 0.5 mm, the invented slice
    of the examples as pixels): series 3 the right joint, 4 the left joint, 5 both joints in
    one series (two slabs, x = -50 and +50), 6 the right joint acquired twice over (repeated
    positions), 7 the right joint as one enhanced (multi-frame) image, as series 3 in all else,
    8 the right joint whose central slice alone is tagged as the left one (ImageLaterality L;
    the series' side, from its first image and its description, stays R). The findings of the
    examples with the closed-mouth key slice of each joint on the central slice of its own
    series; the other key slices removed."""
    from tmjmri.ingest.inventory import build_inventory

    pixels, _ = EX.synthetic_tmj_slice("R", "closed")
    common = dict(plane="sagittal", n_slices=5, rows=256, cols=256, pixel=np.clip(pixels, 0, 4000).astype(np.uint16))
    specs = [SeriesSpec("PD_TSE_SAG_R_CLOSED", joint_x=-50.0, series_number=3, **common),
             SeriesSpec("PD_TSE_SAG_L_CLOSED", joint_x=50.0, series_number=4, **common),
             SeriesSpec("PD_TSE_SAG_CLOSED", joint_x=-50.0, bilateral_second_x=50.0, series_number=5, **common),
             SeriesSpec("PD_TSE_SAG_R_CLOSED", joint_x=-50.0, series_number=6, repeat_positions=2, **common),
             SeriesSpec("PD_TSE_SAG_R_CLOSED", joint_x=-50.0, series_number=7, enhanced=True, **common),
             SeriesSpec("PD_TSE_SAG_R_CLOSED", joint_x=-50.0, series_number=8, **common)]
    root = tmp_path / "dicom"
    write_study(StudySpec(specs), root)
    import pydicom

    central = root / "series_008" / "s008_0003.dcm"                    # the third of five positions: x = -50
    ds = pydicom.dcmread(central)
    assert float(ds.ImagePositionPatient[0]) == pytest.approx(-50.0)
    ds.ImageLaterality = "L"
    ds.save_as(central, enforce_file_format=True)
    doc, _ = build_inventory(root, salt="synthetic-salt")
    series = {s["series_number"]: s for s in doc["studies"][0]["series"]}
    assert [series[n]["side"]["value"] for n in (3, 4, 5, 7, 8)] == ["R", "L", "bilateral", "R", "R"]
    assert not series[8]["side"]["conflict"]
    assert series[7]["sop_class"] == "enhanced_mr" and series[7]["n_files"] == 1 and series[7]["n_frames"] == 5
    refs = {n: s["series_ref"] for n, s in series.items()}
    f = copy.deepcopy(EXAMPLE)
    for j in f["joints"]:
        j["disc_open"]["evidence"] = []
        [ev] = j["disc_closed"]["evidence"]
        ev.update(series_ref=refs[3 if j["side"] == "R" else 4], slice_index=2, image_ref=None,
                  overlay=_overlay(-50.0 if j["side"] == "R" else 50.0))
    f["report_text"] = {"uk": None, "en": None}
    return root, f, refs


def test_key_images_from_a_synthetic_study(tmp_path):
    root, f, _ = _study(tmp_path)
    src = tmp_path / "f.json"
    src.write_text(json.dumps(f, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    assert cli_main(["key-images", str(src), str(root), "--salt", "synthetic-salt", "--out", str(out)]) == 0
    written = json.loads((out / "tmj_findings.json").read_text(encoding="utf-8"))
    assert not validation_errors("findings", written)
    refs = [j["disc_closed"]["evidence"][0]["image_ref"] for j in written["joints"]]
    assert len(set(refs)) == 2 and sorted(p.name for p in (out / "images").iterdir()) == sorted(refs)
    for ref in refs:
        assert re.fullmatch(r"[0-9a-f]{64}\.png", ref)
        png = (out / "images" / ref).read_bytes()
        assert png_content_sha256(png) == ref[:-4]
        assert written["report_text"]["uk"] and ref in written["report_text"]["uk"]
        # the image of synthetic findings says so
        img = np.asarray(Image.open(__import__("io").BytesIO(png)).convert("RGB"))
        assert np.any(np.all(img[:40, img.shape[1] // 2:] == (255, 214, 0), axis=2))
    # the report and the review page made from the written findings show them
    assert cli_main(["report", str(out / "tmj_findings.json"), "--out", str(out)]) == 0
    page = (out / "report.uk.html").read_text(encoding="utf-8")
    assert page.count('<figure class="key">') == 2 and "image-problem\">" not in page
    assert cli_main(["review-page", str(out / "tmj_findings.json"), "--out", str(out)]) == 0
    assert (out / "review.uk.html").read_text(encoding="utf-8").count('<figure class="key">') == 2


def test_the_side_of_an_image_is_the_side_of_its_series(tmp_path):
    """Prompt section 5: a side error is a critical defect. The right joint's key slice taken
    from the left joint's series, from the left slab of a series with both joints, or from a
    slice tagged as the left one gets no image (exit 2, nothing written); from the right slab,
    or from an untagged slice of the right joint's series, it does."""
    root, f, refs = _study(tmp_path)
    src = tmp_path / "f.json"

    def run(series, index, out, x=-50.0):
        doc = copy.deepcopy(f)
        doc["joints"][0]["disc_closed"]["evidence"][0].update(series_ref=refs[series], slice_index=index,
                                                              overlay=_overlay(x))
        doc["joints"][1]["disc_closed"]["evidence"] = []
        src.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        code = cli_main(["key-images", str(src), str(root), "--salt", "synthetic-salt", "--out", str(tmp_path / out)])
        return code, (tmp_path / out).exists()

    assert f["joints"][0]["side"] == "R"
    assert run(4, 2, "left_series") == (2, False)
    assert run(5, 7, "left_slab") == (2, False)                       # slices 5-9: the left slab, ascending x
    assert run(5, 2, "right_slab") == (0, True)                       # slices 0-4: the right slab
    assert run(6, 2, "repeated") == (1, False)                        # the slice index names no one slice
    assert run(8, 2, "slice_tagged_left") == (2, False)               # the slice itself says L (ADR-0024)
    assert run(8, 1, "slice_untagged", x=-53.0) == (0, True)          # its neighbour says nothing


def test_an_enhanced_series_gives_the_image_of_its_classic_twin(tmp_path):
    """ADR-0024: the frames of an enhanced image of the right joint (series 7) are the slices of
    its classic twin (series 3): the same key slice, the same pixels, the same image."""
    root, f, refs = _study(tmp_path)
    src = tmp_path / "f.json"
    names = []
    for series in (3, 7):
        doc = copy.deepcopy(f)
        doc["joints"][0]["disc_closed"]["evidence"][0].update(series_ref=refs[series], slice_index=2)
        doc["joints"][1]["disc_closed"]["evidence"] = []
        src.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        out = tmp_path / f"out{series}"
        assert cli_main(["key-images", str(src), str(root), "--salt", "synthetic-salt", "--out", str(out)]) == 0
        written = json.loads((out / "tmj_findings.json").read_text(encoding="utf-8"))
        names.append(written["joints"][0]["disc_closed"]["evidence"][0]["image_ref"])
    assert names[0] == names[1]


def test_check_side_confirms_or_refuses():
    _, geom = _slice(FRONT, DOWN, centre=(-50.0, 0.0, 0.0))
    shape = (65, 65)
    slabs = [{"side": "R", "n_slices": 5, "center_lps_mm": [-50.0, 0.0, 0.0]},
             {"side": "L", "n_slices": 5, "center_lps_mm": [50.0, 0.0, 0.0]}]
    ok = [({"side": {"value": "R", "conflict": False}}, "R"),
          ({"side": {"value": "bilateral", "conflict": False}, "subseries": slabs}, "R")]
    for series, side in ok:
        check_side(series, side, shape, geom)
        check_side(series, side, shape, geom, side)                   # the slice says the same side
    refused = [
        (None, "R", "not in the inventory"),
        ({"side": {"value": "L", "conflict": False}}, "R", "of the L joint"),
        ({"side": {"value": "bilateral", "conflict": False}, "subseries": slabs}, "L", "lies in the R slab"),
        ({"side": {"value": "bilateral", "conflict": False}}, "R", "both joints in one image"),
        ({"side": {"value": "unknown", "conflict": True}}, "R", "in conflict"),
        ({"side": {"value": "unknown", "conflict": False}}, "R", "the side of the series is unknown"),
        ({"side": {"value": "R", "conflict": True}}, "R", "in conflict"),
    ]
    for series, side, why in refused:
        with pytest.raises(SideConflict, match=why):
            check_side(series, side, shape, geom)
    # the slice's own laterality tags (ADR-0024): another side, or both sides at once
    for laterality, why in (("L", "the slice itself is labelled L"), ("RL", "name both sides")):
        with pytest.raises(SideConflict, match=why):
            check_side({"side": {"value": "R", "conflict": False}}, "R", shape, geom, laterality)


def test_key_images_refuse_what_they_must(tmp_path):
    root, f, _ = _study(tmp_path)
    src = tmp_path / "f.json"

    def run(doc, out, salt="synthetic-salt"):
        src.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        code = cli_main(["key-images", str(src), str(root), "--salt", salt, "--out", str(tmp_path / out)])
        return code, (tmp_path / out).exists()

    assert run(f, "o1", salt="another-salt") == (1, False)          # the refs of another inventory
    off = copy.deepcopy(f)
    off["joints"][0]["disc_closed"]["evidence"][0]["overlay"]["points"][1]["lps_mm"] = [-47.0, 0.0, -14.0]
    assert run(off, "o2") == (1, False)                              # a landmark of the next slice
    missing = copy.deepcopy(f)
    missing["joints"][0]["disc_closed"]["evidence"][0]["slice_index"] = 9
    assert run(missing, "o3") == (1, False)
    reviewed = copy.deepcopy(f)
    reviewed["review"]["reviewer"] = "Dr Synthetic"                  # a review has begun
    assert run(reviewed, "o4") == (5, False)
    for begun in ({"status": "rejected"}, {"reviewer": "Dr Synthetic"},
                  {"items": [{"joint": "R", "item": "laterality", "decision": "accepted"}]},
                  {"audit": {"log": "audit-log.jsonl", "head_sha256": "0" * 64}}):
        doc = copy.deepcopy(f)
        doc["review"].update(begun)
        with pytest.raises(KeyImagesRefused):
            make_key_images(doc, root, "synthetic-salt")
    cloud = tmp_path / "cloud"
    assert cli_main(["dataset", "cloud-init", str(cloud)]) == 0
    src.write_text(json.dumps(f, ensure_ascii=False), encoding="utf-8")
    assert cli_main(["key-images", str(src), str(root), "--salt", "synthetic-salt", "--out", str(cloud / "k")]) == 5
    assert not (cloud / "k").exists()


# ---------------------------------------------------------------- the images in the pages

def _ref(f):
    return f["joints"][0]["disc_closed"]["evidence"][0]["image_ref"]


def test_the_report_shows_each_image_in_its_row_or_says_why_not():
    ref = _ref(EXAMPLE)
    page = report_html(EXAMPLE, "uk", images=IMAGES)
    assert page.count('<figure class="key">') == 4
    row = re.search(r'<tr><td>Позиція диска, закритий рот.*?</tr>', page, re.S).group(0)
    assert 'data:image/png;base64,' in row and "дах ямки" in row and "вершина горбка" in row and "центр виростка" in row
    assert GLOSSARY.get("ui.image_convention").uk.replace("'", "&#x27;") in page
    missing = report_html(EXAMPLE, "uk", images={k: v for k, v in IMAGES.items() if k != ref})
    assert missing.count('<figure class="key">') == 3
    assert f"зображення {ref} не знайдено поруч із висновками" in missing
    other = next(v for k, v in IMAGES.items() if k != ref)
    for bad in (other, b"not a png"):
        altered = report_html(EXAMPLE, "uk", images={**IMAGES, ref: bad})
        assert f"зображення {ref} змінено після аналізу" in altered and altered.count('<figure class="key">') == 3
    assert '<figure' not in report_html(EXAMPLE, "uk")               # no images given: none shown
    text = build_document(EXAMPLE, "uk", GLOSSARY, IMAGES)
    assert {"ui.image_convention", "ui.image_alt"} <= set(text.proposed_terms)


def test_a_missing_imaging_library_is_not_a_changed_image(monkeypatch):
    """Without Pillow the images cannot be checked: an installation error, never «changed»."""
    import sys

    monkeypatch.setitem(sys.modules, "PIL", None)                   # import PIL now raises ImportError
    with pytest.raises(ImportError):
        report_html(EXAMPLE, "uk", images=IMAGES)


def test_the_review_page_and_the_applied_review_carry_the_images(tmp_path):
    page = build_review_page(EXAMPLE, "uk", images=IMAGES)
    assert page.count('<figure class="key">') == 4
    doc = {"kind": "tmj_review", "format": "0.1.0", "findings_sha256": findings_digest(EXAMPLE),
           "pseudo_id": "SYNTH0001", "events": [{"seq": 1, "at": "2026-11-13T00:00:00Z", "type": "opened"}]}
    done = apply_review(EXAMPLE, doc, tmp_path / "out", images=IMAGES)
    assert (tmp_path / "out" / "report.uk.html").read_text(encoding="utf-8").count('<figure class="key">') == 4
    assert done.status == "pending"


def test_the_image_words_are_shown_and_proposed():
    """Every word of the images is in the glossary and shown on some page; the proposed ones
    wait for the clinician (glossary 0.3.0)."""
    image_words = {"ui.image_convention", "ui.image_missing", "ui.image_altered", "ui.image_alt"} | {
        k for k in GLOSSARY.entries if k.startswith("value.evidence_item.overlay.")}
    full = copy.deepcopy(EXAMPLE)
    a, geom = _slice(FRONT, DOWN, n=128, px=0.5)
    every = {"points": [{"name": n, "lps_mm": [0.0, 0.0, 0.0]} for n in
                        load_schema("findings")["$defs"]["evidence_item"]["properties"]["overlay"]["properties"]
                        ["points"]["items"]["properties"]["name"]["enum"]],
             "lines": [{"name": "reference_12", "method": "condyle_centre_vertical", "from_lps_mm": [0, 0, 0],
                        "to_lps_mm": [0, 0, 5]}, {"name": "pb_line", "from_lps_mm": [0, 0, 0], "to_lps_mm": [0, -3, 3]}],
             "contours": [{"name": n, "lps_mm": [[0, -2, -2], [0, 2, -2], [0, 0, 2]]}
                          for n in ("condyle", "disc", "effusion", "temporal_bone")]}
    img = render_key_image(a, geom, every, "R", synthetic=True)
    ev = full["joints"][0]["disc_closed"]["evidence"][0]
    ev.update(overlay=every, image_ref=img.file_name)
    shown = set()
    for lang in ("uk", "en"):
        shown |= set(build_document(full, lang, GLOSSARY, {img.file_name: img.png}).proposed_terms)
        shown |= set(build_document(full, lang, GLOSSARY, {}).proposed_terms)                     # missing
        shown |= set(build_document(full, lang, GLOSSARY, {img.file_name: b"x"}).proposed_terms)  # altered
        shown |= set(review_page(full, lang, GLOSSARY, {img.file_name: img.png})[1].proposed_terms)
    proposed = {k for k in GLOSSARY.proposed() if k in image_words}
    assert proposed <= shown and len(proposed) == 13


def test_the_review_page_shows_its_images_in_a_browser(tmp_path):
    """The content security policy lets the page show its own embedded images and nothing
    else; every image loads."""
    sync_api = pytest.importorskip("playwright.sync_api")
    path = tmp_path / "review.uk.html"
    path.write_text(build_review_page(EXAMPLE, "uk", images=IMAGES), encoding="utf-8")
    errors = []
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:                                  # pragma: no cover - no browser here
            pytest.skip(f"no browser: {exc}")
        page = browser.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(path.as_uri())
        widths = page.eval_on_selector_all("figure.key img", "els => els.map(e => e.naturalWidth)")
        browser.close()
    assert len(widths) == 4 and all(w > 0 for w in widths) and errors == []


def test_display_of_a_slice_is_only_a_flip_or_a_transpose():
    """No resampling: the shown array is the stored one turned, voxel for voxel."""
    a = np.arange(12.0).reshape(3, 4)
    for row_dir, col_dir in ((FRONT, DOWN), (BACK, UP), (DOWN, FRONT), (UP, BACK)):
        _, geom = _slice(row_dir, col_dir, n=4)
        d = Display.for_slice(geom)
        shown = d.array(a)
        assert sorted(shown.ravel()) == sorted(a.ravel())
        r, c = 1, 2
        x, y = d.point(r, c, a.shape)
        assert shown[int(y), int(x)] == a[r, c]
