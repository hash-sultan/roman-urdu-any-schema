import copy
import json

import pytest

import score
from helpers import FIXTURES, FOOD, REPAIR, REPAIR_OK, change
from score import (
    business_of, difference_margin, same_value, score_files, score_margin, score_message, summarise,
)

TEXT, NUMBER = {"type": "text"}, {"type": "number"}
CHOICE, ITEMS = FOOD["payment"], FOOD["items"]
BURGERS, PEPSI = {"item": "zinger burger", "quantity": 2}, {"item": "pepsi", "quantity": 1}
BLANK_ITEM = {"item": "", "quantity": None}

SCHEMAS = {"food_order": FOOD, "repair": REPAIR}
GOLD, MIXED = (
    [json.loads(line) for line in (FIXTURES / name).read_text().splitlines()]
    for name in ("gold.jsonl", "mixed_outputs.jsonl")
)

MIXED_ARGS = [
    "--gold", str(FIXTURES / "gold.jsonl"),
    "--outputs", str(FIXTURES / "mixed_outputs.jsonl"),
    "--schemas", str(FIXTURES / "schemas"),
]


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
    (ITEMS, None, [BLANK_ITEM], True),
    (ITEMS, [BURGERS], [BURGERS, BLANK_ITEM], True),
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


def write_rows(path, rows):
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    return path


@pytest.fixture
def run(tmp_path):
    def run(gold, outputs):
        return score_files(
            write_rows(tmp_path / "gold.jsonl", gold),
            write_rows(tmp_path / "outputs.jsonl", outputs),
            FIXTURES / "schemas",
        )
    return run


def test_score_margin():
    assert score_margin(105, 150) == pytest.approx((0.622, 0.768), abs=0.001)
    assert score_margin(50, 50) == pytest.approx((0.929, 1.0), abs=0.001)
    assert score_margin(0, 50) == pytest.approx((0.0, 0.071), abs=0.001)


def test_clear_improvement_excludes_zero():
    low, high = difference_margin([True] * 105 + [False] * 45, [True] * 75 + [False] * 75)
    assert 0 < low < 0.20 < high


def test_tiny_improvement_includes_zero():
    ours = [True] * 11 + [False] * 10 + [True] * 129
    other = [False] * 11 + [True] * 10 + [True] * 129
    low, high = difference_margin(ours, other)
    assert low < 0 < high


def test_same_files_give_the_same_margin():
    ours, other = [True, False] * 50, [False, True, True, False] * 25
    assert difference_margin(ours, other) == difference_margin(ours, other)


def test_outputs_can_be_in_any_order(run):
    scores = run(GOLD, MIXED[::-1])
    assert list(scores) == ["m1", "m2", "m3", "m4"]
    assert [s.exact for s in scores.values()] == [True, False, False, False]


@pytest.mark.parametrize("outputs, named", [
    (MIXED[:3], "m4"),                                       # one message skipped
    (MIXED + [MIXED[0]], "m1"),                              # one answered twice
    (MIXED + [{"id": "m9", "output": "{}"}], "m9"),          # not in the test set
    (MIXED[:3] + [{"id": "m4", "output": None}], "m4"),      # nothing was saved
])
def test_outputs_must_match_the_test_set(run, outputs, named):
    with pytest.raises(ValueError, match=named):
        run(GOLD, outputs)


def test_a_wrong_label_stops_scoring_and_names_the_message(run):
    bad = copy.deepcopy(GOLD)
    bad[2]["accepted"][0]["data"]["device"] = "laptop"
    with pytest.raises(ValueError, match="m3"):
        run(bad, MIXED)


def test_a_message_with_no_correct_answer_stops_scoring(run):
    bad = copy.deepcopy(GOLD)
    bad[1]["accepted"] = []
    with pytest.raises(ValueError, match="m2"):
        run(bad, MIXED)


def test_an_empty_test_set_stops_scoring(run):
    with pytest.raises(ValueError, match="no messages"):
        run([], [])


def test_command_prints_and_saves_the_report(tmp_path, capsys):
    saved = tmp_path / "report.json"
    score.main(MIXED_ARGS + ["--save", str(saved)])
    assert "1/4" in capsys.readouterr().out
    report = json.loads(saved.read_text())
    assert report["overall"]["exact_match"]["count"] == 1
    assert report["overall"]["exact_match"]["margin"] == pytest.approx([0.046, 0.699], abs=0.001)
    assert report["by_business"]["repair"]["exact_match"]["total"] == 2
    assert "difference" not in report


@pytest.mark.parametrize("name, business", [
    ("clinic_1", "clinic"), ("home_services_2", "home_services"), ("food_order", "food_order"),
])
def test_business_of(name, business):
    assert business_of(name) == business


def test_two_field_lists_for_one_business_are_reported_together(tmp_path):
    schemas = tmp_path / "schemas"
    (schemas / "a").mkdir(parents=True)
    (schemas / "b").mkdir()
    (schemas / "a" / "repair_1.json").write_text(json.dumps(REPAIR))
    (schemas / "b" / "repair_2.json").write_text(json.dumps(REPAIR))
    gold = [{**GOLD[1], "schema": "repair_1"}, {**GOLD[2], "schema": "repair_2"}]
    saved = tmp_path / "report.json"
    score.main([
        "--gold", str(write_rows(tmp_path / "gold.jsonl", gold)),
        "--outputs", str(write_rows(tmp_path / "outputs.jsonl", MIXED[1:3])),
        "--schemas", str(schemas), "--save", str(saved),
    ])
    by_business = json.loads(saved.read_text())["by_business"]
    assert list(by_business) == ["repair"]
    assert by_business["repair"]["exact_match"]["total"] == 2


def test_command_shows_na_when_there_is_nothing_to_count(tmp_path, capsys):
    gold = write_rows(tmp_path / "gold.jsonl", GOLD[:1])
    outputs = write_rows(tmp_path / "outputs.jsonl", MIXED[:1])
    score.main(["--gold", str(gold), "--outputs", str(outputs),
                "--schemas", str(FIXTURES / "schemas")])
    assert "n/a" in capsys.readouterr().out


def test_command_compares_two_systems(tmp_path, capsys):
    perfect = [{"id": row["id"], "output": json.dumps(row["accepted"][0])} for row in GOLD]
    ours = write_rows(tmp_path / "ours.jsonl", perfect)
    saved = tmp_path / "report.json"
    args = MIXED_ARGS.copy()
    args[3] = str(ours)
    score.main(args + ["--compare-to", MIXED_ARGS[3], "--save", str(saved)])
    difference = json.loads(saved.read_text())["difference"]
    assert difference["exact_match"] == 0.75                 # 4/4 against 1/4
    assert difference["margin"][0] > 0
    assert "+75.0 points" in capsys.readouterr().out


def test_command_warns_when_the_difference_could_be_luck(capsys):
    score.main(MIXED_ARGS + ["--compare-to", MIXED_ARGS[3]])
    assert "Don't claim" in capsys.readouterr().out


def test_command_explains_a_problem_without_a_crash_report(tmp_path):
    args = MIXED_ARGS.copy()
    args[3] = str(write_rows(tmp_path / "short.jsonl", MIXED[:3]))
    with pytest.raises(SystemExit, match="m4"):
        score.main(args)


def order(*items):
    """A correct food order with these items."""
    return {
        "status": "complete",
        "data": {"items": list(items), "address": "Gulshan", "payment": "cash"},
        "missing": [],
        "question": None,
    }


SOME_BURGERS = {"item": "zinger burger", "quantity": None}   # customer gave no quantity


@pytest.mark.parametrize("expected, actual, invented, should_be_empty", [
    ([SOME_BURGERS], [BURGERS], 1, 1),                       # guessed the quantity
    ([SOME_BURGERS], [SOME_BURGERS], 0, 1),
    ([SOME_BURGERS, PEPSI], [PEPSI, BURGERS], 1, 1),         # order doesn't matter
    ([SOME_BURGERS, BURGERS], [BURGERS, SOME_BURGERS], 0, 1),
    ([SOME_BURGERS], [PEPSI], 0, 1),                         # wrong item, not a guess
    ([SOME_BURGERS, SOME_BURGERS], [BURGERS], 1, 2),         # one guess is counted once
    ([BURGERS], [BURGERS], 0, 0),
])
def test_guessing_inside_a_list_counts_as_inventing(expected, actual, invented, should_be_empty):
    s = score_message(FOOD, [order(*expected)], json.dumps(order(*actual)))
    assert (s.invented, s.should_be_empty) == (invented, should_be_empty)


def test_a_blank_item_is_not_an_invented_value():
    greeting = GOLD[3]["accepted"]
    blank = change(greeting[0], data={"items": [BLANK_ITEM]})
    s = score_message(FOOD, greeting, json.dumps(blank))
    assert s.exact and s.invented == 0


def test_flagged_wrongly_is_a_share_of_what_the_model_asked_for():
    asked = change(REPAIR_OK, data={"phone": None}, status="needs_info",
                   missing=["phone"], question="Apna number bata dein?")
    asks_too_much = change(asked, missing=["phone", "budget", "device"])
    s = summarise([score_message(REPAIR, [asked], json.dumps(asks_too_much))])
    assert pair(s, "missing_flagged_wrongly") == (2, 3)
    assert pair(s, "missing_caught") == (1, 1)


def test_the_closest_accepted_answer_is_used():
    a = change(REPAIR_OK, data={"device": "mobile", "problem": "charge nahi ho raha"})
    b = change(REPAIR_OK, data={"device": "mobile charge", "problem": "nahi ho raha"})
    near_b = change(b, data={"phone": "0311 1111111"})
    s = score_message(REPAIR, [a, b], json.dumps(near_b))
    assert sum(s.field_right.values()) == 3                  # only the phone is wrong


def test_difference_margin_has_the_right_width():
    ours, other = [True] * 105 + [False] * 45, [True] * 75 + [False] * 75
    # The usual formula for a paired gap gives 0.20 plus or minus 0.064.
    assert difference_margin(ours, other) == pytest.approx((0.136, 0.264), abs=0.01)


def test_difference_margin_depends_on_which_messages_were_right():
    ours, other = [True] * 105 + [False] * 45, [False] * 75 + [True] * 75
    # Same totals as above, but the systems disagree far more: plus or minus 0.139.
    assert difference_margin(ours, other) == pytest.approx((0.061, 0.339), abs=0.01)


def test_command_keeps_the_messages_paired(tmp_path):
    right = json.dumps(REPAIR_OK)
    gold, ours, other = [], [], []
    for n in range(100):                                     # each right on a different half
        gold.append({**GOLD[2], "id": f"r{n}"})
        ours.append({"id": f"r{n}", "output": right if n < 50 else ""})
        other.append({"id": f"r{n}", "output": "" if n < 50 else right})
    saved = tmp_path / "report.json"
    score.main([
        "--gold", str(write_rows(tmp_path / "gold.jsonl", gold)),
        "--outputs", str(write_rows(tmp_path / "ours.jsonl", ours)),
        "--compare-to", str(write_rows(tmp_path / "other.jsonl", other[::-1])),
        "--schemas", str(FIXTURES / "schemas"), "--save", str(saved),
    ])
    low, high = json.loads(saved.read_text())["difference"]["margin"]
    assert low < -0.15 and high > 0.15


def test_every_accepted_answer_is_checked(run):
    bad = copy.deepcopy(GOLD)
    bad[2]["accepted"].append(change(REPAIR_OK, data={"device": "laptop"}))
    with pytest.raises(ValueError, match="m3"):
        run(bad, MIXED)


def test_save_creates_the_folder(tmp_path):
    saved = tmp_path / "results" / "report.json"
    score.main(MIXED_ARGS + ["--save", str(saved)])
    assert saved.exists()
