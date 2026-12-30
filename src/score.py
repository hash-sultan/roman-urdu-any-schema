"""Marks model answers against the correct answers."""

from collections import Counter

from schema import clean_text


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
