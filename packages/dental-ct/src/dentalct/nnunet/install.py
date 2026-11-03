"""Copy our trainers into the installed nnU-Net, where nnU-Net looks trainers up by class name."""

from __future__ import annotations

import shutil
from pathlib import Path


def install_trainers() -> Path:
    import nnunetv2

    dst_dir = Path(nnunetv2.__path__[0]) / "training" / "nnUNetTrainer" / "variants" / "dentalct"
    dst_dir.mkdir(parents=True, exist_ok=True)
    init = dst_dir / "__init__.py"
    if not init.exists():
        init.write_text("")
    dst = dst_dir / "nnUNetTrainer_dentalct.py"
    shutil.copy(Path(__file__).with_name("trainers.py"), dst)
    return dst


def trainers_installed() -> bool:
    try:
        import nnunetv2
    except ImportError:
        return False
    dst = Path(nnunetv2.__path__[0]) / "training" / "nnUNetTrainer" / "variants" / "dentalct" / \
        "nnUNetTrainer_dentalct.py"
    src = Path(__file__).with_name("trainers.py")
    return dst.exists() and dst.read_bytes() == src.read_bytes()
