"""dental-face: a face scan's geometry, its scale, quality and registration with the teeth (research use only).

A leaf of the repository's dependency graph (docs/architecture.md): it imports no other module of the repository and
none imports it; the platform (`dental-case`) reads its files. Geometry only: nothing but vertices and triangles is
read from a scan file, so no name, date, device or texture can reach an output.
"""
__version__ = "0.1.0.dev0"

INTENDED_USE = "Research use only - not for clinical decision-making"
