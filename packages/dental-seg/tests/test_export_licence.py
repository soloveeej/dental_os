"""NFR-05: export-model writes the dataset manifest into meta.licence_note; dental-seg reads it back."""

import pytest

torch = pytest.importorskip("torch")  # optional extra `train`; the suite must collect without it

from alignerseg.train import export_model  # noqa: E402  (imports torch)


def test_licence_note_is_written_and_read(tmp_path):
    ck = {"model": {}, "meta": {"num_classes": 17}, "config": {}, "epoch": 3, "best_metric": 0.5, "optimizer": {}}
    torch.save(ck, tmp_path / "best.pt")
    export_model(tmp_path / "best.pt", tmp_path / "model.pt", licence_note="Teeth3DS+ only (research)")
    slim = torch.load(tmp_path / "model.pt", map_location="cpu", weights_only=False)
    assert slim["meta"] == {"num_classes": 17, "licence_note": "Teeth3DS+ only (research)"}
    assert "optimizer" not in slim

    from dentalseg.pipeline import model_info

    class P:
        meta = slim["meta"]

    assert model_info(P(), tmp_path / "model.pt")["licence_note"] == "Teeth3DS+ only (research)"
    export_model(tmp_path / "best.pt", tmp_path / "plain.pt")
    assert "licence_note" not in torch.load(tmp_path / "plain.pt", map_location="cpu", weights_only=False)["meta"]
