import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import ROOT
from predict import SYSTEMS

NOTEBOOK = json.loads((ROOT / "notebooks" / "kaggle.ipynb").read_text(encoding="utf-8"))
CODE = ["".join(cell["source"]) for cell in NOTEBOOK["cells"] if cell["cell_type"] == "code"]
INSTALL = ROOT / "notebooks" / "install.sh"


def test_the_notebook_only_runs_commands():
    """Any logic belongs in src/, where pytest can check it."""
    for cell in CODE:
        settings_only = all(line.startswith(("%env ", "%cd ", "#")) for line in cell.splitlines())
        # Without -e, a failed command wouldn't stop "Run all".
        assert settings_only or cell.startswith("%%bash\nset -euo pipefail\n"), cell


def test_the_notebook_runs_programs_that_exist():
    text = "\n".join(CODE)
    for path in re.findall(r"(?:src|notebooks|tests|data)/[\w./]+", text):
        assert (ROOT / path).exists() or path == "data/dev.jsonl", path
    loops = re.findall(r"for system in (.+); do", text)
    assert len(loops) == 2
    for systems in loops:
        assert systems.split() == list(SYSTEMS)


def test_every_run_must_use_the_cards():
    runs = [line for cell in CODE for line in cell.splitlines() if "src/predict.py" in line]
    assert runs and all("--need-gpu" in line for line in runs)


def test_the_notebook_never_touches_the_final_tests():
    assert "test_a" not in "".join(CODE) and "test_b" not in "".join(CODE) and "test_c" not in "".join(CODE)


def test_the_notebook_is_saved_without_outputs():
    for cell in NOTEBOOK["cells"]:
        assert not cell.get("outputs") and cell.get("execution_count") is None


def install(tmp_path, *libraries, uses_cards=True):
    """Run install.sh with stand-ins for pip and Python. Returns the result and what pip was given."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "cuda").mkdir()
    for name in libraries:
        (tmp_path / "cuda" / name).touch()
    for name, body in {"pip": f'echo "$@" >> "{tmp_path}/pip.txt"', "python": f"exit {int(not uses_cards)}"}.items():
        (tmp_path / "bin" / name).write_text(f"#!/usr/bin/env bash\n{body}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    paths = {"PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "LD_LIBRARY_PATH": f"/nowhere:{tmp_path}/cuda"}
    done = subprocess.run(["bash", str(INSTALL)], env={**os.environ, **paths}, capture_output=True, text=True)
    asked = tmp_path / "pip.txt"
    return done, asked.read_text() if asked.exists() else ""


on_linux = pytest.mark.skipif(sys.platform != "linux", reason="the script is only for Kaggle, which uses Linux")


@on_linux
@pytest.mark.parametrize("library, build", [("libcublas.so.12", "cu125"), ("libcublas.so.13", "cu130")])
def test_the_ready_built_tool_matches_the_computer(tmp_path, library, build):
    done, asked = install(tmp_path, library)
    version = re.search(r"llama-cpp-python==(\S+)", (ROOT / "requirements-model.txt").read_text())[1]
    assert done.returncode == 0, done.stderr
    assert f"/v{version}-{build}/llama_cpp_python-{version}-py3-none-manylinux_2_35_x86_64.whl#sha256=" in asked
    assert "-r requirements.txt -r requirements-model.txt" in asked


@on_linux
@pytest.mark.skipif(Path("/usr/local/cuda").exists(), reason="this computer has the libraries")
def test_a_computer_without_the_libraries_is_explained(tmp_path):
    done, asked = install(tmp_path)
    assert done.returncode == 1 and "GPU T4 x2" in done.stdout and not asked


@on_linux
def test_a_tool_that_cannot_use_the_cards_stops_the_notebook(tmp_path):
    done, _ = install(tmp_path, "libcublas.so.12", uses_cards=False)
    assert done.returncode != 0


@pytest.mark.skipif(not shutil.which("bash"), reason="needs bash")
def test_the_commands_are_valid_bash():
    scripts = [INSTALL.read_text()] + [cell.split("\n", 1)[1] for cell in CODE if cell.startswith("%%bash")]
    for script in scripts:
        assert subprocess.run(["bash", "-n"], input=script.encode()).returncode == 0
