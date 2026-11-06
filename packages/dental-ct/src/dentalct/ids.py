"""Study and patient IDs of dental-ct outputs (phase 2, A38; R-MIG-08).

* clinic study: ``<8 characters>_<tag>`` exactly as the anonymiser names the volume - ``Q7K2M9XA_cbct``, and
  ``Q7K2M9XA_cbct2`` for the same patient's second CBCT; the patient's pseudonym is the 8 characters;
* phantom: ``phantom:<name>`` (file names ``phantom-<name>...``); open dataset case: ``pub:<dataset>:<case>``.

v0 cut ``_cbct`` off the file name, so the second CBCT of a patient became ``Q7K2M9XA2`` and its outputs could
be mixed up with the first.  Now every output file is named after the study (``StudyId.file_stem``), and a
name that is not an anonymiser ID is refused instead of being copied into the outputs (privacy rule: no raw
file names in outputs).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# 8 capitals or digits with at least one capital: eight digits alone would be a card number, not a pseudonym (m7)
CLINIC = re.compile(r"^((?=[0-9]{0,7}[A-Z])[A-Z0-9]{8})_(cbct[0-9]*)$")
PHANTOM = re.compile(r"^phantom:([A-Za-z0-9][A-Za-z0-9_-]{0,63})$")
PUBLIC = re.compile(r"^pub:([a-z0-9][a-z0-9_-]{0,31}):([A-Za-z0-9][A-Za-z0-9_.-]{0,63})$")
VOLUME_EXT = (".nii.gz", ".nii", ".nrrd", ".mha", ".mhd")
OUTPUT_SUFFIXES = ("_labels_scan_numbering", "_image", "_labels")


class StudyIdError(ValueError):
    pass


@dataclass(frozen=True)
class StudyId:
    study_id: str
    patient_pseudo_id: str | None
    kind: str                     # clinic | phantom | public | unvalidated (library calls only)

    @property
    def file_stem(self) -> str:
        """Prefix of every output file of the study."""
        if self.kind in ("clinic", "unvalidated"):
            return self.study_id
        return self.study_id.replace(":", "-")

    @property
    def case_id(self) -> str:
        """The v0 key ``case_id``: the patient's pseudonym (scans are per patient), else the file stem."""
        return self.patient_pseudo_id or self.file_stem


def as_study_id(value) -> StudyId:
    """A ``StudyId``; at the library level any other text is accepted as ``unvalidated`` (the CLI never passes
    one: it validates the ID first)."""
    if isinstance(value, StudyId):
        return value
    try:
        return parse_study_id(value)
    except StudyIdError:
        return StudyId(str(value), None, "unvalidated")


def parse_study_id(text: str) -> StudyId:
    s = str(text).strip()
    m = CLINIC.match(s)
    if m:
        return StudyId(s, m.group(1), "clinic")
    if PHANTOM.match(s):
        return StudyId(s, None, "phantom")
    m = PUBLIC.match(s)
    if m:
        if re.match(r"^[A-Z0-9]{8}(_cbct[0-9]*)?$", m.group(2)):
            # a clinic pseudonym dressed as an open-dataset case would bypass the clinic rules (phase 2, 5.2)
            raise StudyIdError(f"'{s}': an open-dataset case may not look like a clinic pseudonym")
        return StudyId(s, None, "public")
    raise StudyIdError(
        f"'{s}' is not a study ID: expected an anonymiser ID such as Q7K2M9XA_cbct (8 capitals or digits with at "
        "least one capital, '_cbct' and the study number), phantom:<name> or pub:<dataset>:<case>")


def strip_volume_name(name: str) -> str:
    low = name.lower()
    for ext in VOLUME_EXT:
        if low.endswith(ext):
            name = name[: -len(ext)]
            break
    for suf in OUTPUT_SUFFIXES:
        if name.endswith(suf):
            return name[: -len(suf)]
    return name


def study_id_from_path(path) -> StudyId:
    """Study ID from a volume written by the anonymiser (``<ID>_cbct2.nii.gz``) or by ``predict``
    (``<ID>_cbct2_image.nii.gz``); phantoms are ``phantom-<name>...``.  Anything else is refused."""
    stem = strip_volume_name(Path(path).name)
    if CLINIC.match(stem):
        return parse_study_id(stem)
    if stem.startswith("phantom-") and PHANTOM.match("phantom:" + stem[len("phantom-"):]):
        return parse_study_id("phantom:" + stem[len("phantom-"):])
    raise StudyIdError(
        "the file name is not an anonymiser ID (like Q7K2M9XA_cbct.nii.gz), so it may carry patient data: "
        "anonymise the export first (`dentalct anonymize`) or pass --study-id")
