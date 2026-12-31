import json

import pytest

from helpers import FIXTURES, FOOD, REPAIR, REPAIR_MSG, REPAIR_OK, change
from schema import (
    answer_json_schema,
    business_of, clean_text, find_schema, label_problems, load_schema, shape_problems,
)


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


def test_a_broken_field_list_is_named(tmp_path):
    (tmp_path / "x_1.json").write_text("{oops")
    with pytest.raises(ValueError, match="x_1.json"):
        load_schema(tmp_path / "x_1.json")


def test_field_lists_are_found_in_subfolders(tmp_path):
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "x_1.json").write_text(json.dumps(REPAIR))
    assert find_schema(tmp_path, "x_1") == REPAIR
    with pytest.raises(ValueError, match="x_2"):
        find_schema(tmp_path, "x_2")
    (tmp_path / "x_1.json").write_text(json.dumps(REPAIR))   # now there are two
    with pytest.raises(ValueError, match="x_1"):
        find_schema(tmp_path, "x_1")


@pytest.mark.parametrize("name, business", [
    ("clinic_1", "clinic"), ("home_services_2", "home_services"), ("food_order", "food_order"),
])
def test_business_of(name, business):
    assert business_of(name) == business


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


@pytest.mark.parametrize("data", [
    {"phone": "0300 000000"},                                # last digit lost
    {"phone": "300 0000000"},                                # first digit lost
    {"device": "mob"},                                       # half a word
])
def test_a_label_cannot_cut_a_word_or_number_short(data):
    assert label_problems(REPAIR, REPAIR_MSG, change(REPAIR_OK, data=data)) != []


def test_a_label_may_split_a_number_from_a_word():
    answer = change(REPAIR_OK, data={"device": "mobile", "problem": "screen", "phone": "0300"})
    assert label_problems(REPAIR, "2mobile ki screen, 0300", answer) == []


GREETING = {
    "status": "not_a_request",
    "data": {"items": None, "address": None, "payment": None},
    "missing": [],
    "question": None,
}
ORDER = {
    "status": "complete",
    "data": {"items": [{"item": "pepsi", "quantity": None}], "address": "Gulshan", "payment": None},
    "missing": [],
    "question": None,
}
ORDER_MSG = "pepsi Gulshan bhej dein"


def test_the_examples_below_start_out_correct():
    assert label_problems(FOOD, "salam", GREETING) == []
    assert label_problems(FOOD, ORDER_MSG, ORDER) == []


@pytest.mark.parametrize("message, answer, expected", [
    (ORDER_MSG, change(ORDER, data={"items": []}), "items"),
    (ORDER_MSG, change(ORDER, data={"address": " "}), "address"),
    (ORDER_MSG, change(ORDER, data={"items": [{"item": None, "quantity": None}]}), "items"),
    ("salam", change(GREETING, missing=["address"]), "missing"),
    (ORDER_MSG, change(ORDER, status="needs_info", question="Payment kaise?"), "status"),
])
def test_each_label_rule_works_alone(message, answer, expected):
    problems = label_problems(FOOD, message, answer)
    assert len(problems) == 1 and expected in problems[0]


def test_the_reply_fills_in_the_form_before_judging_it():
    assert list(answer_json_schema(REPAIR)["properties"]) == ["data", "missing", "status", "question"]


@pytest.mark.parametrize("length, allowed", [(150, True), (151, False)])
def test_a_question_can_only_be_so_long(length, allowed):
    """A small model once repeated one word until its whole reply was cut off."""
    answer = {**REPAIR_OK, "question": "ا" * length}
    assert (shape_problems(REPAIR, answer) == []) is allowed
