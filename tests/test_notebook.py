import json
import re
import shutil
import subprocess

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


def test_kaggle_installs_the_versions_we_test_with():
    wanted = [line for line in (ROOT / "requirements-model.txt").read_text().splitlines() if "==" in line]
    assert len(wanted) == 2
    assert "requirements-model.txt" in INSTALL.read_text()


@pytest.mark.skipif(not shutil.which("bash"), reason="needs bash")
def test_the_commands_are_valid_bash():
    scripts = [INSTALL.read_text()] + [cell.split("\n", 1)[1] for cell in CODE if cell.startswith("%%bash")]
    for script in scripts:
        assert subprocess.run(["bash", "-n"], input=script, text=True).returncode == 0
