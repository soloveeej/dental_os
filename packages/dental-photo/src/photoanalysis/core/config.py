"""Configuration loading and validation (config/*.yaml, spec section 9).

The config directory is found via (1) an explicit path, (2) $PHOTOANALYSIS_CONFIG, (3) the nearest
`config/` directory above this file (repository checkout).
"""
from __future__ import annotations

import hashlib
import os
import string
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

CONFIG_FILES = ("views.yaml", "conventions.yaml", "qc_rules.yaml", "codes.yaml", "parameter_catalog.yaml",
                "mediapipe_map.yaml", "norms/profiles.yaml", "norms/sources.yaml", "i18n/uk.yaml", "i18n/en.yaml")
LANGUAGES = ("uk", "en")


class ConfigError(ValueError):
    pass


def find_config_root(explicit: str | os.PathLike | None = None) -> Path:
    if explicit:
        return Path(explicit)
    env = os.environ.get("PHOTOANALYSIS_CONFIG")
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        if (parent / "config" / "views.yaml").exists():
            return parent / "config"
    raise ConfigError("config directory not found; set PHOTOANALYSIS_CONFIG")


def _load(root: Path, name: str) -> dict[str, Any]:
    path = root / name
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: expected a mapping")
    return data


def _lookup(tree: dict[str, Any], dotted: str) -> Any:
    """Texts are nested by the first dot only ('qc.blur', 'param.smile.arc')."""
    head, _, tail = dotted.partition(".")
    node = tree.get(head)
    if isinstance(node, dict) and tail in node:
        return node[tail]
    return None


@dataclass(frozen=True)
class Config:
    root: Path
    views: dict[str, Any]
    conventions: dict[str, Any]
    qc_rules: dict[str, Any]
    codes: dict[str, Any]
    parameters: dict[str, Any]
    planner_inputs: dict[str, Any]
    parameter_defaults: dict[str, Any]
    mediapipe_map: dict[str, Any]
    norm_profiles: dict[str, Any]
    norm_sources: dict[str, Any]
    i18n: dict[str, dict[str, Any]]
    sha256: str

    # -- lookups -------------------------------------------------------------------------------
    def view(self, view_type: str) -> dict[str, Any]:
        return self.views["views"].get(view_type, self.views["views"]["unknown"])

    def param(self, key: str) -> dict[str, Any]:
        try:
            return self.parameters[key]
        except KeyError as exc:
            raise ConfigError(f"parameter key not in catalog: {key}") from exc

    def code(self, code: str, group: str | None = None) -> dict[str, Any]:
        info = self.codes.get(code)
        if info is None:
            raise ConfigError(f"code not in config/codes.yaml: {code}")
        if group is not None and group not in info["groups"]:
            raise ConfigError(f"code {code} is not allowed in group {group}")
        return info

    def text(self, key: str, lang: str = "uk", **params: Any) -> str:
        template = _lookup(self.i18n[lang], key)
        if template is None and lang != "en":
            template = _lookup(self.i18n["en"], key)
        if template is None:
            raise ConfigError(f"missing text {key!r} ({lang})")
        return string.Formatter().vformat(str(template), (), _SafeDict(params))

    def side_dependent(self, view_type: str) -> bool:
        return view_type in self.views["side_dependent_views"]

    def min_confidence(self, key: str) -> float:
        return float(self.param(key).get("min_confidence", self.parameter_defaults.get("min_confidence", 0.5)))

    def typed_range(self, key: str, unit: str) -> tuple[float, float] | None:
        """Values a number the doctor types for this parameter in `unit` may take (catalog `typed_range`)."""
        r = (self.param(key).get("typed_range") or {}).get(unit)
        return (float(r[0]), float(r[1])) if r else None


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def load_config(root: str | os.PathLike | None = None) -> Config:
    base = find_config_root(root)
    raw = {name: _load(base, name) for name in CONFIG_FILES}
    digest = hashlib.sha256()
    for name in CONFIG_FILES:
        digest.update(name.encode())
        digest.update((base / name).read_bytes())
    catalog = raw["parameter_catalog.yaml"]
    cfg = Config(
        root=base,
        views=raw["views.yaml"],
        conventions=raw["conventions.yaml"],
        qc_rules=raw["qc_rules.yaml"],
        codes=raw["codes.yaml"]["codes"],
        parameters=catalog["parameters"],
        planner_inputs=catalog.get("planner_inputs", {}),
        parameter_defaults=catalog.get("defaults", {}),
        mediapipe_map=raw["mediapipe_map.yaml"],
        norm_profiles=raw["norms/profiles.yaml"]["profiles"],
        norm_sources=raw["norms/sources.yaml"]["sources"],
        i18n={"uk": raw["i18n/uk.yaml"], "en": raw["i18n/en.yaml"]},
        sha256=digest.hexdigest(),
    )
    problems = validate_config(cfg)
    if problems:
        raise ConfigError("invalid configuration:\n- " + "\n- ".join(problems))
    return cfg


UNITS = {"px", "mm", "deg", "ratio", "category"}
USAGE_GROUPS = {"face_frontal", "smile", "midline", "gingival", "profile", "occlusion_right", "occlusion_left",
                "occlusal_upper", "occlusal_lower", "tissue_status", "shade"}


def _unread_qc_keys(cfg: Config) -> list[str]:
    """Keys of the QC rules that no code of the package names (audit P3-10): a number in the config that nothing
    reads looks like a working threshold and is not one. A key counts as read when its name appears quoted in the
    package's source."""
    src = "\n".join(p.read_text(encoding="utf-8") for p in Path(__file__).resolve().parents[1].rglob("*.py"))
    out = []
    for code, rule in (cfg.qc_rules.get("rules") or {}).items():
        for key in rule if isinstance(rule, dict) else ():
            if f'"{key}"' not in src and f"'{key}'" not in src:
                out.append(f"qc_rules.yaml: {code}.{key} is read by no code")
    return out


def validate_config(cfg: Config) -> list[str]:
    """Cross-file consistency checks (also run by `photoanalysis check-config`)."""
    problems: list[str] = _unread_qc_keys(cfg)
    views = cfg.views["views"]
    for v in cfg.views["side_dependent_views"] + cfg.views["mirror_capable_views"] + cfg.views["incisor_plane_views"]:
        if v not in views:
            problems.append(f"views.yaml: unknown view {v}")
    for proto, spec in cfg.views["protocols"].items():
        for slot in spec["required"] + spec.get("optional", []):
            if slot.split(":")[0] not in views:
                problems.append(f"protocol {proto}: unknown view in slot {slot}")
    for code, info in cfg.codes.items():
        for lang in LANGUAGES:
            if _lookup(cfg.i18n[lang], info["message_key"]) is None:
                problems.append(f"codes.yaml: {code}: missing {lang} text {info['message_key']}")
    for code in cfg.qc_rules["rules"]:
        if code not in cfg.codes or "quality_issue" not in cfg.codes[code]["groups"]:
            problems.append(f"qc_rules.yaml: {code} is not a quality_issue code")
        if code not in cfg.qc_rules["affects"]:
            problems.append(f"qc_rules.yaml: {code} has no 'affects' entry")
    for key, spec in cfg.parameters.items():
        for field in ("unit_calibrated", "unit_uncalibrated"):
            if spec.get(field) not in UNITS:
                problems.append(f"parameter {key}: bad {field}")
        # a field YAML 1.1 reads as a boolean or a number (`no:`, `on:`, `1:`) is lost to every lookup by name
        for field in spec:
            if not isinstance(field, str):
                problems.append(f"parameter {key}: field {field!r} is not a name (YAML read it as {type(field).__name__})")
        # every unit a number can be typed in has its range (audit P0-01): no typed value without bounds
        typed = spec.get("typed_range") or {}
        for unit in {spec.get("unit_calibrated"), spec.get("unit_uncalibrated")} - {"category", None}:
            r = typed.get(unit)
            if not (isinstance(r, list) and len(r) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                                               for v in r) and r[0] < r[1]):
                problems.append(f"parameter {key}: typed_range for {unit} must be [low, high] with low < high")
        for unit in set(typed) - {spec.get("unit_calibrated"), spec.get("unit_uncalibrated")}:
            problems.append(f"parameter {key}: typed_range for {unit}, which is not a unit of the parameter")
        if spec.get("reliability_class") not in {"reliable", "indicative", "3d_only"}:
            problems.append(f"parameter {key}: bad reliability_class")
        for v in spec.get("views", []):
            if v not in views:
                problems.append(f"parameter {key}: unknown view {v}")
        for g in spec.get("qc_groups", []):
            if g not in USAGE_GROUPS:
                problems.append(f"parameter {key}: unknown qc group {g}")
        for lang in LANGUAGES:
            if key not in cfg.i18n[lang].get("param", {}):
                problems.append(f"parameter {key}: missing {lang} display name")
        pk = spec.get("planner_key")
        if pk and pk not in cfg.planner_inputs:
            problems.append(f"parameter {key}: planner key {pk} not declared")
    for pk, spec in cfg.planner_inputs.items():
        if spec.get("role") != pk.split(".")[0]:
            problems.append(f"planner input {pk}: role must match the key prefix")
        if spec.get("frame", "none") not in {"patient_ras", "planner_scan_frame", "image", "none"}:
            problems.append(f"planner input {pk}: bad frame")
    for key, spec in cfg.parameters.items():
        pk = spec.get("planner_key")
        if pk and pk in cfg.planner_inputs and cfg.planner_inputs[pk]["role"] != "info" \
                and spec.get("reliability_class") != "reliable":
            problems.append(f"parameter {key}: only reliable parameters may feed a {cfg.planner_inputs[pk]['role']} (spec 14)")
    for pid, prof in cfg.norm_profiles.items():
        parent = prof.get("inherits")
        if parent and parent not in cfg.norm_profiles:
            problems.append(f"norm profile {pid}: inherits unknown {parent}")
        for key, entry in (prof.get("entries") or {}).items():
            if key not in cfg.parameters:
                problems.append(f"norm profile {pid}: unknown parameter {key}")
                continue
            if entry.get("source_id") not in cfg.norm_sources:
                problems.append(f"norm profile {pid}/{key}: unknown source {entry.get('source_id')}")
            spec = cfg.parameters[key]
            if entry.get("unit") not in {spec.get("unit_calibrated"), spec.get("unit_uncalibrated")}:
                problems.append(f"norm profile {pid}/{key}: unit {entry.get('unit')} matches no parameter unit")
            if "verified" not in entry:
                problems.append(f"norm profile {pid}/{key}: missing 'verified'")
    for name, point in cfg.mediapipe_map["points"].items():
        if not 0 <= int(point["index"]) <= 477:
            problems.append(f"mediapipe_map: {name} index out of range")
    return problems
