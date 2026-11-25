import json
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.exceptions import InvalidTag

from photoanalysis.audit.log import AuditLog
from photoanalysis.storage.local import LocalStore, StorageConfigError, load_master_key


def test_store_encrypts_roundtrips_and_shreds(tmp_path):
    store = LocalStore(tmp_path, b"k" * 32)
    secret = b"PATIENT FACE PIXELS"
    marker = "case_K4Q7M2PA_marker"   # long enough not to occur by chance in base64 or ciphertext
    store.put("images", "img_1", secret, {"case_id": marker})
    raw = (tmp_path / "images" / "img_1.bin").read_bytes()
    assert secret not in raw and marker.encode() not in raw
    assert store.get("images", "img_1") == secret and store.meta("images", "img_1")["case_id"] == marker
    assert store.delete("images", "img_1") and not store.exists("images", "img_1")


def test_store_rejects_tampering_and_wrong_keys(tmp_path):
    store = LocalStore(tmp_path, b"k" * 32)
    store.put_json("analyses", "a1", {"x": 1})
    with pytest.raises(InvalidTag):
        LocalStore(tmp_path, b"j" * 32).get("analyses", "a1")
    p = tmp_path / "analyses" / "a1.bin"
    raw = bytearray(p.read_bytes())
    raw[-1] ^= 1
    p.write_bytes(bytes(raw))
    with pytest.raises(InvalidTag):
        store.get("analyses", "a1")
    with pytest.raises(ValueError):
        store.put("images", "../evil", b"x")


def test_master_key_is_required_outside_development(tmp_path, monkeypatch):
    monkeypatch.delenv("PHOTOANALYSIS_MASTER_KEY", raising=False)
    with pytest.raises(StorageConfigError):
        load_master_key(tmp_path)
    assert len(load_master_key(tmp_path, insecure_dev=True)) == 32


def test_retention_purge(tmp_path):
    store = LocalStore(tmp_path, b"k" * 32)
    store.put("images", "old", b"1")
    store.put("images", "new", b"2")
    future = datetime.now(timezone.utc) + timedelta(days=400)
    assert store.purge("images", 365, now=future) == ["new", "old"]


def test_audit_chain_detects_edits(tmp_path):
    log = AuditLog(tmp_path / "audit.jsonl")
    log.record({"user_id": "dr_1", "role": "doctor"}, "image.read_content", "img_1", variant="normalized")
    log.record({"user_id": "dr_1", "role": "doctor"}, "image.delete", "img_1")
    assert log.verify() == []
    lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    e = json.loads(lines[0])
    e["actor"] = "someone_else"
    lines[0] = json.dumps(e)
    (tmp_path / "audit.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert any("altered" in p for p in log.verify())


def test_the_head_catches_an_end_cut_off_and_a_head_rewritten_without_the_key(tmp_path):
    """Audit P2-16: the chain alone does not show records cut off the end of the log; the keyed head does, and a head
    written down elsewhere catches an end cut off together with its head."""
    from photoanalysis.audit.log import head_key

    key = head_key(b"k" * 32)
    log = AuditLog(tmp_path / "audit.jsonl", key=key)
    for n in range(3):
        log.record({"user_id": "dr_1", "role": "doctor"}, "image.read_content", f"img_{n}")
    assert log.verify() == []
    kept = (log.head()["count"], log.head()["hash"])
    lines = (tmp_path / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    (tmp_path / "audit.jsonl").write_text("\n".join(lines[:2]) + "\n", encoding="utf-8")      # the last record cut off
    assert any("cut off" in p for p in log.verify())
    # the head rewritten to match, without the key: the MAC fails; the head kept elsewhere still differs
    head = json.loads(log.head_path.read_text())
    head.update(count=2, hash=json.loads(lines[1])["hash"])
    log.head_path.write_text(json.dumps(head))
    problems = log.verify(expected=kept)
    assert any("key" in p for p in problems) and any("kept elsewhere" in p for p in problems)
    log.head_path.unlink()
    assert any("head is missing" in p for p in log.verify())
    assert AuditLog(tmp_path / "other.jsonl", key=key).verify() == []                          # an empty log is fine
