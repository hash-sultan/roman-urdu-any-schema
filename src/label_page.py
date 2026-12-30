"""Builds label.html, the page used to label messages.

    python src/label_page.py

The page holds everything it needs, so it works without the internet and the
messages never leave the computer. It doesn't include the situations: we label
what the writer wrote, not what they were asked to write.
"""

import json
from pathlib import Path

from cards import BUSINESSES, LONG_NUMBER, ROOT, Card, load_cards
from schema import business_of, find_schema

TEMPLATE = Path(__file__).with_name("label_page.html")


def build_page(cards: list[Card], schemas: Path) -> str:
    """Put the packs and field lists into the page template."""
    packs: dict[int, list[dict]] = {}
    for card in cards:
        packs.setdefault(card.pack, []).append({
            "id": card.id,
            "schema": card.schema,
            "business": BUSINESSES[business_of(card.schema)],
        })
    names = sorted({card.schema for card in cards})
    data = {
        "packs": packs,
        "schemas": {name: find_schema(schemas, name) for name in names},
        "long_number": LONG_NUMBER,
    }
    # "<" could end the script early, so write it in a form JSON reads the same way.
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/", text)


def main() -> None:
    page = build_page(load_cards(ROOT / "data" / "cards.csv"), ROOT / "schemas")
    (ROOT / "label.html").write_text(page, encoding="utf-8")
    print("Wrote label.html")


if __name__ == "__main__":
    main()
