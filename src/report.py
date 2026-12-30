"""Puts the systems side by side, and lists every mistake to read.

    python src/report.py results/stage3 --gold data/dev.jsonl

Every score comes from score.py. This program only arranges them on a page.
"""

import argparse
import json
import sys
from pathlib import Path

from cards import ROOT
from predict import SYSTEMS, messages_id
from score import MessageScore, difference_margin, read_rows, score_files, score_margin, show, summarise

COLUMNS = {
    "field_accuracy": "Fields right",
    "invented": "Invented values",
    "missing_caught": "Missing fields caught",
    "missing_flagged_wrongly": "Missing fields flagged wrongly",
    "valid": "Readable replies",
}
GAPS = [("small_examples", "small"), ("large_examples", "small_examples")]


def write_report(folder: Path, gold: Path, schemas: Path) -> None:
    """Write README.md and mistakes.md in the folder. Raises ValueError if runs can't be compared."""
    names = [name for name in SYSTEMS if (folder / f"{name}.run.json").exists()]
    if not names:
        raise ValueError(f"{folder}: there are no runs here yet")
    notes = {name: json.loads((folder / f"{name}.run.json").read_text(encoding="utf-8")) for name in names}
    _refuse_different_runs(folder, notes)
    if notes[names[0]]["messages"] != messages_id(gold, schemas):
        raise ValueError(f"{names[0]}: the messages or field lists in {gold} have changed since "
                         "this run, so the saved replies don't answer them. Run the models again")
    scores = {name: score_files(gold, folder / f"{name}.jsonl", schemas) for name in names}
    replies = {name: read_rows(folder / f"{name}.jsonl", needs={"output": str}) for name in names}

    page = _page(notes, scores, replies)
    (folder / "README.md").write_text(page, encoding="utf-8", newline="\n")
    mistakes = _mistakes(gold, scores, replies)
    (folder / "mistakes.md").write_text(mistakes, encoding="utf-8", newline="\n")


def _refuse_different_runs(folder: Path, notes: dict[str, dict]) -> None:
    """A gap means nothing if the systems also had different prompts or computers."""
    first = next(iter(notes))
    with_examples = [name for name in notes if SYSTEMS[name].examples]
    checks = [(key, first, list(notes)) for key in ("messages", "instructions", "limits", "tool", "cards")]
    if with_examples:
        checks.append(("prompt", with_examples[0], with_examples))
    for key, reference, names in checks:
        for name in names:
            if notes[name][key] != notes[reference][key]:
                raise ValueError(f"{folder}: {name} and {reference} used different {key}. "
                                 "Run them again the same way")


def _page(
    notes: dict[str, dict], scores: dict[str, dict[str, MessageScore]], replies: dict[str, dict]
) -> str:
    first = next(iter(notes.values()))
    count = len(next(iter(scores.values())))
    lines = [
        "# Results", "",
        f"{count} messages. Run on: {', '.join(first['cards']) or 'the processor, without a graphics card'}. "
        f"Prompt instructions: `{first['instructions']}`.", "",
        f"| System | Exact match | 95% margin | {' | '.join(COLUMNS.values())} | Seconds per message | Memory |",
        "|---" * (5 + len(COLUMNS)) + "|",
    ]
    for name, marks in scores.items():
        summary = summarise(list(marks.values()))
        exact = summary["exact_match"]
        low, high = score_margin(exact["count"], exact["total"])
        seconds = sum(row["seconds"] for row in replies[name].values()) / count
        memory = notes[name]["memory_mb"]
        cells = [
            f"`{name}`", show(exact), f"{low:.0%} to {high:.0%}",
            *(show(summary[key]) for key in COLUMNS), f"{seconds:.1f}",
            "n/a" if memory is None else f"{memory * 1024 * 1024 / 1e9:.1f} GB",
        ]
        lines.append(f"| {' | '.join(cells)} |")

    gaps = [(ours, other) for ours, other in GAPS if ours in scores and other in scores]
    if gaps:
        lines += ["", "## Gaps in exact match", "",
                  "| Compared | Points | 95% margin | Can we claim a difference? |", "|---|---|---|---|"]
    for ours, other in gaps:
        a, b = ([mark.exact for mark in scores[name].values()] for name in (ours, other))
        low, high = difference_margin(a, b)
        clear = "No, the margin includes zero" if low <= 0 <= high else "Yes"
        lines.append(f"| `{ours}` vs `{other}` | {(sum(a) - sum(b)) / count * 100:+.1f} | "
                     f"{low * 100:+.1f} to {high * 100:+.1f} | {clear} |")

    lines += ["", "## Models", ""]
    lines += [f"- `{name}`: `{note['file']}` from `{note['repo']}`, revision `{note['revision']}`, "
              f"run with {note['tool']}, code version `{', '.join(note['commits'])}`" for name, note in notes.items()]
    return "\n".join(lines) + "\n"


def _mistakes(gold: Path, scores: dict[str, dict[str, MessageScore]], replies: dict[str, dict]) -> str:
    lines = ["# Mistakes", "",
             "Read each one and decide: wrong label, unclear rule, or model error."]
    for id, row in read_rows(gold, needs={"message": str, "accepted": list}).items():
        wrong = [name for name in scores if not scores[name][id].exact]
        if not wrong:
            continue
        lines += ["", f"## {id} ({row['schema']})", "", *(f"> {line}" for line in row["message"].split("\n")), ""]
        lines += [_answer("Right answer", json.dumps(_essentials(answer), ensure_ascii=False))
                  for answer in row["accepted"]]
        lines += [_answer(f"`{name}`", replies[name][id]["output"]) for name in wrong]
    return "\n".join(lines) + "\n"


def _essentials(answer: dict) -> dict:
    """The parts we mark, in the order models write them."""
    return {part: answer[part] for part in ("data", "missing", "status")}


def _answer(who: str, text: str) -> str:
    return f"**{who}:**\n\n```json\n{text}\n```\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Compare the systems in one results folder.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--gold", type=Path, required=True, help="correct answers (.jsonl)")
    parser.add_argument("--schemas", type=Path, default=ROOT / "schemas", help="folder of field lists")
    args = parser.parse_args(argv)
    try:
        write_report(args.folder, args.gold, args.schemas)
    except (ValueError, OSError) as error:
        sys.exit(f"Stopped. {error}")
    print((args.folder / "README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
