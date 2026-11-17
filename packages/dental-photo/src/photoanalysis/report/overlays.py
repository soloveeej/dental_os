"""SVG overlays (schema `Overlay`): what each value was computed from, drawn over the normalized image.

The SVG holds only vector marks in normalized-image pixels (viewBox = image size); the UI draws it over the
photo, so no pixels of the face are copied into the overlay file.
"""
from __future__ import annotations

import hashlib
from html import escape
from pathlib import Path
from typing import Any

from ..core.types import ImageState, ParameterResult

STYLE = {"reference": 'stroke="#2b6cb0" stroke-dasharray="8 6"', "measure": 'stroke="#c53030"',
         "display": 'stroke="#718096" stroke-dasharray="2 6"'}


def _svg(width: int, height: int, body: list[str], title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
            f"<title>{escape(title)}</title><g fill=\"none\" stroke-width=\"2\">" + "".join(body) + "</g></svg>")


def _landmark_marks(state: ImageState, names: set[str]) -> list[str]:
    out = []
    for n in sorted(names):
        lm = state.lm(n)
        if lm is None:
            continue
        out.append(f'<circle cx="{lm.x:.1f}" cy="{lm.y:.1f}" r="4" stroke="#d69e2e"/>'
                   f'<text x="{lm.x + 6:.1f}" y="{lm.y - 6:.1f}" font-size="14" fill="#d69e2e" stroke="none">{escape(n)}</text>')
    return out


def build_overlays(states: list[ImageState], params: list[ParameterResult], out_dir: str | Path | None) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    """One SVG per (image, kind). Returns the schema entries and image_id -> overlay ids."""
    by_image: dict[tuple[str, str], dict[str, Any]] = {}
    for p in params:
        if p.status != "determined" or not p.source_image_ids:
            continue
        img = p.source_image_ids[0]
        ov = p.extras.get("overlay")
        kind = ov.get("kind", "midlines") if ov else "landmarks"
        slot = by_image.setdefault((img, kind), {"lines": [], "points": set(), "params": []})
        slot["params"].append(p.parameter_id)
        slot["points"].update(n for i, n in p.evidence_landmarks if i == img)
        if ov:
            slot["lines"] += ov.get("lines", [])
            for pt in ("canine_r", "central", "canine_l"):  # the arc runs canine - centrals - canine
                if pt in ov.get("points", {}):
                    slot.setdefault("arc", []).append(ov["points"][pt])
            if ov.get("lower_lip_points"):
                slot["lip"] = ov["lower_lip_points"]
    states_by_id = {s.image_id: s for s in states}
    entries, index = [], {}
    for n, ((img, kind), slot) in enumerate(sorted(by_image.items())):
        s = states_by_id.get(img)
        if s is None:
            continue
        body = _landmark_marks(s, slot["points"])
        for ln in slot["lines"]:
            body.append(f'<line x1="{ln["from"][0]}" y1="{ln["from"][1]}" x2="{ln["to"][0]}" y2="{ln["to"][1]}" '
                        f'{STYLE.get(ln.get("style", "measure"), STYLE["measure"])}><title>{escape(ln["label"])}</title></line>')
        if slot.get("arc"):
            pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in slot["arc"][:3])
            body.append(f'<polyline points="{pts}" stroke="#c53030"/>')
        if slot.get("lip"):
            pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in slot["lip"])
            body.append(f'<polyline points="{pts}" stroke="#2f855a"/>')
        svg = _svg(s.image.width, s.image.height, body, f"{kind} {img}").encode("utf-8")
        oid = f"ov_{img}_{kind}"
        uri = f"overlays/{oid}.svg"
        if out_dir is not None:
            path = Path(out_dir) / uri
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(svg)
        entries.append({"overlay_id": oid, "image_id": img, "kind": kind, "media_type": "image/svg+xml", "uri": uri,
                        "sha256": hashlib.sha256(svg).hexdigest()})
        index.setdefault(img, []).append(oid)
    return entries, index
