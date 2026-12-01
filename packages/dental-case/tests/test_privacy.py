"""Privacy (PLT-SEC-02; repository rule 4): the guard passes over every file of the package, a case document holds
only the intake's names, pseudonyms and synthetic-year dates, and the package writes no logs."""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys

from conftest import PACKAGE, REPO

DATE = re.compile(r"\b(19|20)\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])")


def test_the_privacy_guard_passes_over_every_file_of_the_package():
    files = [str(p) for p in sorted(PACKAGE.rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    proc = subprocess.run([sys.executable, str(REPO / "scripts" / "guard_private_files.py"), *files],
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_a_case_document_holds_no_path_outside_the_case_and_no_real_date(full_case):
    text = json.dumps(full_case, ensure_ascii=False)
    assert "/tmp" not in text and "/home" not in text and "\\\\" not in text
    # the only dates are those the modules wrote into their own synthetic outputs - none reaches the document
    assert DATE.findall(text) == []


def test_the_package_writes_no_logs_and_prints_nothing():
    """The builder returns documents and raises errors with codes; nothing is printed or logged (a log is where
    identifiers leak: dental-ct audit P3-12). The command line alone prints (phase 3): the server's address, the
    actors' links and the logs' problems and heads - never a case's content, path or folder name
    (test_serve.py, test_the_command_line_prints_no_case_data)."""
    offenders = []
    for p in sorted((PACKAGE / "src").rglob("*.py")):
        if p.name == "cli.py":
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
                offenders.append(f"{p.name}:{node.lineno} print")
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] + ([node.module] if isinstance(node, ast.ImportFrom) else [])
                if "logging" in names:
                    offenders.append(f"{p.name}:{node.lineno} logging")
    assert offenders == []


def test_a_module_identifier_that_is_not_a_pseudonym_never_reaches_the_case(tmp_path):
    """A cephalogram whose case id is eight digits (the form of a card number) is refused; the value is nowhere."""
    from dentalcase import build, synthetic

    m = synthetic.lay_out(tmp_path, ("ceph",))
    p = tmp_path / m["studies"][0]["results"][0]["path"]
    doc = json.loads(p.read_text())
    doc["case_id"] = "12345678"
    p.unlink()
    p.write_text(json.dumps(doc))
    built = build.build(m, tmp_path)
    assert built["module_results"][0]["rejection"]["code"] == "identifier_suspect"
    assert "12345678" not in json.dumps(built)
