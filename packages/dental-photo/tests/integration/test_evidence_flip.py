"""A buccal photo that a view model flags as taken through a mirror: flipped back from evidence, side and
usable_for follow the TRUE side (QC runs after the parity decision)."""
import numpy as np

from photoanalysis.core.types import ViewPrediction
from photoanalysis.pipeline.run import CaseInput, ImageInput, Providers, run_case
from photoanalysis.testing import encode_jpeg, synthetic_image


class MirrorFlaggingViewModel:
    name, version = "fake_view_model", "0.0.1"

    def predict(self, image):
        # sees a right buccal and strong mirror cues (calibrated logit = LLR)
        return ViewPrediction("io_buccal", 0.99, source="model", visible_side="right", side_confidence=0.99,
                              arch="both", mirror_artifacts_llr=8.0)


def test_mirrored_buccal_from_evidence():
    si = synthetic_image("io_frontal_occlusion", "img_b", px_per_mm=14, center=(600, 500), size=(1200, 900), seed=7)
    case = CaseInput(case_id="case_flip", images=[ImageInput(encode_jpeg(si), "b.jpg", image_id="img_b")])
    res = run_case(case, providers=Providers(view_model=MirrorFlaggingViewModel()))
    assert res.problems == []
    img = res.result["images"][0]
    assert img["parity"]["value"] == "mirrored" and img["flip_applied"] is True
    assert img["side"] == "left"
    usable = set(img["quality"]["usable_for"])
    assert "occlusion_right" not in usable and usable <= {"occlusion_left", "tissue_status"}
    flip = np.array(img["normalization"]["transform_original_to_normalized"])
    assert flip[0][0] == -1.0  # the normalisation records the flip
