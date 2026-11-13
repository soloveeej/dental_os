"""The dentition stage of a scan, as the technician or the doctor declares it (dental-seg G-55, audit P1-02).

The networks know permanent teeth only: Teeth3DS+ has no primary codes (51-85) and labels primary molars as premolar
positions, so on a child's scan a primary tooth gets the number of the permanent tooth of its position (55 as 15),
with high confidence. Nothing here tells the stage from the geometry: that would need thresholds from a source, and
G-55 chose none. The stage is declared instead - for a whole run, or per scan in a list - and a scan declared mixed
or primary gets no automatic numbers. A scan with no declaration is numbered as a permanent dentition, as before.
"""

from __future__ import annotations

import csv
from pathlib import Path

from .io import MESH_EXTS

STAGES = ("permanent", "mixed", "primary")
NO_NUMBERS = ("mixed", "primary")        # stages that get no automatic numbers
NOT_DECLARED_NOTE = ("dentition stage not declared (--dentition / --dentition-list): every scan is numbered as a "
                     "permanent dentition; declare children's scans as mixed or primary (G-55)")


def read_dentition_list(path) -> dict[str, str]:
    """Rows ``name,dentition`` -> ``{name: stage}``. ``name`` is the anonymised scan's file name (``K7Q2M9XA_lower2``,
    with or without its extension), ``dentition`` one of ``STAGES``. Comma or semicolon separated, UTF-8 with or
    without a BOM (Excel). Errors give the row number, never the name."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    if not lines:
        raise ValueError("the dentition list is empty: it needs a header row 'name,dentition'")
    delimiter = ";" if ";" in lines[0] and "," not in lines[0] else ","
    reader = csv.DictReader(lines, delimiter=delimiter)
    if not {"name", "dentition"} <= {str(f).strip().lower() for f in (reader.fieldnames or [])}:
        raise ValueError("the dentition list needs the columns 'name' and 'dentition'")
    out: dict[str, str] = {}
    for k, row in enumerate(reader, start=2):
        row = {str(key).strip().lower(): (value or "").strip() for key, value in row.items() if key is not None}
        name, stage = row.get("name", ""), row.get("dentition", "").lower()
        if not name and not stage:
            continue                                          # an empty row
        if not name:
            raise ValueError(f"dentition list, row {k}: no scan name")
        if stage not in STAGES:
            raise ValueError(f"dentition list, row {k}: the stage must be one of {', '.join(STAGES)}")
        if Path(name).suffix.lower() in MESH_EXTS:
            name = Path(name).stem
        if out.get(name, stage) != stage:
            raise ValueError(f"dentition list, row {k}: the same scan is listed with two stages")
        out[name] = stage
    return out


def stage_of(name: str, run_stage: str | None = None, listed: dict | None = None) -> str | None:
    """The declared stage of one scan: the list's entry when the list names the scan, else the run's (or None)."""
    if listed and name in listed:
        return listed[name]
    if run_stage not in (None, *STAGES):
        raise ValueError(f"dentition must be one of {', '.join(STAGES)} or not given, not {run_stage!r}")
    return run_stage


def refusal_reason(stage: str) -> str:
    return (f"declared {stage} dentition: the network knows permanent teeth only and would number a primary tooth "
            "as the permanent one of its position (55 as 15), so no tooth is numbered (G-55)")
