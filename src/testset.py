"""Turns label files into the locked test sets.

    python src/testset.py check       look for mistakes in the packs so far
    python src/testset.py dev         write only the development set
    python src/testset.py agreement   compare the two labellers, once
    python src/testset.py build       write the test sets
    python src/testset.py lock        build them and save their fingerprints
"""

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from cards import ROOT, Card, has_real_number, load_cards
from schema import clean_text, find_schema, label_problems
from score import score_margin, score_message

OUTPUTS = {"dev": "dev.jsonl", "a": "test_a.jsonl", "b": "test_b.jsonl", "c": "test_c.jsonl"}
FINAL_TESTS = ("a", "b", "c")
MAX_PACKS_PER_WRITER = 3
MIN_WRITERS = 5
MIN_SECOND_LABELS = 50


# ---------- Reading one label file ----------

def complete_answer(schema: dict, data: dict, is_request: bool) -> dict:
    """Add the parts that follow from the fields: status, missing and question."""
    if not is_request:
        return {"status": "not_a_request", "data": data, "missing": [], "question": None}
    missing = [name for name, field in schema.items() if field["required"] and data[name] is None]
    return {
        "status": "needs_info" if missing else "complete",
        "data": data,
        "missing": missing,
        # A simple stand-in. The wording of the question is never scored.
        "question": f"Yeh bhi bata dein: {', '.join(missing)}?" if missing else None,
    }


def read_labels(
    path: Path, cards: list[Card], schemas: Path, labeller: str = "first"
) -> list[dict]:
    """Read one finished pack as test rows. Raises ValueError if anything is wrong."""
    try:
        file = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: this file is damaged. Download it again") from error
    if not isinstance(file.get("messages"), list):
        raise ValueError(f"{path}: not a finished pack. Use the file from 'Download finished pack'")
    if not re.fullmatch(r"w[1-9]\d*", str(file.get("writer"))):
        raise ValueError(f"{path}: the writer must be a code such as w3, never a name")
    if file.get("labeller") != labeller:
        raise ValueError(f"{path}: this is the {file.get('labeller')} labeller's file")
    expected = [card for card in cards if card.pack == file.get("pack")]
    if not expected:
        raise ValueError(f"{path}: there is no pack {file.get('pack')}")
    name = _file_name(file["pack"], labeller)
    if path.name != name:
        raise ValueError(f"{path}: this file holds pack {file['pack']}, so its name must be {name}")

    messages = {message["id"]: message for message in file["messages"]}
    if list(messages) != [card.id for card in expected]:
        wrong = {card.id for card in expected} ^ set(messages)
        raise ValueError(f"{path}: these messages are missing or don't belong: {sorted(wrong)}")

    rows = []
    for card in expected:
        schema = find_schema(schemas, card.schema)
        message = messages[card.id]["message"]
        accepted = [
            complete_answer(schema, answer["data"], answer["is_request"])
            for answer in messages[card.id]["answers"]
        ]
        problems = [problem for answer in accepted
                    for problem in label_problems(schema, message, answer)]
        if not accepted:
            problems.append("there is no answer")
        if not message.strip():
            problems.append("the message is empty")
        if has_real_number(message):
            problems.append("this looks like a real phone number or ID number")
        if problems:
            raise ValueError(f"{path}: {card.id}: {'; '.join(problems)}")
        rows.append({
            "id": card.id, "schema": card.schema, "kind": card.kind, "writer": file["writer"],
            "message": message, "accepted": accepted,
        })
    _refuse_repeats(rows)
    return rows


def _file_name(pack: int, labeller: str) -> str:
    return f"pack-{pack:02}{'-second' if labeller == 'second' else ''}.json"


def label_files(folder: Path, cards: list[Card], labeller: str = "first") -> dict[int, Path]:
    """Find the label file of each finished pack.

    A browser names a second download "pack-07 (1).json". Ignoring that file
    could mean using the old labels after a correction, so we stop instead.
    """
    files = {_file_name(pack, labeller): pack for pack in sorted({card.pack for card in cards})}
    found = {path.name: path for path in folder.glob("*.json")}
    for name in sorted(found):
        if name not in files:
            raise ValueError(f"{found[name]}: unexpected file. Keep only the newest file for each "
                             f"pack, with a name like {_file_name(7, labeller)}")
    return {pack: found[name] for name, pack in files.items() if name in found}


def _refuse_repeats(rows: list[dict]) -> None:
    """The same request twice would count twice. Two people may both say 'salam'."""
    seen: dict[str, str] = {}
    for row in rows:
        if all(answer["status"] == "not_a_request" for answer in row["accepted"]):
            continue
        text = clean_text(row["message"])
        if text in seen:
            raise ValueError(f"{row['id']} is the same message as {seen[text]}")
        seen[text] = row["id"]


# ---------- Comparing the two labellers ----------

def agreement(first: list[dict], second: list[dict], schemas: Path) -> dict:
    """How often both people gave the same whole answer.

    We mark the second person's answers against the first person's with our own
    scorer, as if the second person were a model.
    """
    first_by_id = {row["id"]: row for row in first}
    differ = []
    for row in second:
        other = first_by_id.get(row["id"])
        if other is None or clean_text(other["message"]) != clean_text(row["message"]):
            raise ValueError(f"{row['id']}: the two labellers have different messages")
        schema = find_schema(schemas, row["schema"])
        if not any(score_message(schema, other["accepted"], json.dumps(answer)).exact
                   for answer in row["accepted"]):
            differ.append(row["id"])
    count = len(second) - len(differ)
    return {
        "count": count,
        "total": len(second),
        "rate": count / len(second),
        "margin": score_margin(count, len(second)),
        "differ": differ,
    }


# ---------- Building and locking ----------

def build(root: Path) -> dict[str, int]:
    """Write the test sets. Returns how many messages each one has."""
    _refuse_if_locked(root)
    return _write_sets(root, OUTPUTS)


def build_dev(root: Path) -> int:
    """Write only the development set. Returns how many messages it has.

    It isn't locked, so a wrong label can still be corrected later.
    """
    return _write_sets(root, ["dev"])["dev"]


def _write_sets(root: Path, names: Iterable[str]) -> dict[str, int]:
    """Check every pack these sets need, then write the sets."""
    cards = load_cards(root / "data" / "cards.csv")
    set_of = {card.id: card.set for card in cards}
    files = label_files(root / "data" / "labels", cards)
    rows: list[dict] = []
    packs_by_writer: Counter[str] = Counter()
    for pack in sorted({card.pack for card in cards if card.set in names}):
        if pack not in files:
            if all(card.set == "a" for card in cards if card.pack == pack):
                continue  # if we run short of writers, Test A is the one that shrinks
            raise ValueError(f"pack {pack} isn't labelled yet: {_file_name(pack, 'first')} is missing")
        pack_rows = read_labels(files[pack], cards, root / "schemas")
        packs_by_writer[pack_rows[0]["writer"]] += 1
        rows += pack_rows

    _refuse_repeats(rows)
    for writer, count in packs_by_writer.items():
        if count > MAX_PACKS_PER_WRITER:
            raise ValueError(f"{writer} wrote {count} packs. The limit is {MAX_PACKS_PER_WRITER}")

    counts = {}
    for name in names:
        chosen = [row for row in rows if set_of[row["id"]] == name]
        text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in chosen)
        (root / "data" / OUTPUTS[name]).write_text(text, encoding="utf-8", newline="\n")
        counts[name] = len(chosen)
    return counts


def lock(root: Path) -> None:
    """Build the test sets and save a fingerprint of everything that defines them."""
    _refuse_if_locked(root)
    if not (root / "results" / "agreement.json").exists():
        raise ValueError("measure agreement first. It can't be measured fairly after corrections")
    build(root)
    files = [root / "data" / OUTPUTS[name] for name in FINAL_TESTS]
    rows = [json.loads(line) for file in files
            for line in file.read_text(encoding="utf-8").split("\n") if line]
    writers = {row["writer"] for row in rows}
    if len(writers) < MIN_WRITERS:
        raise ValueError(f"only {len(writers)} people wrote the final tests. We need at least five")

    names = {row["schema"] for row in rows}
    files += [path for path in (root / "schemas").rglob("*.json") if path.stem in names]
    fingerprints = {path.relative_to(root).as_posix(): _fingerprint(path) for path in sorted(files)}
    _fingerprint_file(root).write_text(
        json.dumps(fingerprints, indent=2) + "\n", encoding="utf-8", newline="\n")


def changed_files(root: Path) -> list[str]:
    """Locked files that are no longer exactly what they were."""
    saved = json.loads(_fingerprint_file(root).read_text(encoding="utf-8"))
    return [name for name, fingerprint in saved.items()
            if not (root / name).exists() or _fingerprint(root / name) != fingerprint]


def _fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fingerprint_file(root: Path) -> Path:
    return root / "data" / "fingerprints.json"


def _refuse_if_locked(root: Path) -> None:
    if _fingerprint_file(root).exists():
        raise ValueError("the test sets are already locked. README.md says how to fix a wrong label")


# ---------- Commands ----------

def _check() -> None:
    cards = load_cards(ROOT / "data" / "cards.csv")
    files = label_files(ROOT / "data" / "labels", cards)
    if not files:
        raise ValueError(f"there are no label files in {ROOT / 'data' / 'labels'}")
    for pack, path in files.items():
        rows = read_labels(path, cards, ROOT / "schemas")
        print(f"Pack {pack}: {len(rows)} messages are fine")


def _agreement() -> None:
    saved = ROOT / "results" / "agreement.json"
    if saved.exists():
        raise ValueError(f"agreement is already saved in {saved}. It must be measured before "
                         "you correct any labels, so it can't be measured again")
    cards = load_cards(ROOT / "data" / "cards.csv")
    first_files = label_files(ROOT / "data" / "labels", cards)
    first, second = [], []
    for pack, path in label_files(ROOT / "data" / "second_labels", cards, "second").items():
        if pack not in first_files:
            raise ValueError(f"the first labeller hasn't finished pack {pack}")
        second += read_labels(path, cards, ROOT / "schemas", labeller="second")
        first += read_labels(first_files[pack], cards, ROOT / "schemas")
    if len(second) < MIN_SECOND_LABELS:
        raise ValueError(f"the second person has labelled {len(second)} messages. "
                         f"We need at least {MIN_SECOND_LABELS}")
    result = agreement(first, second, ROOT / "schemas")
    saved.parent.mkdir(exist_ok=True)
    saved.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    low, high = result["margin"]
    print(f"Agreed on {result['count']}/{result['total']} whole answers "
          f"({result['rate']:.1%}, 95% margin {low:.1%} to {high:.1%})")
    if result["differ"]:
        print("Discuss these together:", ", ".join(result["differ"]))


def _build() -> None:
    for name, count in build(ROOT).items():
        print(f"{OUTPUTS[name]}: {count} messages")


def _dev() -> None:
    print(f"{OUTPUTS['dev']}: {build_dev(ROOT)} messages")


def _lock() -> None:
    lock(ROOT)
    print("Locked. Put the files on GitHub now, before any training. README.md has the commands.")


def main(argv: list[str] | None = None) -> None:
    commands = {"check": _check, "dev": _dev, "agreement": _agreement, "build": _build, "lock": _lock}
    parser = argparse.ArgumentParser(description="Check, compare, build and lock the test sets.")
    parser.add_argument("command", choices=commands)
    args = parser.parse_args(argv)
    try:
        commands[args.command]()
    except (ValueError, OSError) as error:
        sys.exit(f"Stopped. {error}")


if __name__ == "__main__":
    main()
