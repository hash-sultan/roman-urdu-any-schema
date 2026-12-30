import json

import pytest

from helpers import FIXTURES, FOOD, REPAIR, REPAIR_MSG, REPAIR_OK, change
from schema import clean_text, label_problems, load_schema, shape_problems


@pytest.mark.parametrize("name, expected", [("food_order", FOOD), ("repair", REPAIR)])
def test_good_field_lists_load(name, expected):
    assert load_schema(FIXTURES / "schemas" / f"{name}.json") == expected


@pytest.mark.parametrize("bad", [
    {},                                                      # no fields
    {"a": {"type": "date", "required": True}},               # unknown type
    {"a": {"type": "text"}},                                 # required not stated
    {"a": {"type": "choice", "required": True}},             # no options
    {"a": {"type": "list", "required": True}},               # no item fields
    {"a": {"type": "list", "required": True,
           "items": {"b": {"type": "list", "items": {}}}}},  # list inside a list
])
def test_bad_field_lists_are_refused(tmp_path, bad):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        load_schema(path)


def test_good_shape_has_no_problems():
    assert shape_problems(REPAIR, REPAIR_OK) == []


@pytest.mark.parametrize("bad", [
    "just text",
    {"status": "complete"},                                  # parts missing
    change(REPAIR_OK, status="done"),                        # unknown status
    change(REPAIR_OK, data={"budget": "5000"}),              # number sent as text
    change(REPAIR_OK, data={"colour": "red"}),               # field we never asked for
    change(REPAIR_OK, missing=["colour"]),                   # unknown field name
])
def test_wrong_shapes_are_reported(bad):
    assert shape_problems(REPAIR, bad) != []


def test_optional_field_in_missing_is_a_mistake_not_a_broken_shape():
    answer = change(REPAIR_OK, missing=["budget"])
    assert shape_problems(REPAIR, answer) == []
    assert label_problems(REPAIR, REPAIR_MSG, answer) != []


def test_good_label_has_no_problems():
    assert label_problems(REPAIR, REPAIR_MSG, REPAIR_OK) == []


@pytest.mark.parametrize("bad", [
    change(REPAIR_OK, data={"device": "phone"}),             # not copied from the message
    change(REPAIR_OK, data={"phone": None}),                 # required, empty, but "complete"
    change(REPAIR_OK, data={"phone": None}, status="needs_info",
           missing=["phone"]),                               # asks no question
    change(REPAIR_OK, status="not_a_request"),               # but fields are filled
])
def test_labels_that_break_our_rules_are_reported(bad):
    assert label_problems(REPAIR, REPAIR_MSG, bad) != []


def test_list_items_are_checked_too():
    message = "2 zinger burger Gulshan bhej dein"
    good = {
        "status": "complete",
        "data": {
            "items": [{"item": "zinger burger", "quantity": 2}],
            "address": "Gulshan",
            "payment": None,
        },
        "missing": [],
        "question": None,
    }
    assert label_problems(FOOD, message, good) == []
    wrong_item = change(good, data={"items": [{"item": "pizza", "quantity": 2}]})
    assert label_problems(FOOD, message, wrong_item) != []
    wrong_shape = change(good, data={"items": [{"item": "zinger burger"}]})
    assert shape_problems(FOOD, wrong_shape) != []
    unknown_choice = change(good, data={"payment": "cheque"})
    assert shape_problems(FOOD, unknown_choice) != []


def test_clean_text():
    assert clean_text("  Gulshan   Block 5. ") == clean_text("gulshan block 5")
    assert clean_text("kl") != clean_text("kal")
