"""STL-side geometry for the photo analysis: segmented jaws (teeth3ds_v1, dental-seg 2.0), patient RAS frame,
occlusion check, and tooth measurements for the photo calibration. See docs/stl-geometry.md."""
from .frame import (SIDE_CHECK_REASON, AnatomicalFrame, ArchAxes, FrameParams, anatomical_frame,
                    arch_axes, to_ras)
from .io import (FORMAT_ID, OTHER, STL_MERGE_TOL_MM, JawMesh, load_jaw, read_obj, read_ply, read_stl,
                 stl_vertex_order, validate_labels, write_obj, write_stl)
from .occlusion import (REASON_CODES, OcclusionCheck, OcclusionParams, closest_points_on_triangles,
                        occlusion_check, posterior_teeth)
from .seg2 import ScanNotUsable, load_seg2_jaw
from .teeth import (ClinicalCrown, ContactPoint, ToothWidth, clinical_crown, contact_point,
                    incisal_points, incisor_widths)

__all__ = [
    "FORMAT_ID", "STL_MERGE_TOL_MM", "SIDE_CHECK_REASON", "REASON_CODES",
    "JawMesh", "OTHER", "load_jaw", "read_obj", "read_ply", "read_stl", "write_obj", "write_stl",
    "stl_vertex_order", "validate_labels", "ScanNotUsable", "load_seg2_jaw",
    "AnatomicalFrame", "ArchAxes", "FrameParams", "anatomical_frame", "arch_axes", "to_ras",
    "OcclusionCheck", "OcclusionParams", "occlusion_check", "posterior_teeth",
    "closest_points_on_triangles",
    "ContactPoint", "ToothWidth", "ClinicalCrown", "contact_point", "incisor_widths",
    "incisal_points", "clinical_crown",
]
