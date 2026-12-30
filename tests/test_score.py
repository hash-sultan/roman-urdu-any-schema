import pytest

from helpers import FOOD
from score import same_value

TEXT, NUMBER = {"type": "text"}, {"type": "number"}
CHOICE, ITEMS = FOOD["payment"], FOOD["items"]
BURGERS, PEPSI = {"item": "zinger burger", "quantity": 2}, {"item": "pepsi", "quantity": 1}


@pytest.mark.parametrize("field, expected, actual, right", [
    (TEXT, "Gulshan Block 5", "gulshan  block 5.", True),
    (TEXT, "Gulshan Block 5", "Gulshan", False),
    (TEXT, "kal", "tomorrow", False),                        # translated
    (TEXT, "0300 0000000", "300 0000000", False),            # lost a digit
    (NUMBER, 250, 250.0, True),
    (NUMBER, 250, 2500, False),
    (NUMBER, 0, None, False),                                # zero is a real value
    (CHOICE, "cash", "cash", True),
    (CHOICE, "cash", "card", False),
    (ITEMS, [BURGERS, PEPSI], [PEPSI, BURGERS], True),
    (ITEMS, [BURGERS], [{"item": "Zinger  Burger", "quantity": 2.0}], True),
    (ITEMS, [BURGERS, PEPSI], [BURGERS], False),
    (ITEMS, [BURGERS], [BURGERS, BURGERS], False),
    (ITEMS, [BURGERS], [{"item": "zinger burger", "quantity": 3}], False),
    (TEXT, None, None, True),
    (TEXT, None, "", True),
    (ITEMS, None, [], True),
    (TEXT, None, "null", False),                             # the word, not an empty value
])
def test_same_value(field, expected, actual, right):
    assert same_value(field, expected, actual) is right
