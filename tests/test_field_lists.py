from helpers import ROOT
from schema import load_schema

SCHEMAS = ROOT / "schemas"


def test_every_project_field_list_loads():
    lists = {path.stem: load_schema(path) for path in SCHEMAS.rglob("*.json")}
    assert len(lists) >= 14                                  # stage 4 adds more


def test_the_final_test_uses_every_field_type():
    used = {
        field["type"]
        for path in (SCHEMAS / "test").glob("*.json")
        for field in load_schema(path).values()
    }
    assert used == {"text", "number", "choice", "list"}


def test_every_field_list_can_need_a_question():
    for path in SCHEMAS.rglob("*.json"):
        assert any(field["required"] for field in load_schema(path).values()), path
