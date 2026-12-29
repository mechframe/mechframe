"""Each rounding rule and Daily Value at the regulation's own edges
(`dev plans/contracts/nutrition-facts.md` §7, 2)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from nutrition_facts.nutrients import BY_KEY, NUTRIENTS, percent, printed


def _row(key: str, amount: str) -> tuple[str, int | None]:
    nutrient, value = BY_KEY[key], Decimal(amount)
    rounded = nutrient.rule(value)
    return printed(nutrient, rounded), percent(nutrient, value, rounded)


@pytest.mark.parametrize(
    ("key", "amount", "said"),
    [
        # Calories: under 5 is 0; by 5 to 50, by 10 above.
        ("calories", "4.9", "0"),
        ("calories", "5", "5"),
        ("calories", "47.4", "45"),
        ("calories", "47.5", "50"),
        ("calories", "50", "50"),
        ("calories", "54.9", "50"),
        ("calories", "55", "60"),
        ("calories", "1234", "1,230"),
        # Fats: under half a gram is 0; by half a gram under 5, by 1 from there.
        ("total_fat", "0.49", "0 g"),
        ("total_fat", "0.5", "0.5 g"),
        ("total_fat", "0.74", "0.5 g"),
        ("total_fat", "0.75", "1 g"),
        ("saturated_fat", "4.74", "4.5 g"),
        ("saturated_fat", "4.75", "5 g"),
        ("trans_fat", "5.4", "5 g"),
        ("polyunsaturated_fat", "5.5", "6 g"),
        ("monounsaturated_fat", "2.3", "2.5 g"),
        # Cholesterol: under 2 mg is 0, then "less than 5", then by 5.
        ("cholesterol", "1.9", "0 mg"),
        ("cholesterol", "2", "less than 5 mg"),
        ("cholesterol", "4.9", "less than 5 mg"),
        ("cholesterol", "5", "5 mg"),
        ("cholesterol", "32.5", "35 mg"),
        # Sodium: under 5 mg is 0; by 5 to 140, by 10 above.
        ("sodium", "4.9", "0 mg"),
        ("sodium", "5", "5 mg"),
        ("sodium", "137.5", "140 mg"),
        ("sodium", "140", "140 mg"),
        ("sodium", "144.9", "140 mg"),
        ("sodium", "145", "150 mg"),
        # Carbohydrates and protein: under half a gram is 0, under a gram says so, then by 1.
        ("total_carbohydrate", "0.49", "0 g"),
        ("dietary_fiber", "0.5", "less than 1 g"),
        ("total_sugars", "0.99", "less than 1 g"),
        ("added_sugars", "1", "1 g"),
        ("sugar_alcohol", "1.5", "2 g"),
        ("soluble_fiber", "1.49", "1 g"),
        ("protein", "0.2", "0 g"),
        # Vitamins and minerals, each to the FDA's increment.
        ("vitamin_d", "2.04", "2 mcg"),
        ("vitamin_d", "2.05", "2.1 mcg"),
        ("calcium", "264.9", "260 mg"),
        ("calcium", "1300", "1,300 mg"),
        ("iron", "0.44", "0.4 mg"),
        ("potassium", "235", "240 mg"),
        ("vitamin_a", "95", "100 mcg"),
        ("thiamin", "0.125", "0.13 mg"),
        ("niacin", "3.16", "3.2 mg"),
        ("folate", "202.5", "205 mcg DFE"),
        ("magnesium", "12.4", "10 mg"),
        ("omega_3", "124", "120 mg"),
    ],
)
def test_an_amount_is_rounded_as_the_label_is(key: str, amount: str, said: str) -> None:
    assert _row(key, amount)[0] == said


@pytest.mark.parametrize(
    ("key", "amount", "said"),
    [
        # Of the rounded amount: 12.4 g is 12 g, 15 % of 78 g and not 16 %.
        ("total_fat", "12.4", 15),
        ("saturated_fat", "20", 100),
        ("cholesterol", "300", 100),
        ("sodium", "2300", 100),
        ("total_carbohydrate", "37", 13),
        ("dietary_fiber", "28", 100),
        ("added_sugars", "10", 20),
        # Too small to say as a number: from the amount entered.
        ("dietary_fiber", "0.7", 3),
        ("cholesterol", "3", 1),
        # Vitamins and minerals: by 2 up to 10 %, by 5 up to 50 %, else by 10.
        ("vitamin_d", "0.1", 0),
        ("vitamin_d", "0.2", 2),
        ("vitamin_d", "2", 10),
        ("vitamin_d", "2.4", 10),
        ("vitamin_d", "2.5", 15),
        ("vitamin_d", "10", 50),
        ("vitamin_d", "10.8", 50),
        ("vitamin_d", "11", 60),
        ("calcium", "260", 20),
        ("iron", "8", 45),
        ("potassium", "240", 6),
        ("vitamin_a", "900", 100),
        # The rows with none.
        ("calories", "200", None),
        ("trans_fat", "1", None),
        ("total_sugars", "12", None),
        ("protein", "5", None),
        ("omega_3", "120", None),
    ],
)
def test_the_daily_value_is_the_fdas(key: str, amount: str, said: int | None) -> None:
    assert _row(key, amount)[1] == said


def test_the_daily_values_are_the_regulations() -> None:
    assert {each.key: str(each.daily) for each in NUTRIENTS if each.daily is not None} == {
        "total_fat": "78",
        "saturated_fat": "20",
        "cholesterol": "300",
        "sodium": "2300",
        "total_carbohydrate": "275",
        "dietary_fiber": "28",
        "added_sugars": "50",
        "vitamin_d": "20",
        "calcium": "1300",
        "iron": "18",
        "potassium": "4700",
        "vitamin_a": "900",
        "vitamin_c": "90",
        "vitamin_e": "15",
        "vitamin_k": "120",
        "thiamin": "1.2",
        "riboflavin": "1.3",
        "niacin": "16",
        "vitamin_b6": "1.7",
        "folate": "400",
        "vitamin_b12": "2.4",
        "biotin": "30",
        "pantothenic_acid": "5",
        "phosphorus": "1250",
        "iodine": "150",
        "magnesium": "420",
        "zinc": "11",
        "selenium": "55",
        "copper": "0.9",
        "manganese": "2.3",
        "chromium": "35",
        "molybdenum": "45",
        "chloride": "2300",
        "choline": "550",
    }


def test_the_list_is_the_labels_fifteen_the_optional_ones_and_omega_3_last() -> None:
    assert [each.name for each in NUTRIENTS if each.usual] == [
        "Calories",
        "Total Fat",
        "Saturated Fat",
        "Trans Fat",
        "Cholesterol",
        "Sodium",
        "Total Carbohydrate",
        "Dietary Fiber",
        "Total Sugars",
        "Added Sugars",
        "Protein",
        "Vitamin D",
        "Calcium",
        "Iron",
        "Potassium",
    ]
    assert NUTRIENTS[-1].name == "Omega-3"
    assert len(BY_KEY) == len(NUTRIENTS)
    for each in NUTRIENTS:
        if each.within is not None:
            assert BY_KEY[each.within].level < each.level
