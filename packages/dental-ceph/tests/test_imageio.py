"""Етап 2, крок 1: читання знімка (DICOM DX / CR / SC, TIFF, PNG, JPEG, BMP) і блоки ``image`` / ``scale`` файлу
точок з метаданих — на синтетичних файлах (рішення 30.10).  Класи масштабу вирішує measure (З6, И5, І1); тут —
що теги перенесено так, що measure дає правильний клас і крок (рядки й стовпці окремо), і що жодного ідентифікатора у
виводі немає.  Посилання «огляд кроку 1» — знахідки незалежного огляду."""

import hashlib
import io
import itertools
import json
import zlib
from pathlib import Path

import jsonschema
import numpy as np
import pydicom
import pytest
from PIL import Image

from dentalceph import imageio as IO
from dentalceph.measure import frame_from_input
from dicom_synth import FAKE_ID, FAKE_NAME, FAKE_SERIAL, make_dicom

LM_SCHEMA = json.loads((Path(IO.__file__).parent / "schema" / "landmarks.schema.json").read_text(encoding="utf-8"))


def _blocks(path, **kw):
    im = IO.read_image(path)
    b = IO.input_blocks(im, **kw)
    # the blocks are valid parts of a landmarks file (format 1.1)
    for key in ("image", "scale"):
        jsonschema.Draft202012Validator(LM_SCHEMA["properties"][key]).validate(b[key])
    return im, b


def _class(cfg, b):
    # the side of the profile — as the doctor states it in the annotator when the tags do not (аудит 17.11, P1-02:
    # measure takes no default)
    _, info = frame_from_input({"image": {"profile": "right", **b["image"]}, "scale": b["scale"]}, cfg)
    return info


# ------------------------------------------------------------------------------------------- DICOM: scale tags
def test_dx_pixel_spacing_equal_to_detector_step_with_magnification(cfg, tmp_path):
    """DX: PixelSpacing = ImagerPixelSpacing (the detector step, rows ≠ columns), M from (0018,1114), SID:
    pixel_spacing as is, M and D = SID / M beside it — measure divides by M itself: class B (И5), rows and columns
    each their own."""
    p = make_dicom(tmp_path / "a.dcm", pixel_spacing=[0.12, 0.1], imager_pixel_spacing=[0.12, 0.1],
                   magnification=1.1, sid=1650.0)
    _, b = _blocks(p)
    sc = b["scale"]
    assert sc["method"] == "pixel_spacing" and sc["pixel_spacing_mm"] == [0.12, 0.1]
    assert sc["imager_pixel_spacing_mm"] == [0.12, 0.1] and sc["magnification"] == pytest.approx(1.1)
    assert sc["magnification_source"] == "dicom_0018_1114"
    assert sc["source_to_midsagittal_mm"] == pytest.approx(1500.0)
    assert b["image"]["dicom_iod"] == "DX" and b["image"]["acquisition"] == "digital"
    assert "magnification_plane_vendor_defined" in b["notes"]               # Р1
    info = _class(cfg, b)
    assert info["source_class"] == "B" and info["class_rule"] == "pixel_spacing_is_detector_spacing"
    assert info["spacing_mm"]["y"] == pytest.approx(0.12 / 1.1) and info["spacing_mm"]["x"] == pytest.approx(0.1 / 1.1)


def test_detector_step_without_magnification_is_class_c(cfg, tmp_path):
    """PixelSpacing = ImagerPixelSpacing without M — class C (Ж4); ImagerPixelSpacing alone without M — C as well,
    the pixel aspect (rows / columns) from it (Ж5)."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", pixel_spacing=[0.1, 0.1], imager_pixel_spacing=[0.1, 0.1]))
    assert _class(cfg, b)["class_rule"] == "pixel_spacing_is_detector_spacing_without_magnification"
    _, b2 = _blocks(make_dicom(tmp_path / "b.dcm", imager_pixel_spacing=[0.12, 0.1]))
    assert b2["scale"]["method"] == "imager_spacing_magnification" and "magnification" not in b2["scale"]
    info = _class(cfg, b2)
    assert info["source_class"] == "C" and "imager_spacing_without_magnification" in info["flags"]
    assert info["pixel_aspect_y_over_x"] == pytest.approx(1.2)


def test_imager_spacing_with_sid_sod(cfg, tmp_path):
    """ImagerPixelSpacing (rows ≠ columns), no (0018,1114), SID and SOD: M = SID / SOD (by its definition (0018,1114)
    is the same ratio), source ``dicom_sid_sod``; each step divided by M; D = SID / M = SOD; class B."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", imager_pixel_spacing=[0.132, 0.11], sid=1650.0, sod=1500.0))
    sc = b["scale"]
    assert sc["method"] == "imager_spacing_magnification" and sc["magnification_source"] == "dicom_sid_sod"
    assert sc["magnification"] == pytest.approx(1.1) and sc["pixel_spacing_mm"] == pytest.approx([0.12, 0.1])
    assert sc["source_to_midsagittal_mm"] == pytest.approx(1500.0)
    info = _class(cfg, b)
    assert info["source_class"] == "B"
    assert info["spacing_mm"]["y"] == pytest.approx(0.12) and info["spacing_mm"]["x"] == pytest.approx(0.1)


@pytest.mark.parametrize("tags,note", [
    ({"magnification": 2.0}, "magnification_outside_ceph_range"),
    ({"magnification": 1.0}, "magnification_outside_ceph_range"),          # огляд кроку 1 (5): the detector plane
    ({"sid": 1650.0, "sod": 1650.0}, "magnification_outside_ceph_range"),
    ({"magnification": 1.1, "sid": 1650.0, "sod": 1300.0}, "magnification_tags_disagree"),   # 1.1 vs 1.27
])
def test_magnification_not_passed_on(cfg, tmp_path, tags, note):
    """M outside the ceph band of И5 (1.08–1.16; my extension to M from tags, Р1) or two magnification tags that
    disagree by more than 2 % (А1: sources disagree) — no M passed on (no D either), a note: the detector step without
    M is class C."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", pixel_spacing=[0.1, 0.1], imager_pixel_spacing=[0.1, 0.1], **tags))
    assert "magnification" not in b["scale"] and "source_to_midsagittal_mm" not in b["scale"] and note in b["notes"]
    assert "magnification_plane_vendor_defined" not in b["notes"]
    assert _class(cfg, b)["source_class"] == "C"


def test_magnification_tags_within_two_percent_and_a_negative_sid(tmp_path):
    """(0018,1114) and SID / SOD within 2 % — the tag's M; a negative SID gives no D (the block stays valid)."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", imager_pixel_spacing=[0.11, 0.11], magnification=1.1,
                              sid=1650.0, sod=1490.0))
    assert b["scale"]["magnification"] == pytest.approx(1.1) and "magnification_tags_disagree" not in b["notes"]
    _, n = _blocks(make_dicom(tmp_path / "n.dcm", imager_pixel_spacing=[0.11, 0.11], magnification=1.1,
                              sid=-1650.0))
    assert n["scale"]["magnification"] == pytest.approx(1.1) and "source_to_midsagittal_mm" not in n["scale"]


def test_cr_pixel_spacing_alone_cannot_be_determined(cfg, tmp_path):
    """CR with PixelSpacing only — none of the three tags (calibration type, ImagerPixelSpacing,
    NominalScannedPixelSpacing): class C, «calibration_tags_absent» (І1)."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", sop="CR", pixel_spacing=[0.1, 0.1]))
    assert b["image"]["dicom_iod"] == "CR" and b["scale"]["imager_pixel_spacing_mm"] is None
    assert _class(cfg, b)["class_rule"] == "calibration_tags_absent"


def test_ratio_in_the_ceph_range_and_geometry(cfg, tmp_path):
    """PixelSpacing ≠ ImagerPixelSpacing with the ratio 1.1 — class B with a flag (И5); GEOMETRY with a description —
    the type passed on, the plane not guessed from free text (note to confirm it): B «plane not named»."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", pixel_spacing=[0.1, 0.1], imager_pixel_spacing=[0.11, 0.11]))
    assert _class(cfg, b)["class_rule"] == "pixel_spacing_ratio_in_ceph_range"
    _, g = _blocks(make_dicom(tmp_path / "g.dcm", pixel_spacing=[0.1, 0.1], calibration_type="GEOMETRY",
                              calibration_description="Midsagittal plane calibration"))
    assert g["scale"]["calibration_type"] == "GEOMETRY" and "calibration_plane" not in g["scale"]
    assert "calibration_description_present" in g["notes"]
    assert _class(cfg, g)["class_rule"] == "geometry_plane_not_named"
    assert "Midsagittal" not in json.dumps(g)                      # free text is not carried


def test_scanned_film_secondary_capture(cfg, tmp_path):
    """SC, ConversionType DF (digitized film) with NominalScannedPixelSpacing = PixelSpacing: acquisition film_scan,
    the film step needs M or a ruler — class C without M (І1, З7)."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", sop="SC", conversion_type="DF", pixel_spacing=[0.085, 0.085],
                              nominal_scanned=[0.085, 0.085], bits_stored=8, bits_allocated=8))
    assert b["image"]["dicom_iod"] == "SC" and b["image"]["acquisition"] == "film_scan"
    assert b["scale"]["nominal_scanned_pixel_spacing_mm"] == [0.085, 0.085]
    assert _class(cfg, b)["class_rule"] == "pixel_spacing_is_film_spacing_without_magnification"
    _, o = _blocks(make_dicom(tmp_path / "o.dcm", sop="SC", conversion_type="WSD", bits_stored=8, bits_allocated=8))
    assert "acquisition" not in o["image"] and "acquisition_unknown" in o["notes"]


def test_pixel_aspect_ratio_tag_and_a_conflict(cfg, tmp_path):
    """No spacing: PixelAspectRatio (0028,0034) — vertical\\horizontal — gives the aspect (Ж5); spacing and the tag that
    disagree — metadata_conflict (z not shown, Ж5); rows 0.11 \\ columns 0.1 against 11 \\ 10 agree, 0.1 \\ 0.11 not."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", pixel_aspect_ratio=[11, 10]))
    assert b["image"]["pixel_aspect_y_over_x"] == pytest.approx(1.1)
    assert b["image"]["pixel_aspect_source"] == "pixel_aspect_ratio_tag" and b["scale"] == {"method": "none"}
    assert _class(cfg, b)["pixel_aspect_y_over_x"] == pytest.approx(1.1)
    _, c = _blocks(make_dicom(tmp_path / "c.dcm", pixel_spacing=[0.1, 0.11], pixel_aspect_ratio=[11, 10]))
    assert c["image"]["metadata_conflict"] is True and "pixel_aspect_sources_disagree" in c["notes"]
    _, ok = _blocks(make_dicom(tmp_path / "ok.dcm", pixel_spacing=[0.11, 0.1], pixel_aspect_ratio=[11, 10]))
    assert "metadata_conflict" not in ok["image"]


@pytest.mark.parametrize("orient,profile", [(["A", "F"], "right"), (["P", "F"], "left"), (None, None),
                                            (["L", "F"], None), (["A", "H"], None), (["P", "H"], None), (["A"], None)])
def test_profile_from_patient_orientation(tmp_path, orient, profile):
    """(0020,0020): the first value is the direction of the row axis (left to right) — A: the face to the right, P:
    to the left (the module mirrors it); the second, of the column axis (top to bottom) — F for an upright image;
    otherwise (upside down, rotated, one value) the profile is not taken — the clinician confirms it (Р4)."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", patient_orientation=orient))
    assert b["image"].get("profile") == profile
    assert ("profile_unknown" in b["notes"]) == (profile is None)
    assert ("patient_orientation_not_upright_lateral" in b["notes"]) == (orient is not None and profile is None)


def test_unparseable_numbers_are_absent_with_a_note(tmp_path):
    """A tag that is there but no number (a decimal comma «0,1») is treated as absent — with ``<field>_invalid`` so the
    clinician sees why (огляд кроку 1, 8); the meta names the field, not its value."""
    p = make_dicom(tmp_path / "a.dcm", imager_pixel_spacing=[0.11, 0.11],
                   raw={"PixelSpacing": b"0,1\\0,1", "EstimatedRadiographicMagnificationFactor": b"1,1"})
    im, b = _blocks(p)
    assert {"pixel_spacing", "magnification_0018_1114"} <= set(im.meta["invalid"])
    assert {"pixel_spacing_invalid", "magnification_0018_1114_invalid"} <= set(b["notes"])
    assert b["scale"]["method"] == "imager_spacing_magnification" and "magnification" not in b["scale"]
    assert "0,1" not in json.dumps(im.meta)


def test_dx_for_processing_is_noted(tmp_path):
    """DX «for processing» — the detector's raw data: shown, with a note (the display may be wrong)."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", sop="DX_PROC", pixel_spacing=[0.1, 0.1]))
    assert "dx_for_processing" in b["notes"] and b["image"]["dicom_iod"] == "DX"
    _, n = _blocks(make_dicom(tmp_path / "n.dcm", pixel_spacing=[0.1, 0.1]))
    assert "dx_for_processing" not in n["notes"]


# ------------------------------------------------------------------------------------- DICOM: grey levels and bits
def test_monochrome1_minimum_is_white_and_voi_lut(tmp_path):
    """MONOCHROME1: the minimum value is white; a VOI LUT sequence maps the stored values (16-bit entries) and the
    output is normalised by its bit depth; then inverted."""
    lut = [v * 16 for v in range(4096)]                                    # 12 bits → 16 bits, linear
    im = IO.read_image(make_dicom(tmp_path / "a.dcm", photometric="MONOCHROME1", voi_lut=(0, 16, lut)))
    assert im.display[0, 0] == pytest.approx(1.0) and im.display[0, -1] == pytest.approx(1.0 - 65520 / 65535, abs=1e-6)
    assert np.all(np.diff(im.display[0]) <= 1e-9) and "display_minmax_stretch" not in im.notes
    m2 = IO.read_image(make_dicom(tmp_path / "b.dcm", voi_lut=(0, 16, lut)))
    assert np.allclose(m2.display + im.display, 1.0, atol=1e-6)


def test_window_linear_as_the_standard(tmp_path):
    """Window Center / Width, LINEAR (PS3.3 C.11.2.1.2): values at and below c − 0.5 − (w − 1)/2 black, above
    c − 0.5 + (w − 1)/2 white, between linear; 12-bit unsigned."""
    px = np.array([[0, 1000, 1500, 2000, 2500, 3000, 4095]])
    im = IO.read_image(make_dicom(tmp_path / "a.dcm", rows=1, cols=7, pixels=px, window=(2000, 1001)))
    expect = np.clip(((px[0] - 1999.5) / 1000.0 + 0.5), 0.0, 1.0)
    expect[px[0] <= 1499.5] = 0.0
    assert im.display[0] == pytest.approx(expect, abs=1e-6)


def test_rescale_then_window_and_signed_16_bit(tmp_path):
    """Modality LUT first (slope / intercept), then the window in the rescaled units; signed 16-bit pixels."""
    px = np.array([[-1000, 0, 500, 1000]])
    im = IO.read_image(make_dicom(tmp_path / "a.dcm", rows=1, cols=4, pixels=px, bits_stored=16, signed=True,
                                  rescale=(2.0, 100.0), window=(1100, 2001)))
    hu = 2.0 * px[0] + 100.0                                             # −1900, 100, 1100, 2100
    expect = np.clip((hu - 1099.5) / 2000.0 + 0.5, 0.0, 1.0)
    assert im.display[0] == pytest.approx(expect, abs=1e-6)


def test_negative_rescale_slope_keeps_above_the_window_white(tmp_path):
    """огляд кроку 1 (13): slope −1, intercept 4095 — the stored 0 is 4095 after rescale, above the window: white."""
    px = np.array([[0, 4095]])
    im = IO.read_image(make_dicom(tmp_path / "a.dcm", rows=1, cols=2, pixels=px, rescale=(-1.0, 4095.0),
                                  window=(2048, 1000)))
    assert im.display[0, 0] == pytest.approx(1.0) and im.display[0, 1] == pytest.approx(0.0)


@pytest.mark.parametrize("bits,alloc", [(8, 8), (12, 16), (16, 16)])
def test_bit_depths_without_voi_are_stretched(tmp_path, bits, alloc):
    """8 / 12 / 16 bits stored: the gradient read in full (the unused high bits masked), without VOI — stretched by
    the minimum and maximum, with a note."""
    im = IO.read_image(make_dicom(tmp_path / "a.dcm", bits_stored=bits, bits_allocated=alloc))
    assert im.bits_stored == bits and im.display[0, 0] == 0.0 and im.display[0, -1] == 1.0
    assert "display_minmax_stretch" in im.notes and im.width_px == 50 and im.height_px == 40


@pytest.mark.parametrize("extra", [{"WindowCenter": 2000, "WindowWidth": 0},
                                   {"WindowCenter": 2000, "WindowWidth": 1000, "VOILUTFunction": "LOG"}])
def test_bad_window_tags_fall_back_to_a_stretch(tmp_path, extra):
    """огляд кроку 1 (3): a window pydicom refuses (width 0, an unknown function) — no exception: the min–max stretch,
    with a note (the display only; the coordinates do not depend on it)."""
    im = IO.read_image(make_dicom(tmp_path / "a.dcm", extra=extra))
    assert "display_voi_not_applied" in im.notes and "display_minmax_stretch" in im.notes
    assert im.display[0, 0] == 0.0 and im.display[0, -1] == 1.0


def test_voi_lut_8_bit_not_applied_and_a_lut_without_data(tmp_path):
    """огляд кроку 1 (4, 14): an 8-bit VOI LUT is not applied (pydicom 3.0.2 wraps its indices at 256) — the window
    when there is one, else the stretch, with a note; a VOI LUT item without LUT Data — the window, as pydicom does."""
    lut8 = [v // 16 for v in range(4096)]
    im = IO.read_image(make_dicom(tmp_path / "a.dcm", voi_lut=(0, 8, lut8)))
    assert "display_voi_lut_8bit_not_applied" in im.notes and "display_minmax_stretch" in im.notes
    assert im.display[0, -1] == 1.0 and np.all(np.diff(im.display[0]) >= -1e-9)
    w = IO.read_image(make_dicom(tmp_path / "w.dcm", voi_lut=(0, 8, lut8), window=(2048, 4096)))
    assert "display_voi_lut_8bit_not_applied" in w.notes and "display_minmax_stretch" not in w.notes
    p = make_dicom(tmp_path / "n.dcm", window=(2048, 4096))
    ds = pydicom.dcmread(p)
    item = pydicom.Dataset()
    item.add_new(0x00283002, "US", [4096, 0, 16])
    ds.VOILUTSequence = pydicom.Sequence([item])
    ds.save_as(p, enforce_file_format=True)
    n = IO.read_image(p)
    assert "display_minmax_stretch" not in n.notes and n.display.max() > 0.9


def test_presentation_lut_and_colour(tmp_path):
    """MONOCHROME2 + Presentation LUT Shape INVERSE — inverted, with a note (as MONOCHROME1 + IDENTITY is: both
    unusual); RGB — luma; PALETTE COLOR — the palette applied (a grey palette: index / 255), not the indices."""
    plain = IO.read_image(make_dicom(tmp_path / "p.dcm", window=(2048, 4096)))
    inv = IO.read_image(make_dicom(tmp_path / "i.dcm", window=(2048, 4096), presentation_lut_shape="INVERSE"))
    assert np.allclose(inv.display + plain.display, 1.0, atol=1e-6)
    assert "presentation_lut_inverse_with_monochrome2" in inv.notes
    m1 = IO.read_image(make_dicom(tmp_path / "m1.dcm", window=(2048, 4096), photometric="MONOCHROME1",
                                  presentation_lut_shape="IDENTITY"))
    assert np.allclose(m1.display, inv.display) and "presentation_lut_identity_with_monochrome1" in m1.notes
    rgb = IO.read_image(make_dicom(tmp_path / "rgb.dcm", sop="SC", samples=3, photometric="RGB", bits_stored=8,
                                   bits_allocated=8))
    assert "color_converted_to_gray" in rgb.notes and rgb.display.shape == (40, 50)
    idx = np.tile(np.arange(50, dtype=np.int64) * 5, (40, 1))                  # 0 … 245
    pal = IO.read_image(make_dicom(tmp_path / "pal.dcm", sop="SC", photometric="PALETTE COLOR", bits_stored=8,
                                   bits_allocated=8, pixels=idx, palette=[v * 257 for v in range(256)]))
    assert pal.display[0] == pytest.approx(idx[0] / 255.0, abs=1e-6)


def test_compressed_transfer_syntaxes(tmp_path):
    """огляд кроку 1 (7): RLE (pydicom) and JPEG Baseline (Pillow) are decoded — the lossy one noted, the syntax in the
    meta; a syntax without a decoder (JPEG Lossless SV1) — the coded error naming it."""
    from pydicom.encaps import encapsulate
    from pydicom.uid import JPEGBaseline8Bit, JPEGLosslessSV1, RLELossless

    p = make_dicom(tmp_path / "rle.dcm", pixel_spacing=[0.1, 0.1])
    ds = pydicom.dcmread(p)
    ds.compress(RLELossless, encoding_plugin="pydicom")
    ds.save_as(p, enforce_file_format=True)
    r = IO.read_image(p)
    assert r.meta["transfer_syntax_uid"] == RLELossless and "lossy_compression" not in r.notes
    assert r.display[0, 0] == 0.0 and r.display[0, -1] == 1.0
    a = np.tile(np.linspace(0, 255, 50), (40, 1)).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, format="JPEG", quality=95)
    p = make_dicom(tmp_path / "jpg.dcm", bits_stored=8, bits_allocated=8, pixel_spacing=[0.1, 0.1])
    ds = pydicom.dcmread(p)
    ds.PixelData = encapsulate([buf.getvalue()])
    ds["PixelData"].VR = "OB"
    ds.file_meta.TransferSyntaxUID = JPEGBaseline8Bit
    ds.save_as(p, enforce_file_format=True)
    j = IO.read_image(p)
    assert "lossy_compression" in j.notes and j.display.shape == (40, 50)
    p = make_dicom(tmp_path / "jll.dcm", pixel_spacing=[0.1, 0.1])
    ds = pydicom.dcmread(p)
    ds.PixelData = encapsulate([b"\xff\xd8garbage\xff\xd9"])
    ds["PixelData"].VR = "OB"
    ds.file_meta.TransferSyntaxUID = JPEGLosslessSV1
    ds.save_as(p, enforce_file_format=True)
    with pytest.raises(IO.ImageReadError) as e:
        IO.read_image(p)
    assert e.value.code == "dicom_pixels_not_decoded" and JPEGLosslessSV1 in str(e.value)


def test_dicom_read_errors(tmp_path):
    """Several frames, no pixel data, an unknown format, truncated pixel data, a file that is not there — an error with
    a code, no path in the message; a DICOM without the Part-10 preamble (.dcm) is read, and so is a raw dataset
    without the file meta group (огляд кроку 1, 6)."""
    with pytest.raises(IO.ImageReadError) as e:
        IO.read_image(make_dicom(tmp_path / "mf.dcm", sop="SC_MF", frames=2))
    assert e.value.code == "dicom_multiframe"
    with pytest.raises(IO.ImageReadError) as e:
        IO.read_image(make_dicom(tmp_path / "np.dcm", with_pixels=False))
    assert e.value.code == "dicom_no_pixels"
    (tmp_path / "x.bin").write_bytes(b"not an image at all")
    with pytest.raises(IO.ImageReadError) as e:
        IO.read_image(tmp_path / "x.bin")
    assert e.value.code == "format_unknown"
    with pytest.raises(IO.ImageReadError) as e:
        IO.read_image(make_dicom(tmp_path / "t.dcm", pixel_bytes=b"\x00" * 100))
    assert e.value.code == "dicom_pixels_unreadable"
    with pytest.raises(IO.ImageReadError) as e:
        IO.read_image(tmp_path / "Testenko_card_123.dcm")
    assert e.value.code == "file_unreadable" and "Testenko" not in str(e.value)
    raw = make_dicom(tmp_path / "raw.dcm", preamble=False)
    assert raw.read_bytes()[128:132] != b"DICM" and IO.read_image(raw).format == "dicom"
    bare = make_dicom(tmp_path / "bare.dcm", file_meta=False, pixel_spacing=[0.1, 0.1])
    assert bare.read_bytes()[:2] != b"\x02\x00"                         # no group 0002 at the start
    im = IO.read_image(bare)
    assert im.width_px == 50 and im.display[0, -1] == 1.0


def test_no_identifier_leaves_the_reader(tmp_path):
    """The synthetic file carries a name, an ID, a date, an institution, a device serial number and a manufacturer with
    a person's name in it: none of them is in the notes or the blocks; ``meta`` holds only the whitelisted technical
    tags (serial: present or not; the manufacturer and model — free text — in ``meta`` only, for the device profile)."""
    p = make_dicom(tmp_path / "a.dcm", pixel_spacing=[0.1, 0.1], serial=FAKE_SERIAL,
                   manufacturer="Dr Testenko Dental", model="Ceph 1", burned_in="YES",
                   extra={"OtherPatientIDs": "ZZ-1", "ImageComments": "Testenko 1980", "StationName": "Testova",
                          "PixelSpacingCalibrationDescription": "by Testenko 2026"})
    im, b = _blocks(p)
    allowed = set(IO.DICOM_TECH.values()) | set(IO.DICOM_PRESENCE.values()) | {"iod", "transfer_syntax_uid", "invalid"}
    assert set(im.meta) <= allowed and im.meta["device_serial_present"] is True
    text = json.dumps({"blocks": b, "notes": im.notes}, ensure_ascii=False)
    meta_text = json.dumps(im.meta, ensure_ascii=False)
    for s in (FAKE_NAME, FAKE_ID, FAKE_SERIAL, "20260101", "Testova", "ZZ-1", "1980", "Testenko"):
        assert s not in text
    for s in (FAKE_NAME, FAKE_ID, FAKE_SERIAL, "20260101", "Testova", "ZZ-1", "1980", "by Testenko"):
        assert s not in meta_text
    assert "burned_in_annotation" in b["notes"]                  # for the de-identification step (Р3)
    assert im.sha256 == hashlib.sha256(p.read_bytes()).hexdigest() == b["image"]["sha256"]


# all the scale tags of DICOM against each other (огляд кроку 1: «all combinations» was ~10 cases): every block valid
_PS = [None, [0.1, 0.1], [0.1, 0.12]]
_IPS = [None, [0.11, 0.11], [0.1, 0.1], [0.11, 0.132]]
_SWEEP = list(itertools.product(_PS, _IPS, [None, [0.11, 0.11]], [None, "GEOMETRY", "FIDUCIAL"], [None, 1.1],
                                [(None, None), (1650.0, 1500.0)], ["DX", "CR", "SC"]))


def test_every_combination_of_scale_tags_gives_valid_blocks(cfg, tmp_path):
    """864 combinations of PixelSpacing, ImagerPixelSpacing, NominalScannedPixelSpacing, calibration type, M, SID / SOD
    and the SOP class: the blocks are valid parts of a landmarks file and measure takes every one; mm (class B) only
    where a source of the mid-sagittal step is there — a calibration type, M, or PixelSpacing beside a detector / film
    step in the ratio band."""
    seen = set()
    for ps, ips, nsps, ct, mag, (sid, sod), sop in _SWEEP:
        p = make_dicom(tmp_path / "s.dcm", sop=sop, pixel_spacing=ps, imager_pixel_spacing=ips, nominal_scanned=nsps,
                       calibration_type=ct, magnification=mag, sid=sid, sod=sod, identifiers=False,
                       conversion_type="DF" if sop == "SC" else None, bits_stored=8 if sop == "SC" else 12,
                       bits_allocated=8 if sop == "SC" else 16)
        _, b = _blocks(p)
        info = _class(cfg, b)
        seen.add((info["source_class"], info["class_rule"]))
        if info["source_class"] in ("A", "B"):
            assert ct is not None or mag is not None or sid is not None or (ps and (ips or nsps))
    assert len(_SWEEP) == 864 and {c_ for c_, _ in seen} == {"B", "C"}


# ------------------------------------------------------------------------------------------------------- rasters
def _with_png_chunk(png: bytes, ctype: bytes, data: bytes) -> bytes:
    """A chunk inserted right after IHDR (Pillow writes no pHYs with the unit unknown)."""
    at = 8 + 4 + 4 + 13 + 4
    chunk = len(data).to_bytes(4, "big") + ctype + data + zlib.crc32(ctype + data).to_bytes(4, "big")
    return png[:at] + chunk + png[at:]


def test_png_8_bit_with_dpi_and_with_aspect_only(cfg, tmp_path):
    """PNG pHYs in pixels per metre — the DPI method (class C, «dpi_tags»: only the pixel aspect, Ж5); pHYs with the
    unit unknown — the aspect alone (``png_phys``), no scale."""
    a = (np.arange(60 * 80) % 256).reshape(60, 80).astype(np.uint8)
    Image.fromarray(a).save(tmp_path / "a.png", dpi=(300, 150))
    _, b = _blocks(tmp_path / "a.png")
    assert b["scale"]["method"] == "dpi" and b["image"]["pixel_aspect_source"] == "png_phys"
    assert b["image"]["pixel_aspect_y_over_x"] == pytest.approx(2.0, rel=1e-3)
    info = _class(cfg, b)
    assert info["class_rule"] == "dpi_tags" and info["pixel_aspect_y_over_x"] == pytest.approx(2.0, rel=1e-3)
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, format="PNG")
    (tmp_path / "b.png").write_bytes(_with_png_chunk(buf.getvalue(), b"pHYs",
                                                     (10).to_bytes(4, "big") + (11).to_bytes(4, "big") + b"\x00"))
    _, b2 = _blocks(tmp_path / "b.png")
    assert b2["scale"] == {"method": "none"} and b2["image"]["pixel_aspect_y_over_x"] == pytest.approx(10 / 11)
    assert "acquisition_unknown" in b2["notes"] and "profile_unknown" in b2["notes"]


def test_tiff_16_bit_resolution(tmp_path):
    """TIFF 16-bit: read in full and stretched for display; XResolution / YResolution in inches → the aspect."""
    a = np.linspace(0, 4095, 30 * 40).reshape(30, 40).astype(np.uint16)
    Image.fromarray(a).save(tmp_path / "a.tif", dpi=(254, 127))
    im, b = _blocks(tmp_path / "a.tif")
    assert im.bits_stored == 16 and im.display.min() == 0.0 and im.display.max() == 1.0
    assert b["image"]["pixel_aspect_source"] == "tiff_resolution"
    assert b["image"]["pixel_aspect_y_over_x"] == pytest.approx(2.0)
    assert b["scale"]["pixel_spacing_mm"] == pytest.approx([25.4 / 127, 25.4 / 254])


@pytest.mark.parametrize("fmt", ["TIFF", "JPEG", "PNG"])
def test_quarter_turn_orientation_swaps_the_axes(tmp_path, fmt):
    """огляд кроку 1 (1): Orientation 6 (a quarter turn) with 254 × 127 dpi on a 30 × 40 image — shown 40 × 30 turned
    (width 30, height 40), the densities swapped: rows 0.1 mm, columns 0.2 mm, y / x 0.5 — for a TIFF too, which Pillow
    turns itself while reading (and drops the tag)."""
    a = np.zeros((30, 40), dtype=np.uint8)
    a[:, :20] = 200
    im0 = Image.fromarray(a)
    ex = im0.getexif()
    ex[0x0112] = 6
    path = tmp_path / f"a.{fmt.lower()}"
    im0.save(path, format=fmt, exif=ex.tobytes(), dpi=(254, 127))
    im, b = _blocks(path)
    assert (im.width_px, im.height_px) == (30, 40) and "exif_orientation_applied" in im.notes
    assert b["image"]["pixel_aspect_y_over_x"] == pytest.approx(0.5)
    assert b["scale"]["pixel_spacing_mm"] == pytest.approx([0.1, 0.2])


def test_jpeg_without_jfif_has_no_density(cfg, tmp_path):
    """огляд кроку 1 (2): a JPEG without a JFIF segment (camera-style: EXIF only) — Pillow would report EXIF XResolution
    for both axes or 72; that is not the file's density: no aspect source, so measure assumes 1 : 1 WITH its flag."""
    a = np.full((20, 30), 120, dtype=np.uint8)
    im0 = Image.fromarray(a)
    ex = im0.getexif()
    ex[0x011A], ex[0x011B], ex[0x0128] = 300, 150, 2
    buf = io.BytesIO()
    im0.save(buf, format="JPEG", exif=ex.tobytes())
    data = buf.getvalue()
    i = data.find(b"\xff\xe0")                                        # drop the APP0 (JFIF) segment
    if i >= 0:
        n_ = int.from_bytes(data[i + 2:i + 4], "big")
        data = data[:i] + data[i + 2 + n_:]
    (tmp_path / "c.jpg").write_bytes(data)
    assert "jfif_density" not in Image.open(tmp_path / "c.jpg").info
    _, b = _blocks(tmp_path / "c.jpg")
    assert "pixel_aspect_source" not in b["image"] and "pixel_aspect_unknown" in b["notes"]
    assert "pixel_aspect_assumed_square" in _class(cfg, b)["flags"]


def test_jpeg_exif_orientation_and_bmp(tmp_path):
    """JPEG with EXIF Orientation 6 (a quarter turn): the image as the clinician sees it (width and height swapped,
    the densities too); BMP pixels per metre; RGB — grey for display, with a note; Orientation 9 — invalid, nothing
    turned."""
    a = np.zeros((20, 30, 3), dtype=np.uint8)
    a[..., 0] = 200
    im0 = Image.fromarray(a)
    ex = im0.getexif()
    ex[0x0112] = 6
    buf = io.BytesIO()
    im0.save(buf, format="JPEG", exif=ex.tobytes(), dpi=(100, 200))
    (tmp_path / "a.jpg").write_bytes(buf.getvalue())
    im, b = _blocks(tmp_path / "a.jpg")
    assert (im.width_px, im.height_px) == (20, 30) and "exif_orientation_applied" in im.notes
    assert "color_converted_to_gray" in im.notes
    assert b["image"]["pixel_aspect_y_over_x"] == pytest.approx(200 / 100)      # the axes swapped
    ex[0x0112] = 9
    buf = io.BytesIO()
    im0.save(buf, format="JPEG", exif=ex.tobytes())
    (tmp_path / "n.jpg").write_bytes(buf.getvalue())
    n = IO.read_image(tmp_path / "n.jpg")
    assert (n.width_px, n.height_px) == (30, 20) and "exif_orientation_invalid" in n.notes
    assert "exif_orientation_applied" not in n.notes
    Image.fromarray(a[..., 0]).save(tmp_path / "b.bmp", dpi=(96, 96))
    _, bb = _blocks(tmp_path / "b.bmp")
    assert bb["image"]["pixel_aspect_source"] == "bmp_resolution"
    assert bb["image"]["pixel_aspect_y_over_x"] == pytest.approx(1.0, rel=1e-2)


def test_raster_without_density(cfg, tmp_path):
    """No density at all — no scale, the aspect unknown (measure assumes 1 : 1 with a flag, Ж5)."""
    Image.fromarray(np.zeros((10, 10), dtype=np.uint8)).save(tmp_path / "a.png")
    _, b = _blocks(tmp_path / "a.png")
    assert b["scale"] == {"method": "none"} and "pixel_aspect_unknown" in b["notes"]
    assert "pixel_aspect_assumed_square" in _class(cfg, b)["flags"]


def test_raster_frames_and_errors(tmp_path):
    """огляд кроку 1 (18): a TIFF with a thumbnail page — its largest page, with a note (thumbnail first or last); an
    MPO (a JPEG with a preview) — the primary image; an animated PNG — an error; a truncated PNG — ``raster_unreadable``."""
    big = Image.fromarray(np.full((40, 60), 100, dtype=np.uint8))
    thumb = Image.fromarray(np.full((4, 6), 100, dtype=np.uint8))
    big.save(tmp_path / "a.tif", save_all=True, append_images=[thumb])
    thumb.save(tmp_path / "b.tif", save_all=True, append_images=[big])
    for name in ("a.tif", "b.tif"):
        im = IO.read_image(tmp_path / name)
        assert (im.width_px, im.height_px) == (60, 40) and "raster_extra_frames_ignored" in im.notes
    big.convert("RGB").save(tmp_path / "c.mpo", format="MPO", save_all=True, append_images=[thumb.convert("RGB")])
    mpo = IO.read_image(tmp_path / "c.mpo")
    assert (mpo.width_px, mpo.height_px) == (60, 40) and "raster_extra_frames_ignored" in mpo.notes
    big.save(tmp_path / "d.png", save_all=True, append_images=[big.point(lambda v: 255 - v)])
    with pytest.raises(IO.ImageReadError) as e:
        IO.read_image(tmp_path / "d.png")
    assert e.value.code == "raster_multiframe"
    buf = io.BytesIO()
    big.save(buf, format="PNG")
    (tmp_path / "e.png").write_bytes(buf.getvalue()[:60])
    with pytest.raises(IO.ImageReadError) as e:
        IO.read_image(tmp_path / "e.png")
    assert e.value.code == "raster_unreadable"


def test_format_1_0_does_not_take_the_new_sources():
    """огляд кроку 1 (21): ``png_phys``, ``bmp_resolution``, ``dicom_sid_sod`` are values of format 1.1 — a file that
    says 1.0 and uses one is invalid; the same file as 1.1 is valid."""
    from dentalceph.phantoms import tracing_to_input, typical_tracing

    doc = tracing_to_input(typical_tracing())
    doc["image"].update(pixel_aspect_y_over_x=1.0, pixel_aspect_source="png_phys")
    v = jsonschema.Draft202012Validator(LM_SCHEMA)
    assert doc["version"] == "1.0" and not v.is_valid(doc)
    doc["version"] = "1.1"
    assert v.is_valid(doc)
