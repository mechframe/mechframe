"""The nutrients a panel may hold, in the US label's order, and how each is
rounded for visitors (`dev plans/contracts/nutrition-facts.md` §2).

**Where the numbers come from,** read on 2026-12-29:
- the rounding of calories, fats, cholesterol, sodium, carbohydrates and
  protein: 21 CFR 101.9(c)(1) to (c)(7);
- the vitamins' and minerals' increments: the table of recommended increments
  in the FDA's guidance on the Nutrition and Supplement Facts labels (Questions
  and Answers Related to the Compliance Date, Added Sugars, and Declaration of
  Quantitative Amounts of Vitamins and Minerals);
- the Daily Values, for adults and children of 4 and over: 21 CFR
  101.9(c)(8)(iv) and (c)(9);
- the % Daily Value's own steps: 101.9(d)(7)(ii), a whole percent, and for a
  vitamin or mineral (c)(8)(iii), by 2 up to 10 %, by 5 up to 50 %, else by 10.

**Omega-3** isn't on that list, and the rules let nothing outside it into the
label itself, so its `section` is `below`: a page draws it under the label.

**The % Daily Value is worked out from the rounded amount,** which the rules
allow, so a panel's percent says nothing its amount doesn't. Where the amount
is only words ("less than 1 g") it's from the amount entered, rounded.

A half goes up, as the rules' own examples do, and the sums are in decimals:
0.1 + 0.2 is 0.3 here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

Section = Literal["main", "vitamins", "below"]
D = Decimal


@dataclass(frozen=True)
class Rounded:
    """An amount as the label says it: a number, or the words for one too small to say."""

    amount: Decimal | None
    #: "less than 1", when `amount` is None.
    words: str = ""


Rule = Callable[[Decimal], Rounded]


def nearest(value: Decimal, step: Decimal) -> Decimal:
    """`value` to the nearest `step`, a half going up."""
    return (value / step).quantize(D(1), rounding=ROUND_HALF_UP) * step


def _to(step: str) -> Rule:
    by = D(step)
    return lambda value: Rounded(nearest(value, by))


def _calories(value: Decimal) -> Rounded:
    """(c)(1): under 5 is 0; by 5 up to 50, by 10 above."""
    if value < 5:
        return Rounded(D(0))
    return Rounded(nearest(value, D(5) if value <= 50 else D(10)))


def _fat(value: Decimal) -> Rounded:
    """(c)(2): under half a gram is 0; by half a gram under 5 g, by 1 g from there."""
    if value < D("0.5"):
        return Rounded(D(0))
    return Rounded(nearest(value, D("0.5") if value < 5 else D(1)))


def _cholesterol(value: Decimal) -> Rounded:
    """(c)(3): under 2 mg is 0, from there to 5 "less than 5", then by 5."""
    if value < 2:
        return Rounded(D(0))
    if value < 5:
        return Rounded(None, "less than 5")
    return Rounded(nearest(value, D(5)))


def _sodium(value: Decimal) -> Rounded:
    """(c)(4): under 5 mg is 0; by 5 up to 140, by 10 above."""
    if value < 5:
        return Rounded(D(0))
    return Rounded(nearest(value, D(5) if value <= 140 else D(10)))


def _gram(value: Decimal) -> Rounded:
    """(c)(6) and (c)(7): under half a gram is 0, under a gram "less than 1", then by 1."""
    if value < D("0.5"):
        return Rounded(D(0))
    if value < 1:
        return Rounded(None, "less than 1")
    return Rounded(nearest(value, D(1)))


@dataclass(frozen=True)
class Nutrient:
    """One row a panel may have."""

    #: What a panel keeps it by, and the API's name for it.
    key: str
    name: str
    #: What its amount is typed in, in full: "mcg RAE". Calories have none.
    unit: str
    rule: Rule
    #: The adult Daily Value, in `unit`; None for a row with no percent.
    daily: Decimal | None = None
    section: Section = "main"
    #: How far its row is set in: 1 under Total Fat, 2 under Total Sugars.
    level: int = 0
    #: The nutrient it's a part of, which it can't be more than.
    within: str | None = None
    #: One of the 15 the US label always has: the editor shows these open.
    usual: bool = False
    #: The unit as the label prints it, when that's shorter.
    printed: str | None = None

    @property
    def print_unit(self) -> str:
        return self.unit if self.printed is None else self.printed


def _vitamin(
    key: str,
    name: str,
    unit: str,
    step: str,
    daily: str,
    *,
    usual: bool = False,
    printed: str | None = None,
) -> Nutrient:
    return Nutrient(key, name, unit, _to(step), D(daily), "vitamins", usual=usual, printed=printed)


#: Every nutrient, in the label's order.
NUTRIENTS: tuple[Nutrient, ...] = (
    Nutrient("calories", "Calories", "", _calories, usual=True),
    Nutrient("total_fat", "Total Fat", "g", _fat, D(78), usual=True),
    Nutrient(
        "saturated_fat", "Saturated Fat", "g", _fat, D(20), level=1, within="total_fat", usual=True
    ),
    Nutrient("trans_fat", "Trans Fat", "g", _fat, level=1, within="total_fat", usual=True),
    Nutrient("polyunsaturated_fat", "Polyunsaturated Fat", "g", _fat, level=1, within="total_fat"),
    Nutrient("monounsaturated_fat", "Monounsaturated Fat", "g", _fat, level=1, within="total_fat"),
    Nutrient("cholesterol", "Cholesterol", "mg", _cholesterol, D(300), usual=True),
    Nutrient("sodium", "Sodium", "mg", _sodium, D(2300), usual=True),
    Nutrient("total_carbohydrate", "Total Carbohydrate", "g", _gram, D(275), usual=True),
    Nutrient(
        "dietary_fiber",
        "Dietary Fiber",
        "g",
        _gram,
        D(28),
        level=1,
        within="total_carbohydrate",
        usual=True,
    ),
    Nutrient("soluble_fiber", "Soluble Fiber", "g", _gram, level=2, within="dietary_fiber"),
    Nutrient("insoluble_fiber", "Insoluble Fiber", "g", _gram, level=2, within="dietary_fiber"),
    Nutrient(
        "total_sugars",
        "Total Sugars",
        "g",
        _gram,
        level=1,
        within="total_carbohydrate",
        usual=True,
    ),
    Nutrient(
        "added_sugars",
        "Added Sugars",
        "g",
        _gram,
        D(50),
        level=2,
        within="total_sugars",
        usual=True,
    ),
    Nutrient("sugar_alcohol", "Sugar Alcohol", "g", _gram, level=1, within="total_carbohydrate"),
    # No percent: the rules ask for protein's only beside a claim about it.
    Nutrient("protein", "Protein", "g", _gram, usual=True),
    _vitamin("vitamin_d", "Vitamin D", "mcg", "0.1", "20", usual=True),
    _vitamin("calcium", "Calcium", "mg", "10", "1300", usual=True),
    _vitamin("iron", "Iron", "mg", "0.1", "18", usual=True),
    _vitamin("potassium", "Potassium", "mg", "10", "4700", usual=True),
    _vitamin("vitamin_a", "Vitamin A", "mcg RAE", "10", "900", printed="mcg"),
    _vitamin("vitamin_c", "Vitamin C", "mg", "1", "90"),
    _vitamin("vitamin_e", "Vitamin E", "mg", "0.1", "15"),
    _vitamin("vitamin_k", "Vitamin K", "mcg", "1", "120"),
    _vitamin("thiamin", "Thiamin", "mg", "0.01", "1.2"),
    _vitamin("riboflavin", "Riboflavin", "mg", "0.01", "1.3"),
    _vitamin("niacin", "Niacin", "mg NE", "0.1", "16", printed="mg"),
    _vitamin("vitamin_b6", "Vitamin B6", "mg", "0.01", "1.7"),
    _vitamin("folate", "Folate", "mcg DFE", "5", "400"),
    _vitamin("vitamin_b12", "Vitamin B12", "mcg", "0.01", "2.4"),
    _vitamin("biotin", "Biotin", "mcg", "0.1", "30"),
    _vitamin("pantothenic_acid", "Pantothenic Acid", "mg", "0.1", "5"),
    _vitamin("phosphorus", "Phosphorus", "mg", "10", "1250"),
    _vitamin("iodine", "Iodine", "mcg", "1", "150"),
    _vitamin("magnesium", "Magnesium", "mg", "5", "420"),
    _vitamin("zinc", "Zinc", "mg", "0.1", "11"),
    _vitamin("selenium", "Selenium", "mcg", "1", "55"),
    _vitamin("copper", "Copper", "mg", "0.01", "0.9"),
    _vitamin("manganese", "Manganese", "mg", "0.01", "2.3"),
    _vitamin("chromium", "Chromium", "mcg", "0.1", "35"),
    _vitamin("molybdenum", "Molybdenum", "mcg", "0.1", "45"),
    _vitamin("chloride", "Chloride", "mg", "10", "2300"),
    _vitamin("choline", "Choline", "mg", "10", "550"),
    # Fatty acids with no Daily Value and no rounding rule of their own: by 10 mg, as choline.
    Nutrient("omega_3", "Omega-3", "mg", _to("10"), section="below"),
)
BY_KEY = {each.key: each for each in NUTRIENTS}


def percent(nutrient: Nutrient, value: Decimal, rounded: Rounded) -> int | None:
    """The % Daily Value, or None for a nutrient with none."""
    if nutrient.daily is None:
        return None
    amount = value if rounded.amount is None else rounded.amount
    found = amount * 100 / nutrient.daily
    if nutrient.section != "vitamins":
        return int(nearest(found, D(1)))
    step = D(2) if found <= 10 else D(5) if found <= 50 else D(10)
    return int(nearest(found, step))


def printed(nutrient: Nutrient, rounded: Rounded) -> str:
    """The amount as a page prints it: "12 g", "less than 1 g", "1,300 mg", and Calories "230"."""
    said = rounded.words if rounded.amount is None else f"{rounded.amount.normalize():,f}"
    return f"{said} {nutrient.print_unit}".rstrip()
