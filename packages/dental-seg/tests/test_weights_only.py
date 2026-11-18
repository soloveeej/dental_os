"""Brief §7 (audit P3-03): every torch.load in the package reads tensors and plain data only - weights_only=True,
so a checkpoint file can never run code when it is opened. Static: the source is read, nothing is loaded."""

from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"


def _calls(text: str):
    """The argument text of every ``torch.load(...)`` call, up to its matching parenthesis."""
    start = 0
    while (i := text.find("torch.load(", start)) >= 0:
        j, depth = i + len("torch.load("), 1
        while depth:
            depth += {"(": 1, ")": -1}.get(text[j], 0)
            j += 1
        yield text[i:j]
        start = j


def test_every_torch_load_is_weights_only():
    found, unsafe = 0, []
    for p in sorted(SRC.rglob("*.py")):
        for call in _calls(p.read_text(encoding="utf-8")):
            found += 1
            if "weights_only=True" not in call:
                unsafe.append(f"{p.relative_to(SRC)}: {' '.join(call.split())}")
    assert found > 0                           # the scan reached the package's checkpoint readers
    assert unsafe == []


def test_the_reader_finds_an_unsafe_call():
    text = 'a = torch.load(p, map_location="cpu", weights_only=False)\nb = torch.load(f(x), weights_only=True)\n'
    calls = list(_calls(text))
    assert len(calls) == 2 and "weights_only=True" not in calls[0] and "weights_only=True" in calls[1]
