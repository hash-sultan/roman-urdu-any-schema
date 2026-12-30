"""Marks model answers against the correct answers."""

import json
from collections import Counter
from dataclasses import dataclass

from schema import clean_text, shape_problems


@dataclass
class MessageScore:
    """The marks for one message."""

    valid: bool                   # could we read the output at all?
    exact: bool                   # every field and the status are right
    status_right: bool
    field_right: dict[str, bool]
    is_request: bool              # False for greetings and spam
    should_be_empty: int          # fields the customer never mentioned...
    invented: int                 # ...and how many of those the model filled in
    missing_expected: int         # fields the model should have asked about...
    missing_caught: int           # ...and how many of those it listed
    missing_flagged_wrongly: int  # fields it listed that didn't need asking


def is_empty(value: object) -> bool:
    """True for null, an empty list, or text with nothing in it. Zero is a real value."""
    if isinstance(value, str):
        return not clean_text(value)
    return value is None or value == []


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
        return Counter(
            tuple(_comparable(item_field, item[name])
                  for name, item_field in field["items"].items())
            for item in value
        )
    return value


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
    empty_fields = [name for name in schema if is_empty(expected["data"][name])]
    should_ask = set(expected["missing"])

    if answer is None:
        field_right = dict.fromkeys(schema, False)
        status_right = False
        invented = 0
        asked = set()
    else:
        field_right = {
            name: same_value(field, expected["data"][name], answer["data"][name])
            for name, field in schema.items()
        }
        status_right = answer["status"] == expected["status"]
        invented = sum(not is_empty(answer["data"][name]) for name in empty_fields)
        asked = set(answer["missing"])

    return MessageScore(
        valid=answer is not None,
        exact=status_right and all(field_right.values()),
        status_right=status_right,
        field_right=field_right,
        is_request=expected["status"] != "not_a_request",
        should_be_empty=len(empty_fields),
        invented=invented,
        missing_expected=len(should_ask),
        missing_caught=len(asked & should_ask),
        missing_flagged_wrongly=len(asked - should_ask),
    )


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
