"""Синтетичні DICOM для тестів етапу 2 (рішення 30.10: «синтетичні DICOM (pydicom) на всі комбінації тегів,
MONOCHROME1, VOI LUT, 8/12/16 біт, вшитий текст, профіль ліворуч»).  Жодного реального знімка: пікселі — градієнт або
задана матриця, «ідентифікатори» — вигадані рядки, щоб перевірити, що їх не видно ніде у виводі."""

from __future__ import annotations

import numpy as np
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import (ComputedRadiographyImageStorage, DigitalXRayImageStorageForPresentation,
                         DigitalXRayImageStorageForProcessing, ExplicitVRLittleEndian,
                         MultiFrameGrayscaleWordSecondaryCaptureImageStorage, SecondaryCaptureImageStorage,
                         generate_uid)

SOP = {"DX": DigitalXRayImageStorageForPresentation, "DX_PROC": DigitalXRayImageStorageForProcessing,
       "CR": ComputedRadiographyImageStorage, "SC": SecondaryCaptureImageStorage,
       "SC_MF": MultiFrameGrayscaleWordSecondaryCaptureImageStorage}
FAKE_NAME = "Testenko^Ivanna"           # вигадане ім'я — не має з'явитися у виводі
FAKE_ID = "ZZ-998877"
FAKE_SERIAL = "SN-000123"


def gradient(rows: int, cols: int, bits: int, signed: bool = False) -> np.ndarray:
    """Горизонтальний градієнт від мінімуму до максимуму збережених значень."""
    lo, hi = (-(2 ** (bits - 1)), 2 ** (bits - 1) - 1) if signed else (0, 2 ** bits - 1)
    row = np.round(np.linspace(lo, hi, cols)).astype(np.int64)
    return np.tile(row, (rows, 1))


def make_dicom(path, *, sop="DX", rows=40, cols=50, bits_stored=12, bits_allocated=16, signed=False,
               photometric="MONOCHROME2", pixels=None, frames=1, preamble=True, with_pixels=True,
               pixel_spacing=None, imager_pixel_spacing=None, nominal_scanned=None, calibration_type=None,
               calibration_description=None, magnification=None, sid=None, sod=None, pixel_aspect_ratio=None,
               patient_orientation=None, window=None, voi_lut=None, rescale=None, presentation_lut_shape=None,
               conversion_type=None, burned_in=None, manufacturer=None, model=None, serial=None, identifiers=True,
               samples=1, palette=None, extra=None, raw=None, file_meta=True, pixel_bytes=None):
    """Записати синтетичний DICOM (Part 10 з преамбулою або без; ``file_meta=False`` — сирий набір без групи 0002) і
    повернути шлях.  ``samples=3`` — RGB; ``palette`` — 16-бітні записи сірої палітри (PALETTE COLOR); ``extra`` —
    інші атрибути за ключовими словами; ``raw`` — {ключове слово: байти} як є, без перевірки VR (хибні значення, яких
    pydicom не присвоїть, — десяткова кома тощо); ``pixel_bytes`` — сирі байти PixelData (обрізані тощо)."""
    ds = Dataset()
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = SOP[sop]
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.file_meta = meta
    ds.SOPClassUID = SOP[sop]
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.Modality = {"DX": "DX", "DX_PROC": "DX", "CR": "CR"}.get(sop, "OT")
    if identifiers:                                     # вигадані ідентифікатори: перевірка білого списку
        ds.PatientName = FAKE_NAME
        ds.PatientID = FAKE_ID
        ds.StudyDate = "20260101"
        ds.InstitutionName = "Clinic Testova"
    ds.Rows, ds.Columns = rows, cols
    ds.SamplesPerPixel = samples
    if samples == 3:
        ds.PlanarConfiguration = 0
    ds.PhotometricInterpretation = photometric
    ds.BitsAllocated = bits_allocated
    ds.BitsStored = bits_stored
    ds.HighBit = bits_stored - 1
    ds.PixelRepresentation = 1 if signed else 0
    if frames > 1:
        ds.NumberOfFrames = frames
    opt = {"PixelSpacing": pixel_spacing, "ImagerPixelSpacing": imager_pixel_spacing,
           "NominalScannedPixelSpacing": nominal_scanned, "PixelSpacingCalibrationType": calibration_type,
           "PixelSpacingCalibrationDescription": calibration_description,
           "EstimatedRadiographicMagnificationFactor": magnification, "DistanceSourceToDetector": sid,
           "DistanceSourceToPatient": sod, "PixelAspectRatio": pixel_aspect_ratio,
           "PatientOrientation": patient_orientation, "PresentationLUTShape": presentation_lut_shape,
           "ConversionType": conversion_type, "BurnedInAnnotation": burned_in, "Manufacturer": manufacturer,
           "ManufacturerModelName": model, "DeviceSerialNumber": serial}
    for kw, v in opt.items():
        if v is not None:
            setattr(ds, kw, v)
    if window is not None:
        ds.WindowCenter, ds.WindowWidth = window
    if rescale is not None:
        ds.RescaleSlope, ds.RescaleIntercept = rescale
        ds.RescaleType = "US"
    if palette is not None:                             # the same 16-bit entries for R, G and B: a grey palette
        for c_ in ("Red", "Green", "Blue"):
            ds.add_new(f"{c_}PaletteColorLookupTableDescriptor", "US", [len(palette), 0, 16])
            ds.add_new(f"{c_}PaletteColorLookupTableData", "OW", np.asarray(palette, np.uint16).tobytes())
    for kw, v in (extra or {}).items():
        setattr(ds, kw, v)
    for kw, v in (raw or {}).items():
        from pydicom.datadict import dictionary_VR, tag_for_keyword
        from pydicom.dataelem import RawDataElement
        from pydicom.tag import Tag

        t_ = Tag(tag_for_keyword(kw))
        v = v + b" " * (len(v) % 2)                     # even length
        ds[t_] = RawDataElement(t_, dictionary_VR(t_), len(v), v, 0, False, True)
    if voi_lut is not None:                             # (first mapped value, LUT bits, entries)
        first, lut_bits, entries = voi_lut
        item = Dataset()
        item.add_new(0x00283002, "US", [len(entries), first, lut_bits])        # LUT Descriptor
        item.add_new(0x00283006, "US", [int(x) for x in entries])              # LUT Data
        ds.VOILUTSequence = Sequence([item])
    if pixel_bytes is not None:
        ds.PixelData = pixel_bytes
    elif with_pixels:
        arr = gradient(rows, cols, bits_stored, signed) if pixels is None else np.asarray(pixels)
        if samples == 3 and arr.ndim == 2:
            arr = np.stack([arr, arr // 2, arr // 4], axis=-1)
        if frames > 1:
            arr = np.stack([arr] * frames)
        dt = {(8, False): np.uint8, (16, False): np.uint16, (16, True): np.int16}[(bits_allocated, signed)]
        ds.PixelData = arr.astype(dt).tobytes()
    if not file_meta:
        del ds.file_meta
        ds.save_as(path, implicit_vr=True, little_endian=True, enforce_file_format=False)
        return path
    ds.save_as(path, enforce_file_format=preamble)
    return path
