"""Reading DICOM headers (classic and Enhanced MR multi-frame) into plain dataclasses.

pydicom >= 3.0 is used with ``stop_before_pixels=True``: only headers are read. Enhanced MR
attributes live in functional-group sequences; ``find_attr`` looks at the top level, the
shared functional groups and the first per-frame item, so the code does not depend on the
exact module placement used by a vendor.
"""

from __future__ import annotations

import datetime as _dt
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

import pydicom
from pydicom.dataset import Dataset
from pydicom.errors import InvalidDicomError

DICOMDIR_SOP = "1.2.840.10008.1.3.10"
MR_IMAGE = "1.2.840.10008.5.1.4.1.1.4"
ENHANCED_MR_IMAGE = "1.2.840.10008.5.1.4.1.1.4.1"
SECONDARY_CAPTURE_PREFIX = "1.2.840.10008.5.1.4.1.1.7"

SKIP_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".txt", ".xml", ".pdf", ".zip", ".json", ".csv",
                 ".nii", ".gz", ".html", ".htm", ".exe", ".ini", ".db", ".md", ".py", ".log", ".nrrd", ".mha"}


@dataclass
class Frame:
    iop: tuple[float, ...] | None
    ipp: tuple[float, float, float] | None
    pixel_spacing: tuple[float, float] | None
    slice_thickness: float | None
    rows: int | None
    columns: int | None
    laterality: str | None = None


@dataclass
class FileHeader:
    path: Path
    sop_class_uid: str
    modality: str | None
    study_uid: str | None
    series_uid: str | None
    series_number: int | None
    instance_number: int | None
    series_description: str | None
    protocol_name: str | None
    sequence_name: str | None
    pulse_sequence_name: str | None
    image_type: list[str]
    manufacturer: str | None
    model: str | None
    field_strength: float | None
    scanning_sequence: list[str]
    sequence_variant: list[str]
    scan_options: list[str]
    mr_acquisition_type: str | None
    tr: float | None
    te: float | None
    ti: float | None
    echo_train_length: int | None
    echo_pulse_sequence: str | None
    inversion_recovery: str | None
    spectrally_selected_suppression: str | None
    laterality: str | None
    acquisition_key: float | None
    patient_age_years: float | None
    spacing_between_slices: float | None
    burned_in_annotation: str | None
    frames: list[Frame] = field(default_factory=list)
    # compared exactly between the files of a series (H5, decision 2026-11-08, item 3); never written out
    frame_of_reference_uid: str | None = None

    @property
    def n_frames(self) -> int:
        return max(1, len(self.frames))

    @property
    def is_enhanced(self) -> bool:
        return self.sop_class_uid == ENHANCED_MR_IMAGE


# ----------------------------------------------------------------------- value helpers
def _clean(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        return None
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def get(ds: Dataset, keyword: str) -> Any:
    try:
        return _clean(ds.get(keyword, None))
    except Exception:  # malformed element; treat as absent
        return None


def as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [v.strip() for v in value.split("\\") if v.strip()]
    try:
        return [str(v).strip() for v in value if str(v).strip()]
    except TypeError:
        return [str(value).strip()]


def as_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if not isinstance(value, (int, float, str)):
            value = list(value)[0]
        return float(value)
    except (TypeError, ValueError, IndexError):
        return None


def as_int(value: Any) -> int | None:
    f = as_float(value)
    return None if f is None else int(round(f))


def _floats(value: Any, n: int) -> tuple[float, ...] | None:
    if value is None:
        return None
    try:
        vals = tuple(float(v) for v in value)
    except (TypeError, ValueError):
        return None
    return vals if len(vals) == n else None


def find_attr(ds: Dataset, keyword: str) -> Any:
    """Top level, then shared functional groups, then the first per-frame item (depth 2)."""
    v = get(ds, keyword)
    if v is not None:
        return v
    for container in ("SharedFunctionalGroupsSequence", "PerFrameFunctionalGroupsSequence"):
        seq = ds.get(container)
        if not seq:
            continue
        item = seq[0]
        v = get(item, keyword)
        if v is not None:
            return v
        for elem in item:
            if elem.VR == "SQ" and elem.value:
                v = get(elem.value[0], keyword)
                if v is not None:
                    return v
    return None


def _fg_item(fg: Dataset, seq_kw: str) -> Dataset | None:
    seq = fg.get(seq_kw) if fg is not None else None
    return seq[0] if seq else None


def parse_age(value: Any) -> float | None:
    """'045Y' -> 45.0, '006M' -> 0.5, '010W', '003D'."""
    if not value or not isinstance(value, str) or len(value) < 2:
        return None
    num, unit = value[:-1], value[-1].upper()
    try:
        n = float(num)
    except ValueError:
        return None
    return {"Y": n, "M": n / 12.0, "W": n / 52.1775, "D": n / 365.25}.get(unit)


def _time_key(ds: Dataset) -> float | None:
    """Seconds used only to order series inside one study (never written out)."""
    dt = find_attr(ds, "AcquisitionDateTime")
    if isinstance(dt, str) and len(dt) >= 14:
        try:
            return _dt.datetime.strptime(dt[:14], "%Y%m%d%H%M%S").timestamp()
        except ValueError:
            pass
    for kw in ("AcquisitionTime", "ContentTime", "SeriesTime"):
        t = get(ds, kw)
        if isinstance(t, str) and len(t) >= 4:
            try:
                hh, mm = int(t[0:2]), int(t[2:4])
                ss = float(t[4:]) if len(t) > 4 else 0.0
                date = get(ds, "AcquisitionDate") or get(ds, "SeriesDate") or get(ds, "StudyDate")
                base = 0.0
                if isinstance(date, str) and len(date) == 8:
                    try:
                        base = _dt.datetime.strptime(date, "%Y%m%d").timestamp()
                    except ValueError:
                        base = 0.0
                return base + hh * 3600 + mm * 60 + ss
            except ValueError:
                continue
    return None


# ----------------------------------------------------------------------- frames
def _classic_frame(ds: Dataset) -> Frame:
    ps = _floats(get(ds, "PixelSpacing"), 2)
    return Frame(
        iop=_floats(get(ds, "ImageOrientationPatient"), 6),
        ipp=_floats(get(ds, "ImagePositionPatient"), 3),
        pixel_spacing=ps,
        slice_thickness=as_float(get(ds, "SliceThickness")),
        rows=as_int(get(ds, "Rows")),
        columns=as_int(get(ds, "Columns")),
        laterality=None,
    )


def _enhanced_frames(ds: Dataset) -> list[Frame]:
    shared = ds.get("SharedFunctionalGroupsSequence")
    shared = shared[0] if shared else None
    per_frame = ds.get("PerFrameFunctionalGroupsSequence") or []
    rows, cols = as_int(get(ds, "Rows")), as_int(get(ds, "Columns"))
    n = as_int(get(ds, "NumberOfFrames")) or len(per_frame) or 1
    frames: list[Frame] = []
    for i in range(n):
        fg = per_frame[i] if i < len(per_frame) else None

        def pick(seq_kw: str, kw: str):
            for source in (fg, shared):
                item = _fg_item(source, seq_kw) if source is not None else None
                if item is not None:
                    v = get(item, kw)
                    if v is not None:
                        return v
            return None

        frames.append(Frame(
            iop=_floats(pick("PlaneOrientationSequence", "ImageOrientationPatient"), 6),
            ipp=_floats(pick("PlanePositionSequence", "ImagePositionPatient"), 3),
            pixel_spacing=_floats(pick("PixelMeasuresSequence", "PixelSpacing"), 2),
            slice_thickness=as_float(pick("PixelMeasuresSequence", "SliceThickness")),
            rows=rows, columns=cols,
            laterality=pick("FrameAnatomySequence", "FrameLaterality"),
        ))
    return frames


# ----------------------------------------------------------------------- files
def iter_candidate_files(root: Path) -> Iterator[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            if name.startswith(".") or name.upper() == "DICOMDIR":
                continue
            p = Path(dirpath) / name
            if p.suffix.lower() in SKIP_SUFFIXES:
                continue
            yield p


def read_dataset(path: Path) -> Dataset | None:
    """Header-only read; None for files that are not DICOM images."""
    try:
        ds = pydicom.dcmread(path, stop_before_pixels=True)
    except InvalidDicomError:
        try:
            ds = pydicom.dcmread(path, stop_before_pixels=True, force=True)
        except Exception:
            return None
        if "SOPClassUID" not in ds or "Modality" not in ds:
            return None
    except Exception:
        return None
    sop = get(ds, "SOPClassUID") or ""
    media = get(getattr(ds, "file_meta", Dataset()), "MediaStorageSOPClassUID") or ""
    if sop == DICOMDIR_SOP or media == DICOMDIR_SOP or not sop:
        return None
    return ds


def header_from_dataset(ds: Dataset, path: Path) -> FileHeader:
    sop = str(get(ds, "SOPClassUID") or "")
    enhanced = sop == ENHANCED_MR_IMAGE
    frames = _enhanced_frames(ds) if enhanced else [_classic_frame(ds)]
    te = as_float(find_attr(ds, "EchoTime"))
    if te is None:
        te = as_float(find_attr(ds, "EffectiveEchoTime"))
    ti = as_float(find_attr(ds, "InversionTime"))
    if ti is None:
        ti = as_float(find_attr(ds, "InversionTimes"))
    lat = get(ds, "Laterality") or get(ds, "ImageLaterality")
    if lat is None:
        frame_lats = {f.laterality for f in frames if f.laterality}
        lat = frame_lats.pop() if len(frame_lats) == 1 else ("B" if len(frame_lats) > 1 else None)
    return FileHeader(
        path=path,
        sop_class_uid=sop,
        modality=get(ds, "Modality"),
        study_uid=get(ds, "StudyInstanceUID"),
        series_uid=get(ds, "SeriesInstanceUID"),
        series_number=as_int(get(ds, "SeriesNumber")),
        instance_number=as_int(get(ds, "InstanceNumber")),
        series_description=get(ds, "SeriesDescription"),
        protocol_name=get(ds, "ProtocolName"),
        sequence_name=get(ds, "SequenceName"),
        pulse_sequence_name=find_attr(ds, "PulseSequenceName"),
        image_type=[t.upper() for t in as_list(get(ds, "ImageType"))],
        manufacturer=get(ds, "Manufacturer"),
        model=get(ds, "ManufacturerModelName"),
        field_strength=as_float(get(ds, "MagneticFieldStrength")),
        scanning_sequence=[s.upper() for s in as_list(get(ds, "ScanningSequence"))],
        sequence_variant=[s.upper() for s in as_list(get(ds, "SequenceVariant"))],
        scan_options=[s.upper() for s in as_list(get(ds, "ScanOptions"))],
        mr_acquisition_type=(find_attr(ds, "MRAcquisitionType") or None),
        tr=as_float(find_attr(ds, "RepetitionTime")),
        te=te,
        ti=ti,
        echo_train_length=as_int(find_attr(ds, "EchoTrainLength")),
        echo_pulse_sequence=find_attr(ds, "EchoPulseSequence"),
        inversion_recovery=find_attr(ds, "InversionRecovery"),
        spectrally_selected_suppression=find_attr(ds, "SpectrallySelectedSuppression"),
        laterality=(str(lat).upper() if lat else None),
        acquisition_key=_time_key(ds),
        patient_age_years=parse_age(get(ds, "PatientAge")),
        spacing_between_slices=as_float(find_attr(ds, "SpacingBetweenSlices")),
        burned_in_annotation=get(ds, "BurnedInAnnotation"),
        frames=frames,
        frame_of_reference_uid=get(ds, "FrameOfReferenceUID"),
    )


def read_header(path: Path) -> FileHeader | None:
    ds = read_dataset(path)
    if ds is None:
        return None
    return header_from_dataset(ds, path)
