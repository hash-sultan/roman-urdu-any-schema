"""The instructions every model gets, and the examples some of them get.

All five systems use the same instructions, so a difference in their scores
can't come from the wording.
"""

import hashlib
import json
from pathlib import Path

from cards import has_real_number
from schema import answer_json_schema, find_schema, label_problems

INSTRUCTIONS = """\
You fill in a form from one customer message. The message is in Roman Urdu mixed with English. \
The form is different every time, so read its fields carefully.

How to fill each field:
- text: copy the shortest part of the message that fully says it. Don't translate it or correct the spelling.
- number: write digits. "dhai sau" is 250 and "15 hazar" is 15000.
- choice: pick the option that fits. Use null if none fits, or if more than one could.
- list: one entry for each thing.
- If the message doesn't give a value, use null. Never guess.
- If the customer changes their mind, use the final version.

Then finish the reply:
- missing: the required fields that are null. Never include optional fields. If the message isn't a \
request, leave missing empty.
- status: "not_a_request" if the message isn't asking for what the form is for, and then every \
field is null. Otherwise "needs_info" if anything is in missing, or "complete" if nothing is.
- question: one short question in Roman Urdu asking for what is missing, or null."""


def load_examples(path: Path, schemas: Path) -> list[dict]:
    """Read the worked examples. Raises ValueError if one breaks our own rules.

    A wrong example would teach every model the same mistake.
    """
    training = {file.stem for file in (Path(schemas) / "train").glob("*.json")}
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").split("\n") if line]
    for row in rows:
        if row["schema"] not in training:
            raise ValueError(f"{path}: {row['id']}: examples must use a training field list")
        if has_real_number(row["message"]):
            raise ValueError(f"{path}: {row['id']}: this looks like a real phone number")
        schema = find_schema(schemas, row["schema"])
        problems = label_problems(schema, row["message"], row["accepted"][0])
        if problems:
            raise ValueError(f"{path}: {row['id']}: {'; '.join(problems)}")
    return rows


def build_messages(schema: dict, message: str, examples: list[dict], schemas: Path) -> list[dict]:
    """The whole conversation we show a model: rules, any examples, then the real message."""
    turns = [{"role": "system", "content": INSTRUCTIONS}]
    for row in examples:
        example_schema = find_schema(schemas, row["schema"])
        answer = row["accepted"][0]
        reply = {part: answer[part] for part in answer_json_schema(example_schema)["properties"]}
        turns.append({"role": "user", "content": _question(example_schema, row["message"])})
        turns.append({"role": "assistant", "content": json.dumps(reply, ensure_ascii=False)})
    turns.append({"role": "user", "content": _question(schema, message)})
    return turns


def _question(schema: dict, message: str) -> str:
    return f"Form:\n{json.dumps(schema, ensure_ascii=False)}\n\nMessage:\n{message}"


def prompt_id(examples: list[dict], schemas: Path) -> str:
    """A short code that changes if anything in the prompt changes."""
    sample = {"any": {"type": "text", "required": True}}
    prompt = [build_messages(sample, "any", examples, schemas), list(answer_json_schema(sample)["properties"])]
    return hashlib.sha256(json.dumps(prompt).encode()).hexdigest()[:12]
