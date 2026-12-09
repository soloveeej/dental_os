"""What the census tests need from outside the repository: nothing here is a patient's.

    ARCHIVE_CENSUS_YUNET     path of face_detection_yunet_2023mar.onnx (OpenCV Zoo, MIT; README, "Model")
    ARCHIVE_CENSUS_CASCADES  folder with OpenCV's Haar cascades; by default the one opencv-python 4 ships

A test whose tool is absent is skipped and says which one - it is not counted as passed.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

import pytest


def run_script(path: str, args: list[str], cwd: str | None = None, env: dict | None = None,
               timeout: float = 150.0, tries: int = 4) -> subprocess.CompletedProcess:
    """Run a census script; one that does not come back within `timeout` is stopped and run again.

    The scripts that open photos keep their results in a cache and go on from it, so a second run costs nothing.
    Seen on 09.12.2026 under load: q4_views.py with its time budget spent did not return - both worker processes had
    ended and the parent waited for the pool. On the clinic's computer every call ran under `timeout 170`.
    """
    last = None
    for _ in range(tries):
        try:
            return subprocess.run([sys.executable, path, *args], capture_output=True, text=True, cwd=cwd, env=env,
                                  timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            last = exc
    raise AssertionError(f"{os.path.basename(path)} did not return within {timeout:.0f} s in {tries} tries: {last}")


def cascades() -> str:
    folder = os.environ.get("ARCHIVE_CENSUS_CASCADES", "")
    if not folder:
        try:
            import cv2
        except ImportError:
            pytest.skip("no OpenCV: pip install -r requirements.txt")
        folder = getattr(getattr(cv2, "data", None), "haarcascades", "") or ""
    if not os.path.isfile(os.path.join(folder, "haarcascade_frontalface_default.xml")):
        pytest.skip("no Haar cascades (OpenCV 5 wheels do not ship them): set ARCHIVE_CENSUS_CASCADES")
    return folder


def yunet() -> str:
    model = os.environ.get("ARCHIVE_CENSUS_YUNET", "")
    if not os.path.isfile(model):
        pytest.skip("no YuNet model: set ARCHIVE_CENSUS_YUNET to face_detection_yunet_2023mar.onnx")
    return model


def soffice() -> str:
    exe = shutil.which("soffice") or ""
    if not exe:
        pytest.skip("no LibreOffice (soffice): a legacy .doc card cannot be made")
    return exe
