"""Shared examples for the tests."""

import copy
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
FOOD = json.loads((FIXTURES / "schemas" / "food_order.json").read_text())
REPAIR = json.loads((FIXTURES / "schemas" / "repair.json").read_text())

REPAIR_MSG = "mobile charge nahi ho raha, number 0300 0000000"
REPAIR_OK = {
    "status": "complete",
    "data": {
        "device": "mobile",
        "problem": "charge nahi ho raha",
        "budget": None,
        "phone": "0300 0000000",
    },
    "missing": [],
    "question": None,
}


def change(answer, data=None, **parts):
    """Copy an answer and replace some of it. The original is left alone."""
    changed = copy.deepcopy(answer)
    changed["data"].update(data or {})
    changed.update(parts)
    return changed
