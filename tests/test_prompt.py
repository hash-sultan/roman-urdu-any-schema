import copy
import json

import pytest

from cards import load_cards
from helpers import REPAIR, ROOT
from prompt import build_messages, load_examples, prompt_id
from schema import answer_json_schema

SCHEMAS = ROOT / "schemas"
EXAMPLES = load_examples(ROOT / "data" / "examples.jsonl", SCHEMAS)


def texts_in(value):
    """Every piece of text inside an answer."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        value = list(value.values())
    return [text for part in value for text in texts_in(part)] if isinstance(value, list) else []


def test_examples_use_training_types_only():
    training = {path.stem for path in (SCHEMAS / "train").glob("*.json")}
    assert len(EXAMPLES) == 4
    assert {row["schema"] for row in EXAMPLES} <= training
    assert {row["accepted"][0]["status"] for row in EXAMPLES} == {
        "complete", "needs_info", "not_a_request"}


def test_no_example_repeats_a_card():
    cards = " ".join(card.situation for card in load_cards(ROOT / "data" / "cards.csv")).lower()
    for row in EXAMPLES:
        for text in texts_in({**row["accepted"][0]["data"], "payment": None}):
            assert text.lower() not in cards, (row["id"], text)


def test_the_prompt_never_mentions_a_final_test_type():
    text = json.dumps(build_messages(REPAIR, "salam", EXAMPLES, SCHEMAS)).lower()
    assert not [word for word in ("clinic", "courier", "salon", "doctor", "parcel") if word in text]


def test_the_message_comes_last_and_examples_are_optional():
    with_examples = build_messages(REPAIR, "salam bhai", EXAMPLES, SCHEMAS)
    without = build_messages(REPAIR, "salam bhai", [], SCHEMAS)
    assert [turn["role"] for turn in without] == ["system", "user"]
    assert [turn["role"] for turn in with_examples] == ["system"] + ["user", "assistant"] * 4 + ["user"]
    assert with_examples[-1] == without[-1]
    assert with_examples[-1]["content"].endswith("salam bhai")
    assert '"handover"' not in with_examples[-1]["content"]  # its own form, not an example's


def test_example_replies_look_like_the_replies_we_ask_for():
    replies = [turn["content"] for turn in build_messages(REPAIR, "x", EXAMPLES, SCHEMAS)
               if turn["role"] == "assistant"]
    for reply in replies:
        assert list(json.loads(reply)) == list(answer_json_schema(REPAIR)["properties"])


def test_the_prompt_id_notices_any_change(monkeypatch):
    changed = copy.deepcopy(EXAMPLES)
    changed[0]["message"] += "!"
    ids = [prompt_id(EXAMPLES, SCHEMAS), prompt_id([], SCHEMAS), prompt_id(changed, SCHEMAS)]
    monkeypatch.setattr("prompt.INSTRUCTIONS", "Fill in the form.")
    ids += [prompt_id(EXAMPLES, SCHEMAS), prompt_id([], SCHEMAS)]
    assert len(set(ids)) == 5
    assert prompt_id([], SCHEMAS) == ids[-1]


@pytest.mark.parametrize("change, named", [
    ({"message": "mera laptop theek kar dein"}, "wrong-1.*Tecno"),       # not what the answer says
    ({"message": "Tecno, mic kaam nahi kar raha, 3 hazar, 0321 4567890"}, "wrong-1.*real"),
    ({"schema": "clinic_1"}, "wrong-1.*training"),
])
def test_a_wrong_example_is_refused(tmp_path, change, named):
    row = {**next(row for row in EXAMPLES if row["schema"] == "repair_1"), "id": "wrong-1", **change}
    path = tmp_path / "examples.jsonl"
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError, match=named):
        load_examples(path, SCHEMAS)


def test_the_prompt_in_use_is_logged():
    """We allow three tries at most, so each one must be written down."""
    log = (ROOT / "results" / "stage3" / "prompts.md").read_text(encoding="utf-8")
    assert f"`{prompt_id([], SCHEMAS)}`" in log
    assert log.count("\n| ") - 1 <= 3
