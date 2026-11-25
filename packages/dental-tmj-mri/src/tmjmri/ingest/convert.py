"""DICOM -> NIfTI with dcm2niix; sidecars keep technical tags only (answers, question 4)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sysconfig
import tempfile
from pathlib import Path

# Sidecar keys that may leave the machine: technical acquisition parameters only. dcm2niix
# "-ba y" removes names, IDs and dates but keeps SeriesDescription, ProtocolName,
# StudyDescription, ProcedureStepDescription, InstitutionName and AcquisitionTime (checked on
# dcm2niix v1.0.20261029), so an allowlist is applied after conversion.
SIDECAR_KEYS = {
    "Modality", "MagneticFieldStrength", "ImagingFrequency", "Manufacturer", "ManufacturersModelName",
    "SoftwareVersions", "MRAcquisitionType", "SeriesNumber", "AcquisitionNumber", "EchoNumber", "EchoTime",
    "RepetitionTime", "InversionTime", "FlipAngle", "EchoTrainLength", "ScanningSequence", "SequenceVariant",
    "ScanOptions", "SequenceName", "PulseSequenceType", "PulseSequenceName", "PulseSequenceDetails", "ImageType",
    "ImageTypeText", "ImageOrientationPatientDICOM", "ImageOrientationText", "SliceThickness",
    "SpacingBetweenSlices", "PixelBandwidth", "PhaseEncodingDirection", "InPlanePhaseEncodingDirectionDICOM",
    "PhaseEncodingSteps", "PercentPhaseFOV", "PercentSampling", "AcquisitionMatrixPE", "ReconMatrixPE",
    "BaseResolution", "ParallelReductionFactorInPlane", "ParallelAcquisitionTechnique", "PartialFourier",
    "MultibandAccelerationFactor", "NonlinearGradientCorrection", "SpoilingState", "SAR", "MTState",
    "WaterFatShift", "DwellTime", "EffectiveEchoSpacing", "TotalReadoutTime", "ReceiveCoilName",
    "ReceiveCoilActiveElements", "CoilString", "BodyPartExamined", "ConversionSoftware",
    "ConversionSoftwareVersion",
}


class ConversionError(RuntimeError):
    pass


# NIfTI-1 header text fields (offset, length): db_name, descrip, aux_file, intent_name.
# dcm2niix writes "TE=..;Time=<AcquisitionTime>;.." into descrip even with -ba y (checked
# with v1.0.20261029 on 2026-10-31), so every converted file is scrubbed.
NIFTI1_TEXT_FIELDS = (("db_name", 14, 18), ("descrip", 148, 80), ("aux_file", 228, 24), ("intent_name", 328, 16))


def scrub_nifti_header(path: Path) -> list[str]:
    """Blank the free-text fields of a NIfTI-1 (.nii or .nii.gz) header in place.

    Returns the names of the fields that held text. Refuses NIfTI-2 and unknown formats.
    """
    import gzip

    path = Path(path)
    gz = path.name.endswith(".gz")
    raw = path.read_bytes()
    data = bytearray(gzip.decompress(raw) if gz else raw)
    if len(data) < 348 or int.from_bytes(data[0:4], "little") != 348 and int.from_bytes(data[0:4], "big") != 348:
        raise ConversionError("not a NIfTI-1 header")
    found = []
    for name, off, n in NIFTI1_TEXT_FIELDS:
        if bytes(data[off:off + n]).strip(b"\0 "):
            found.append(name)
        data[off:off + n] = bytes(n)
    path.write_bytes(gzip.compress(bytes(data), mtime=0) if gz else bytes(data))
    return found


def dcm2niix_path() -> str | None:
    """The dcm2niix the module runs: the one the pinned `dcm2niix` dependency installed next to
    this Python (extras `data` and `dev`), else the one on PATH; the data card records the
    version of the one used (audit of 2026-11-18, P3-02)."""
    exe = Path(sysconfig.get_path("scripts")) / ("dcm2niix.exe" if os.name == "nt" else "dcm2niix")
    if exe.is_file() and os.access(exe, os.X_OK):
        return str(exe)
    return shutil.which("dcm2niix")


def scrub_sidecar(path: Path) -> list[str]:
    """Keep allowlisted keys only; return the dropped key names."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    dropped = sorted(k for k in doc if k not in SIDECAR_KEYS)
    path.write_text(json.dumps({k: v for k, v in doc.items() if k in SIDECAR_KEYS}, indent=2) + "\n",
                    encoding="utf-8")
    return dropped


def convert_files(files: list[Path], out_dir: Path, stem: str) -> tuple[list[Path], list[str]]:
    """Convert one series (its files) to NIfTI named <stem>[ _partN].nii.gz with scrubbed sidecars.

    dcm2niix may write several volumes for one input (inconsistent geometry, several echoes);
    they become parts. Returns (NIfTI paths, dropped sidecar keys).
    """
    exe = dcm2niix_path()
    if exe is None:
        raise ConversionError("dcm2niix not found (install the package with its extra 'data')")
    out_dir.mkdir(parents=True, exist_ok=True)
    dropped: set[str] = set()
    with tempfile.TemporaryDirectory(dir=out_dir, prefix=".convert_") as tmp:
        src_dir, dst_dir = Path(tmp) / "in", Path(tmp) / "out"
        src_dir.mkdir()
        dst_dir.mkdir()
        for i, f in enumerate(sorted(set(files))):
            dst = src_dir / f"f{i:05d}.dcm"
            try:
                os.link(f, dst)
            except OSError:
                shutil.copy2(f, dst)
        # -f: never the default '%f_%p_%t_%s' (folder names and times can identify the patient);
        # -ba y: anonymise the sidecar; -z i: internal zlib (no pigz needed).
        cmd = [exe, "-b", "y", "-ba", "y", "-z", "i", "-f", "v", "-o", str(dst_dir), str(src_dir)]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise ConversionError(f"dcm2niix failed with code {res.returncode}")
        niis = sorted(dst_dir.glob("*.nii.gz"))
        outs: list[Path] = []
        for n, nii in enumerate(niis, start=1):
            name = stem if len(niis) == 1 else f"{stem}_part{n}"
            target = out_dir / f"{name}.nii.gz"
            shutil.move(str(nii), target)
            scrub_nifti_header(target)
            js = nii.with_name(nii.name[:-7] + ".json")
            if js.exists():
                dropped.update(scrub_sidecar(js))
                shutil.move(str(js), out_dir / f"{name}.json")
            outs.append(target)
    return outs, sorted(dropped)
