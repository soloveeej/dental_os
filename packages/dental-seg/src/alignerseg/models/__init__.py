from .meshsegnet import MeshSegNet


def build_model(name: str = "meshsegnet", **kwargs):
    if name == "meshsegnet":
        return MeshSegNet(**kwargs)
    raise ValueError(f"unknown model {name!r}")


__all__ = ["MeshSegNet", "build_model"]
