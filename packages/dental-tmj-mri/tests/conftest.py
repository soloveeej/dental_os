import sys
from pathlib import Path

# tests/ holds the SYNTHETIC DICOM generator used by several test modules
sys.path.insert(0, str(Path(__file__).parent))
