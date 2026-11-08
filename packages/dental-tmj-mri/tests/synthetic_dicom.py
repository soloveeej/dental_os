"""SYNTHETIC DICOM generator for unit tests. No real patient data anywhere.

Vendor "conventions" here are approximations built from the DICOM standard's defined terms
(ScanningSequence, ScanOptions, ImageType, Enhanced MR functional groups). They test the
logic, not a vendor's exact behaviour; real-header tests use files shipped with pydicom and
nibabel, and the stage-0 gate is re-run on the external datasets when they arrive.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from pydicom.dataset import Dataset, FileDataset, FileMetaDataset
from pydicom.sequence import Sequence
from pydicom.uid import ExplicitVRLittleEndian, generate_uid

MR = "1.2.840.10008.5.1.4.1.1.4"
ENHANCED_MR = "1.2.840.10008.5.1.4.1.1.4.1"


def oblique_sagittal_iop(side: str, tilt_deg: float = 20.0) -> tuple[list[float], list[float]]:
    """Row/column direction cosines of an oblique-sagittal slice (rows -> anterior, columns -> inferior)."""
    t = math.radians(tilt_deg)
    sign = 1.0 if side == "R" else -1.0
    normal = np.array([math.cos(t), sign * math.sin(t), 0.0])
    col = np.array([0.0, 0.0, -1.0])                      # down the image = inferior
    row = np.cross(col, normal)                            # completes a right-handed frame
    if row[1] > 0:                                         # make rows run anterior (-y)
        row = -row
    return [round(float(v), 6) for v in row], [round(float(v), 6) for v in col]


def coronal_iop() -> tuple[list[float], list[float]]:
    return [1.0, 0.0, 0.0], [0.0, 0.0, -1.0]


def axial_iop() -> tuple[list[float], list[float]]:
    return [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]


@dataclass
class SeriesSpec:
    description: str | None
    joint_x: float = -50.0                   # LPS: right joint has negative x
    joint_y: float = 0.0                     # LPS y of the slab centre (another visit: other scanner coordinates)
    side_tag: str | None = None
    plane: str = "oblique_sagittal"          # oblique_sagittal | sagittal | coronal | axial | localizer
    tilt_deg: float = 20.0
    manufacturer: str = "SIEMENS"
    model: str = "SYNTHETIC-3T"
    field_T: float | str = 3.0
    scanning_sequence: str = "SE"
    sequence_variant: str = "SK\\SP\\OSP"
    scan_options: str = "PFP"
    mr_type: str = "2D"
    tr: float | None = 2500.0
    te: float | None = 30.0
    ti: float | None = None
    etl: int = 7
    n_slices: int = 7
    slice_gap_mm: float = 3.0
    rows: int = 32
    cols: int = 32
    pixel_mm: float = 0.5
    thickness_mm: float = 3.0
    acq_time: str | None = "101500"
    series_number: int = 1
    image_type: str = "ORIGINAL\\PRIMARY\\M\\ND"
    enhanced: bool = False
    spectral_suppression: str | None = None   # enhanced only
    bilateral_second_x: float | None = None   # second slab in the same series
    echo_times: list[float] | None = None      # dual echo: every position written once per TE
    repeat_positions: int = 1                  # >1: each position repeated (pseudo-dynamic / cine)
    patient: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict)
    pixel: np.ndarray | None = None


@dataclass
class StudySpec:
    series: list[SeriesSpec]
    study_uid: str = field(default_factory=generate_uid)
    frame_of_reference_uid: str = field(default_factory=generate_uid)
    patient_id: str = "SYNTH0001"
    patient_name: str = "SYNTH0001"
    age: str | None = "045Y"


def _base(spec: SeriesSpec, study: StudySpec, sop_class: str, series_uid: str) -> FileDataset:
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = sop_class
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = FileDataset(None, {}, file_meta=meta, preamble=b"\0" * 128)
    ds.SOPClassUID = sop_class
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.Modality = "MR"
    ds.StudyInstanceUID = study.study_uid
    ds.SeriesInstanceUID = series_uid
    ds.FrameOfReferenceUID = study.frame_of_reference_uid
    ds.SeriesNumber = spec.series_number
    ds.PatientID = study.patient_id
    ds.PatientName = study.patient_name
    if study.age:
        ds.PatientAge = study.age
    ds.Manufacturer = spec.manufacturer
    ds.ManufacturerModelName = spec.model
    ds.MagneticFieldStrength = spec.field_T
    if spec.description is not None:
        ds.SeriesDescription = spec.description
    ds.ImageType = spec.image_type.split("\\")
    if spec.acq_time:
        ds.AcquisitionTime = spec.acq_time
        ds.AcquisitionDate = "20260101"
    if spec.side_tag:
        ds.Laterality = spec.side_tag
    ds.Rows, ds.Columns = spec.rows, spec.cols
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 12, 11, 0
    for k, v in spec.patient.items():
        setattr(ds, k, v)
    for k, v in spec.extra.items():
        setattr(ds, k, v)
    return ds


def _geometry(spec: SeriesSpec):
    if spec.plane in ("oblique_sagittal", "sagittal"):
        row, col = oblique_sagittal_iop("R" if spec.joint_x < 0 else "L",
                                        spec.tilt_deg if spec.plane == "oblique_sagittal" else 0.0)
    elif spec.plane == "coronal":
        row, col = coronal_iop()
    else:
        row, col = axial_iop()
    normal = np.cross(np.array(row), np.array(col))
    xs = [spec.joint_x] + ([spec.bilateral_second_x] if spec.bilateral_second_x is not None else [])
    centers = []
    for x0 in xs:
        base = np.array([x0, spec.joint_y, -20.0])
        for k in range(spec.n_slices):
            offset = (k - (spec.n_slices - 1) / 2.0) * spec.slice_gap_mm
            centers.append(base + offset * normal)
    return row, col, centers


def _ipp_for_center(center, row, col, spec) -> list[float]:
    r, c = np.array(row), np.array(col)
    ipp = center - r * spec.pixel_mm * (spec.cols - 1) / 2.0 - c * spec.pixel_mm * (spec.rows - 1) / 2.0
    return [round(float(v), 4) for v in ipp]


def _pixels(spec: SeriesSpec, n: int = 1) -> bytes:
    if spec.pixel is not None:
        return np.asarray(spec.pixel, dtype=np.uint16).tobytes() * n
    rng = np.random.default_rng(spec.series_number)
    return rng.integers(0, 400, size=(n, spec.rows, spec.cols), dtype=np.uint16).tobytes()


def _localizer(spec: SeriesSpec, study: StudySpec, out: Path, series_uid: str) -> list[Path]:
    paths = []
    for i, (row, col) in enumerate([axial_iop(), coronal_iop(), oblique_sagittal_iop("R", 0.0)] * 3):
        ds = _base(spec, study, MR, series_uid)
        ds.InstanceNumber = i + 1
        ds.ImageOrientationPatient = row + col
        ds.ImagePositionPatient = [-120.0, -120.0, 60.0 - i]
        ds.PixelSpacing = [1.0, 1.0]
        ds.SliceThickness = 5.0
        ds.ScanningSequence, ds.SequenceVariant = "GR", "SP"
        ds.RepetitionTime, ds.EchoTime = 8.0, 4.0
        ds.PixelData = _pixels(spec)
        p = out / f"loc_{spec.series_number:03d}_{i:03d}.dcm"
        ds.save_as(p, enforce_file_format=True)
        paths.append(p)
    return paths


def write_series(spec: SeriesSpec, study: StudySpec, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    series_uid = generate_uid()
    if spec.plane == "localizer":
        return _localizer(spec, study, out, series_uid)
    row, col, centers = _geometry(spec)
    if spec.enhanced:
        ds = _base(spec, study, ENHANCED_MR, series_uid)
        ds.NumberOfFrames = len(centers)
        ds.MRAcquisitionType = spec.mr_type
        ds.EchoPulseSequence = "GRADIENT" if spec.scanning_sequence == "GR" else "SPIN"
        ds.PulseSequenceName = "TSE" if spec.scanning_sequence != "GR" else "FFE"   # VR SH: <= 16 chars
        if spec.spectral_suppression:
            ds.SpectrallySelectedSuppression = spec.spectral_suppression
        shared = Dataset()
        pm = Dataset(); pm.PixelSpacing = [spec.pixel_mm, spec.pixel_mm]; pm.SliceThickness = spec.thickness_mm
        po = Dataset(); po.ImageOrientationPatient = row + col
        timing = Dataset(); timing.RepetitionTime = spec.tr
        echo = Dataset(); echo.EffectiveEchoTime = spec.te
        mod = Dataset(); mod.InversionRecovery = "YES" if spec.ti else "NO"
        if spec.ti:
            mod.InversionTimes = [spec.ti]
        shared.PixelMeasuresSequence = Sequence([pm])
        shared.PlaneOrientationSequence = Sequence([po])
        shared.MRTimingAndRelatedParametersSequence = Sequence([timing])
        shared.MREchoSequence = Sequence([echo])
        shared.MRModifierSequence = Sequence([mod])
        if spec.side_tag:
            fa = Dataset(); fa.FrameLaterality = spec.side_tag
            shared.FrameAnatomySequence = Sequence([fa])
        ds.SharedFunctionalGroupsSequence = Sequence([shared])
        per = []
        for c in centers:
            fg = Dataset(); pp = Dataset(); pp.ImagePositionPatient = _ipp_for_center(c, row, col, spec)
            fg.PlanePositionSequence = Sequence([pp])
            per.append(fg)
        ds.PerFrameFunctionalGroupsSequence = Sequence(per)
        ds.InstanceNumber = 1
        ds.PixelData = _pixels(spec, len(centers))
        p = out / f"enh_{spec.series_number:03d}.dcm"
        ds.save_as(p, enforce_file_format=True)
        return [p]
    paths = []
    tes = spec.echo_times or [spec.te]
    k = 0
    for rep in range(spec.repeat_positions):
        for te in tes:
            for c in centers:
                ds = _base(spec, study, MR, series_uid)
                k += 1
                ds.InstanceNumber = k
                if spec.repeat_positions > 1:
                    ds.AcquisitionTime = f"{101500 + rep:06d}"
                    ds.TemporalPositionIdentifier = rep + 1
                ds.ImageOrientationPatient = row + col
                ds.ImagePositionPatient = _ipp_for_center(c, row, col, spec)
                ds.PixelSpacing = [spec.pixel_mm, spec.pixel_mm]
                ds.SliceThickness = spec.thickness_mm
                ds.ScanningSequence = spec.scanning_sequence
                ds.SequenceVariant = spec.sequence_variant
                if spec.scan_options:
                    ds.ScanOptions = spec.scan_options
                ds.MRAcquisitionType = spec.mr_type
                if spec.tr is not None:
                    ds.RepetitionTime = spec.tr
                if te is not None:
                    ds.EchoTime = te
                if spec.ti is not None:
                    ds.InversionTime = spec.ti
                ds.EchoTrainLength = spec.etl
                ds.PixelData = _pixels(spec)
                p = out / f"s{spec.series_number:03d}_{k:04d}.dcm"
                ds.save_as(p, enforce_file_format=True)
                paths.append(p)
    return paths


def write_study(study: StudySpec, out: Path) -> Path:
    for spec in study.series:
        write_series(spec, study, out / f"series_{spec.series_number:03d}")
    return out


# ---------------------------------------------------------------- ready-made studies
VENDORS = {
    "siemens": dict(manufacturer="SIEMENS", model="SYNTH Skyra", field_T=3.0),
    "ge": dict(manufacturer="GE MEDICAL SYSTEMS", model="SYNTH Discovery", field_T=1.5),
    "philips": dict(manufacturer="Philips Medical Systems", model="SYNTH Ingenia", field_T=3.0, enhanced=True),
    "canon": dict(manufacturer="CANON_MEC", model="SYNTH Vantage", field_T=1.5),
    "united_imaging": dict(manufacturer="UIH", model="SYNTH uMR", field_T=3.0),
    "fujifilm": dict(manufacturer="FUJIFILM Healthcare Corporation", model="SYNTH Echelon", field_T=1.5),
}


def standard_bilateral_study(vendor: str = "siemens", with_tokens: bool = True) -> tuple[StudySpec, dict]:
    """PD closed/open + T2 FS closed (oblique sagittal) + PD coronal closed, both joints, + localizer.

    Returns the study and the ground truth {series_number: (class, fs, plane, side, mouth)}.
    """
    v = VENDORS[vendor]
    enhanced = v.get("enhanced", False)
    common = {k: v[k] for k in ("manufacturer", "model", "field_T")}
    series: list[SeriesSpec] = []
    truth: dict[int, tuple] = {}
    n = 1
    series.append(SeriesSpec("localizer" if with_tokens else None, plane="localizer", series_number=n,
                             acq_time="100000", **common))
    truth[n] = ("LOCALIZER", None, "mixed", None, None)
    t = 100100
    for side, x in (("R", -50.0), ("L", 50.0)):
        s = "R" if side == "R" else "L"
        items = [
            (f"PD_TSE_SAG_{s}_CLOSED", "oblique_sagittal", 2500.0, 30.0, "PFP", None, ("PD", False, "oblique_sagittal", side, "closed")),
            (f"T2_TSE_FS_SAG_{s}_CLOSED", "oblique_sagittal", 3500.0, 80.0, "PFP\\FS", "FAT", ("T2", True, "oblique_sagittal", side, "closed")),
            (f"PD_TSE_COR_{s}_CLOSED", "coronal", 2600.0, 28.0, "PFP", None, ("PD", False, "coronal", side, "closed")),
            (f"PD_TSE_SAG_{s}_OPEN", "oblique_sagittal", 2500.0, 30.0, "PFP", None, ("PD", False, "oblique_sagittal", side, "open")),
        ]
        for desc, plane, tr, te, opts, sss, gt in items:
            n += 1
            t += 100
            series.append(SeriesSpec(desc if with_tokens else None, joint_x=x, plane=plane, tr=tr, te=te,
                                     scan_options=opts, series_number=n, acq_time=str(t), enhanced=enhanced,
                                     spectral_suppression=(sss or "NONE") if enhanced else None, **common))
            truth[n] = gt
    return StudySpec(series), truth
