from cards import load_cards
from helpers import ROOT
from label_page import build_page

CARDS = load_cards(ROOT / "data" / "cards.csv")


def test_the_page_is_up_to_date():
    assert (ROOT / "label.html").read_text(encoding="utf-8") == build_page(CARDS, ROOT / "schemas")


def test_the_page_works_offline_and_hides_the_card():
    page = build_page(CARDS, ROOT / "schemas")
    assert "http://" not in page and "https://" not in page
    assert not any(card.situation in page for card in CARDS)
    assert "missing_details" not in page and "changed_mind" not in page
