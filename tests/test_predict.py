import json

import pytest

import predict
from helpers import FIXTURES, ROOT
from predict import SYSTEMS, run
from score import score_files, summarise

GOLD = FIXTURES / "gold.jsonl"
SCHEMAS = FIXTURES / "schemas"
RIGHT = [json.dumps(json.loads(line)["accepted"][0]) for line in GOLD.read_text().splitlines()]


class FakeModel:
    """Stands in for a real model, so the tests need no download."""

    memory_mb = 1234

    def __init__(self, replies):
        self.replies = list(replies)
        self.asked = []

    def reply(self, turns, shape):
        self.asked.append(turns[-1]["content"].split("Message:\n")[1])
        if self.asked[-1] == predict.WARM_UP:
            return "{}"
        reply = self.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply


def start(folder, model, name="small", gold=GOLD):
    run(lambda: model, name, gold, folder, SCHEMAS, ROOT)
    return folder / f"{name}.jsonl"


def refuse_to_load():
    raise AssertionError("the model must not be loaded")


def test_replies_are_saved_for_the_scorer(tmp_path):
    outputs = start(tmp_path / "new", FakeModel(RIGHT))
    scores = score_files(GOLD, outputs, SCHEMAS)
    assert [score.exact for score in scores.values()] == [True] * 4
    rows = [json.loads(line) for line in outputs.read_text().splitlines()]
    assert all(row["seconds"] >= 0 for row in rows)


def test_the_run_is_described_well_enough_to_repeat(tmp_path):
    start(tmp_path, FakeModel(RIGHT), name="small_examples")
    notes = json.loads((tmp_path / "small_examples.run.json").read_text())
    system = SYSTEMS["small_examples"]
    assert [notes[key] for key in ("repo", "file", "revision")] == [system.repo, system.file, system.revision]
    assert notes["prompt"] != notes["instructions"]          # the examples are part of the prompt
    assert notes["memory_mb"] == 1234
    assert notes["messages"] and notes["commit"] and "tool" in notes and "cards" in notes


def test_only_some_systems_see_examples(tmp_path):
    turns = {}
    for name in ("small", "small_examples"):
        model = FakeModel(RIGHT)
        reply = model.reply
        model.reply = lambda given, shape: (turns.__setitem__(name, given), reply(given, shape))[1]
        start(tmp_path, model, name=name)
    assert (len(turns["small"]), len(turns["small_examples"])) == (2, 10)


def test_the_warm_up_message_is_not_saved(tmp_path):
    model = FakeModel(RIGHT)
    outputs = start(tmp_path, model)
    assert model.asked[0] == predict.WARM_UP
    assert len(model.asked) == 5 and len(outputs.read_text().splitlines()) == 4


def test_a_stopped_run_carries_on(tmp_path):
    with pytest.raises(KeyboardInterrupt):
        start(tmp_path, FakeModel([*RIGHT[:2], KeyboardInterrupt()]))
    model = FakeModel(RIGHT[2:])
    outputs = start(tmp_path, model)
    assert len(model.asked) == 3                             # warm-up, then messages 3 and 4
    assert all(score.exact for score in score_files(GOLD, outputs, SCHEMAS).values())


def test_a_half_written_line_is_run_again(tmp_path):
    outputs = start(tmp_path, FakeModel(RIGHT))
    outputs.write_text(outputs.read_text()[:-20])            # Kaggle stopped while saving
    start(tmp_path, FakeModel(RIGHT[3:]))
    assert all(score.exact for score in score_files(GOLD, outputs, SCHEMAS).values())


def test_a_finished_run_does_not_load_the_model(tmp_path):
    start(tmp_path, FakeModel(RIGHT))
    run(refuse_to_load, "small", GOLD, tmp_path, SCHEMAS, ROOT)


def test_a_run_never_mixes_two_prompts(tmp_path, monkeypatch):
    start(tmp_path, FakeModel(RIGHT))
    monkeypatch.setattr("prompt.INSTRUCTIONS", "Fill in the form.")
    with pytest.raises(ValueError, match="prompt"):
        run(refuse_to_load, "small", GOLD, tmp_path, SCHEMAS, ROOT)


def edited(folder, change):
    rows = [json.loads(line) for line in GOLD.read_text().splitlines()]
    change(rows[0])
    path = folder / "edited.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows))
    return path


def test_a_changed_message_needs_a_new_run_but_a_corrected_label_does_not(tmp_path):
    start(tmp_path, FakeModel(RIGHT))
    label = edited(tmp_path, lambda row: row["accepted"][0]["data"].update(payment=None))
    run(refuse_to_load, "small", label, tmp_path, SCHEMAS, ROOT)
    message = edited(tmp_path, lambda row: row.update(message=row["message"] + " please"))
    with pytest.raises(ValueError, match="messages"):
        run(refuse_to_load, "small", message, tmp_path, SCHEMAS, ROOT)


@pytest.mark.parametrize("name", ["test_a.jsonl", "test_b.jsonl", "test_c.jsonl", "renamed.jsonl"])
def test_the_final_tests_are_refused(tmp_path, name):
    row = json.loads(GOLD.read_text().splitlines()[0])
    if name == "renamed.jsonl":
        row["id"] = "b-001"                                  # the IDs give it away
    (tmp_path / name).write_text(json.dumps(row))
    with pytest.raises(ValueError, match="stage 6"):
        run(refuse_to_load, "small", tmp_path / name, tmp_path / "out", SCHEMAS, ROOT)
    assert not (tmp_path / "out").exists()


def test_a_cut_off_or_empty_reply_counts_as_wrong(tmp_path):
    outputs = start(tmp_path, FakeModel(['{"data": {"dev', "", *RIGHT[2:]]))
    summary = summarise(list(score_files(GOLD, outputs, SCHEMAS).values()))
    assert (summary["valid"]["count"], summary["exact_match"]["count"]) == (2, 2)


def test_need_gpu_stops_without_one(tmp_path, monkeypatch):
    monkeypatch.setattr(predict, "graphics_cards", lambda: [])
    monkeypatch.setattr(predict, "Model", lambda *args: refuse_to_load())
    with pytest.raises(SystemExit, match="graphics card"):
        predict.main(["small", "--gold", str(GOLD), "--schemas", str(SCHEMAS),
                      "--folder", str(tmp_path), "--need-gpu"])


@pytest.mark.parametrize("used, fits", [(1800, True), (300, False)])
def test_a_model_left_off_the_cards_is_noticed(used, fits):
    """The file is 1,750 MB, so using 300 MB of a card means it isn't really there."""
    if fits:
        predict.check_on_cards(used, 1_750_000_000)
    else:
        with pytest.raises(ValueError, match="processor"):
            predict.check_on_cards(used, 1_750_000_000)
