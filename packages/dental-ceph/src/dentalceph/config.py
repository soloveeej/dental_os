"""Loading and consistency checks of the clinical configuration (``configs/``).

Everything clinical — landmark definitions, analyses, norms, interpretation rules, uncertainty and
geometry assumptions — is read from YAML here.  Code never holds a norm, threshold or definition.

Where the configuration lives (first found wins):
  1. an explicit directory (CLI ``--config``),
  2. environment variable ``DENTALCEPH_CONFIG``,
  3. ``configs/`` of the source tree (editable install: ``pip install -e .``),
  4. ``configs/`` in the current directory.
"""

from __future__ import annotations

import datetime
import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path

import re

import yaml

ANGLE_KINDS = {"angle3", "line_angle", "axis_angle", "vector_angle", "tilt", "signed_supplement"}
LENGTH_KINDS = {"dist", "sdist", "proj_dist", "perp_dist"}
DERIVED_KINDS = {"ratio", "sum", "difference"}
KINDS = ANGLE_KINDS | LENGTH_KINDS | DERIVED_KINDS
UNITS = {"deg", "mm", "percent"}
GROUPS = {"sagittal", "vertical", "dental", "soft_tissue", "service", "reference_3d"}
DIFFICULTY = {"low", "medium", "high"}
LANDMARK_GROUPS = {"skeletal", "dental", "soft_tissue"}

_COMMON_KEYS = {"name_uk", "group", "unit", "kind", "sign_uk", "note_uk", "fallback", "fallback_flag",
                "verify", "source", "open_question"}
_ENTRY_KEYS = {"mean", "sd", "target", "range", "sex", "age", "sample_mean", "sample_range"}
_UNCONFIRMED = {"verify", "confirm_by_clinician"}
# аудит 17.11, P2-03: the source of a number — a decision of the doctor with an id (configs/decisions.yaml) or an
# article with a PMID or a DOI and the place in it
DECISION_ID_RE = re.compile(r"^(?:[А-ЯҐЄІЇ]{1,2}-?\d+)$")       # А1, Б6, Ж2, З1, Н5, О2, Р14, РЛ-1, ТЗ-7
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_REF_KEYS = {"cite", "pmid", "doi", "where", "note_uk"}
_SOURCE_SKIP = ("version", "unconfirmed", "sources")
# аудит 17.11, P2-09: the register of the doctor's decisions — every decision with its date, text, config keys and
# tests, the rows of the table of 30.10 without a number, and the open questions with what acts now
DECISIONS_FILE = "decisions.yaml"
DECISION_STATUS = ("in_force", "pending", "info")
_DECISION_FIELDS = {"date", "title_uk", "status", "summary_uk", "later_uk", "where_uk", "note_uk", "sets", "keys", "tests",
                    "see"}
_OPEN_FIELDS = {"where_uk", "question_uk", "interim_uk", "keys", "tests", "see"}
KEY_REF_RE = re.compile(r"^([a-z0-9_]+(?:/[a-z0-9_]+)*\.yaml):([A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*)$")
TEST_REF_RE = re.compile(r"^(test_[a-z0-9_]+\.py)::(test_[A-Za-z0-9_]+)$")
_KIND_KEYS = {
    "angle3": {"points"},
    "signed_supplement": {"points"},
    "line_angle": {"lines", "offset_deg"},
    "axis_angle": {"line", "axis"},
    "vector_angle": {"vectors"},
    "tilt": {"line", "perpendicular_to", "tooth"},
    "dist": {"points"},
    "sdist": {"point", "line"},
    "proj_dist": {"points", "line"},
    "perp_dist": {"points", "line"},
    "ratio": {"num", "den"},
    "sum": {"of"},
    "difference": {"of"},
}


class ConfigError(ValueError):
    pass


@dataclass
class Measurement:
    id: str
    analysis: str
    spec: dict

    @property
    def kind(self) -> str:
        return self.spec["kind"]

    @property
    def unit(self) -> str:
        return self.spec["unit"]

    @property
    def name_uk(self) -> str:
        return self.spec.get("name_uk", self.id)

    @property
    def group(self) -> str:
        return self.spec.get("group", "")

    @property
    def fallback(self) -> dict:
        return dict(self.spec.get("fallback") or {})

    @property
    def deps(self) -> list[str]:
        """Other measurements this one is computed from (sum, difference)."""
        return list(self.spec.get("of") or []) if self.kind in ("sum", "difference") else []

    @property
    def points(self) -> list[str]:
        """Point codes used directly (before fallback), in order of appearance, without duplicates."""
        return _unique(spec_points(self.spec))


def _unique(seq):
    out = []
    for s in seq:
        if s not in out:
            out.append(s)
    return out


def spec_points(spec: dict) -> list[str]:
    """Point codes referenced by a measurement spec (nested ``num``/``den`` included)."""
    k = spec.get("kind")
    if k in ("angle3", "signed_supplement", "dist"):
        return list(spec.get("points") or [])
    if k == "line_angle":
        return [p for line in spec.get("lines") or [] for p in line]
    if k == "axis_angle":
        return [*(spec.get("line") or []), *(spec.get("axis") or [])]
    if k == "vector_angle":
        return [p for v in spec.get("vectors") or [] for p in v]
    if k == "tilt":
        tooth = spec.get("tooth") or {}
        base = spec.get("line") or spec.get("perpendicular_to") or []
        return [*base, tooth.get("apex"), tooth.get("tip")]
    if k == "sdist":
        return [spec.get("point"), *(spec.get("line") or [])]
    if k in ("proj_dist", "perp_dist"):
        return [*(spec.get("points") or []), *(spec.get("line") or [])]
    if k == "ratio":
        return [*spec_points(spec.get("num") or {}), *spec_points(spec.get("den") or {})]
    return []


@dataclass
class Config:
    root: Path
    landmarks: dict
    computed: dict
    measurements: dict           # id -> Measurement, in dependency order
    reports: dict                # name -> report dict (sections)
    norm_sets: dict              # set name -> dict
    interpretation: dict
    planner_limits: dict
    uncertainty: dict
    geometry: dict
    datasets: dict
    files: dict = field(default_factory=dict)   # relative path -> sha256
    hash: str = ""
    versions: dict = field(default_factory=dict)  # version strings of the YAML files
    ar_prior: object | None = None               # М2: ar_prior.ArPrior when ar_shift.midpoint_prior is «data»
    norm_files: dict = field(default_factory=dict)  # set name → its file under configs/ (norms/<name>.yaml)
    decisions: dict = field(default_factory=dict)  # аудит 17.11, P2-03, P2-09: id → decision (decisions.yaml)
    unnumbered_decisions: list = field(default_factory=list)  # P2-09: rows of the table of 30.10 without a number
    open_questions: dict = field(default_factory=dict)        # P2-09: id → open question (what acts now)
    register_version: str | None = None
    register_raw: dict = field(default_factory=dict)           # the register as read (check_config checks its shape)

    @property
    def point_codes(self) -> set[str]:
        return set(self.landmarks) | set(self.computed)

    @property
    def default_norm_set(self) -> str:
        defaults = [n for n, s in self.norm_sets.items() if s.get("default")]
        return defaults[0] if defaults else ""

    def report(self, name: str = "mvp") -> dict:
        if name not in self.reports:
            raise ConfigError(f"немає набору звіту «{name}» у configs/analyses/")
        return self.reports[name]

    def report_measurements(self, name: str = "mvp") -> list[str]:
        return [m for s in self.report(name)["sections"] for m in s["measurements"]]

    def computed_closure(self, codes) -> set[str]:
        """Base landmark codes that the given point codes depend on (computed points expanded)."""
        from .geometry.constructs import _refs

        out, stack = set(), list(codes)
        while stack:
            c = stack.pop()
            if c in self.computed:
                stack.extend(_refs(self.computed[c]["construct"]))
            else:
                out.add(c)
        return out

    def point_dependencies(self, codes) -> set[str]:
        """All codes the given point codes depend on, intermediate computed points included."""
        from .geometry.constructs import _refs

        out, stack = set(), list(codes)
        while stack:
            c = stack.pop()
            if c in out:
                continue
            out.add(c)
            if c in self.computed:
                stack.extend(_refs(self.computed[c]["construct"]))
        return out

    def measurement_points(self, mid: str, with_fallback: bool = True) -> set[str]:
        """All points (direct, through dependencies and fallbacks) a measurement can use."""
        m = self.measurements[mid]
        pts = set(m.points)
        if with_fallback:
            pts |= set(m.fallback.values())
        for d in m.deps:
            pts |= self.measurement_points(d, with_fallback)
        return pts


# ---------------------------------------------------------------------------- loading

def default_config_dir() -> Path:
    env = os.environ.get("DENTALCEPH_CONFIG")
    candidates = [Path(env)] if env else []
    candidates += [Path(__file__).resolve().parents[2] / "configs", Path.cwd() / "configs"]
    for c in candidates:
        if (c / "landmarks.yaml").is_file():
            return c
    raise ConfigError("не знайдено теки configs/ (вкажіть --config або змінну DENTALCEPH_CONFIG)")


def _load_yaml(path: Path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


PRIORS_DIR = "priors"     # М2: files of the prior of Ar — in the hash only when the configs use one (load_config)
# крок 3 етапу 2: профілі апаратів читає лише import (блоки файлу точок несуть назву й sha256 профілю) — не в хеші
DEVICES_DIR = "devices"


def _hash_files(root: Path) -> tuple[dict, str]:
    files = {}
    h = hashlib.sha256()
    for p in sorted(root.rglob("*.yaml")):
        rel = p.relative_to(root).as_posix()
        if rel.split("/", 1)[0] in (PRIORS_DIR, DEVICES_DIR):
            continue                       # огляд М (m6 e): an unused prior file must not change every seed
        if rel == DECISIONS_FILE:
            continue                       # аудит 17.11, P2-09: the register is a record (dates, texts, keys, tests)
            #                                — it changes no number, so its edits change neither the hash nor the seeds
        data = p.read_bytes()
        files[rel] = hashlib.sha256(data).hexdigest()
        h.update(rel.encode() + b"\0" + data + b"\0")
    return files, h.hexdigest()


def _toposort(measurements: dict) -> dict:
    order, state = [], {}

    def visit(mid, chain=()):
        if state.get(mid) == "done":
            return
        if state.get(mid) == "active":
            raise ConfigError(f"циклічна залежність вимірів: {' -> '.join(chain + (mid,))}")
        state[mid] = "active"
        for d in measurements[mid].deps:
            if d in measurements:
                visit(d, chain + (mid,))
        state[mid] = "done"
        order.append(mid)

    for mid in measurements:
        visit(mid)
    return {m: measurements[m] for m in order}


def _typed(v, typ):
    """A part of the register of the right type, or an empty one (check_config names the wrong type)."""
    return v if isinstance(v, typ) else typ()


def load_config(root: str | Path | None = None, check: bool = True) -> Config:
    root = Path(root) if root else default_config_dir()
    if not (root / "landmarks.yaml").is_file():
        raise ConfigError(f"у {root} немає landmarks.yaml")
    lm = _load_yaml(root / "landmarks.yaml") or {}
    measurements, reports, dup = {}, {}, []
    versions = {"landmarks": lm.get("version"), "analyses": {}, "rules": {}}
    for p in sorted((root / "analyses").glob("*.yaml")):
        d = _load_yaml(p) or {}
        if "report" in d:
            reports[d["report"]] = d
            continue
        name = d.get("analysis", p.stem)
        versions["analyses"][name] = d.get("version")
        for mid, spec in (d.get("measurements") or {}).items():
            if mid in measurements:
                dup.append(f"{mid} ({measurements[mid].analysis} і {name})")
            measurements[mid] = Measurement(mid, name, spec or {})
    if dup:
        raise ConfigError("повторені id вимірів: " + ", ".join(dup))
    norm_sets, norm_files = {}, {}
    for p in sorted((root / "norms").glob("*.yaml")):
        d = _load_yaml(p) or {}
        norm_sets[d.get("set", p.stem)] = d
        norm_files[d.get("set", p.stem)] = f"norms/{p.name}"
    datasets = {}
    for p in sorted((root / "datasets").glob("*.yaml")):
        d = _load_yaml(p) or {}
        datasets[d.get("dataset", p.stem)] = d
    rules = root / "rules"
    for p in sorted(rules.glob("*.yaml")):
        versions["rules"][p.stem] = (_load_yaml(p) or {}).get("version")
    files, digest = _hash_files(root)
    dec = root / DECISIONS_FILE
    reg = (_load_yaml(dec) or {}) if dec.is_file() else {}
    reg = reg if isinstance(reg, dict) else {}          # not a mapping: check_config reports the missing version
    cfg = Config(
        root=root,
        landmarks=lm.get("landmarks") or {},
        computed=lm.get("computed") or {},
        measurements=_toposort(measurements),
        reports=reports,
        norm_sets=norm_sets,
        interpretation=_load_yaml(rules / "interpretation.yaml") or {},
        planner_limits=_load_yaml(rules / "planner_limits.yaml") or {},
        uncertainty=_load_yaml(root / "uncertainty.yaml") or {},
        geometry=_load_yaml(root / "geometry.yaml") or {},
        datasets=datasets,
        files=files,
        hash=digest,
        versions=versions,
        norm_files=norm_files,
        decisions=_typed(reg.get("decisions"), dict),
        unnumbered_decisions=_typed(reg.get("unnumbered"), list),
        open_questions=_typed(reg.get("open"), dict),
        register_version=reg.get("version"),
        register_raw=reg,
    )
    if check:
        problems = check_config(cfg)
        if problems:
            raise ConfigError("помилки конфігурації:\n  - " + "\n  - ".join(problems))
    ars = cfg.geometry.get("ar_shift") or {}
    if ars.get("midpoint_prior", "uniform") == "data":
        # М2: the prior of the mid-sagittal Ar from data — a file inside configs/ (so that it is part of the hash of
        # the configs, and of the seeds of the Monte-Carlo)
        from .ar_prior import load_prior

        f = root / str(ars.get("midpoint_prior_file") or "")
        if not f.is_file() or root.resolve() not in f.resolve().parents:
            raise ConfigError(f"ar_shift.midpoint_prior_file — файл апріорного всередині {root} (немає {f}); "
                              "створює його `dentalceph ar-prior-fit`")
        try:
            cfg.ar_prior = load_prior(f)
        except ValueError as e:
            raise ConfigError(f"апріорне положення Ar: {e}") from e
        # the file in use is part of the hash (and of the seeds of the Monte-Carlo), wherever under configs/ it is
        data = f.read_bytes()
        rel = f.resolve().relative_to(root.resolve()).as_posix()
        cfg.files[rel] = hashlib.sha256(data).hexdigest()
        cfg.hash = hashlib.sha256((cfg.hash + "\0" + rel + "\0").encode() + data).hexdigest()
    return cfg


# ---------------------------------------------------------------------------- checks

def _is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _check_points(where: str, pts, known: set, problems: list, n: int | None = None):
    if not isinstance(pts, list) or (n is not None and len(pts) != n):
        problems.append(f"{where}: очікується список з {n} точок, маємо {pts!r}")
        return
    for p in pts:
        if p not in known:
            problems.append(f"{where}: невідома точка {p!r}")


def _check_measure_spec(where: str, spec: dict, known: set, problems: list, nested: bool = False):
    kind = spec.get("kind")
    if kind not in KINDS:
        problems.append(f"{where}: невідомий kind {kind!r}")
        return
    allowed = _KIND_KEYS[kind] | ({"kind"} if nested else _COMMON_KEYS)
    for k in spec:
        if k not in allowed:
            problems.append(f"{where}: зайвий ключ {k!r} для kind {kind}")
    if kind in ("angle3", "signed_supplement"):
        _check_points(where, spec.get("points"), known, problems, 3)
    elif kind == "dist":
        _check_points(where, spec.get("points"), known, problems, 2)
    elif kind == "line_angle":
        lines = spec.get("lines")
        if not isinstance(lines, list) or len(lines) != 2:
            problems.append(f"{where}: lines — дві лінії")
        else:
            for ln in lines:
                _check_points(where, ln, known, problems, 2)
        if "offset_deg" in spec and not _is_num(spec["offset_deg"]):
            problems.append(f"{where}: offset_deg — число, °")
    elif kind == "axis_angle":
        _check_points(where, spec.get("line"), known, problems, 2)
        _check_points(where, spec.get("axis"), known, problems, 2)
    elif kind == "vector_angle":
        vs = spec.get("vectors")
        if not isinstance(vs, list) or len(vs) != 2:
            problems.append(f"{where}: vectors — два вектори")
        else:
            for v in vs:
                _check_points(where, v, known, problems, 2)
    elif kind == "tilt":
        if ("line" in spec) == ("perpendicular_to" in spec):
            problems.append(f"{where}: tilt — рівно одне з line / perpendicular_to")
        _check_points(where, spec.get("line") or spec.get("perpendicular_to"), known, problems, 2)
        tooth = spec.get("tooth") or {}
        if set(tooth) != {"apex", "tip"}:
            problems.append(f"{where}: tooth — apex і tip")
        else:
            _check_points(where, [tooth["apex"], tooth["tip"]], known, problems, 2)
    elif kind == "sdist":
        _check_points(where, [spec.get("point")], known, problems, 1)
        _check_points(where, spec.get("line"), known, problems, 2)
    elif kind in ("proj_dist", "perp_dist"):
        _check_points(where, spec.get("points"), known, problems, 2)
        _check_points(where, spec.get("line"), known, problems, 2)
    elif kind == "ratio":
        for part in ("num", "den"):
            sub = spec.get(part)
            if not isinstance(sub, dict) or sub.get("kind") != "dist":
                problems.append(f"{where}: {part} — вкладений вимір kind: dist")
            else:
                _check_measure_spec(f"{where}.{part}", sub, known, problems, nested=True)


def check_config(cfg: Config) -> list[str]:
    """All consistency problems, in Ukrainian; empty list = configuration is consistent."""
    problems: list[str] = []
    known = cfg.point_codes

    # landmarks
    for code, d in cfg.landmarks.items():
        w = f"landmarks.{code}"
        for k in ("name_uk", "definition_uk", "group", "difficulty"):
            if not d.get(k):
                problems.append(f"{w}: немає {k}")
        if d.get("group") and d["group"] not in LANDMARK_GROUPS:
            problems.append(f"{w}: невідома група {d['group']!r}")
        if d.get("difficulty") and d["difficulty"] not in DIFFICULTY:
            problems.append(f"{w}: difficulty має бути low / medium / high")
        if not d.get("sources"):
            problems.append(f"{w}: немає джерела (sources)")
        if not d.get("verify") and not d.get("decided"):
            problems.append(f"{w}: визначення не звірене й не затверджене — потрібне verify: true або decided")
        if "bilateral" not in d:
            problems.append(f"{w}: не вказано bilateral")
    for code, d in cfg.computed.items():
        w = f"computed.{code}"
        if code in cfg.landmarks:
            problems.append(f"{w}: код збігається з точкою з landmarks")
        c = d.get("construct") or {}
        op = c.get("op")
        if op == "midpoint":
            _check_points(w, c.get("points"), known, problems, 2)
        elif op == "intersection":
            lines = c.get("lines")
            if not isinstance(lines, list) or len(lines) != 2:
                problems.append(f"{w}: intersection — дві лінії")
            else:
                for ln in lines:
                    _check_points(w, ln, known, problems, 2)
        elif op == "projection":
            _check_points(w, [c.get("point")], known, problems, 1)
            _check_points(w, c.get("line"), known, problems, 2)
        else:
            problems.append(f"{w}: невідома побудова {op!r}")
        if not d.get("sources"):
            problems.append(f"{w}: немає джерела (sources)")
    if not problems:
        from .geometry.constructs import construct_order

        try:
            construct_order(cfg.computed)
        except ValueError as e:
            problems.append(str(e))

    # measurements
    for mid, m in cfg.measurements.items():
        w = f"{m.analysis}.{mid}"
        s = m.spec
        for k in ("name_uk", "group", "unit", "kind"):
            if not s.get(k):
                problems.append(f"{w}: немає {k}")
        if s.get("unit") and s["unit"] not in UNITS:
            problems.append(f"{w}: невідома одиниця {s['unit']!r}")
        if s.get("group") and s["group"] not in GROUPS:
            problems.append(f"{w}: невідома група {s['group']!r}")
        _check_measure_spec(w, s, known, problems)
        kind, unit = s.get("kind"), s.get("unit")
        if kind in ANGLE_KINDS and unit != "deg":
            problems.append(f"{w}: kind {kind} дає градуси, unit має бути deg")
        if kind in LENGTH_KINDS and unit != "mm":
            problems.append(f"{w}: kind {kind} дає мм, unit має бути mm")
        if kind == "ratio" and unit != "percent":
            problems.append(f"{w}: ratio дає відсотки, unit має бути percent")
        if kind in ("sum", "difference"):
            of = s.get("of")
            if not isinstance(of, list) or not of or (kind == "difference" and len(of) != 2):
                problems.append(f"{w}: of — список вимірів (для difference — два)")
            else:
                for d in of:
                    if d not in cfg.measurements:
                        problems.append(f"{w}: невідомий вимір {d!r}")
                    elif cfg.measurements[d].unit != unit:
                        problems.append(f"{w}: {d} має іншу одиницю")
        fb = s.get("fallback")
        if fb is not None:
            if not isinstance(fb, dict) or not fb:
                problems.append(f"{w}: fallback — словник точка → запасна точка")
            else:
                for a, b in fb.items():
                    if a not in m.points:
                        problems.append(f"{w}: fallback для точки {a!r}, якої вимір не використовує")
                    if b not in known:
                        problems.append(f"{w}: невідома запасна точка {b!r}")
            if not s.get("fallback_flag"):
                problems.append(f"{w}: fallback без fallback_flag")
        if s.get("open_question") is not None:
            if not isinstance(s["open_question"], str) or not s["open_question"]:
                problems.append(f"{w}: open_question — номер питання з плану (наприклад, Б12)")
            elif not s.get("verify"):
                problems.append(f"{w}: вимір з відкритим питанням має бути verify: true")

    # reports
    if "mvp" not in cfg.reports:
        problems.append("analyses/mvp.yaml: немає набору звіту mvp")
    for name, r in cfg.reports.items():
        seen = set()
        for sec in r.get("sections") or []:
            if not sec.get("title_uk"):
                problems.append(f"звіт {name}: розділ без title_uk")
            for mid in sec.get("measurements") or []:
                if mid not in cfg.measurements:
                    problems.append(f"звіт {name}: невідомий вимір {mid!r}")
                if mid in seen:
                    problems.append(f"звіт {name}: вимір {mid} двічі")
                seen.add(mid)

    # norms
    defaults = [n for n, s in cfg.norm_sets.items() if s.get("default")]
    if len(defaults) != 1:
        problems.append(f"norms: має бути рівно один набір default: true, маємо {defaults}")
    for set_name, ns in cfg.norm_sets.items():
        # аудит 17.11, P1-03: the age of the population of the set.  The default set must state it (a norm of adults
        # went to a child of 9 with a status and no flag); an entry with its own age band is matched by that band
        band = ns.get("population_age_years")
        band_ok = (isinstance(band, list) and len(band) == 2 and all(x is None or (_is_num(x) and x >= 0) for x in band)
                   and any(x is not None for x in band) and (band[0] is None or band[1] is None or band[0] < band[1]))
        if band is not None and not band_ok:
            problems.append(f"norms/{set_name}: population_age_years — [від, до] у роках, null — без межі (хоч одна "
                            "межа — число)")
        if ns.get("default") and band is None:
            problems.append(f"norms/{set_name}: набір за замовчуванням має назвати вік своєї популяції — "
                            "population_age_years: [від, до] (для дорослих — [18, null])")
        # огляд P2-03, № 6: the numbers of the set outside its norms (the age of the population, the assumed
        # magnification) — a mark or a source, as in geometry.yaml
        top, wf = {k: v for k, v in ns.items() if k != "norms"}, cfg.norm_files.get(set_name, f"norms/{set_name}.yaml")
        problems += _check_unconfirmed(wf, top)
        problems += check_sources(wf, top, cfg.decisions)
        pol = (ns.get("policy") or {}).get("linear_unknown_magnification", "no_z")
        if pol not in ("no_z", "assume"):
            problems.append(f"norms/{set_name}: policy.linear_unknown_magnification — no_z або assume")
        if pol == "assume":
            am = (ns.get("policy") or {}).get("assume_magnification")
            if not (isinstance(am, list) and am and all(_is_num(x) and 1.0 <= x <= 1.3 for x in am)):
                problems.append(f"norms/{set_name}: assume_magnification — список чисел 1,0…1,3")
        for mid, n in (ns.get("norms") or {}).items():
            w = f"norms/{set_name}.{mid}"
            if mid not in cfg.measurements:
                problems.append(f"{w}: невідомий вимір")
                continue
            unit = cfg.measurements[mid].unit
            if n.get("unit") != unit:
                problems.append(f"{w}: unit норми {n.get('unit')!r} не збігається з одиницею виміру {unit!r}")
            if "source" not in n:
                problems.append(f"{w}: не вказано source (null — якщо джерело не встановлено)")
            if n.get("source") is None and not n.get("no_z"):
                problems.append(f"{w}: без джерела норма може бути лише довідкою (no_z: true)")
            # аудит 17.11, P2-03: a norm without verify names where it comes from — an article with a PMID or a DOI
            # and the place in it, or a decision of the doctor with an id (a reference-only norm without a source
            # is marked by no_z already)
            refs, ref_ok = n.get("ref"), False
            if refs is not None:
                if not isinstance(refs, list) or not refs:
                    problems.append(f"{w}: ref — непорожній список посилань")
                else:
                    for i, r in enumerate(refs):
                        probs, ok = _check_ref(f"{w}.ref[{i}]", r, cfg.decisions)
                        key = f"{cfg.norm_files.get(set_name, f'norms/{set_name}.yaml')}:norms.{mid}.entries"
                        if ok and isinstance(r, dict) and "decision" in r \
                                and not covers(cfg.decisions[r["decision"]].get("sets"), key):
                            # аудит 17.11, P2-09: a norm rests on a decision only when the decision named its numbers
                            probs.append(f"{w}.ref[{i}]: рішення {r['decision']} у реєстрі не встановлює {key} (sets у "
                                         "configs/decisions.yaml — записи норми, які встановило рішення)")
                            ok = False
                        problems += probs
                        ref_ok = ref_ok or ok
            if not n.get("verify") and not (n.get("no_z") and n.get("source") is None) and not ref_ok:
                problems.append(f"{w}: норма без verify — потрібне ref: стаття з PMID чи DOI і місцем у ній (where) "
                                "або рішення лікаря з ідентифікатором (decision, configs/decisions.yaml); до того — "
                                "verify: true (аудит 17.11, P2-03)")
            mag = n.get("magnification")
            if unit == "mm":
                if mag is None:
                    problems.append(f"{w}: для лінійного виміру вкажіть magnification (число або unknown)")
                elif not (mag == "unknown" or (_is_num(mag) and 1.0 <= mag <= 1.3)):
                    problems.append(f"{w}: magnification — unknown або число 1,0…1,3")
            elif mag is not None:
                problems.append(f"{w}: magnification лише для лінійних вимірів")
            entries = n.get("entries")
            if not isinstance(entries, list) or not entries:
                problems.append(f"{w}: немає entries")
                continue
            for i, e in enumerate(entries):
                we = f"{w}.entries[{i}]"
                if not isinstance(e, dict):
                    problems.append(f"{we}: запис має бути словником")
                    continue
                kinds = [k for k in ("mean", "target", "range") if k in e]
                if len(kinds) != 1:
                    problems.append(f"{we}: рівно одне з mean, target, range (маємо {kinds or 'жодного'})")
                for k in ("mean", "target", "sample_mean"):
                    if k in e and not _is_num(e[k]):
                        problems.append(f"{we}: {k} має бути числом, маємо {e[k]!r}")
                if "sample_range" in e and not (isinstance(e["sample_range"], list) and len(e["sample_range"]) == 2
                                                and all(_is_num(x) for x in e["sample_range"])):
                    problems.append(f"{we}: sample_range — [від, до]")
                if "sd" in e and not (_is_num(e["sd"]) and e["sd"] > 0):
                    problems.append(f"{we}: sd має бути додатним числом")
                if "sd" in e and "mean" not in e:
                    problems.append(f"{we}: sd без mean")
                if "range" in e and not (isinstance(e["range"], list) and len(e["range"]) == 2
                                         and all(_is_num(x) for x in e["range"]) and e["range"][0] < e["range"][1]):
                    problems.append(f"{we}: range — [від, до]")
                if e.get("sex") not in (None, "M", "F"):
                    problems.append(f"{we}: sex — M або F")
                if "age" in e:
                    a = e["age"]
                    if not (isinstance(a, list) and len(a) == 2 and all(x is None or _is_num(x) for x in a)
                            and (a[0] is None or a[1] is None or a[0] < a[1])):
                        problems.append(f"{we}: age — [від, до], null — без межі")
                for k in e:
                    if k not in _ENTRY_KEYS:
                        problems.append(f"{we}: зайвий ключ {k!r}")
            # two entries that can match the same patient with the same specificity → ambiguous choice
            good = [e for e in entries if isinstance(e, dict)]
            for i, a in enumerate(good):
                for b in good[i + 1:]:
                    sex_ok = a.get("sex") is None or b.get("sex") is None or a.get("sex") == b.get("sex")
                    if sex_ok and _ages_overlap(a.get("age"), b.get("age")) and _specificity(a) == _specificity(b):
                        problems.append(f"{w}: два записи підходять тому самому пацієнтові (стать / вік перетинаються)")

    # rules
    problems += _check_rules(cfg)

    # uncertainty
    u = cfg.uncertainty
    if not (_is_num(u.get("samples")) and _is_num(u.get("min_samples")) and u["samples"] >= u["min_samples"] >= 100):
        problems.append("uncertainty.yaml: samples ≥ min_samples ≥ 100")
    sig = u.get("sigma_mm") or {}
    if not isinstance(sig, dict):                    # огляд P2-03, № 5: a message, not a traceback
        problems.append("uncertainty.yaml: sigma_mm — {default, per_landmark, source}, маємо "
                        f"{type(sig).__name__} {sig!r}")
        sig = {}
    if not isinstance(sig.get("per_landmark") or {}, dict):
        problems.append("uncertainty.yaml: sigma_mm.per_landmark — точка → σ")
        sig = {**sig, "per_landmark": {}}
    if sig.get("default") is not None and not (_is_num(sig["default"]) and sig["default"] > 0):
        problems.append("uncertainty.yaml: sigma_mm.default — додатне число або null")
    # аудит 17.11, P2-11: σ of the points switches the intervals on — only with where the numbers come from
    if (sig.get("default") is not None or sig.get("per_landmark")) \
            and not (isinstance(sig.get("source"), str) and sig["source"].strip()):
        problems.append("uncertainty.yaml: sigma_mm — σ точок лише з джерелом: sigma_mm.source — звідки ці числа "
                        "(набір і розрахунок етапу 3 чи інше); для дослідів — --sigma-mm (аудит 17.11, P2-11)")
    for k in sig:
        if k not in ("default", "per_landmark", "source"):
            problems.append(f"uncertainty.yaml: sigma_mm — зайвий ключ {k!r}")
    for code, v in (sig.get("per_landmark") or {}).items():
        if code not in cfg.landmarks:
            problems.append(f"uncertainty.yaml: sigma_mm.per_landmark — невідома точка {code!r}")
        if _is_num(v):
            if v <= 0:
                problems.append(f"uncertainty.yaml: sigma_mm.per_landmark.{code} — додатне число")
        elif isinstance(v, dict):
            sm = v.get("sigma_mm")
            if not (isinstance(sm, list) and len(sm) == 2 and all(_is_num(x) and x > 0 for x in sm)):
                problems.append(f"uncertainty.yaml: sigma_mm.per_landmark.{code}.sigma_mm — [σ1, σ2] > 0")
            if not _is_num(v.get("angle_deg", 0.0)):
                problems.append(f"uncertainty.yaml: sigma_mm.per_landmark.{code}.angle_deg — число")
            for k in v:
                if k not in ("sigma_mm", "angle_deg"):
                    problems.append(f"uncertainty.yaml: sigma_mm.per_landmark.{code} — зайвий ключ {k!r}")
        else:
            problems.append(f"uncertainty.yaml: sigma_mm.per_landmark.{code} — число або {{sigma_mm: [σ1, σ2], angle_deg}}")
    for k in ("fop_pm2_angle_sigma_deg", "doubling_residual_sigma_factor"):
        if not (_is_num(u.get(k)) and u[k] >= 0):
            problems.append(f"uncertainty.yaml: {k} — невід'ємне число")
    if not _range2(u.get("aspect_ratio_unknown_range"), lo=0.5, hi=2.0):
        problems.append("uncertainty.yaml: aspect_ratio_unknown_range — [від, до] навколо 1")
    problems += _check_uncertainty_zh(u)
    problems += _check_unconfirmed("uncertainty.yaml", u)
    problems += check_sources("uncertainty.yaml", u, cfg.decisions)
    problems += _check_decisions(cfg)

    # geometry
    g = cfg.geometry
    problems += _check_geometry(cfg, known)
    sn = g.get("sn_length_plausible_mm")
    if not (isinstance(sn, list) and len(sn) == 2 and all(_is_num(x) for x in sn) and sn[0] < sn[1]):
        problems.append("geometry.yaml: sn_length_plausible_mm — [від, до]")

    # datasets
    for name, d in cfg.datasets.items():
        for key, v in (d.get("mapping") or {}).items():
            if (v or {}).get("code") not in cfg.landmarks:
                problems.append(f"datasets/{name}: {key} → невідома точка {(v or {}).get('code')!r}")
            if (v or {}).get("status") not in ("same", "similar", "different"):
                problems.append(f"datasets/{name}: {key} — status same / similar / different")
    return problems


def _specificity(e: dict) -> int:
    return int(e.get("sex") is not None) + int(e.get("age") is not None)


_MISSING = object()


def config_path(d: dict, dotted: str):
    """Value at a dotted path ('projection.g.deterministic') or _MISSING."""
    cur = d
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return _MISSING
        cur = cur[part]
    return cur


NUMBER_TEXT_RE = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")


def _numberlike(v) -> bool:
    """A number, or text that reads as one («0.3», «1e-6» — PyYAML 1.1 reads 1e-6 without a dot as text): огляд P2-03,
    № 10.  true / false are switches, not numbers."""
    return _is_num(v) or (isinstance(v, str) and NUMBER_TEXT_RE.fullmatch(v.strip()) is not None)


def numeric_keys(d: dict, prefix: str = ""):
    """Аудит 17.11, P2-03: the dotted key of every number of a config — a number (or text that reads as one), or a
    list holding numbers at any depth, in lists or mappings inside it (one key for the whole list) — outside the
    top-level version, unconfirmed and sources."""
    for k, v in d.items():
        if not prefix and k in _SOURCE_SKIP:
            continue
        key = f"{prefix}.{k}" if prefix else str(k)
        if _numberlike(v):
            yield key
        elif isinstance(v, dict):
            yield from numeric_keys(v, key)
        elif isinstance(v, list):
            if _holds_number(v):
                yield key
            for x in v:
                if isinstance(x, dict):
                    yield from numeric_keys(x, key)


def _holds_number(v) -> bool:
    if isinstance(v, dict):
        return any(_holds_number(x) for x in v.values())
    return _numberlike(v) or (isinstance(v, list) and any(_holds_number(x) for x in v))


def dotted_keys(d: dict, prefix: str = ""):
    """Keys with a dot outside the top-level unconfirmed and sources (whose keys are dotted paths): «a.b: 7» next to
    «a: {b: …}» would take the source of «a»."""
    for k, v in d.items():
        if not prefix and k in _SOURCE_SKIP:
            continue
        key = f"{prefix}.{k}" if prefix else str(k)
        if "." in str(k):
            yield key
        if isinstance(v, dict):
            yield from dotted_keys(v, key)


def _ancestors(key: str) -> set[str]:
    parts = key.split(".")
    return {".".join(parts[:i]) for i in range(1, len(parts) + 1)}


def _check_ref(where: str, ref, decisions: dict) -> tuple[list[str], bool]:
    """Problems of one reference, and whether it names the source of a number: a decision of the doctor that the
    register has, or an article with a PMID or a DOI and the place in it (``where``; null — the article is named, the
    number not found in it)."""
    if not isinstance(ref, dict):
        return [f"{where}: посилання — {{decision: ідентифікатор}} або {{cite, pmid, doi, where}}"], False
    if "decision" in ref:
        out = [f"{where}: зайвий ключ {k!r} (рішення — decision і note_uk)" for k in ref if k not in ("decision",
                                                                                                    "note_uk")]
        did = ref["decision"]
        if not (isinstance(did, str) and DECISION_ID_RE.fullmatch(did)):
            out.append(f"{where}: decision — ідентифікатор рішення лікаря (А1, З1, Н5, РЛ-1 …), маємо {did!r}")
        elif did not in decisions:
            out.append(f"{where}: рішення {did} немає в configs/decisions.yaml")
        elif not isinstance(decisions[did], dict):
            # огляд 25.11, № 18: запис не словником — повідомлення, а не traceback у check_sources
            out.append(f"{where}: запис рішення {did} у configs/decisions.yaml — не словник; число на ньому не "
                       "тримається")
        elif decisions[did].get("status") != "in_force":
            # аудит 17.11, P2-09: a number rests only on a decision in force (not on a pending one or a note)
            out.append(f"{where}: рішення {did} не чинне (status: {decisions[did].get('status')}) — число на ньому "
                       "не тримається")
        return out, not out
    out = [f"{where}: зайвий ключ {k!r}" for k in ref if k not in _REF_KEYS]
    if not (isinstance(ref.get("cite"), str) and ref["cite"].strip()):
        out.append(f"{where}: cite — автори, рік, видання")
    pmid, doi, loc = ref.get("pmid"), ref.get("doi"), ref.get("where")
    if pmid is not None and not (isinstance(pmid, int) and not isinstance(pmid, bool) and pmid > 0):
        out.append(f"{where}: pmid — додатне ціле число (PubMed), маємо {pmid!r}")
    if doi is not None and not (isinstance(doi, str) and DOI_RE.fullmatch(doi)):
        out.append(f"{where}: doi — 10.xxxx/…, маємо {doi!r}")
    if loc is not None and not (isinstance(loc, str) and loc.strip()):
        out.append(f"{where}: where — сторінка, таблиця чи «анотація»; null — число в статті не знайдено")
    return out, not out and (pmid is not None or doi is not None) and loc is not None


def check_sources(where: str, d: dict, decisions: dict) -> list[str]:
    """Аудит 17.11, P2-03: every number of the config is either unconfirmed (an entry for its key or a key above it)
    or has a source in ``sources`` (for its key or a key above): a decision of the doctor with an id or an article
    with a PMID or a DOI and the place in it.  An article at a number that stays unconfirmed says what of it is
    checked."""
    out, counted = [], set()
    src = d.get("sources")
    if src is not None and not isinstance(src, dict):
        return [f"{where}: sources — ключ → посилання чи список посилань"]
    for k, v in (src or {}).items():
        if config_path(d, k) is _MISSING or k.split(".")[0] in _SOURCE_SKIP:
            out.append(f"{where}: sources.{k} — такого параметра немає")
            continue
        refs = v if isinstance(v, list) else [v]
        if not refs:
            out.append(f"{where}: sources.{k} — порожній список")
        for i, r in enumerate(refs):
            w_ = f"{where}: sources.{k}" + (f"[{i}]" if isinstance(v, list) else "")
            probs, ok = _check_ref(w_, r, decisions)
            if ok and "decision" in r and not covers(decisions[r["decision"]].get("sets"), f"{where}:{k}"):
                # аудит 17.11, P2-09: a number rests on a decision only when the register says the decision set it
                # (sets: the key and the value, which check-config compares with the configuration)
                probs.append(f"{w_}: рішення {r['decision']} у реєстрі не встановлює {where}:{k} (sets у "
                             "configs/decisions.yaml — цей ключ чи ключ вище і значення)")
                ok = False
            out += probs
            if ok:
                counted.add(k)
    marked = set(d.get("unconfirmed") or {})
    bare = [key for key in numeric_keys(d) if not _ancestors(key) & (marked | counted)]
    out += [f"{where}: {key} — число без джерела" for key in bare]
    if bare:
        # огляд P2-03, № 13: the explanation once, not with every number
        out.append(f"{where}: числу без джерела — запис у unconfirmed (verify), рішення лікаря, що його встановило "
                   "(sources: {decision: …}; sets у configs/decisions.yaml), чи стаття з PMID або DOI і місцем у ній "
                   "(sources: {cite, pmid, doi, where}) — аудит 17.11, P2-03")
    out += [f"{where}: ключ {key!r} з крапкою — крапка розділяє рівні, тож такий ключ неоднозначний (огляд P2-03, № 10)"
            for key in dotted_keys(d)]
    return out


def covers(keys, key: str) -> bool:
    """Аудит 17.11, P2-09: whether a list of «file:dotted.key» entries holds ``key`` or a key above it."""
    return any(isinstance(k, str) and (k == key or key.startswith(k + ".")) for k in (keys or []))


def _nonempty(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def is_date(v) -> bool:
    """A calendar date: «РРРР-ММ-ДД» (an existing day, nothing after it) or a YAML date written without quotes."""
    if isinstance(v, datetime.date) and not isinstance(v, datetime.datetime):
        return True
    if not (isinstance(v, str) and DATE_RE.fullmatch(v)):
        return False
    try:
        datetime.date.fromisoformat(v)
    except ValueError:
        return False
    return True


def _same(a, b) -> bool:
    """Equal values of a config (1 and 1.0 alike; None, lists and mappings compared through)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) == float(b)
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def follow_register(root: str | Path, rel: str) -> list[str]:
    """Аудит 17.11, P2-09: in a COPY of the configuration whose file ``rel`` was changed on purpose — a comparison
    variant of the coverage, a test of behaviour — the values that decisions of the copy's register set follow the file,
    as a new decision would.  The shipped register is never edited this way.  Returns the keys that followed."""
    root = Path(root)
    reg_p = root / DECISIONS_FILE
    if rel == DECISIONS_FILE or not reg_p.is_file() or not (root / rel).is_file():
        return []
    reg, doc, changed = _load_yaml(reg_p) or {}, _load_yaml(root / rel), []
    for d in [*((reg.get("decisions") or {}).values()), *(reg.get("unnumbered") or [])]:
        sets = d.get("sets") if isinstance(d, dict) else None
        for ref in list(sets or {}):
            f, _, key = str(ref).partition(":")
            v = config_path(doc, key) if f == rel else _MISSING
            if v is not _MISSING and not _same(v, sets[ref]):
                sets[ref] = v
                changed.append(ref)
    if changed:
        reg_p.write_text(yaml.safe_dump(reg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return changed


def _config_doc(root: Path, f: str, docs: dict):
    if f not in docs:
        p = root / f
        docs[f] = _load_yaml(p) if p.is_file() and f != DECISIONS_FILE else _MISSING
    return docs[f]


def _check_refs_of(w: str, d: dict, root: Path, docs: dict, ids: set) -> list[str]:
    """sets (a key of a config file and the value the decision set, compared with the file), keys (each a key of a
    config file), tests («file::test» — their being there is checked by the package's test) and see (ids of the
    register) of one entry of the register."""
    out = []
    sets = d.get("sets")
    if sets is not None:
        if not isinstance(sets, dict) or not sets:
            out.append(f"{w}: sets — «файл.yaml:ключ» → значення, яке встановило рішення")
        else:
            for ref, want in sets.items():
                m = KEY_REF_RE.fullmatch(ref) if isinstance(ref, str) else None
                if m is None:
                    out.append(f"{w}: sets — «файл.yaml:ключ.через.крапку» у configs/, маємо {ref!r}")
                    continue
                doc = _config_doc(root, m.group(1), docs)
                have = _MISSING if doc is _MISSING else config_path(doc, m.group(2))
                if doc is _MISSING:
                    out.append(f"{w}: sets — файлу configs/{m.group(1)} немає")
                elif have is _MISSING:
                    out.append(f"{w}: sets — у configs/{m.group(1)} немає ключа {m.group(2)}")
                elif not _same(have, want):
                    out.append(f"{w}: {ref} = {have!r} у конфігурації, а рішення встановило {want!r} — змінити число "
                               "можна лише новим рішенням лікаря (аудит 17.11, P2-09)")
    for name, rx in (("keys", KEY_REF_RE), ("tests", TEST_REF_RE)):
        v = d.get(name)
        if v is None:
            continue
        if not isinstance(v, list) or not v:
            out.append(f"{w}: {name} — непорожній список")
            continue
        for ref in v:
            m = rx.fullmatch(ref) if isinstance(ref, str) else None
            if m is None:
                out.append(f"{w}: {name} — " + ("«файл.yaml:ключ.через.крапку» у configs/" if name == "keys" else
                                                "«test_файл.py::test_назва» у tests/") + f", маємо {ref!r}")
                continue
            if name == "keys":
                f, key = m.group(1), m.group(2)
                doc = _config_doc(root, f, docs)
                if doc is _MISSING:
                    out.append(f"{w}: keys — файлу configs/{f} немає")
                elif config_path(doc, key) is _MISSING:
                    out.append(f"{w}: keys — у configs/{f} немає ключа {key}")
    see = d.get("see")
    if see is not None:
        if not isinstance(see, list) or not see:
            out.append(f"{w}: see — непорожній список ідентифікаторів")
        else:
            out += [f"{w}: see — {s!r} немає в реєстрі" for s in see if s not in ids]
    return out


def _check_decision_entry(w: str, d, root: Path, docs: dict, ids: set, extra=()) -> list[str]:
    if not isinstance(d, dict):
        return [f"{w} — {{date, status, summary_uk, keys / tests …}}"]
    out = []
    if not is_date(d.get("date")):
        out.append(f"{w}: date — РРРР-ММ-ДД, коли рішення прийнято")
    if not _nonempty(d.get("summary_uk")):
        out.append(f"{w}: summary_uk — що каже рішення")
    st = d.get("status")
    if st not in DECISION_STATUS:
        out.append(f"{w}: status — {' / '.join(DECISION_STATUS)}, маємо {st!r}")
    elif st == "in_force" and not (d.get("sets") or d.get("keys") or d.get("tests")):
        out.append(f"{w}: чинне рішення — значення (sets), ключ конфігурації (keys) чи тест (tests), де його видно "
                   "(аудит 17.11, P2-09)")
    elif st == "pending" and not _nonempty(d.get("where_uk")):
        out.append(f"{w}: рішення ще не зроблено — where_uk: де і коли")
    elif st == "info" and not _nonempty(d.get("note_uk")):
        out.append(f"{w}: рішення без числа й поведінки коду — note_uk: чому")
    for k in ("title_uk", "later_uk", "where_uk", "note_uk"):
        if k in d and not _nonempty(d[k]):
            out.append(f"{w}: {k} — непорожній текст")
    out += [f"{w}: зайвий ключ {k!r}" for k in d if k not in _DECISION_FIELDS | set(extra)]
    return out + _check_refs_of(w, d, root, docs, ids)


def _check_decisions(cfg) -> list[str]:
    """Аудит 17.11, P2-03 і P2-09: the register of decisions — ids, dates, texts, the status and where each decision is
    seen (config keys, tests); rows without a number; open questions with what acts now."""
    if not (cfg.root / DECISIONS_FILE).is_file():
        return []
    out, docs = [], {}
    w0 = DECISIONS_FILE
    if not _nonempty(cfg.register_version):
        out.append(f"{w0}: version — рядок")
    dec, opn, unn = cfg.decisions, cfg.open_questions, cfg.unnumbered_decisions
    for name, typ in (("decisions", dict), ("open", dict), ("unnumbered", list)):
        v = (cfg.register_raw or {}).get(name)
        if v is not None and not isinstance(v, typ):
            out.append(f"{w0}: {name} — " + ("ідентифікатор → запис" if typ is dict else "список рядків"))
    ids = set(dec) | set(opn)
    for did, d in dec.items():
        w = f"{w0}: {did}"
        if not (isinstance(did, str) and DECISION_ID_RE.fullmatch(did)):
            out.append(f"{w} — ідентифікатор рішення лікаря (А1, З1, Н5, РЛ-1 …)")
        out += _check_decision_entry(w, d, cfg.root, docs, ids)
    titles = []
    for i, d in enumerate(unn):
        t = d.get("title_uk") if isinstance(d, dict) else None
        w = f"{w0}: unnumbered[{i}]" + (f" «{t}»" if _nonempty(t) else "")
        if not _nonempty(t):
            out.append(f"{w}: title_uk — назва рядка таблиці (номера в плані немає)")
        elif t in titles:
            out.append(f"{w}: title_uk — повторено")
        titles.append(t)
        out += _check_decision_entry(w, d, cfg.root, docs, ids)
    for qid, q in opn.items():
        w = f"{w0}: open.{qid}"
        if not (isinstance(qid, str) and DECISION_ID_RE.fullmatch(qid)):
            out.append(f"{w} — ідентифікатор питання з плану (Б3, В4, Р10, РЛ-7 …)")
        if qid in dec:
            out.append(f"{w} — питання вирішено (є в decisions): прибрати з open")
        if not isinstance(q, dict):
            out.append(f"{w} — {{where_uk, question_uk, interim_uk}}")
            continue
        for k in ("where_uk", "question_uk", "interim_uk"):
            if not _nonempty(q.get(k)):
                out.append(f"{w}: {k} — " + {"where_uk": "де поставлено", "question_uk": "питання",
                                             "interim_uk": "що діє зараз, до рішення"}[k])
        out += [f"{w}: зайвий ключ {k!r}" for k in q if k not in _OPEN_FIELDS]
        out += _check_refs_of(w, q, cfg.root, docs, ids)
    # an open question of a measure is a question of the register, not a decision
    for mid, m in cfg.measurements.items():
        q = m.spec.get("open_question")
        if isinstance(q, str) and q:
            if q in dec:
                out.append(f"{m.analysis}.{mid}: open_question {q} — питання вирішено (configs/decisions.yaml): "
                           "прибрати open_question і verify або записати, що лишається")
            elif q not in opn:
                out.append(f"{m.analysis}.{mid}: open_question {q} — немає в open configs/decisions.yaml")
    return out


def _check_unconfirmed(where: str, d: dict) -> list[str]:
    out = []
    for k, v in (d.get("unconfirmed") or {}).items():
        if config_path(d, k) is _MISSING:
            out.append(f"{where}: unconfirmed.{k} — такого параметра немає")
        if v not in _UNCONFIRMED:
            out.append(f"{where}: unconfirmed.{k} — verify або confirm_by_clinician")
    return out


def _range2(x, lo=None, hi=None, strict=True) -> bool:
    if not (isinstance(x, list) and len(x) == 2 and all(_is_num(v) for v in x)):
        return False
    a, b = x
    if (a >= b) if strict else (a > b):
        return False
    return (lo is None or a >= lo) and (hi is None or b <= hi)


def _check_h_rule(w, code, v, pri) -> list[str]:
    """З8: RP — {interpolate: [A, B], by: height, sd_mm}; MT — {like: A, sd_factor}."""
    out = []
    if "interpolate" in v:
        ab = v.get("interpolate")
        if not (isinstance(ab, list) and len(ab) == 2 and all(isinstance(pri.get(x), dict) and "any" in pri[x] for x in ab)):
            out.append(f"{w}: half_width_prior_mm.{code}.interpolate — дві точки з таблиці")
        if v.get("by") != "height":
            out.append(f"{w}: half_width_prior_mm.{code}.by — height")
        if not (_is_num(v.get("sd_mm")) and v["sd_mm"] > 0):
            out.append(f"{w}: half_width_prior_mm.{code}.sd_mm — додатне число")
    else:
        if not (isinstance(pri.get(v.get("like")), dict) and "any" in pri[v["like"]]):
            out.append(f"{w}: half_width_prior_mm.{code}.like — точка з таблиці")
        if not (_is_num(v.get("sd_factor")) and v["sd_factor"] > 0):
            out.append(f"{w}: half_width_prior_mm.{code}.sd_factor — додатне число")
    extra = set(v) - {"interpolate", "by", "sd_mm", "like", "sd_factor"}
    if extra:
        out.append(f"{w}: half_width_prior_mm.{code} — зайві ключі {sorted(extra)}")
    return out


def _check_uncertainty_zh(u) -> list[str]:
    """uncertainty.yaml after З1, З5–З7."""
    out, w = [], "uncertainty.yaml"
    if not isinstance(u.get("single_contour_asymmetry"), bool):
        out.append(f"{w}: single_contour_asymmetry — true / false")
    if u.get("pair_midpoint_sigma") not in ("contour_over_sqrt2", "b6_half_residual"):
        out.append(f"{w}: pair_midpoint_sigma — contour_over_sqrt2 або b6_half_residual")
    if u.get("single_pair_omega", "tied") not in ("tied", "tilt_zero"):                  # И4 (г)
        out.append(f"{w}: single_pair_omega — tied або tilt_zero")
    if u.get("without_rotation", "withhold_intervals") not in ("withhold_intervals", "geometric_only"):   # И4 (б)
        out.append(f"{w}: without_rotation — withhold_intervals або geometric_only")
    if u.get("solution_weights", "likelihood") not in ("likelihood", "equal_plausible"):                # И5
        out.append(f"{w}: solution_weights — likelihood або equal_plausible")
    rs = u.get("rough_scale_for_intervals") or {}
    for k in ("u1_rel_sd", "sn_rel_sd", "disagreement_flag"):
        if not (_is_num(rs.get(k)) and 0 < rs[k] < 1):
            out.append(f"{w}: rough_scale_for_intervals.{k} — частка 0…1")
    ref = rs.get("sn_reference") or {}
    ad, ch = ref.get("adult") or {}, ref.get("child") or {}
    if not all(_is_num(ad.get(k)) and ad[k] > 0 for k in ("film_mm", "sd_mm", "magnification")):
        out.append(f"{w}: rough_scale_for_intervals.sn_reference.adult — film_mm, sd_mm, magnification")
    if not (_range2(ch.get("age_years"), lo=0.0) and _range2(ch.get("device_mm"), lo=0.0, strict=False)
            and _is_num(ch.get("magnification")) and ch["magnification"] > 0):
        out.append(f"{w}: rough_scale_for_intervals.sn_reference.child — age_years, device_mm, magnification")
    ss = u.get("scale_sigma_rel") or {}
    for k in ("A", "B"):
        if ss.get(k) is not None and not (_is_num(ss[k]) and 0 <= ss[k] < 0.5):
            out.append(f"{w}: scale_sigma_rel.{k} — частка або null")
    fe = (u.get("film_photo") or {}).get("max_aspect_error_rel")
    if not (_is_num(fe) and 0 < fe < 0.5):
        out.append(f"{w}: film_photo.max_aspect_error_rel — частка 0…0,5")
    ru = u.get("ruler")                          # Р18: the check of the ruler's ticks (technical values, verify)
    if not isinstance(ru, dict):
        out.append(f"{w}: ruler — блок з click_sigma_px і residual_check_level (Р18)")
    else:
        if not (_is_num(ru.get("click_sigma_px")) and 0 < ru["click_sigma_px"] <= 20):
            out.append(f"{w}: ruler.click_sigma_px — пікселі, 0…20")
        if not (_is_num(ru.get("residual_check_level")) and 0.5 <= ru["residual_check_level"] < 1):
            out.append(f"{w}: ruler.residual_check_level — імовірність 0,5…1 (без 1)")
    return out


def _check_geometry(cfg, known) -> list[str]:
    """geometry.yaml after the decisions Ж1–Ж5 (projection, central ray, h priors, rotation fit)."""
    g, out, w = cfg.geometry, [], "geometry.yaml"
    pr = g.get("projection") or {}
    dd = pr.get("source_to_midsagittal_mm") or {}
    if not _range2(dd.get("unknown_range"), lo=100.0):
        out.append(f"{w}: projection.source_to_midsagittal_mm.unknown_range — [від, до], мм")
    if not (_is_num(dd.get("deterministic")) and dd["deterministic"] > 100):
        out.append(f"{w}: projection.source_to_midsagittal_mm.deterministic — число мм")
    gg = pr.get("g") or {}
    if not _range2(gg.get("unknown_range"), lo=0.0, hi=1.0, strict=False):
        out.append(f"{w}: projection.g.unknown_range — [від, до] у межах 0…1")
    if not (_is_num(gg.get("deterministic")) and 0.0 <= gg["deterministic"] <= 1.0):
        out.append(f"{w}: projection.g.deterministic — число 0…1")
    cg = pr.get("cbct_synthetic_g")
    if not (isinstance(cg, list) and len(cg) == 2 and all(_is_num(v) and 0 <= v <= 1 for v in cg)):
        out.append(f"{w}: projection.cbct_synthetic_g — [gx, gy] у межах 0…1")
    cr = g.get("central_ray") or {}
    if cr.get("from") not in cfg.landmarks:
        out.append(f"{w}: central_ray.from — невідома точка {cr.get('from')!r}")
    for k in ("offset_mm", "sigma_mm"):
        v = cr.get(k)
        if not (isinstance(v, list) and len(v) == 2 and all(_is_num(x) for x in v)):
            out.append(f"{w}: central_ray.{k} — [уперед, угору] мм")
    if isinstance(cr.get("sigma_mm"), list) and any(_is_num(x) and x < 0 for x in cr["sigma_mm"]):
        out.append(f"{w}: central_ray.sigma_mm — невід'ємні")
    er_ = g.get("ear_rods")                                 # етап 2, крок 4; Р14
    if er_ is not None:
        if not isinstance(er_, dict) or set(er_) - {"rho_min_sigma", "aspect_disagreement_interval"}:
            out.append(f"{w}: ear_rods — лише rho_min_sigma і aspect_disagreement_interval")
        else:
            if not (_is_num(er_.get("rho_min_sigma")) and er_["rho_min_sigma"] > 0):
                out.append(f"{w}: ear_rods.rho_min_sigma — додатне число")
            if er_.get("aspect_disagreement_interval", "between") not in ("between", "none"):
                out.append(f"{w}: ear_rods.aspect_disagreement_interval — between (Р14) чи none (лише для порівняння)")
    pri = g.get("half_width_prior_mm") or {}
    d_max = (dd.get("unknown_range") or [None, None])[0]
    for code, v in pri.items():
        if code != "canine":
            if code not in cfg.landmarks:
                out.append(f"{w}: half_width_prior_mm — невідома точка {code!r}")
            elif not cfg.landmarks[code].get("bilateral"):
                out.append(f"{w}: half_width_prior_mm.{code} — точка не двобічна")
        if v is None:
            continue
        if isinstance(v, dict) and ("interpolate" in v or "like" in v):          # З8: RP, MT
            out += _check_h_rule(w, code, v, pri)
            continue
        if not isinstance(v, dict) or not set(v) <= {"M", "F", "any"} or "any" not in v:
            out.append(f"{w}: half_width_prior_mm.{code} — {{M, F, any: [середнє, SD]}}, any обов'язковий")
            continue
        for sx, ms in v.items():
            if not (isinstance(ms, list) and len(ms) == 2 and all(_is_num(x) for x in ms)
                    and ms[0] > 0 and ms[1] > 0 and (not _is_num(d_max) or ms[0] < d_max)):
                out.append(f"{w}: half_width_prior_mm.{code}.{sx} — [середнє > 0, SD > 0], мм")
    pi = g.get("premolar_interpolation") or {}
    if pi.get("from") not in pri or pri.get(pi.get("from")) is None:
        out.append(f"{w}: premolar_interpolation.from — ключ із half_width_prior_mm")
    to = pi.get("to")
    if not (isinstance(to, dict) and set(to) == {"UPM", "LPM"}):
        out.append(f"{w}: premolar_interpolation.to — {{UPM: …, LPM: …}}")
    else:
        for k, v in to.items():
            if v not in pri or pri.get(v) is None:
                out.append(f"{w}: premolar_interpolation.to.{k} — ключ із half_width_prior_mm")
    for k, v in (pi.get("position") or {}).items():
        if k not in ("PM1", "PM2") or not (_is_num(v) and 0 < v < 1):
            out.append(f"{w}: premolar_interpolation.position.{k} — PM1 / PM2, число 0…1")
    for k, v in (pi.get("sd_mm") or {}).items():
        if k not in ("UPM", "LPM") or not (_is_num(v) and v > 0):
            out.append(f"{w}: premolar_interpolation.sd_mm.{k} — UPM / LPM, додатне число")
    asym = g.get("asymmetry_sd_mm") or {}
    for axis in ("vertical", "horizontal"):
        for code, v in (asym.get(axis) or {}).items():
            if code not in cfg.landmarks:
                out.append(f"{w}: asymmetry_sd_mm.{axis} — невідома точка {code!r}")
            if not (_is_num(v) and v > 0):
                out.append(f"{w}: asymmetry_sd_mm.{axis}.{code} — додатне число")
    one_of = g.get("fit_one_of")
    if one_of is not None and not (isinstance(one_of, list) and all(
            isinstance(grp, list) and len(grp) >= 2 and all(c_ in cfg.landmarks and cfg.landmarks[c_].get("bilateral")
                                                            for c_ in grp) for grp in one_of)):
        out.append(f"{w}: fit_one_of — список груп двобічних точок, напр. [[Co, Ar]]")
    like = g.get("asymmetry_sd_like")
    if like is not None:
        if not isinstance(like, dict):
            out.append(f"{w}: asymmetry_sd_like — null або {{точка: точка з таблиці asymmetry_sd_mm}}")
        else:
            in_table = lambda c_: all(c_ in (asym.get(ax) or {}) for ax in ("vertical", "horizontal"))
            for code, src in like.items():
                if code not in cfg.landmarks or not cfg.landmarks[code].get("bilateral") or in_table(code):
                    out.append(f"{w}: asymmetry_sd_like.{code} — двобічна точка без власного SD")
                if isinstance(src, dict):                               # И2: RP між Go і виростком за висотою
                    ab = src.get("interpolate")
                    if not (isinstance(ab, list) and len(ab) == 2 and all(in_table(x) for x in ab)) \
                            or src.get("by") != "height":
                        out.append(f"{w}: asymmetry_sd_like.{code} — {{interpolate: [A, B], by: height}}, A і B з таблиці")
                elif not in_table(src):
                    out.append(f"{w}: asymmetry_sd_like.{code} — {src!r} немає в asymmetry_sd_mm")
    sc_ratio = g.get("pixel_spacing_to_imager_ratio")
    if sc_ratio is not None and not _range2(sc_ratio, 1.0, 2.0):
        out.append(f"{w}: pixel_spacing_to_imager_ratio — [від, до] у межах 1…2")
    cs = g.get("contour_sigma_mm")
    if cs is not None and not (_is_num(cs) and cs >= 0):
        out.append(f"{w}: contour_sigma_mm — невід'ємне число або null")
    for k in ("asymmetry_test_chi2", "ambiguity_delta_chi2"):
        if not (_is_num(g.get(k)) and g[k] > 0):
            out.append(f"{w}: {k} — додатне число")
    pe = g.get("projection_error_deg") or {}
    bands = pe.get("bands")
    if not (isinstance(bands, list) and all(isinstance(b, list) and len(b) == 2 and all(_is_num(x) and x >= 0 for x in b)
                                            for b in bands)
            and all(bands[i][0] < bands[i + 1][0] for i in range(len(bands) - 1))):
        out.append(f"{w}: projection_error_deg.bands — [[від ротації, °; ±межа, °], …] за зростанням")
    elif not (_is_num(pe.get("no_z_above_deg")) and pe["no_z_above_deg"] > (bands[-1][0] if bands else 0.0)):
        out.append(f"{w}: projection_error_deg.no_z_above_deg — додатне число, більше за останню смугу")
    ars = g.get("ar_shift") or {}
    for k in ("ramus", "base"):
        _check_points(f"{w}: ar_shift.{k}", ars.get(k), known, out, 2)
    if not (_is_num(ars.get("min_angle_deg")) and 0 < ars["min_angle_deg"] < 90):
        out.append(f"{w}: ar_shift.min_angle_deg — кут 0…90°")
    lim = ars.get("second_ar_limit")                                                        # І2
    if lim is not None and lim not in known:
        out.append(f"{w}: ar_shift.second_ar_limit — код точки (Ba) або null")
    if not isinstance(ars.get("deterministic_side_from_limit", True), bool):                         # К1
        out.append(f"{w}: ar_shift.deterministic_side_from_limit — true / false")
    if ars.get("single_contour_at_significant_rotation", "keep") not in ("keep", "not_determined",          # К1
                                                                          "not_determined_psi"):
        out.append(f"{w}: ar_shift.single_contour_at_significant_rotation — keep, not_determined або "
                   "not_determined_psi")
    if "max_beyond_limit_share" in ars:                                                      # К1: rule removed
        out.append(f"{w}: ar_shift.max_beyond_limit_share — правило 5 % скасовано (К1): неможливі вибірки "
                   "відкидаються цілком, нічого не приховується; ключ прибрати")
    if ars.get("single_contour_model", "likelihood") not in ("likelihood", "reject"):             # Л2
        out.append(f"{w}: ar_shift.single_contour_model — likelihood або reject")
    qm = ars.get("q_second_contour_missed", 0.5)
    if not (_is_num(qm) and 0.0 < qm <= 1.0):
        out.append(f"{w}: ar_shift.q_second_contour_missed — частка 0…1 (не 0: тоді один контур лише за Ba)")
    if ars.get("midpoint_prior", "uniform") not in ("uniform", "data"):                       # Л3, М2
        out.append(f"{w}: ar_shift.midpoint_prior — uniform або data (Л3, М2: з файлу midpoint_prior_file)")
    if ars.get("midpoint_prior", "uniform") == "data" and not isinstance(ars.get("midpoint_prior_file"), str):
        out.append(f"{w}: ar_shift.midpoint_prior_file — шлях до файлу апріорного відносно configs/ (М2)")
    if ars.get("midpoint_prior_applies_to", "side") not in ("side", "draws"):                       # М2
        out.append(f"{w}: ar_shift.midpoint_prior_applies_to — side або draws")
    if ars.get("side_rule_with_prior", "most_probable") not in ("most_probable", "k1"):            # Н4, Н5
        out.append(f"{w}: ar_shift.side_rule_with_prior — most_probable або k1 (Н4, Н5)")
    osp = ars.get("other_side_min_probability", 0.025)
    if not (_is_num(osp) and 0.0 < osp < 0.5):
        out.append(f"{w}: ar_shift.other_side_min_probability — імовірність між 0 і 0,5 (Н5: 0,025)")
    if ars.get("other_side_with_prior", "always") not in ("always", "threshold"):                  # О2 (в)
        out.append(f"{w}: ar_shift.other_side_with_prior — always (О2 в, доки журнал не перевірив апріорне) або "
                   "threshold (Н5)")
    if ars.get("base_direction_with_prior", "combine") not in ("combine", "chord"):                # Н3 (в)
        out.append(f"{w}: ar_shift.base_direction_with_prior — combine або chord (Н3)")
    if ars.get("safeguard_with_prior", "keep") not in ("keep", "lift"):                            # Н2
        out.append(f"{w}: ar_shift.safeguard_with_prior — keep або lift (Н2)")
    if not isinstance(ars.get("mark_lifts_safeguard", False), bool):                              # О3, П1
        out.append(f"{w}: ar_shift.mark_lifts_safeguard — false (П1 а: запобіжник і для позначених) або true (М4)")
    pck = ars.get("prior_check", {"confident_cases": 100, "max_wrong": 5})                         # О2 (а)
    if not (isinstance(pck, dict) and isinstance(pck.get("confident_cases"), int)
            and isinstance(pck.get("max_wrong"), int) and not isinstance(pck.get("confident_cases"), bool)
            and 0 <= pck["max_wrong"] < pck["confident_cases"]):
        out.append(f"{w}: ar_shift.prior_check — confident_cases і max_wrong, цілі, 0 ≤ max_wrong < confident_cases "
                   "(О2: 100 і 5)")
    cpts = ars.get("continuation_points", ["RP", "Go"])                                         # Л6
    if not (isinstance(cpts, list) and cpts and all(c_ in known for c_ in cpts)):
        out.append(f"{w}: ar_shift.continuation_points — список кодів точок (RP, Go)")
    cmf = ars.get("continuation_min_fwd_mm", 0.5)                                                   # огляд Л, m8
    if not (_is_num(cmf) and cmf >= 0.0):
        out.append(f"{w}: ar_shift.continuation_min_fwd_mm — мм, ≥ 0")
    if ars.get("mark_side_rule", "probability") not in ("probability", "sign"):                    # огляд О
        out.append(f"{w}: ar_shift.mark_side_rule — probability або sign")
    if ars.get("deterministic_side_weights", "model") not in ("model", "reject", "midpoint_limit_only"):  # огляд Л, S1
        out.append(f"{w}: ar_shift.deterministic_side_weights — model, reject або midpoint_limit_only")
    if not isinstance((pr.get("g") or {}).get("fit"), bool):
        out.append(f"{w}: projection.g.fit — true / false")
    if (pr.get("g") or {}).get("prior", "uniform") not in ("uniform", "normal_stand_in"):          # І5
        out.append(f"{w}: projection.g.prior — uniform або normal_stand_in")
    dmw = (pr.get("g") or {}).get("device_determined_max_width", 0.5)                               # Л5
    if not (_is_num(dmw) and 0.0 < dmw < 0.95):
        out.append(f"{w}: projection.g.device_determined_max_width — ширина 0…0,95 (для U(0, 1) інтервал 0,95)")
    rf = g.get("rotation_flags_deg")
    if not (isinstance(rf, dict) and set(rf) == {"possible", "significant"} and all(_is_num(x) and x > 0 for x in rf.values())
            and rf["possible"] < rf["significant"]):
        out.append(f"{w}: rotation_flags_deg — {{possible, significant}}, числа > 0, possible < significant")
    u1 = g.get("u1_length_check") or {}
    if not (_is_num(u1.get("expected_mm")) and u1["expected_mm"] > 0):
        out.append(f"{w}: u1_length_check.expected_mm — додатне число")
    if not _range2(u1.get("ratio_band"), lo=0.0):
        out.append(f"{w}: u1_length_check.ratio_band — [від, до]")
    if not (_is_num(u1.get("min_age_years")) and 0 <= u1["min_age_years"] < 30):
        out.append(f"{w}: u1_length_check.min_age_years — вік, років")
    if not (_is_num(g.get("hp_from_sn_deg")) and 0.0 <= g["hp_from_sn_deg"] < 30.0):
        out.append(f"{w}: hp_from_sn_deg — кут між SN і горизонталлю, градуси")
    if not (_is_num(g.get("pair_midpoint_tolerance_mm")) and g["pair_midpoint_tolerance_mm"] > 0):
        out.append(f"{w}: pair_midpoint_tolerance_mm — додатне число")
    gc = (g.get("gnathion_check") or {}).get("chord_fraction")
    if not _range2(gc, lo=0.0, hi=1.0):
        out.append(f"{w}: gnathion_check.chord_fraction — [від, до] у межах 0…1")
    _check_points(f"{w}: fop_line", g.get("fop_line"), known, out, 2)
    _check_points(f"{w}: planner_points", g.get("planner_points"), known, out)
    out += _check_unconfirmed(w, g)
    out += check_sources(w, g, cfg.decisions)
    for want, lines in (g.get("expected_directions") or {}).items():
        if want not in ("forward", "down"):
            out.append(f"{w}: expected_directions — лише forward / down, маємо {want!r}")
        for ln in lines or []:
            _check_points(f"{w}: expected_directions.{want}", ln, known, out, 2)
    return out


_STATUS_WORDS = {"normal", "high", "low"}


RULES_FILE = "rules/interpretation.yaml"
_Z_STATUS_KEYS = {"normal_within", "confirm_by_clinician", "borderline", "decided", "decision"}
_CLASS_KEYS = {"enabled", "uses", "class_I", "class_II", "class_III", "otherwise", "conflict_helpers", "decided",
               "decision", "note_uk"}


def rule_decision_problems(cfg, name: str, block: dict, needs_value: str | None = None) -> list[str]:
    """Аудит 17.11, P2-11 і огляд P2-03 / P2-11, № 3, № 4: what the doctor decides in rules/interpretation.yaml (the
    class rule switched on, the z threshold confirmed) acts only with the date of the decision (decided) and the
    decision itself (decision): in force in the register and naming this rule — ``needs_value``: the key whose value
    the decision must have set (sets).  Empty list — decided."""
    w, out = f"{RULES_FILE}: {name}", []
    if not is_date(block.get("decided")):
        out.append(f"{w} — лише з рішенням лікаря: decided: РРРР-ММ-ДД, дата рішення (у лапках чи без)")
    did = block.get("decision")
    key = f"{RULES_FILE}:{name}"
    if did is None:
        out.append(f"{w} — лише з рішенням лікаря: decision — його ідентифікатор у configs/decisions.yaml")
    elif not isinstance(did, str) or did not in (cfg.decisions or {}):
        out.append(f"{w}.decision — рішення {did!r} немає в configs/decisions.yaml")
    else:
        d = cfg.decisions[did] if isinstance(cfg.decisions[did], dict) else {}
        if d.get("status") != "in_force":
            out.append(f"{w}.decision — рішення {did} не чинне (status: {d.get('status')})")
        elif needs_value and not covers(d.get("sets"), f"{RULES_FILE}:{needs_value}"):
            out.append(f"{w}.decision — рішення {did} у реєстрі не встановлює {RULES_FILE}:{needs_value} (sets)")
        elif not (covers(d.get("sets"), key) or covers(d.get("keys"), key)
                  or any(isinstance(k, str) and k.startswith(key + ".") for k in d.get("sets") or {})):
            out.append(f"{w}.decision — рішення {did} у реєстрі не називає {key} (keys чи sets)")
    return out


def z_threshold_confirmed(cfg) -> bool:
    """The threshold of the statuses is confirmed only by the doctor's decision (огляд, № 3); otherwise — as before."""
    zs = cfg.interpretation.get("z_status") or {}
    return zs.get("confirm_by_clinician", True) is False and not rule_decision_problems(
        cfg, "z_status", zs, needs_value="z_status.normal_within")


def class_rule_decided(cfg) -> bool:
    sc = cfg.interpretation.get("sagittal_class") or {}
    return sc.get("enabled") is True and not rule_decision_problems(cfg, "sagittal_class", sc)


def _check_rules(cfg) -> list[str]:
    """Interpretation and planner rules: ids exist; a rule the code cannot evaluate yet must stay disabled."""
    out = []
    r = cfg.interpretation
    zs = r.get("z_status") or {}
    z = zs.get("normal_within")
    if z is not None and not (_is_num(z) and z > 0):
        out.append("rules/interpretation.yaml: z_status.normal_within — додатне число або null")
    out += [f"rules/interpretation.yaml: z_status — зайвий ключ {k!r}" for k in zs if k not in _Z_STATUS_KEYS]
    if not isinstance(zs.get("confirm_by_clinician", True), bool):
        out.append("rules/interpretation.yaml: z_status.confirm_by_clinician — true / false")
    elif zs.get("confirm_by_clinician", True) is False:
        # огляд P2-03, P2-11, № 3: the threshold «confirmed» by the configuration alone — only with the decision that
        # set it (В5 is open: until then it stays confirm_by_clinician)
        out += rule_decision_problems(cfg, "z_status", zs, needs_value="z_status.normal_within")

    def ids(where, seq):
        for mid in seq or []:
            if mid not in cfg.measurements:
                out.append(f"rules/interpretation.yaml: {where} — невідомий вимір {mid!r}")

    sc = r.get("sagittal_class") or {}
    ids("sagittal_class.uses", sc.get("uses"))
    if not isinstance(sc.get("enabled", False), bool):
        out.append("rules/interpretation.yaml: sagittal_class.enabled — true / false")
    elif sc.get("enabled"):
        # аудит 17.11, P2-11 (і огляд, № 4): the code can evaluate the rule, but its structure and numbers are the
        # doctor's (Г1, open) — enabled only with the date of his decision and the decision of the register in force
        # that names the rule
        out += rule_decision_problems(cfg, "sagittal_class", sc)
    out += [f"rules/interpretation.yaml: sagittal_class — зайвий ключ {k!r}" for k in sc if k not in _CLASS_KEYS]
    ids("sagittal_class.conflict_helpers", sc.get("conflict_helpers"))
    for cls in ("class_I", "class_II", "class_III"):
        cond = (sc.get(cls) or {}).get("all") or {}
        ids(f"sagittal_class.{cls}", list(cond))
        for mid, want in cond.items():
            if want not in _STATUS_WORDS:
                out.append(f"rules/interpretation.yaml: sagittal_class.{cls}.{mid} — normal / high / low")
    vt = r.get("vertical_type") or {}
    ids("vertical_type.uses", vt.get("uses"))
    inc = r.get("incisors") or {}
    for k, v in inc.items():
        if isinstance(v, list):
            ids(f"incisors.{k}", v)
    for name in ("vertical_type", "incisors"):
        if (r.get(name) or {}).get("enabled"):
            out.append(f"rules/interpretation.yaml: {name} — правило ще не реалізоване, лишіть enabled: false")
    for name, rule in ((cfg.planner_limits.get("rules") or {}).items()):
        if (rule or {}).get("enabled"):
            out.append(f"rules/planner_limits.yaml: {name} — межі ще не реалізовані (етап 4), лишіть enabled: false")
    return out


def _ages_overlap(a, b) -> bool:
    lo1, hi1 = (a or [None, None])
    lo2, hi2 = (b or [None, None])
    lo1 = float("-inf") if lo1 is None else lo1
    lo2 = float("-inf") if lo2 is None else lo2
    hi1 = float("inf") if hi1 is None else hi1
    hi2 = float("inf") if hi2 is None else hi2
    return max(lo1, lo2) <= min(hi1, hi2)          # bands include both ends: touching bands overlap
