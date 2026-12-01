"""The package's parameters (`params.yaml`): every number that changes a result, with what it is."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

FILE = Path(__file__).with_name("params.yaml")
SCHEMA = "dental-face/params/0.1"
NAMES = ("max_vertices", "max_triangles", "pairs_min", "pairs_min_spread_ratio", "band_start_fraction",
         "band_final_fraction", "band_shrink", "max_iterations", "tolerance_fraction", "min_points", "max_points",
         "closest_k", "mirror_ratio", "mirror_shift_steps", "mirror_shift_range", "seed")


class ParamsError(ValueError):
    pass


@dataclass(frozen=True)
class Params:
    values: dict
    sha256: str
    status: str

    def __getattr__(self, name):
        try:
            return self.values[name]
        except KeyError:
            raise AttributeError(name) from None


def problems(doc) -> list[str]:
    if not isinstance(doc, dict) or set(doc) != {"schema", "status", "parameters"} or doc["schema"] != SCHEMA \
            or not isinstance(doc["status"], str) or not isinstance(doc["parameters"], dict):
        return ["not a parameter file of dental-face"]
    out = [f"unknown parameter: {k}" for k in doc["parameters"] if k not in NAMES]
    out += [f"missing parameter: {k}" for k in NAMES if k not in doc["parameters"]]
    for k, p in doc["parameters"].items():
        if not isinstance(p, dict) or set(p) != {"value", "what"} or isinstance(p["value"], bool) \
                or not isinstance(p["value"], (int, float)) or not p["value"] >= 0 or not isinstance(p["what"], str):
            out.append(f"parameter {k}: a non-negative number with what it is")
    if not out:
        v = {k: p["value"] for k, p in doc["parameters"].items()}
        if not 0 < v["band_final_fraction"] <= v["band_start_fraction"] <= 1:
            out.append("the bands: 0 < final <= start <= 1")
        if not 0 < v["band_shrink"] < 1 or not 0 < v["mirror_ratio"] < 1:
            out.append("band_shrink and mirror_ratio lie between 0 and 1")
        for k in ("max_vertices", "max_triangles", "pairs_min", "max_iterations", "min_points", "max_points",
                  "closest_k", "mirror_shift_steps", "seed"):
            if int(v[k]) != v[k]:
                out.append(f"parameter {k}: a whole number")
        if v["pairs_min"] < 3 or v["closest_k"] < 1 or v["min_points"] < 3 or v["max_points"] < v["min_points"]:
            out.append("pairs_min >= 3, closest_k >= 1, 3 <= min_points <= max_points")
        if v["mirror_shift_steps"] < 1 or not 0 <= v["mirror_shift_range"] <= 1 or v["max_iterations"] < 1:
            out.append("mirror_shift_steps >= 1, 0 <= mirror_shift_range <= 1, max_iterations >= 1")
    return out


@lru_cache(maxsize=None)
def load(path: str | None = None) -> Params:
    raw = Path(path or FILE).read_bytes()
    doc = yaml.safe_load(raw.decode("utf-8"))
    found = problems(doc)
    if found:
        raise ParamsError("; ".join(found))
    return Params({k: p["value"] for k, p in doc["parameters"].items()}, hashlib.sha256(raw).hexdigest(),
                  doc["status"])
