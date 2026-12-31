"""The rules for field lists and answers.

A field list ("schema") says what a business needs to know:

    {"phone": {"type": "text", "required": true}, ...}

An answer is what a model, or a person labelling a message, gives back:

    {"status": ..., "data": {...}, "missing": [...], "question": ...}
"""

import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

FIELD_TYPES = ("text", "number", "choice", "list")
STATUSES = ("complete", "needs_info", "not_a_request")
QUESTION_LETTERS = 150  # the longest question a reply may ask


def load_schema(path: Path) -> dict:
    """Read a field list from a file. Raises ValueError if it is badly written."""
    try:
        schema = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: not valid JSON: {error}") from error
    if not isinstance(schema, dict) or not schema:
        raise ValueError(f"{path}: a field list needs at least one field")
    for name, field in schema.items():
        _check_field(f"{path}: {name}", field, inside_list=False)
        if not isinstance(field.get("required"), bool):
            raise ValueError(f"{path}: {name}: 'required' must be true or false")
    return schema


def find_schema(folder: Path, name: str) -> dict:
    """Load a field list by name, wherever it is inside the folder."""
    matches = sorted(Path(folder).rglob(f"{name}.json"))
    if len(matches) != 1:
        raise ValueError(f"{folder}: found {len(matches)} field lists called {name}, need 1")
    return load_schema(matches[0])


def business_of(schema_name: str) -> str:
    """clinic_1 and clinic_2 are two field lists for the same business: clinic."""
    return re.sub(r"_\d+$", "", schema_name)


def _check_field(where: str, field: object, inside_list: bool) -> None:
    if not isinstance(field, dict) or field.get("type") not in FIELD_TYPES:
        raise ValueError(f"{where}: 'type' must be one of {', '.join(FIELD_TYPES)}")

    if field["type"] == "choice":
        options = field.get("options")
        if (
            not isinstance(options, list)
            or not options
            or not all(isinstance(option, str) for option in options)
        ):
            raise ValueError(f"{where}: a choice needs a list of text 'options'")

    if field["type"] == "list":
        if inside_list:
            raise ValueError(f"{where}: a list can't contain another list")
        items = field.get("items")
        if not isinstance(items, dict) or not items:
            raise ValueError(f"{where}: a list needs 'items' describing each item")
        for name, item_field in items.items():
            _check_field(f"{where}: {name}", item_field, inside_list=True)


def answer_json_schema(schema: dict) -> dict:
    """Describe the shape of a whole answer in the standard JSON Schema format.

    'missing' allows any field name, not only required ones. That way a model
    that wrongly asks for an optional field gets marked for it, instead of
    having its whole answer rejected as unreadable.

    Models write the parts in this order. The form comes first, so a model has
    filled it in before it says whether anything is missing.

    The question has a length limit, because a small model can get stuck on one
    word and lose its whole reply. We don't mark the question's wording.
    """
    return _object({
        "data": _object({name: _value(field) for name, field in schema.items()}),
        "missing": {"type": "array", "items": {"enum": list(schema)}},
        "status": {"enum": list(STATUSES)},
        "question": {"anyOf": [{"type": "string", "maxLength": QUESTION_LETTERS}, {"type": "null"}]},
    })


def _object(properties: dict) -> dict:
    """An object where every part must be present and nothing extra is allowed."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _value(field: dict) -> dict:
    """One field's value. Every value may be null, meaning 'not mentioned'."""
    if field["type"] == "text":
        return {"type": ["string", "null"]}
    if field["type"] == "number":
        return {"type": ["number", "null"]}
    if field["type"] == "choice":
        return {"enum": [*field["options"], None]}
    items = {name: _value(item_field) for name, item_field in field["items"].items()}
    return {"type": ["array", "null"], "items": _object(items)}


def shape_problems(schema: dict, answer: object) -> list[str]:
    """What is wrong with an answer's shape. An empty list means nothing is."""
    validator = Draft202012Validator(answer_json_schema(schema))
    return [f"{error.json_path}: {error.message}" for error in validator.iter_errors(answer)]


def label_problems(schema: dict, message: str, answer: dict) -> list[str]:
    """What is wrong with a correct answer that we wrote ourselves.

    This is stricter than shape_problems. A model's wrong content is what we
    measure, but a mistake in our own label would make every score wrong.
    """
    problems = shape_problems(schema, answer)
    if problems:
        return problems

    data = answer["data"]
    for name, field in schema.items():
        if data[name] == []:
            problems.append(f"{name}: use null, not an empty list")
        if field["type"] == "list" and any(
            all(part is None for part in item.values()) for item in data[name] or []
        ):
            problems.append(f"{name}: an item needs at least one value")
        for text in _copied_texts(field, data[name]):
            if not _is_copied(text, message):
                problems.append(f"{name}: {text!r} is not copied from the message")

    if answer["status"] == "not_a_request":
        if any(value is not None for value in data.values()):
            problems.append("not_a_request must have every field null")
        if answer["missing"]:
            problems.append("not_a_request must have nothing in 'missing'")
    else:
        empty = [name for name, field in schema.items()
                 if field["required"] and data[name] is None]
        if sorted(answer["missing"]) != sorted(empty):
            problems.append(f"'missing' should be {empty}")
        if (answer["status"] == "needs_info") != bool(empty):
            problems.append("status must be needs_info exactly when a required field is empty")

    has_question = bool(answer["question"] and answer["question"].strip())
    if has_question != (answer["status"] == "needs_info"):
        problems.append("there must be a question exactly when status is needs_info")
    return problems


def _copied_texts(field: dict, value: object) -> list[str]:
    """Every text value in a field that should have been copied from the message."""
    if value is None:
        return []
    if field["type"] == "text":
        return [value]
    if field["type"] == "list":
        return [
            text
            for item in value
            for name, item_field in field["items"].items()
            for text in _copied_texts(item_field, item[name])
        ]
    return []


def _is_copied(text: str, message: str) -> bool:
    """Is this text in the message, without cutting a word or number short?

    "0300 000000" is inside "0300 0000000", but it has lost a digit.
    """
    cleaned = clean_text(text)
    if not cleaned:
        return False
    before, after = _same_kind(cleaned[0]), _same_kind(cleaned[-1])
    pattern = f"(?<!{before}){re.escape(cleaned)}(?!{after})"
    return re.search(pattern, clean_text(message)) is not None


def _same_kind(character: str) -> str:
    """A pattern for the characters that would continue the same word or number."""
    if character.isdigit():
        return r"\d"
    if character.isalpha():
        return r"[^\W\d_]"  # any letter
    return r"(?!)"  # matches nothing: punctuation can sit next to anything


def clean_text(text: str) -> str:
    """Ignore capitals, extra spaces, and punctuation at the ends. Nothing else."""
    return " ".join(text.split()).casefold().strip(" .,!?;:'\"()")
