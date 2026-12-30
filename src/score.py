"""Marks model answers against the correct answers.

    python src/score.py --gold FILE --outputs FILE --schemas DIR

Models are never run here. They save their raw text to a file and this program
marks the file, so a fix to the scoring never means running a model again.
"""

import argparse
import json
import math
import random
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from schema import clean_text, find_schema, label_problems, shape_problems


@dataclass
class MessageScore:
    """The marks for one message."""

    valid: bool                   # could we read the output at all?
    exact: bool                   # every field and the status are right
    status_right: bool
    field_right: dict[str, bool]
    is_request: bool              # False for greetings and spam
    should_be_empty: int          # values the customer never mentioned...
    invented: int                 # ...and how many of those the model filled in
    missing_expected: int         # fields the model should have asked about...
    missing_caught: int           # ...and how many of those it listed
    missing_flagged_wrongly: int  # fields it listed that didn't need asking


def is_empty(value: object) -> bool:
    """True for null, blank text, or a list with nothing in it. Zero is a real value."""
    if isinstance(value, str):
        return not clean_text(value)
    if isinstance(value, list):
        return all(is_empty(part) for item in value for part in item.values())
    return value is None


def same_value(field: dict, expected: object, actual: object) -> bool:
    """Is one field right? The order of items in a list doesn't matter."""
    return _comparable(field, expected) == _comparable(field, actual)


def _comparable(field: dict, value: object) -> object:
    """Remove the differences we forgive, so that == gives the right answer."""
    if is_empty(value):
        return None
    if field["type"] == "text":
        return clean_text(value)
    if field["type"] == "list":
        # Counter ignores order but notices repeats: two burgers are not one.
        return Counter(_comparable_items(field, value))
    return value


def _comparable_items(field: dict, items: list[dict]) -> list[tuple]:
    """Each item as a tuple of its values, leaving out items with nothing in them."""
    return [
        tuple(_comparable(item_field, item[name]) for name, item_field in field["items"].items())
        for item in items
        if not is_empty([item])
    ]


def score_message(schema: dict, accepted: list[dict], output: str) -> MessageScore:
    """Mark one model output against every answer we accept for that message."""
    answer = _read_answer(schema, output)
    # If two answers are fair, use the one the model came closest to.
    # max() keeps the first one when there is a tie.
    return max(
        (_score_against(schema, expected, answer) for expected in accepted),
        key=lambda score: (score.exact, sum(score.field_right.values())),
    )


def _read_answer(schema: dict, output: str) -> dict | None:
    """Turn the model's text into an answer, or None if an app couldn't use it."""
    try:
        answer = json.loads(output)
    except (ValueError, RecursionError):
        return None
    return None if shape_problems(schema, answer) else answer


def _score_against(schema: dict, expected: dict, answer: dict | None) -> MessageScore:
    should_ask = set(expected["missing"])

    should_be_empty = invented = 0
    for name, field in schema.items():
        actual = answer["data"][name] if answer else None
        blanks, filled = _count_invented(field, expected["data"][name], actual)
        should_be_empty += blanks
        invented += filled

    if answer is None:
        field_right = dict.fromkeys(schema, False)
        status_right = False
        asked = set()
    else:
        field_right = {
            name: same_value(field, expected["data"][name], answer["data"][name])
            for name, field in schema.items()
        }
        status_right = answer["status"] == expected["status"]
        asked = set(answer["missing"])

    return MessageScore(
        valid=answer is not None,
        exact=status_right and all(field_right.values()),
        status_right=status_right,
        field_right=field_right,
        is_request=expected["status"] != "not_a_request",
        should_be_empty=should_be_empty,
        invented=invented,
        missing_expected=len(should_ask),
        missing_caught=len(asked & should_ask),
        missing_flagged_wrongly=len(asked - should_ask),
    )


def _count_invented(field: dict, expected: object, actual: object) -> tuple[int, int]:
    """How many values in this field should be empty, and how many the model filled in.

    This looks inside list items too. If the customer says "burger bhej dein"
    and the model answers quantity 1, that quantity is invented.
    """
    if is_empty(expected):
        return 1, int(not is_empty(actual))
    if field["type"] != "list":
        return 0, 0

    wanted = Counter(_comparable_items(field, expected))
    given = Counter(_comparable_items(field, actual or []))
    blanks = sum(item.count(None) for item in wanted.elements())

    # Set aside the items that are exactly right. For each one left, look for
    # an item that agrees on everything the customer did say.
    unmatched = list((given - wanted).elements())
    filled = 0
    for item in (wanted - given).elements():
        for other in unmatched:
            if all(part is None or part == theirs for part, theirs in zip(item, other)):
                unmatched.remove(other)
                filled += item.count(None) - other.count(None)
                break
    return blanks, filled


def summarise(scores: list[MessageScore]) -> dict:
    """Add up the marks. Every rate keeps its count and total beside it."""
    requests = [score for score in scores if score.is_request]
    by_field: dict[str, list[bool]] = {}
    for score in scores:
        for name, right in score.field_right.items():
            by_field.setdefault(name, []).append(right)
    all_fields = [right for marks in by_field.values() for right in marks]
    caught = sum(score.missing_caught for score in scores)
    flagged_wrongly = sum(score.missing_flagged_wrongly for score in scores)

    return {
        "exact_match": _rate(sum(score.exact for score in scores), len(scores)),
        "valid": _rate(sum(score.valid for score in scores), len(scores)),
        "status_accuracy": _rate(sum(score.status_right for score in scores), len(scores)),
        "field_accuracy": _rate(sum(all_fields), len(all_fields)),
        "invented": _invented_rate(scores),
        "invented_requests_only": _invented_rate(requests),
        "missing_caught": _rate(caught, sum(score.missing_expected for score in scores)),
        "missing_flagged_wrongly": _rate(flagged_wrongly, caught + flagged_wrongly),
        "per_field": {name: _rate(sum(marks), len(marks)) for name, marks in by_field.items()},
    }


def _invented_rate(scores: list[MessageScore]) -> dict:
    return _rate(
        sum(score.invented for score in scores),
        sum(score.should_be_empty for score in scores),
    )


def _rate(count: int, total: int) -> dict:
    """With nothing to count, the rate is unknown. It is not 0% or 100%."""
    return {"count": count, "total": total, "rate": count / total if total else None}


def score_margin(right: int, total: int) -> tuple[float, float]:
    """The 95% margin for one score, using the Wilson formula.

    Unlike the simplest textbook formula, it doesn't claim perfect certainty
    when a model gets everything right or everything wrong.
    """
    z = 1.96  # covers the middle 95% of a bell curve
    p = right / total
    shrink = 1 + z**2 / total
    centre = (p + z**2 / (2 * total)) / shrink
    half_width = z * math.sqrt(p * (1 - p) / total + z**2 / (4 * total**2)) / shrink
    return max(0.0, centre - half_width), min(1.0, centre + half_width)


def difference_margin(
    ours: list[bool], other: list[bool], rounds: int = 10_000, seed: int = 0
) -> tuple[float, float]:
    """The 95% margin for (our score - the other score), using a paired bootstrap.

    Both lists must cover the same messages in the same order. We redraw the
    test set at random many times, allowing repeats, and see how much the gap
    between the two systems moves.
    """
    gaps = [int(a) - int(b) for a, b in zip(ours, other, strict=True)]
    rng = random.Random(seed)
    results = sorted(
        sum(rng.choices(gaps, k=len(gaps))) / len(gaps) for _ in range(rounds)
    )
    return results[int(0.025 * rounds)], results[int(0.975 * rounds) - 1]


def score_files(gold: Path, outputs: Path, schemas: Path) -> dict[str, MessageScore]:
    """Mark a file of outputs. Raises ValueError rather than skip any message."""
    gold_rows = _read_rows(gold, needs={"schema": str, "message": str, "accepted": list})
    output_rows = _read_rows(outputs, needs={"output": str})
    if not gold_rows:
        raise ValueError(f"{gold}: there are no messages to score")

    skipped = [id for id in gold_rows if id not in output_rows]
    unknown = [id for id in output_rows if id not in gold_rows]
    if skipped:
        raise ValueError(f"{outputs}: no output for {', '.join(skipped)}")
    if unknown:
        raise ValueError(f"{outputs}: not in the test set: {', '.join(unknown)}")

    field_lists = {
        name: find_schema(schemas, name)
        for name in {row["schema"] for row in gold_rows.values()}
    }
    scores = {}
    for id, row in gold_rows.items():
        schema = field_lists[row["schema"]]
        if not row["accepted"]:
            raise ValueError(f"{gold}: {id} has no correct answer")
        for answer in row["accepted"]:
            problems = label_problems(schema, row["message"], answer)
            if problems:
                raise ValueError(f"{gold}: the correct answer for {id} is wrong: "
                                 + "; ".join(problems))
        scores[id] = score_message(schema, row["accepted"], output_rows[id]["output"])
    return scores


def _read_rows(path: Path, needs: dict[str, type]) -> dict[str, dict]:
    """Read a file with one JSON object per line, keyed by message ID."""
    rows = {}
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").split("\n"), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as error:
            raise ValueError(f"{path}: line {number} is not valid JSON: {error}") from error
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise ValueError(f"{path}: line {number} needs a text 'id'")
        for key, kind in needs.items():
            if not isinstance(row.get(key), kind):
                raise ValueError(f"{path}: {row['id']} needs a {kind.__name__} '{key}'")
        if row["id"] in rows:
            raise ValueError(f"{path}: {row['id']} appears twice")
        rows[row["id"]] = row
    return rows


def build_report(gold: Path, outputs: Path, schemas: Path, compare_to: Path | None) -> dict:
    """Everything we publish about one run."""
    scores = score_files(gold, outputs, schemas)

    by_business: dict[str, list[MessageScore]] = {}
    for id, row in _read_rows(gold, needs={"schema": str}).items():
        by_business.setdefault(business_of(row["schema"]), []).append(scores[id])

    report = {
        "overall": _summary_with_margin(list(scores.values())),
        "by_business": {
            name: _summary_with_margin(group) for name, group in by_business.items()
        },
    }
    if compare_to:
        ours = [score.exact for score in scores.values()]
        other = [score.exact for score in score_files(gold, compare_to, schemas).values()]
        report["difference"] = {
            "compared_to": str(compare_to),
            "exact_match": (sum(ours) - sum(other)) / len(ours),
            "margin": difference_margin(ours, other),
        }
    return report


def business_of(schema_name: str) -> str:
    """clinic_1 and clinic_2 are two field lists for the same business: clinic."""
    return re.sub(r"_\d+$", "", schema_name)


def _summary_with_margin(scores: list[MessageScore]) -> dict:
    summary = summarise(scores)
    exact = summary["exact_match"]
    exact["margin"] = score_margin(exact["count"], exact["total"])
    return summary


LABELS = {
    "exact_match": "Exact match",
    "field_accuracy": "Fields right",
    "status_accuracy": "Status right",
    "invented": "Invented values",
    "invented_requests_only": "Invented values (requests only)",
    "missing_caught": "Missing fields caught",
    "missing_flagged_wrongly": "Missing fields flagged wrongly",
    "valid": "Readable output",
}


def _print_report(report: dict) -> None:
    print("Overall")
    for name, label in LABELS.items():
        print(f"  {label:<32}{_show(report['overall'][name])}")

    print("\nBy business type. Small groups: treat these as hints.")
    for business, summary in report["by_business"].items():
        print(f"  {business:<32}{_show(summary['exact_match'])}")
        for field, rate in summary["per_field"].items():
            print(f"    {field:<30}{_show(rate)}")

    if "difference" in report:
        difference = report["difference"]
        low, high = difference["margin"]
        print(f"\nExact match compared to {difference['compared_to']}")
        print(f"  {difference['exact_match'] * 100:+.1f} points "
              f"(95% margin {low * 100:+.1f} to {high * 100:+.1f})")
        if low <= 0 <= high:
            print("  The margin includes zero. Don't claim a difference.")
        else:
            print("  The margin excludes zero.")


def _show(rate: dict) -> str:
    if rate["rate"] is None:
        return "n/a"
    text = f"{rate['count']}/{rate['total']} ({rate['rate']:.1%})"
    if "margin" in rate:
        low, high = rate["margin"]
        text += f", 95% margin {low:.1%} to {high:.1%}"
    return text


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Mark model outputs against correct answers.")
    parser.add_argument("--gold", type=Path, required=True, help="correct answers (.jsonl)")
    parser.add_argument("--outputs", type=Path, required=True, help="model outputs (.jsonl)")
    parser.add_argument("--schemas", type=Path, required=True, help="folder of field lists")
    parser.add_argument("--compare-to", type=Path, help="another system's outputs (.jsonl)")
    parser.add_argument("--save", type=Path, help="also save the report as JSON")
    args = parser.parse_args(argv)

    try:
        report = build_report(args.gold, args.outputs, args.schemas, args.compare_to)
    except (ValueError, OSError) as error:
        sys.exit(f"Scoring stopped. {error}")

    _print_report(report)
    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
