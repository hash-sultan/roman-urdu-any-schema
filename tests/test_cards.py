import csv
import re
from collections import Counter

import pytest

from cards import has_real_number, load_cards, pack_text
from helpers import ROOT

CARDS = load_cards(ROOT / "data" / "cards.csv")


def test_card_counts_match_the_plan():
    kinds = Counter((card.set, card.kind) for card in CARDS)
    assert kinds == {
        ("dev", "complete"): 38, ("dev", "missing_details"): 16, ("dev", "unrelated"): 6,
        ("b", "complete"): 96, ("b", "missing_details"): 36, ("b", "unrelated"): 18,
        ("a", "complete"): 66, ("a", "missing_details"): 24, ("a", "unrelated"): 10,
        ("c", "changed_mind"): 13, ("c", "missing_details"): 13, ("c", "typos"): 12,
        ("c", "unrelated"): 12,
    }


def test_field_lists_are_shared_out_as_planned():
    def per_list(set_name):
        return Counter(card.schema for card in CARDS if card.set == set_name)

    assert per_list("dev") == {"home_services_1": 30, "home_services_2": 30}
    assert per_list("b") == {
        "clinic_1": 25, "clinic_2": 25, "courier_1": 25,
        "courier_2": 25, "salon_1": 25, "salon_2": 25,
    }
    assert sorted(per_list("a").values()) == [16, 16, 17, 17, 17, 17]
    training = {path.stem for path in (ROOT / "schemas" / "train").glob("*.json")}
    assert set(per_list("a")) <= training
    assert sum(card.set == "c" and card.schema in training for card in CARDS) == 25


def test_sets_go_in_the_planned_packs():
    assert {card.pack for card in CARDS if card.set == "dev"} == {1, 2, 3}
    assert {card.pack for card in CARDS if card.set in "bc"} == set(range(4, 14))
    assert {card.pack for card in CARDS if card.set == "a"} == set(range(14, 19))


def test_every_phone_number_on_a_card_is_invented():
    for card in CARDS:
        for number in re.findall(r"\d[\d -]{8,}\d", card.situation):
            assert "0000" in number, card.id


def test_no_situation_is_used_twice():
    assert len({card.situation for card in CARDS}) == 360


def test_a_pack_hides_what_we_are_testing():
    text = pack_text(CARDS, 4)
    assert "20. " in text and "21. " not in text
    assert not any(word in text for word in ("missing_details", "clinic_1", "b-0"))


def test_a_pack_says_who_each_message_is_for():
    first = next(card for card in CARDS if card.pack == 4)
    assert first.schema == "courier_1"
    assert "1. To a courier service: " + first.situation in pack_text(CARDS, 4)


def test_every_business_can_be_named_in_a_pack():
    for pack in range(1, 19):
        assert pack_text(CARDS, pack).count(". To ") >= 20


def test_the_saved_packs_are_up_to_date():
    for pack in range(1, 19):
        saved = (ROOT / "packs" / f"pack-{pack:02}.txt").read_text(encoding="utf-8")
        assert saved == pack_text(CARDS, pack)


GOOD = [
    {"id": f"a-{n:03}", "set": "a", "pack": "1", "schema": "repair_1",
     "kind": "complete", "situation": f"Situation {n}"}
    for n in range(1, 21)
]


def save(tmp_path, rows):
    path = tmp_path / "cards.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=GOOD[0])
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_good_cards_load(tmp_path):
    cards = load_cards(save(tmp_path, GOOD))
    assert len(cards) == 20 and cards[0].pack == 1


@pytest.mark.parametrize("rows, named", [
    (GOOD[:19], "pack 1"),                                   # not 20 cards
    (GOOD[:19] + [GOOD[0]], "a-001"),                        # same ID twice
    (GOOD[:19] + [{**GOOD[19], "set": "x"}], "a-020"),
    (GOOD[:19] + [{**GOOD[19], "kind": "funny"}], "a-020"),
    (GOOD[:19] + [{**GOOD[19], "situation": " "}], "a-020"),
])
def test_bad_cards_are_refused(tmp_path, rows, named):
    with pytest.raises(ValueError, match=named):
        load_cards(save(tmp_path, rows))


def test_no_card_has_a_number_that_looks_real():
    assert not [card.id for card in load_cards(ROOT / "data" / "cards.csv") if has_real_number(card.situation)]
