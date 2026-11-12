"""The pod scripts under bash's ``set -Eeuo pipefail``: a function whose last command is a false test returns
non-zero and stops the run (run 2-4's first attempt stopped that way in ``ctx`` on a 96-CPU pod; the 2-CPU smoke run
could not show it)."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS = sorted((Path(__file__).resolve().parents[2] / "scripts").glob("runpod_*.sh"))


def _functions(text: str) -> dict:
    out, name, body = {}, None, []
    for line in text.splitlines():
        m = re.match(r"^([a-z_]+)\(\) \{", line)
        if m:
            name, body = m.group(1), [line]
            continue
        if name:
            body.append(line)
            if line == "}":
                out[name] = "\n".join(body)
                name = None
    return out


def _last_command(body: str) -> str:
    lines = [ln.split(" #")[0].rstrip() for ln in body.splitlines()[1:-1]]
    lines = [ln for ln in lines if ln.strip()]
    return lines[-1].strip() if lines else ""


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_no_function_ends_on_a_test_that_can_be_false(script):
    bad = []
    for name, body in _functions(script.read_text(encoding="utf-8")).items():
        last = _last_command(body)
        tail = last.split(";")[-1].strip()
        # "[ test ] && var=value" as the last command: the function returns 1 whenever the test is false
        # (predicates such as is_done end on a test on purpose and are not flagged)
        if re.match(r"^\[\[? .* \]\]? && [A-Za-z_][A-Za-z0-9_]*\+?=", tail):
            bad.append(f"{name}: {last}")
    assert not bad, bad


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize("script", [s for s in SCRIPTS if "ctx() {" in s.read_text(encoding="utf-8")],
                         ids=lambda p: p.name)
@pytest.mark.parametrize("cpus", [1, 2, 8, 96])
@pytest.mark.parametrize("tta", ["0", "1"])
def test_ctx_returns_zero_whatever_the_cpu_count(script, cpus, tta, tmp_path):
    """The script's own globals and ``ctx`` (everything before the command dispatch), with ``nproc`` faked."""
    text = script.read_text(encoding="utf-8")
    head = text[:text.index('case "${1:-start}" in')]
    prog = tmp_path / "prog.sh"
    prog.write_text(f"nproc() {{ echo {cpus}; }}\n{head}\nctx\necho \"ok nw=$nw\"\n", encoding="utf-8")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "WORKSPACE": str(tmp_path / "ws"), "TTA": tta}
    r = subprocess.run(["bash", str(prog)], capture_output=True, text=True, timeout=30, env=env, cwd=tmp_path)
    assert r.returncode == 0 and "ok nw=" in r.stdout, (r.returncode, r.stdout[-300:], r.stderr[-300:])


HELPERS = ("extra", "parallel", "report", "step", "is_done", "mark_done", "package", "fetch_split", "ctx", "args_of",
           "ckpt_of", "net_of", "show_log", "running_pid", "on_error")


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_every_helper_called_is_defined(script):
    """A helper called as a command is defined in the same script (run 2-5's first smoke run stopped on a missing
    ``extra``, which bash only finds when the line runs)."""
    text = script.read_text(encoding="utf-8")
    code = "\n".join(line.split(" #")[0] for line in text.splitlines() if not line.lstrip().startswith("#"))
    defined = set(re.findall(r"^([A-Za-z_][A-Za-z0-9_]*)\(\) \{", code, re.M))
    called = {h for h in HELPERS
              if re.search(rf"(^\s*|[;&|(]\s*|\bthen\s+|\belse\s+|\bdo\s+){h}\b(?!\(\)|\+?=|\[)", code, re.M)}
    assert called <= defined, sorted(called - defined)
