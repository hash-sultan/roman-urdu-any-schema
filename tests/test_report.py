import json

import pytest

from helpers import FIXTURES
from predict import SYSTEMS
from report import write_report

GOLD = FIXTURES / "gold.jsonl"
SCHEMAS = FIXTURES / "schemas"
MIXED = (FIXTURES / "mixed_outputs.jsonl").read_text()       # 1 of 4 right, counted by hand in stage 1
RIGHT = "".join(
    json.dumps({"id": row["id"], "output": json.dumps(row["accepted"][0])}) + "\n"
    for row in map(json.loads, GOLD.read_text().splitlines())
)


def save_run(folder, name, outputs, **changes):
    rows = [{**json.loads(line), "seconds": 2.0} for line in outputs.splitlines() if line]
    (folder / f"{name}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    notes = {
        "system": name, "repo": "someone/model", "file": "model.gguf", "revision": "abc",
        "tool": "tool 1.0", "instructions": "same", "messages": "same", "cards": ["Tesla T4"] * 2,
        "prompt": "with examples" if SYSTEMS[name].examples else "same",
        "memory_mb": 2000, "commit": "abc", **changes,
    }
    (folder / f"{name}.run.json").write_text(json.dumps(notes))


def report(folder):
    write_report(folder, GOLD, SCHEMAS)
    return (folder / "README.md").read_text(), (folder / "mistakes.md").read_text()


def table_row(page, name):
    return next(line for line in page.splitlines() if line.startswith(f"| `{name}`"))


def test_the_report_matches_the_scorer(tmp_path):
    save_run(tmp_path, "small", MIXED)
    page, _ = report(tmp_path)
    row = table_row(page, "small")
    assert "1/4 (25.0%)" in row and "1/5 (20.0%)" in row
    assert "2.0" in row and "2.0 GB" in row


def test_gaps_between_systems_have_a_margin(tmp_path):
    save_run(tmp_path, "small", MIXED)
    save_run(tmp_path, "small_examples", RIGHT)
    save_run(tmp_path, "large_examples", RIGHT)
    page, _ = report(tmp_path)
    better = next(line for line in page.splitlines() if line.startswith("| `small_examples` − `small`"))
    same = next(line for line in page.splitlines() if line.startswith("| `large_examples` − `small_examples`"))
    assert "+75.0" in better and "Yes" in better
    assert "+0.0" in same and "No" in same


def test_mistakes_show_the_message_and_both_answers(tmp_path):
    save_run(tmp_path, "small", MIXED)
    _, mistakes = report(tmp_path)
    assert "2 zinger burger" not in mistakes                 # m1 is right
    assert mistakes.count("## ") == 3
    assert "Infinix ki screen toot gayi" in mistakes and '"budget": 5000' in mistakes
    assert '{"status": "not_a_req' in mistakes               # the cut-off reply, as the model wrote it


def test_mistakes_are_grouped_by_message(tmp_path):
    for name in ("small", "small_examples"):
        save_run(tmp_path, name, MIXED)
    _, mistakes = report(tmp_path)
    assert mistakes.count("## ") == 3 and mistakes.count("**`small_examples`:**") == 3


@pytest.mark.parametrize("key, named", [
    ("messages", "small_examples.*messages"), ("instructions", "small_examples.*instructions"),
    ("tool", "small_examples.*tool"), ("cards", "small_examples.*cards"),
])
def test_runs_that_differ_are_not_compared(tmp_path, key, named):
    save_run(tmp_path, "small", MIXED)
    save_run(tmp_path, "small_examples", MIXED, **{key: "different"})
    with pytest.raises(ValueError, match=named):
        report(tmp_path)


def test_systems_with_different_examples_are_not_compared(tmp_path):
    save_run(tmp_path, "small_examples", MIXED)
    save_run(tmp_path, "large_examples", MIXED, prompt="other examples")
    with pytest.raises(ValueError, match="large_examples.*prompt"):
        report(tmp_path)


def test_an_unfinished_run_is_refused(tmp_path):
    save_run(tmp_path, "small", MIXED.splitlines()[0])
    with pytest.raises(ValueError, match="no output for"):
        report(tmp_path)


def test_an_empty_folder_is_explained(tmp_path):
    with pytest.raises(ValueError, match="no runs"):
        report(tmp_path)


def test_a_run_without_a_card_has_no_memory_figure(tmp_path):
    save_run(tmp_path, "small", MIXED, memory_mb=None, cards=[])
    page, _ = report(tmp_path)
    assert "processor" in page and "n/a" in table_row(page, "small")
