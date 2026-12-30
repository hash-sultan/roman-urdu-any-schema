import json

import pytest

from helpers import FIXTURES, FOOD, REPAIR, REPAIR_OK, change
from score import same_value, score_message, summarise

TEXT, NUMBER = {"type": "text"}, {"type": "number"}
CHOICE, ITEMS = FOOD["payment"], FOOD["items"]
BURGERS, PEPSI = {"item": "zinger burger", "quantity": 2}, {"item": "pepsi", "quantity": 1}

SCHEMAS = {"food_order": FOOD, "repair": REPAIR}
GOLD, MIXED = (
    [json.loads(line) for line in (FIXTURES / name).read_text().splitlines()]
    for name in ("gold.jsonl", "mixed_outputs.jsonl")
)


def mixed_scores():
    return [
        score_message(SCHEMAS[gold["schema"]], gold["accepted"], row["output"])
        for gold, row in zip(GOLD, MIXED, strict=True)
    ]


def score_repair(output):
    return score_message(REPAIR, [REPAIR_OK], output)


def pair(summary, name):
    return summary[name]["count"], summary[name]["total"]


@pytest.mark.parametrize("field, expected, actual, right", [
    (TEXT, "Gulshan Block 5", "gulshan  block 5.", True),
    (TEXT, "Gulshan Block 5", "Gulshan", False),
    (TEXT, "kal", "tomorrow", False),                        # translated
    (TEXT, "0300 0000000", "300 0000000", False),            # lost a digit
    (NUMBER, 250, 250.0, True),
    (NUMBER, 250, 2500, False),
    (NUMBER, 0, None, False),                                # zero is a real value
    (CHOICE, "cash", "cash", True),
    (CHOICE, "cash", "card", False),
    (ITEMS, [BURGERS, PEPSI], [PEPSI, BURGERS], True),
    (ITEMS, [BURGERS], [{"item": "Zinger  Burger", "quantity": 2.0}], True),
    (ITEMS, [BURGERS, PEPSI], [BURGERS], False),
    (ITEMS, [BURGERS], [BURGERS, BURGERS], False),
    (ITEMS, [BURGERS], [{"item": "zinger burger", "quantity": 3}], False),
    (TEXT, None, None, True),
    (TEXT, None, "", True),
    (ITEMS, None, [], True),
    (TEXT, None, "null", False),                             # the word, not an empty value
])
def test_same_value(field, expected, actual, right):
    assert same_value(field, expected, actual) is right


def test_totals_match_the_hand_count():
    s = summarise(mixed_scores())
    assert pair(s, "exact_match") == (1, 4)                  # only m1
    assert pair(s, "valid") == (3, 4)                        # m4 was cut off
    assert pair(s, "status_accuracy") == (1, 4)
    assert pair(s, "field_accuracy") == (10, 14)             # 3 + 3 + 4 + 0
    assert pair(s, "invented") == (1, 5)
    assert pair(s, "invented_requests_only") == (1, 2)
    assert pair(s, "missing_caught") == (0, 1)
    assert pair(s, "missing_flagged_wrongly") == (1, 1)
    assert s["exact_match"]["rate"] == 0.25


def test_per_field_shows_which_field_is_hardest():
    s = summarise(mixed_scores())
    assert pair(s["per_field"], "device") == (2, 2)
    assert pair(s["per_field"], "phone") == (1, 2)           # m2 invented one
    assert pair(s["per_field"], "address") == (1, 2)         # m4 was cut off


def test_a_correct_missing_field_is_caught():
    asked = change(REPAIR_OK, data={"phone": None}, status="needs_info",
                   missing=["phone"], question="Apna number bata dein?")
    s = summarise([score_message(REPAIR, [asked], json.dumps(asked))])
    assert pair(s, "exact_match") == (1, 1)
    assert pair(s, "missing_caught") == (1, 1)
    assert pair(s, "missing_flagged_wrongly") == (0, 1)


@pytest.mark.parametrize("output", [
    "",
    "Sorry, I can't help with that.",
    "null",
    json.dumps({"status": "complete"}),
    json.dumps(REPAIR_OK)[:-5],
    "[" * 100_000,                                           # a model stuck in a loop
])
def test_unreadable_output_gets_no_credit(output):
    s = score_repair(output)
    assert not s.valid and not s.exact and not s.status_right
    assert not any(s.field_right.values())
    assert s.should_be_empty == 1                            # budget still counts


def test_always_answering_empty_invents_nothing_but_still_fails():
    empty = change(REPAIR_OK, data=dict.fromkeys(REPAIR), status="not_a_request")
    s = score_repair(json.dumps(empty))
    assert s.invented == 0 and not s.exact


def test_question_wording_is_not_scored():
    asked = change(REPAIR_OK, data={"phone": None}, status="needs_info",
                   missing=["phone"], question="Apna number bata dein?")
    other = change(asked, question="Phone number kya hai?")
    assert score_message(REPAIR, [asked], json.dumps(other)).exact


def test_either_fair_answer_is_accepted_but_not_a_mix():
    a = change(REPAIR_OK, data={"device": "mobile", "problem": "charge nahi ho raha"})
    b = change(REPAIR_OK, data={"device": "mobile charge", "problem": "nahi ho raha"})
    mix = change(REPAIR_OK, data={"device": "mobile charge", "problem": "charge nahi ho raha"})
    assert score_message(REPAIR, [a, b], json.dumps(b)).exact
    assert not score_message(REPAIR, [a, b], json.dumps(mix)).exact


def test_nothing_to_count_gives_none():
    s = summarise([score_repair(json.dumps(REPAIR_OK))])
    assert s["missing_caught"] == {"count": 0, "total": 0, "rate": None}
