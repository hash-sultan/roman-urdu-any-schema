import json
import sys
from types import ModuleType, SimpleNamespace

import pytest

import predict
from helpers import FIXTURES, ROOT
from predict import SYSTEMS, run
from prompt import prompt_id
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
    assert notes["instructions"] == prompt_id([], ROOT / "schemas")
    assert notes["prompt"] != notes["instructions"]          # the examples are part of the prompt
    assert notes["memory_mb"] == 1234
    assert notes["messages"] and len(notes["commits"]) == 1 and "tool" in notes and "cards" in notes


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


# ---------- Which computer did the work ----------

@pytest.fixture
def fake_tools(monkeypatch):
    """Stand-ins for llama.cpp and the download, which record how we use them."""
    seen = SimpleNamespace(gpu=True, cards=[{"name": "Tesla T4", "used_mb": 0}], used_after=2000, calls=[])

    class Llama:
        metadata = {"tokenizer.chat_template": "template"}

        def __init__(self, path, **settings):
            seen.settings = settings
            for card in seen.cards:
                card["used_mb"] = seen.used_after

        def tokenize(self, text, **settings):
            return [1, 2, 3]

        def reset(self):
            seen.calls.append("reset")

        def create_completion(self, tokens, **settings):
            seen.calls.append("reply")
            seen.reply = settings
            return {"choices": [{"text": "{}"}]}

    def add(name, **contents):
        module = ModuleType(name)
        module.__dict__.update(contents)
        monkeypatch.setitem(sys.modules, name, module)
        return module

    def render(**given):
        seen.render = given
        return "prompt"

    add("llama_cpp", Llama=Llama, llama_supports_gpu_offload=lambda: seen.gpu,
        LlamaGrammar=SimpleNamespace(from_json_schema=lambda text, verbose: ("shape", json.loads(text))))
    environment = SimpleNamespace(from_string=lambda text: SimpleNamespace(render=render))
    sandbox = add("jinja2.sandbox", ImmutableSandboxedEnvironment=lambda **settings: environment)
    add("jinja2", sandbox=sandbox)
    add("huggingface_hub", hf_hub_download=lambda repo, file, revision: str(seen.file))
    monkeypatch.setattr(predict, "graphics_cards", lambda: [dict(card) for card in seen.cards])
    return seen


@pytest.fixture
def model_file(tmp_path, fake_tools):
    fake_tools.file = tmp_path / "model.gguf"
    with fake_tools.file.open("wb") as file:
        file.truncate(1_800_000_000)                         # takes no real disk space
    return fake_tools.file


def test_the_whole_model_goes_on_the_cards(fake_tools, model_file):
    model = predict.Model(SYSTEMS["small"], need_gpu=True)
    assert fake_tools.settings["n_gpu_layers"] == -1
    assert model.memory_mb == 2000


@pytest.mark.parametrize("change, named", [({"gpu": False}, "support"), ({"used_after": 300}, "processor")])
def test_need_gpu_stops_a_model_that_is_not_on_the_cards(fake_tools, model_file, change, named):
    vars(fake_tools).update(change)
    with pytest.raises(ValueError, match=named):
        predict.Model(SYSTEMS["small"], need_gpu=True)


def test_the_command_passes_need_gpu_on(fake_tools, model_file, tmp_path):
    fake_tools.used_after = 300
    with pytest.raises(SystemExit, match="processor"):
        predict.main(["small", "--gold", str(GOLD), "--schemas", str(SCHEMAS),
                      "--folder", str(tmp_path / "out"), "--need-gpu"])


def test_replies_are_repeatable_and_forced_into_shape(fake_tools, model_file):
    shape = {"type": "object"}
    assert predict.Model(SYSTEMS["small"], need_gpu=True).reply([], shape) == "{}"
    assert fake_tools.calls == ["reset", "reply"]            # nothing carried over
    assert fake_tools.render["enable_thinking"] is False
    assert fake_tools.reply == {"temperature": 0, "max_tokens": 600, "grammar": ("shape", shape)}


def notes_from(folder):
    return json.loads((folder / "small.run.json").read_text())


def test_a_card_the_tool_cannot_use_is_not_reported(tmp_path, fake_tools):
    """The usual install on a laptop runs on the processor, even if there's a card."""
    fake_tools.gpu = False
    start(tmp_path, FakeModel(RIGHT))
    assert notes_from(tmp_path)["cards"] == []


def test_a_run_never_mixes_the_processor_and_the_cards(tmp_path, fake_tools):
    fake_tools.gpu = False
    with pytest.raises(KeyboardInterrupt):
        start(tmp_path, FakeModel([*RIGHT[:2], KeyboardInterrupt()]))
    fake_tools.gpu = True
    with pytest.raises(ValueError, match="cards"):
        run(refuse_to_load, "small", GOLD, tmp_path, SCHEMAS, ROOT)


def test_a_card_we_cannot_measure_is_not_called_the_processor(tmp_path, fake_tools, model_file):
    fake_tools.cards = []                                    # a Mac, for example
    assert predict.Model(SYSTEMS["small"], need_gpu=False).memory_mb is None
    start(tmp_path, FakeModel(RIGHT))
    assert notes_from(tmp_path)["cards"] == ["unknown graphics card"]


@pytest.mark.parametrize("limit", ["REPLY_TOKENS", "QUESTION_LETTERS"])
def test_a_run_never_mixes_two_reply_limits(tmp_path, monkeypatch, limit):
    start(tmp_path, FakeModel(RIGHT))
    monkeypatch.setattr(predict, limit, 20)
    with pytest.raises(ValueError, match="limits"):
        run(refuse_to_load, "small", GOLD, tmp_path, SCHEMAS, ROOT)


def test_a_continued_run_names_every_code_version(tmp_path, monkeypatch):
    monkeypatch.setattr(predict, "_commit", lambda root: "first")
    with pytest.raises(KeyboardInterrupt):
        start(tmp_path, FakeModel([*RIGHT[:2], KeyboardInterrupt()]))
    monkeypatch.setattr(predict, "_commit", lambda root: "second")
    start(tmp_path, FakeModel(RIGHT[2:]))
    assert notes_from(tmp_path)["commits"] == ["first", "second"]


def test_a_changed_field_list_needs_a_new_run(tmp_path):
    start(tmp_path, FakeModel(RIGHT))
    changed = tmp_path / "schemas"
    changed.mkdir()
    for path in SCHEMAS.glob("*.json"):
        (changed / path.name).write_text(path.read_text().replace('"required": false', '"required": true'))
    with pytest.raises(ValueError, match="messages"):
        run(refuse_to_load, "small", GOLD, tmp_path, changed, ROOT)
