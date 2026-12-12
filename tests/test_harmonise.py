import json
from pathlib import Path

import pandas as pd
import pytest

from forge.harmonise import (
    ema_to_products,
    fda_to_products,
    load_substance_index,
    match_ingredient,
    parse_strength,
)

SUBSTANCES = ["apixaban", "sitagliptin"]
INDEX = {
    "APIXABAN": "3Z9Y7UWC1J",
    "SITAGLIPTIN": "QFP0P1DV7Z",
    "SITAGLIPTIN PHOSPHATE": "TS63EW8X6F",
    "METFORMIN HYDROCHLORIDE": "786Z46389E",
}


@pytest.mark.parametrize(
    ("raw", "value", "unit", "per"),
    [
        ("5 mg/1", 5.0, "mg", "1"),
        (".5 mg/1", 0.5, "mg", "1"),
        ("25 kg/25kg", 25.0, "kg", "25kg"),
    ],
)
def test_parse_strength(raw: str, value: float, unit: str, per: str) -> None:
    s = parse_strength(raw)
    assert s is not None
    assert (s.value, s.unit, s.per) == (value, unit, per)


def test_parse_strength_unreadable() -> None:
    assert parse_strength("see label") is None
    assert parse_strength(None) is None


def test_match_ingredient_roles() -> None:
    assert match_ingredient("Apixaban", INDEX, SUBSTANCES).role == "active"

    salt = match_ingredient("sitagliptin  phosphate", INDEX, SUBSTANCES)
    assert (salt.role, salt.substance, salt.unii) == (
        "salt",
        "sitagliptin",
        "TS63EW8X6F",
    )

    partner = match_ingredient("METFORMIN HYDROCHLORIDE", INDEX, SUBSTANCES)
    assert (partner.role, partner.substance, partner.unii) == (
        "partner",
        None,
        "786Z46389E",
    )


def test_match_ingredient_unregistered_name_is_unverified() -> None:
    # contains "rivaroxaban" but is not a registered salt: must not be called a salt
    ing = match_ingredient("RIVAROXABAN GRANULE", INDEX, ["rivaroxaban"])
    assert (ing.role, ing.substance, ing.unii) == ("unverified", "rivaroxaban", None)


def test_match_ingredient_fuzzy() -> None:
    typo = match_ingredient("SITAGLIPTIN PHOSPHAT", INDEX, SUBSTANCES)
    assert (typo.unii, typo.match_method) == ("TS63EW8X6F", "fuzzy")


def fda_record(product_type: str, form: str, strength: str) -> dict[str, object]:
    return {
        "product_ndc": "0003-0894",
        "product_type": product_type,
        "brand_name": "ELIQUIS",
        "labeler_name": "E.R. Squibb",
        "marketing_category": "NDA",
        "dosage_form": form,
        "route": ["ORAL"],
        "active_ingredients": [{"name": "APIXABAN", "strength": strength}],
    }


def test_fda_to_products_keeps_and_quarantines() -> None:
    records = [
        fda_record("HUMAN PRESCRIPTION DRUG", "TABLET, FILM COATED", "5 mg/1"),
        fda_record("BULK INGREDIENT", "POWDER", "1 kg/kg"),
        fda_record("HUMAN PRESCRIPTION DRUG", "KIT", "5 mg/1"),
    ]
    products, quarantine = fda_to_products(records, INDEX, SUBSTANCES, "f.json", "snap")

    assert len(products) == 1
    p = products[0]
    assert (p.product_id, p.dose_form, p.route) == (
        "US:0003-0894",
        "Film-coated tablet",
        "ORAL",
    )
    assert p.ingredients[0].unii == "3Z9Y7UWC1J"
    assert [q.reason for q in quarantine] == [
        "product type BULK INGREDIENT",
        "kit (multi-part pack)",
    ]


def test_fda_unmapped_dose_form_is_quarantined() -> None:
    records = [fda_record("HUMAN PRESCRIPTION DRUG", "PATCH", "5 mg/1")]
    products, quarantine = fda_to_products(records, INDEX, SUBSTANCES, "f.json", "snap")

    assert products == []
    assert quarantine[0].reason == "unmapped dose form PATCH"


def test_ema_to_products_splits_combinations_and_filters_status() -> None:
    df = pd.DataFrame(
        {
            "Category": ["Human", "Human", "Veterinary", "Human"],
            "Name of medicine": [
                "Janumet",
                "Old product",
                "Vet product",
                "No substance",
            ],
            "EMA product number": [
                "EMEA/H/C/000861",
                "EMEA/H/C/000001",
                "EMEA/V/C/000002",
                "EMEA/H/C/000003",
            ],
            "Medicine status": ["Authorised", "Withdrawn", "Authorised", "Authorised"],
            "Active substance": [
                "sitagliptin phosphate;metformin hydrochloride",
                "apixaban",
                "apixaban",
                None,
            ],
            "Marketing authorisation developer / applicant / holder": [
                "MSD",
                "X",
                "Y",
                "Z",
            ],
        }
    )
    products, quarantine = ema_to_products(df, INDEX, SUBSTANCES, "m.xlsx", "snap")

    assert len(products) == 1
    janumet = products[0]
    assert janumet.is_combination
    assert [i.role for i in janumet.ingredients] == ["salt", "partner"]
    assert [i.unii for i in janumet.ingredients] == ["TS63EW8X6F", "786Z46389E"]
    assert janumet.dose_form is None
    assert sorted(q.reason for q in quarantine) == [
        "status Withdrawn",
        "veterinary medicine",
    ]


def test_load_substance_index_skips_manifest(tmp_path: Path) -> None:
    folder = tmp_path / "apixaban" / "20261212T000000Z"
    folder.mkdir(parents=True)
    record = {
        "unii": "3Z9Y7UWC1J",
        "names": [{"name": "Apixaban"}, {"name": "BMS-562247"}],
    }
    (folder / "3Z9Y7UWC1J.json").write_text(json.dumps({"results": [record]}))
    (folder / "manifest.json").write_text(json.dumps({"sha256": "abc"}))

    assert load_substance_index(tmp_path) == {
        "APIXABAN": "3Z9Y7UWC1J",
        "BMS-562247": "3Z9Y7UWC1J",
    }
