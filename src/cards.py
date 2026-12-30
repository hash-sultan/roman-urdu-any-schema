"""The situation cards we give to the people who write test messages.

    python src/cards.py

writes one text file per pack, ready to send on WhatsApp. A card describes a
situation in English. It never suggests wording, so the Roman Urdu is the
writer's own.
"""

import csv
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from schema import business_of

ROOT = Path(__file__).parent.parent
SETS = ("dev", "a", "b", "c")
KINDS = ("complete", "missing_details", "unrelated", "changed_mind", "typos")
CARDS_PER_PACK = 20

# How a writer sees each business. The field list's name stays hidden.
BUSINESSES = {
    "clinic": "a clinic",
    "clothing": "an online clothing shop",
    "courier": "a courier service",
    "food_order": "a restaurant",
    "grocery": "a grocery shop",
    "home_services": "a home repair service",
    "ledger": "the app where you keep your shop's accounts",
    "repair": "a phone and appliance repair shop",
    "salon": "a salon",
    "tailoring": "a tailor",
}

# Phone and ID numbers. The labelling page uses this same pattern, so it's
# written in a way that Python and JavaScript both read the same.
_GAP = r"[\s./()-]*"
LONG_NUMBER = "|".join([
    # A Pakistani number: 0321 4567890, (0321) 4567890, +92 321 4567890, 042 35761234
    rf"(?<![0-9])(?:(?:\+|00)?92{_GAP}0?|0){_GAP}[1-9](?:{_GAP}[0-9]){{8,9}}",
    # Any other country: +44 7911 123456
    rf"\+[0-9](?:{_GAP}[0-9]){{8,13}}",
    # Any other long number, such as an ID card: 35202-1234567-1
    r"[0-9](?:-?[0-9]){9,}",
])

@dataclass
class Card:
    id: str         # such as b-012
    set: str        # which test set the message will go in
    pack: int       # which pack it is sent in
    schema: str     # which field list we label it with
    kind: str       # what the card is meant to test
    situation: str  # the only part the writer sees


def has_real_number(message: str) -> bool:
    """Every number on our cards contains 0000. We accept 000, in case of a typo."""
    return any("000" not in re.sub("[^0-9]", "", match.group())
               for match in re.finditer(LONG_NUMBER, message))


def load_cards(path: Path) -> list[Card]:
    """Read the cards. Raises ValueError if anything is wrong with them."""
    with Path(path).open(newline="", encoding="utf-8") as file:
        cards = [Card(**{**row, "pack": int(row["pack"])}) for row in csv.DictReader(file)]

    seen = set()
    for card in cards:
        if card.id in seen:
            raise ValueError(f"{path}: {card.id} appears twice")
        seen.add(card.id)
        if card.set not in SETS or card.kind not in KINDS or not card.situation.strip():
            raise ValueError(f"{path}: {card.id} has a wrong set or kind, or no situation")
    for pack, count in Counter(card.pack for card in cards).items():
        if count != CARDS_PER_PACK:
            raise ValueError(f"{path}: pack {pack} has {count} cards, not {CARDS_PER_PACK}")
    return cards


def pack_text(cards: list[Card], pack: int) -> str:
    """What we send a writer. It shows only the situations."""
    chosen = [card for card in cards if card.pack == pack]
    numbered = [
        f"{number}. To {BUSINESSES[business_of(card.schema)]}: {card.situation}"
        for number, card in enumerate(chosen, start=1)
    ]
    return "\n\n".join([
        f"Pack {pack}",
        "Write the message you'd send for each one, in your normal Roman Urdu. "
        "Start each message with its number and a full stop, like this: 1. your message",
        *numbered,
    ]) + "\n"


def main() -> None:
    cards = load_cards(ROOT / "data" / "cards.csv")
    folder = ROOT / "packs"
    folder.mkdir(exist_ok=True)
    for pack in sorted({card.pack for card in cards}):
        (folder / f"pack-{pack:02}.txt").write_text(pack_text(cards, pack), encoding="utf-8")
    print(f"Wrote {len(cards)} cards to {folder}")


if __name__ == "__main__":
    main()
