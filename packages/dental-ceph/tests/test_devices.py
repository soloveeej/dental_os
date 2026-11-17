"""Етап 2, крок 3: профілі апаратів — ``configs/devices/<name>.yaml`` (рішення А1, Ж2, И5, І1, Л5).  Профіль
перевіряється (схема, джерело кожного значення, звірення лікарем, узгодженість M = SID / D), упізнається за заголовком
чи названий для растру, доповнює те, чого в тегах немає, а два джерела одного числа, що розходяться > 2 %, ховають мм
(А1).  Усе — на синтетичних DICOM і растрах; апарати й значення вигадані."""

import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pydicom
import pytest
import yaml
from PIL import Image

from dentalceph import deid as D
from dentalceph import imageio as IO
from dentalceph.cli import main
from dentalceph.config import load_config
from dentalceph.devices import DeviceError, DeviceProfile, known_devices, load_profiles, match_profile, norm_text
from dentalceph.measure import InputError, frame_from_input, measure_case, validate_input
from dentalceph.phantoms import tracing_to_input
from dicom_synth import make_dicom

BAND = (1.08, 1.16)
CONFIGS = Path(IO.__file__).resolve().parents[2] / "configs"


def _data(**over) -> dict:
    """Вигаданий звірений профіль: виробник SYNTHCO, модель CEPH-1, кадр 40 × 50."""
    d = {"schema_version": 1, "name": "synth_ceph", "device": "Вигаданий цефалостат для тестів", "confirmed": True,
         "confirmed_by": "IS",
         "match": {"manufacturer": "SynthCo", "model": "Ceph-1", "frames_px": [[40, 50]]},
         "scale": {"magnification": 1.1, "calibration_plane": None, "pixel_spacing_convention": None,
                   "native_pixel_spacing_mm": None},
         "geometry": {"source_to_midsagittal_mm": None, "source_to_image_mm": None, "projection_g": None},
         "sources": {"match.manufacturer": "знеособлений експорт", "match.model": "знеособлений експорт",
                     "match.frames_px": "знеособлений експорт", "scale.magnification": "посібник апарата"}}
    for k, v in over.items():
        sec, _, key = k.partition("__")
        if key:
            d[sec][key] = v
        else:
            d[sec] = v
    return d


def _prof(**over) -> DeviceProfile:
    d = _data(**over)
    return DeviceProfile(d["name"], hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest(), d)


def _blocks(path, profile=None):
    return IO.input_blocks(IO.read_image(path), BAND, profile)


def _cls(blocks):
    """Клас масштабу, який дасть measure (И5), і причина."""
    # the side of the profile — as the doctor states it in the annotator (аудит 17.11, P1-02: no default)
    doc = {"image": {"profile": "right", **blocks["image"]}, "scale": blocks["scale"]}
    _, info = frame_from_input(doc)
    return info["source_class"], info["class_rule"], info


def _dcm(tmp_path, name="a.dcm", **kw):
    kw.setdefault("manufacturer", "SynthCo")
    kw.setdefault("model", "Ceph-1")
    return make_dicom(tmp_path / name, **kw)


# ------------------------------------------------------------------------------------------- loading and checks
def _configs(tmp_path, *profiles, raw=None) -> Path:
    root = tmp_path / "configs"
    shutil.copytree(CONFIGS, root, ignore=shutil.ignore_patterns("devices"))
    (root / "devices").mkdir()
    for d in profiles:
        (root / "devices" / f"{d['name']}.yaml").write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")
    for name, text in (raw or {}).items():
        (root / "devices" / name).write_text(text, encoding="utf-8")
    return root


def test_profiles_load_and_every_problem_is_named(tmp_path):
    """Профіль читається; кожна хиба — у повідомленні з назвою файлу, і жоден профіль тоді не застосовується."""
    root = _configs(tmp_path, _data())
    (p,) = load_profiles(root, BAND)
    assert (p.name, p.manufacturer, p.model, p.frames, p.magnification) == ("synth_ceph", "SynthCo", "Ceph-1",
                                                                            [(40, 50)], 1.1)
    assert p.sha256 == hashlib.sha256((root / "devices" / "synth_ceph.yaml").read_bytes()).hexdigest()
    bad = {
        "a_schema.yaml": yaml.safe_dump({**_data(), "name": "a_schema", "scale": {"magnification": 1.1}}),
        "b_name.yaml": yaml.safe_dump(_data()),                                                  # name ≠ stem
        "c_source.yaml": yaml.safe_dump(_data(name="c_source", sources={"match.manufacturer": "x"})),
        "d_confirm.yaml": yaml.safe_dump(_data(name="d_confirm", confirmed_by=None)),
        "e_band.yaml": yaml.safe_dump(_data(name="e_band", scale__magnification=1.25,
                                            match={"manufacturer": "E", "model": "E", "frames_px": []})),
        "f_sid.yaml": yaml.safe_dump(_data(name="f_sid", match={"manufacturer": "F", "model": "F", "frames_px": []},
                                           geometry__source_to_midsagittal_mm=1500.0,
                                           geometry__source_to_image_mm=1700.0,
                                           sources={"scale.magnification": "x",
                                                    "geometry.source_to_midsagittal_mm": "x",
                                                    "geometry.source_to_image_mm": "x"})),
        "g_native.yaml": yaml.safe_dump(_data(name="g_native", match={"manufacturer": "G", "model": "G", "frames_px": []},
                                              scale__native_pixel_spacing_mm=[0.1, 0.1],
                                              sources={"scale.magnification": "x",
                                                       "scale.native_pixel_spacing_mm": "x"})),
        "h_detector.yaml": yaml.safe_dump(_data(name="h_detector", scale__magnification=None,
                                                scale__pixel_spacing_convention="detector",
                                                match={"manufacturer": "H", "model": "H", "frames_px": []},
                                                sources={"scale.pixel_spacing_convention": "x"})),
        "i_yaml.yaml": "name: [unclosed",
    }
    root2 = _configs(tmp_path / "2", raw=bad)
    with pytest.raises(DeviceError) as e:
        load_profiles(root2, BAND)
    msg = str(e.value)
    for frag in ("a_schema.yaml: не відповідає", "b_name.yaml: name", "c_source.yaml: match.model відомо",
                 "d_confirm.yaml: confirmed: true", "e_band.yaml: scale.magnification 1.25",
                 "f_sid.yaml: SID / D", "g_native.yaml: native_pixel_spacing_mm", "h_detector.yaml: pixel_spacing",
                 "i_yaml.yaml: YAML не прочитано"):
        assert frag in msg, frag
    assert load_profiles(tmp_path / "nowhere", BAND) == []


def test_two_profiles_that_cannot_be_told_apart_are_refused(tmp_path):
    root = _configs(tmp_path, _data(), _data(name="synth_ceph_copy", match={"manufacturer": " synthco ",
                                                                           "model": "CEPH-1", "frames_px": [[40, 50]]}))
    with pytest.raises(DeviceError) as e:
        load_profiles(root, BAND)
    assert "не розрізнити" in str(e.value)


def test_profiles_are_not_in_the_config_hash_but_check_config_checks_them(tmp_path, capsys):
    """Профілі читає лише import (файл точок несе назву й sha256 профілю) — хеш конфігурації, а з ним і зерна
    Монте-Карло, від них не залежать; check-config їх перевіряє."""
    root = _configs(tmp_path, _data())
    h0 = load_config(root).hash
    (root / "devices" / "extra.yaml").write_text(yaml.safe_dump(_data(name="extra", match={
        "manufacturer": "X", "model": "Y", "frames_px": []})), encoding="utf-8")
    assert load_config(root).hash == h0
    assert main(["--config", str(root), "check-config"]) == 0
    assert "профілів апаратів 2" in capsys.readouterr().out
    (root / "devices" / "extra.yaml").write_text("schema_version: 1\n", encoding="utf-8")
    assert main(["--config", str(root), "check-config"]) == 1
    assert "devices/extra.yaml" in capsys.readouterr().out


# ----------------------------------------------------------------------------------------------------- matching
def test_matching_by_header_frame_and_choice():
    """За Manufacturer і Model (без регістру й пробілів), з кількох — за рідним кадром; незвірений — не застосовується;
    названий лікарем — і для растру, але не всупереч заголовку."""
    p = _prof()
    meta = {"manufacturer": "  synthco ", "model_name": "CEPH-1"}
    assert match_profile([p], meta, 50, 40) == (p, ["device_profile_from_header"])
    assert match_profile([p], {"manufacturer": "Other", "model_name": "Ceph-1"}, 50, 40) == (None, [])
    assert match_profile([_prof(confirmed=False)], meta, 50, 40) == (None, ["device_profile_not_confirmed"])
    q = _prof(name="synth_big", match={"manufacturer": "SynthCo", "model": "Ceph-1", "frames_px": [[80, 100]]})
    assert match_profile([p, q], meta, 100, 80)[0] is q and match_profile([p, q], meta, 50, 40)[0] is p
    assert match_profile([p, q], meta, 60, 60) == (None, ["device_profile_ambiguous"])
    assert match_profile([p], {}, 50, 40, chosen="synth_ceph") == (p, ["device_profile_chosen"])
    assert match_profile([p], {"manufacturer": "Other", "model_name": "X"}, 50, 40, chosen="synth_ceph") == \
        (None, ["device_profile_mismatch"])
    with pytest.raises(DeviceError) as e:
        match_profile([p], {}, 50, 40, chosen="nope")
    assert e.value.code == "device_unknown"
    assert known_devices([p, _prof(name="u", confirmed=False, match={"manufacturer": "U", "model": "U",
                                                                       "frames_px": []})]) == \
        frozenset({("SYNTHCO", "CEPH-1")})
    assert norm_text("  a  b ") == "A B"


# ------------------------------------------------------------------------------------- the scale (А1, И5, І1)
def test_magnification_from_the_profile(tmp_path):
    """Лише ImagerPixelSpacing без M у тегах — без профілю клас C (Ж4), з M профілю — крок / M, клас B;
    PixelSpacing = ImagerPixelSpacing (крок детектора) — measure ділить на M профілю."""
    p = _prof()
    a = _dcm(tmp_path, "a.dcm", imager_pixel_spacing=[0.11, 0.11])
    assert _cls(_blocks(a))[0] == "C"
    b = _blocks(a, p)
    assert b["scale"]["magnification_source"] == "device_profile" and b["scale"]["pixel_spacing_mm"] == \
        pytest.approx([0.1, 0.1])
    assert _cls(b)[0] == "B" and "magnification_from_profile" in b["notes"]
    assert b["scale"]["device_profile"] == "synth_ceph" and len(b["scale"]["device_profile_sha256"]) == 64
    c = _dcm(tmp_path, "c.dcm", pixel_spacing=[0.11, 0.11], imager_pixel_spacing=[0.11, 0.11])
    assert _cls(_blocks(c))[1] == "pixel_spacing_is_detector_spacing_without_magnification"
    cls, rule, info = _cls(_blocks(c, p))
    assert (cls, rule) == ("B", "pixel_spacing_is_detector_spacing") and info["spacing_mm"]["x"] == pytest.approx(0.1)


def test_two_sources_of_one_number_that_disagree_hide_the_mm(tmp_path):
    """А1: M з тегу й з профілю, чи відношення ImagerPixelSpacing / PixelSpacing і M профілю, розходяться > 2 % —
    мм приховано (клас C); згода — позначка, клас той самий."""
    tag = _dcm(tmp_path, "t.dcm", imager_pixel_spacing=[0.11, 0.11], magnification=1.10)
    assert "magnification_profile_agrees" in _blocks(tag, _prof())["notes"]
    b = _blocks(tag, _prof(scale__magnification=1.14))
    assert "magnification_profile_disagrees" in b["notes"] and _cls(b)[1] == "sources_disagree"
    ratio = _dcm(tmp_path, "r.dcm", pixel_spacing=[0.1, 0.1], imager_pixel_spacing=[0.11, 0.11])
    assert "pixel_spacing_ratio_matches_profile" in _blocks(ratio, _prof())["notes"]
    assert _cls(_blocks(ratio, _prof()))[0] == "B"
    b2 = _blocks(ratio, _prof(scale__magnification=1.14))
    assert "pixel_spacing_ratio_profile_disagrees" in b2["notes"] and _cls(b2)[1] == "sources_disagree"


def test_calibration_plane_and_pixel_spacing_convention(tmp_path):
    """GEOMETRY без площини — B; площина з профілю (серединна) — A, «інша» — B (И5).  PixelSpacing без жодного іншого
    тегу — C; з профілем «серединна» — B; «крок детектора» — ділиться на M, B."""
    geo = _dcm(tmp_path, "g.dcm", pixel_spacing=[0.1, 0.1], calibration_type="GEOMETRY")
    assert _cls(_blocks(geo))[:2] == ("B", "geometry_plane_not_named")
    pl = _prof(scale__calibration_plane="midsagittal",
               sources={**_data()["sources"], "scale.calibration_plane": "посібник"})
    assert _cls(_blocks(geo, pl))[:2] == ("A", "geometry_midsagittal")
    other = _prof(scale__calibration_plane="other", sources={**_data()["sources"], "scale.calibration_plane": "x"})
    assert _cls(_blocks(geo, other))[0] == "B"
    only = _dcm(tmp_path, "o.dcm", pixel_spacing=[0.1, 0.1])
    assert _cls(_blocks(only))[:2] == ("C", "calibration_tags_absent")
    mid = _prof(scale__pixel_spacing_convention="midsagittal",
                sources={**_data()["sources"], "scale.pixel_spacing_convention": "x"})
    assert _cls(_blocks(only, mid))[:2] == ("B", "pixel_spacing_convention_from_profile")
    det = _prof(scale__pixel_spacing_convention="detector",
                sources={**_data()["sources"], "scale.pixel_spacing_convention": "x"})
    b = _blocks(only, det)
    assert b["scale"]["method"] == "imager_spacing_magnification" and b["scale"]["pixel_spacing_mm"] == \
        pytest.approx([0.1 / 1.1, 0.1 / 1.1]) and _cls(b)[0] == "B"


def test_native_frame_for_exports_without_spacing(tmp_path):
    """Експорт без тегів кроку: крок рідного кадру з профілю — B (И5); кадр інший — C (змінений розмір, З6); растр
    — лише коли лікар назвав апарат, щільність DPI тоді — лише відношення кроків."""
    nat = _prof(scale__native_pixel_spacing_mm=[0.1, 0.1],
                sources={**_data()["sources"], "scale.native_pixel_spacing_mm": "посібник"})
    none = _dcm(tmp_path, "n.dcm")
    assert _blocks(none)["scale"]["method"] == "none"
    b = _blocks(none, nat)
    assert b["scale"]["method"] == "device_profile" and b["scale"]["frame_matches_native"] is True
    assert _cls(b)[0] == "B" and b["image"]["pixel_aspect_source"] == "device_profile"
    big = _dcm(tmp_path, "big.dcm", rows=60, cols=80)
    b2 = _blocks(big, nat)
    assert b2["scale"]["frame_matches_native"] is False and _cls(b2)[1] == "resized_image"
    png = tmp_path / "x.png"
    Image.fromarray(np.zeros((40, 50), np.uint8)).save(png, dpi=(254, 254))
    assert _blocks(png)["scale"]["method"] == "dpi"
    p_, _ = match_profile([nat], IO.read_image(png).meta, 50, 40, chosen="synth_ceph")
    b3 = _blocks(png, p_)
    assert b3["scale"]["method"] == "device_profile" and "scale_from_profile_not_dpi" in b3["notes"]
    assert _cls(b3)[0] == "B"


def test_source_distance_and_g_from_the_profile(tmp_path):
    """D з профілю — коли тегів немає; з тегами, що розходяться, — позначка, лишаються теги (це знімок); g — коли
    задокументовано (Ж2); measure бере їх як відомі."""
    pr = _prof(geometry__source_to_midsagittal_mm=1500.0, geometry__projection_g=[1.0, 1.0],
               sources={**_data()["sources"], "geometry.source_to_midsagittal_mm": "посібник",
                        "geometry.projection_g": "посібник: плоский детектор"})
    a = _dcm(tmp_path, "a.dcm", imager_pixel_spacing=[0.11, 0.11])
    b = _blocks(a, pr)
    assert b["scale"]["source_to_midsagittal_mm"] == 1500.0 and b["scale"]["projection_g"] == [1.0, 1.0]
    assert {"source_distance_from_profile", "projection_g_from_profile"} <= set(b["notes"])
    t = _dcm(tmp_path, "t.dcm", imager_pixel_spacing=[0.11, 0.11], sid=1700.0, sod=1545.5)
    bt = _blocks(t, pr)
    assert "source_distance_profile_disagrees" in bt["notes"]
    assert bt["scale"]["source_to_midsagittal_mm"] == pytest.approx(1700.0 / (1700.0 / 1545.5))
    sid_only = _dcm(tmp_path, "s.dcm", imager_pixel_spacing=[0.11, 0.11], sid=1650.0)
    bs = _blocks(sid_only, _prof())
    assert bs["scale"]["source_to_midsagittal_mm"] == pytest.approx(1650.0 / 1.1)


def test_an_unconfirmed_profile_changes_nothing(tmp_path):
    a = _dcm(tmp_path, "a.dcm", imager_pixel_spacing=[0.11, 0.11])
    p_, notes = match_profile([_prof(confirmed=False)], IO.read_image(a).meta, 50, 40)
    assert p_ is None and notes == ["device_profile_not_confirmed"]
    assert _blocks(a, p_) == _blocks(a)


def test_landmarks_1_0_knows_no_device_fields():
    doc = tracing_to_input({"S": (0.0, 0.0), "N": (70.0, 10.0)}, case_id="AB12CD34")
    doc["image"]["device_key"] = "0123456789abcdef"
    with pytest.raises(InputError):
        validate_input(doc)
    doc.update(version="1.1")
    validate_input(doc)
    doc["scale"]["device_profile"] = "synth_ceph"
    validate_input(doc)
    doc["scale"]["device_profile"] = "Synth Ceph"                    # a code, not free text
    with pytest.raises(InputError):
        validate_input(doc)


# ---------------------------------------------------------------------------------------------------- import
def test_import_with_profiles(tmp_path, cfg, typical):
    """import: DICOM упізнано за заголовком — профіль у файлі точок і маніфесті, виробник і модель у копії — як є
    (звірений профіль, Р2), ключ апарата — у файлі точок (Л5), копію перевірено з тим самим профілем; растр — з
    --device; апарат, якого немає, — помилка; measure переносить профіль і ключ у вихід."""
    src = tmp_path / "export"
    (src / "a").mkdir(parents=True)
    (src / "b").mkdir(parents=True)
    _dcm(src / "a", "x.dcm", imager_pixel_spacing=[0.11, 0.11], serial="SN-SYNTH")
    Image.fromarray(np.full((40, 50), 90, np.uint8)).save(src / "b" / "x.png")
    nat = _prof(scale__native_pixel_spacing_mm=[0.1, 0.1],
                sources={**_data()["sources"], "scale.native_pixel_spacing_mm": "посібник"})
    ids = tmp_path / "clinic" / "ids.csv"
    logs = []
    s = D.import_images(src, tmp_path / "dst", ids, profiles=[nat], device="synth_ceph", log=logs.append)
    assert s["imported"] == 2 and s["errors"] == 0, logs
    by = {r["format"]: r for r in s["rows"]}
    assert by["dicom"]["device_profile"] == by["png"]["device_profile"] == "synth_ceph"
    assert (by["dicom"]["manufacturer"], by["dicom"]["model"]) == ("SynthCo", "Ceph-1")
    assert by["dicom"]["scale_method"] == "imager_spacing_magnification" and by["png"]["scale_method"] == "device_profile"
    assert any("профіль апарата — synth_ceph" in m for m in logs)
    pend = tmp_path / "clinic" / D.PENDING_DIR
    stub = json.loads((pend / by["dicom"]["landmarks"]).read_text(encoding="utf-8"))
    assert stub["scale"]["device_profile"] == "synth_ceph" and stub["image"]["device_key"] == by["dicom"]["device_key"]
    assert len(stub["image"]["device_key"]) == 16
    copy_ = pydicom.dcmread(pend / by["dicom"]["file"])
    assert (copy_.Manufacturer, copy_.ManufacturerModelName) == ("SynthCo", "Ceph-1")
    assert "DeviceSerialNumber" not in copy_
    stub_png = json.loads((pend / by["png"]["landmarks"]).read_text(encoding="utf-8"))
    assert "device_key" not in stub_png["image"]
    lock = ids.with_name(ids.name + ".lock")                    # перевірка огляду якоря (N3): апарат — до замка
    lock.write_text("інший запуск", encoding="utf-8")
    with pytest.raises(D.DeidError) as e:
        D.import_images(src, tmp_path / "dst", ids, profiles=[nat], device="nope", log=lambda *_: None)
    assert e.value.code == "device_unknown" and lock.read_text(encoding="utf-8") == "інший запуск"
    lock.unlink()
    # measure: the profile and the key go into the output
    from dentalceph.phantoms import tracing_to_input as t2i

    doc = t2i(typical, case_id=stub["case_id"])
    doc.update(version="1.1", study="ceph")
    doc["image"]["device_key"] = stub["image"]["device_key"]
    doc["scale"]["device_profile"] = "synth_ceph"
    out = measure_case(doc, cfg, sigma_mm=0.3, samples=200)
    assert out["image"]["device_key"] == stub["image"]["device_key"] and out["scale"]["device_profile"] == "synth_ceph"


def test_cli_import_reads_the_profiles(tmp_path, capsys):
    """CLI: профілі — з configs/devices/ тієї конфігурації; хибний профіль — імпорт не починається (код 2)."""
    root = _configs(tmp_path, _data())
    src = tmp_path / "export"
    src.mkdir()
    _dcm(src, "x.dcm", imager_pixel_spacing=[0.11, 0.11])
    ids = tmp_path / "clinic" / "ids.csv"
    assert main(["--config", str(root), "import", str(src), str(tmp_path / "dst"), "--ids", str(ids)]) == 0
    assert "профіль апарата — synth_ceph" in capsys.readouterr().out
    (root / "devices" / "broken.yaml").write_text("schema_version: 1\n", encoding="utf-8")
    assert main(["--config", str(root), "import", str(src), str(tmp_path / "dst2"), "--ids",
                 str(tmp_path / "c2" / "ids.csv")]) == 2
    assert "devices/broken.yaml" in capsys.readouterr().out


# ------------------------------------------------------------------------------------------- огляд кроку 3
SRC = {**_data()["sources"], "scale.calibration_plane": "посібник апарата",
       "geometry.source_to_midsagittal_mm": "посібник апарата"}


def test_review_a_chosen_profile_never_overrides_a_dx_header():
    """Огляд кроку 3 (2): ``--device`` для теки з растрами не дає DICOM DX із заголовком іншого апарата чужого
    масштабу — DX упізнається лише за заголовком (позначка, коли названо інший профіль); CR, SC і знімок без
    виробника й моделі — названий профіль діє (заголовок CR — зчитувача, SC — сканера чи програми)."""
    raster = _prof(name="raster_dev", match={"manufacturer": "verify", "model": "verify", "frames_px": [[40, 50]]})
    dicom = _prof()
    dx = {"iod": "DX", "manufacturer": "SynthCo", "model_name": "Ceph-1"}
    assert match_profile([raster, dicom], dx, 50, 40, chosen="raster_dev") == \
        (dicom, ["device_profile_from_header", "device_profile_chosen_not_used"])
    assert match_profile([raster], dx, 50, 40, chosen="raster_dev") == (None, ["device_profile_chosen_not_used"])
    assert match_profile([raster, dicom], dx, 50, 40, chosen="synth_ceph") == (dicom, ["device_profile_from_header"])
    assert match_profile([raster, dicom], {**dx, "iod": "CR"}, 50, 40, chosen="raster_dev") == \
        (raster, ["device_profile_chosen"])
    assert match_profile([raster, dicom], {"iod": "DX"}, 50, 40, chosen="raster_dev") == \
        (raster, ["device_profile_chosen"])
    assert match_profile([raster, dicom], {}, 50, 40, chosen="raster_dev") == (raster, ["device_profile_chosen"])


def test_review_a_rejected_tag_magnification_still_disagrees(tmp_path):
    """Огляд кроку 3 (3), А1: M тегів, яке imageio відкинув (теги між собою розходяться > 2 % чи M поза смугою И5),
    не замінюється тихо M профілю — коли M ділить крок, мм приховано; коли M у масштабі не бере участі (PixelSpacing
    калібровано), — лише позначка."""
    p = _prof()
    a = _dcm(tmp_path, "a.dcm", imager_pixel_spacing=[0.11, 0.11], magnification=1.10, sid=1700.0, sod=1400.0)
    assert _cls(_blocks(a))[0] == "C"
    b = _blocks(a, p)
    assert "magnification_tags_disagree" in b["notes"] and "magnification_profile_disagrees" in b["notes"]
    assert b["scale"]["hidden_reason"] == "scale_sources_disagree" and _cls(b)[0] == "C"
    c = _dcm(tmp_path, "c.dcm", imager_pixel_spacing=[0.11, 0.11], magnification=1.25)
    b = _blocks(c, p)
    assert "magnification_outside_ceph_range" in b["notes"] and _cls(b)[0] == "C"
    ok = _dcm(tmp_path, "ok.dcm", imager_pixel_spacing=[0.11, 0.11], magnification=1.105)
    b = _blocks(ok, p)
    assert "magnification_profile_agrees" in b["notes"] and _cls(b)[0] == "B"
    g = _dcm(tmp_path, "g.dcm", pixel_spacing=[0.1, 0.1], calibration_type="GEOMETRY", magnification=1.25)
    b = _blocks(g, _prof(scale__calibration_plane="midsagittal", sources=SRC))
    assert "magnification_profile_disagrees_not_in_scale" in b["notes"] and _cls(b)[0] == "A"


def test_review_the_profile_plane_is_flagged_when_the_image_has_a_description(tmp_path):
    """Огляд кроку 3 (4): опис калібрування (обов'язковий з типом GEOMETRY) модуль не читає — площина з профілю, з
    позначкою, що вона не з опису самого знімка."""
    d = _dcm(tmp_path, "d.dcm", pixel_spacing=[0.1, 0.1], calibration_type="GEOMETRY",
             calibration_description="vendor calibration text")
    b = _blocks(d, _prof(scale__calibration_plane="midsagittal", sources=SRC))
    assert {"calibration_plane_from_profile", "calibration_plane_from_profile_not_description"} <= set(b["notes"])
    assert _cls(b)[0] == "A"
    n = _dcm(tmp_path, "n.dcm", pixel_spacing=[0.1, 0.1], calibration_type="GEOMETRY")
    assert "calibration_plane_from_profile_not_description" not in \
        _blocks(n, _prof(scale__calibration_plane="midsagittal", sources=SRC))["notes"]


def test_review_the_image_sid_is_checked_against_the_profile_d(tmp_path):
    """Огляд кроку 3 (10): SID знімка без M у тегах — D = SID / M профілю, звірене з D профілю (> 2 % — позначка, D —
    профілю); без D у профілі — D = SID знімка / M профілю."""
    pr = _prof(geometry__source_to_midsagittal_mm=1500.0, sources=SRC)
    far = _dcm(tmp_path, "far.dcm", imager_pixel_spacing=[0.11, 0.11], sid=1750.0)
    b = _blocks(far, pr)
    assert "source_to_image_profile_disagrees" in b["notes"] and b["scale"]["source_to_midsagittal_mm"] == 1500.0
    near = _dcm(tmp_path, "near.dcm", imager_pixel_spacing=[0.11, 0.11], sid=1655.0)
    assert "source_to_image_profile_disagrees" not in _blocks(near, pr)["notes"]
    assert _blocks(far, _prof())["scale"]["source_to_midsagittal_mm"] == pytest.approx(1750.0 / 1.1)
