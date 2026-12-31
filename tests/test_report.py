import json
import shutil

import pytest

from helpers import FIXTURES
from predict import SYSTEMS, messages_id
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
        "tool": "tool 1.0", "instructions": "same", "limits": [4096, 600, 150],
        "messages": messages_id(GOLD, SCHEMAS), "cards": ["Tesla T4"] * 2,
        "prompt": "with examples" if SYSTEMS[name].examples else "same",
        "memory_mb": 2000, "commits": ["abc", "def"], **changes,
    }
    (folder / f"{name}.run.json").write_text(json.dumps(notes))


def report(folder):
    write_report(folder, GOLD, SCHEMAS)
    return tuple((folder / name).read_text(encoding="utf-8") for name in ("README.md", "mistakes.md"))


def cells(page, first_cell):
    """One table row, as {column heading: cell}."""
    table = [[cell.strip() for cell in line.strip("|").split("|")]
             for line in page.splitlines() if line.startswith("|")]
    row = next(row for row in table if row[0] == first_cell)
    heading = [row for row in table if row[0] in ("System", "Compared") and len(row) == len(table[table.index(row)])]
    return dict(zip(next(head for head in heading if len(head) == len(row)), row))


def test_the_report_matches_the_scorer(tmp_path):
    save_run(tmp_path, "small", MIXED)
    page, _ = report(tmp_path)
    assert cells(page, "`small`") == {                       # the same figures as score.py prints
        "System": "`small`", "Exact match": "1/4 (25.0%)", "95% margin": "5% to 70%",
        "Fields right": "10/14 (71.4%)", "Invented values": "1/5 (20.0%)",
        "Missing fields caught": "0/1 (0.0%)", "Missing fields flagged wrongly": "1/1 (100.0%)",
        "Readable replies": "3/4 (75.0%)", "Seconds per message": "2.0", "Memory": "2.1 GB",
    }
    assert "abc, def" in page


def test_gaps_between_systems_have_a_margin(tmp_path):
    save_run(tmp_path, "small", MIXED)
    save_run(tmp_path, "small_examples", RIGHT)
    save_run(tmp_path, "large_examples", RIGHT)
    page, _ = report(tmp_path)
    better = cells(page, "`small_examples` vs `small`")
    same = cells(page, "`large_examples` vs `small_examples`")
    assert (better["Points"], better["95% margin"]) == ("+75.0", "+25.0 to +100.0")
    assert better["Can we claim a difference?"] == "Yes"
    assert (same["Points"], same["95% margin"]) == ("+0.0", "+0.0 to +0.0")
    assert same["Can we claim a difference?"].startswith("No")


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
    ("limits", "small_examples.*limits"), ("instructions", "small_examples.*instructions"),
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
    assert "processor" in page and cells(page, "`small`")["Memory"] == "n/a"


def test_replies_to_an_old_version_of_a_message_are_refused(tmp_path):
    """After correcting a message, the saved replies no longer answer it."""
    save_run(tmp_path, "small", RIGHT)
    changed = tmp_path / "gold.jsonl"
    changed.write_text(GOLD.read_text().replace("2 zinger burger", "3 zinger burger", 1))
    with pytest.raises(ValueError, match="small.*messages"):
        write_report(tmp_path, changed, SCHEMAS)


def test_replies_to_an_old_field_list_are_refused(tmp_path):
    save_run(tmp_path, "small", RIGHT)
    schemas = shutil.copytree(SCHEMAS, tmp_path / "schemas")
    path = schemas / "repair.json"
    path.write_text(path.read_text().replace("false", "true"))
    with pytest.raises(ValueError, match="small.*messages"):
        write_report(tmp_path, GOLD, schemas)


def test_a_corrected_label_can_be_scored_again(tmp_path):
    save_run(tmp_path, "small", RIGHT)
    changed = tmp_path / "gold.jsonl"
    changed.write_text(GOLD.read_text().replace('"payment": "cash"', '"payment": null', 1))
    write_report(tmp_path, changed, SCHEMAS)
    assert "3/4" in (tmp_path / "README.md").read_text(encoding="utf-8")
