"""Stage 0 ingest: multivendor DICOM series inventory, classification and quality gates.

Nothing here reads pixel data except the optional OCR audit; nothing here writes patient
identifiers to its outputs (UIDs and paths are replaced by salted hashes).
"""
