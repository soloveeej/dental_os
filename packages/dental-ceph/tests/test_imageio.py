"""Етап 2, крок 1: читання знімка (DICOM DX / CR / SC, TIFF, PNG, JPEG, BMP) і блоки ``image`` / ``scale`` файлу
точок з метаданих — на синтетичних файлах (рішення 30.10).  Класи масштабу вирішує measure (З6, И5, І1); тут —
що теги перенесено так, що measure дає правильний клас, і що жодного ідентифікатора у виводі немає."""

import hashlib
import io
import zlib
import json
from pathlib import Path

import jsonschema
import numpy as np
import pytest
from PIL import Image

from dentalceph import imageio as IO
from dentalceph.measure import frame_from_input
from dicom_synth import FAKE_ID, FAKE_NAME, FAKE_SERIAL, make_dicom

LM_SCHEMA = json.loads((Path(IO.__file__).parent / "schema" / "landmarks.schema.json").read_text(encoding="utf-8"))


def _blocks(path):
    im = IO.read_image(path)
    b = IO.input_blocks(im)
    # the blocks are valid parts of a landmarks file (format 1.1)
    for key in ("image", "scale"):
        jsonschema.Draft202012Validator(LM_SCHEMA["properties"][key]).validate(b[key])
    return im, b


def _class(cfg, b):
    _, info = frame_from_input({"image": b["image"], "scale": b["scale"]}, cfg)
    return info


# ------------------------------------------------------------------------------------------- DICOM: scale tags
def test_dx_pixel_spacing_equal_to_detector_step_with_magnification(cfg, tmp_path):
    """DX: PixelSpacing = ImagerPixelSpacing (the detector step), M from (0018,1114), SID: pixel_spacing as is, M and
    D = SID / M beside it — measure divides by M itself: class B (И5)."""
    p = make_dicom(tmp_path / "a.dcm", pixel_spacing=[0.1, 0.1], imager_pixel_spacing=[0.1, 0.1], magnification=1.1,
                   sid=1650.0)
    _, b = _blocks(p)
    sc = b["scale"]
    assert sc["method"] == "pixel_spacing" and sc["pixel_spacing_mm"] == [0.1, 0.1]
    assert sc["imager_pixel_spacing_mm"] == [0.1, 0.1] and sc["magnification"] == pytest.approx(1.1)
    assert sc["magnification_source"] == "dicom_0018_1114"
    assert sc["source_to_midsagittal_mm"] == pytest.approx(1500.0)
    assert b["image"]["dicom_iod"] == "DX" and b["image"]["acquisition"] == "digital"
    assert "magnification_plane_vendor_defined" in b["notes"]               # Р1
    info = _class(cfg, b)
    assert info["source_class"] == "B" and info["class_rule"] == "pixel_spacing_is_detector_spacing"
    assert info["spacing_mm"]["x"] == pytest.approx(0.1 / 1.1)


def test_detector_step_without_magnification_is_class_c(cfg, tmp_path):
    """PixelSpacing = ImagerPixelSpacing without M — class C (Ж4); ImagerPixelSpacing alone without M — C as well,
    the pixel aspect from it (Ж5)."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", pixel_spacing=[0.1, 0.1], imager_pixel_spacing=[0.1, 0.1]))
    assert _class(cfg, b)["class_rule"] == "pixel_spacing_is_detector_spacing_without_magnification"
    _, b2 = _blocks(make_dicom(tmp_path / "b.dcm", imager_pixel_spacing=[0.12, 0.1]))
    assert b2["scale"]["method"] == "imager_spacing_magnification" and "magnification" not in b2["scale"]
    info = _class(cfg, b2)
    assert info["source_class"] == "C" and "imager_spacing_without_magnification" in info["flags"]
    assert info["pixel_aspect_y_over_x"] == pytest.approx(1.2)


def test_imager_spacing_with_sid_sod(cfg, tmp_path):
    """ImagerPixelSpacing, no (0018,1114), SID and SOD: M = SID / SOD (by its definition (0018,1114) is the same
    ratio), source ``dicom_sid_sod``; the spacing divided by M; D = SID / M = SOD; class B."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", imager_pixel_spacing=[0.11, 0.11], sid=1650.0, sod=1500.0))
    sc = b["scale"]
    assert sc["method"] == "imager_spacing_magnification" and sc["magnification_source"] == "dicom_sid_sod"
    assert sc["magnification"] == pytest.approx(1.1) and sc["pixel_spacing_mm"] == pytest.approx([0.1, 0.1])
    assert sc["source_to_midsagittal_mm"] == pytest.approx(1500.0)
    info = _class(cfg, b)
    assert info["source_class"] == "B" and info["spacing_mm"]["y"] == pytest.approx(0.1)


def test_magnification_outside_the_range_is_dropped(cfg, tmp_path):
    """M outside 1.0–1.3 (the range of the input format) is not passed on — a note, and the class as without M."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", imager_pixel_spacing=[0.1, 0.1], magnification=2.0))
    assert "magnification" not in b["scale"] and "magnification_out_of_range" in b["notes"]
    assert _class(cfg, b)["source_class"] == "C"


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
    """No spacing: PixelAspectRatio (0028,0034) gives the aspect (Ж5); spacing and the tag that disagree —
    metadata_conflict (z not shown, Ж5)."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", pixel_aspect_ratio=[11, 10]))
    assert b["image"]["pixel_aspect_y_over_x"] == pytest.approx(1.1)
    assert b["image"]["pixel_aspect_source"] == "pixel_aspect_ratio_tag" and b["scale"] == {"method": "none"}
    assert _class(cfg, b)["pixel_aspect_y_over_x"] == pytest.approx(1.1)
    _, c = _blocks(make_dicom(tmp_path / "c.dcm", pixel_spacing=[0.1, 0.1], pixel_aspect_ratio=[11, 10]))
    assert c["image"]["metadata_conflict"] is True and "pixel_aspect_sources_disagree" in c["notes"]
    _, ok = _blocks(make_dicom(tmp_path / "ok.dcm", pixel_spacing=[0.1, 0.1], pixel_aspect_ratio=[1, 1]))
    assert "metadata_conflict" not in ok["image"]


@pytest.mark.parametrize("orient,profile", [(["A", "F"], "right"), (["P", "F"], "left"), (None, None),
                                            (["L", "F"], None)])
def test_profile_from_patient_orientation(tmp_path, orient, profile):
    """(0020,0020): the first value is the direction of the row axis (left to right) — A: the face to the right, P:
    to the left (the module mirrors it); otherwise unknown — the clinician confirms it (Р4)."""
    _, b = _blocks(make_dicom(tmp_path / "a.dcm", patient_orientation=orient))
    assert b["image"].get("profile") == profile
    assert ("profile_unknown" in b["notes"]) == (profile is None)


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


@pytest.mark.parametrize("bits,alloc", [(8, 8), (12, 16), (16, 16)])
def test_bit_depths_without_voi_are_stretched(tmp_path, bits, alloc):
    """8 / 12 / 16 bits stored: the gradient read in full (the unused high bits masked), without VOI — stretched by
    the minimum and maximum, with a note."""
    im = IO.read_image(make_dicom(tmp_path / "a.dcm", bits_stored=bits, bits_allocated=alloc))
    assert im.bits_stored == bits and im.display[0, 0] == 0.0 and im.display[0, -1] == 1.0
    assert "display_minmax_stretch" in im.notes and im.width_px == 50 and im.height_px == 40


def test_dicom_read_errors(tmp_path):
    """Several frames, no pixel data, an unknown format — an error with a code, not a silent substitute; a DICOM
    without the Part-10 preamble (.dcm) is read."""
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
    raw = make_dicom(tmp_path / "raw.dcm", preamble=False)
    assert raw.read_bytes()[128:132] != b"DICM" and IO.read_image(raw).format == "dicom"


def test_no_identifier_leaves_the_reader(tmp_path):
    """The synthetic file carries a name, an ID, a date, an institution and a device serial number: none of them is
    in ``meta``, the notes or the blocks — only the whitelisted technical tags (serial: present or not)."""
    p = make_dicom(tmp_path / "a.dcm", pixel_spacing=[0.1, 0.1], serial=FAKE_SERIAL, manufacturer="Vendor",
                   model="Ceph 1", burned_in="YES")
    im, b = _blocks(p)
    allowed = set(IO.DICOM_TECH.values()) | set(IO.DICOM_PRESENCE.values()) | {"iod"}
    assert set(im.meta) <= allowed and im.meta["device_serial_present"] is True
    text = json.dumps({"meta": im.meta, "blocks": b, "notes": im.notes}, ensure_ascii=False)
    for s in (FAKE_NAME, FAKE_ID, FAKE_SERIAL, "20260101", "Testova"):
        assert s not in text
    assert "burned_in_annotation" in b["notes"]                  # for the de-identification step (Р3)
    assert im.sha256 == hashlib.sha256(p.read_bytes()).hexdigest() == b["image"]["sha256"]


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


def test_jpeg_exif_orientation_and_bmp(tmp_path):
    """JPEG with EXIF Orientation 6 (a quarter turn): the image as the clinician sees it (width and height swapped,
    the densities too); BMP pixels per metre; RGB — grey for display, with a note."""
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
