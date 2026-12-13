from collections import Counter
from pathlib import Path

import pytest
from rdflib import Graph

from forge.graph import build_graph, pharmaceutical_product_iri
from forge.html_report import render_html
from forge.model import Ingredient, MedicinalProduct, Provenance, Strength
from forge.report import (
    QueryResult,
    build_report,
    load_queries,
    readiness,
    run_query,
    write_csv,
)

INDEX = {
    "APIXABAN": "3Z9Y7UWC1J",
    "ELIQUIS": "3Z9Y7UWC1J",
    "SITAGLIPTIN": "QFP0P1DV7Z",
    "SITAGLIPTIN PHOSPHATE": "TS63EW8X6F",
    "METFORMIN HYDROCHLORIDE": "786Z46389E",
}
LABELS = {"3Z9Y7UWC1J": "Apixaban", "QFP0P1DV7Z": "Sitagliptin"}
SUBSTANCES = ["apixaban", "sitagliptin"]
QUERIES = {q.name: q for q in load_queries()}


def ing(name: str, role: str, unii: str | None, mg: float | None) -> Ingredient:
    strength = Strength(value=mg, unit="mg", per="1", raw=f"{mg} mg/1") if mg else None
    return Ingredient.model_validate(
        {
            "name": name,
            "substance": next(
                (s for s in SUBSTANCES if s.upper() in name.upper()), None
            ),
            "role": role,
            "unii": unii,
            "match_method": "registry" if unii else "none",
            "strength": strength,
        }
    )


def product(
    pid: str, name: str, holder: str, form: str | None, ings: list[Ingredient]
) -> MedicinalProduct:
    region, record = pid.split(":", 1)
    return MedicinalProduct.model_validate(
        {
            "product_id": pid,
            "region": region,
            "name": name,
            "holder": holder,
            "status": "x",
            "dose_form": form,
            "dose_form_raw": None,
            "route": None,
            "ingredients": ings,
            "provenance": Provenance(
                source="t", file="f", snapshot="s", record_id=record
            ),
        }
    )


FCT = "Film-coated tablet"
PRODUCTS = [
    # two US brands of the same pharmaceutical product
    product(
        "US:1", "ELIQUIS", "BMS", FCT, [ing("APIXABAN", "active", "3Z9Y7UWC1J", 5)]
    ),
    product(
        "US:2",
        "APIXABAN",
        "Generic Co",
        FCT,
        [ing("APIXABAN", "active", "3Z9Y7UWC1J", 5)],
    ),
    # a salt inside a combination product
    product(
        "US:3",
        "JANUMET",
        "MSD",
        FCT,
        [
            ing("SITAGLIPTIN PHOSPHATE", "salt", "TS63EW8X6F", 50),
            ing("METFORMIN HYDROCHLORIDE", "partner", "786Z46389E", 500),
        ],
    ),
    # EU rows: no dose form or strength, one ingredient without a UNII
    product(
        "EU:EMEA/H/C/002148",
        "Eliquis",
        "BMS EEIG",
        None,
        [ing("apixaban", "active", "3Z9Y7UWC1J", None)],
    ),
    product(
        "EU:EMEA/H/C/005741",
        "Sitagliptin SUN",
        "Sun",
        None,
        [ing("sitagliptin hydrochloride monohydrate", "unverified", None, None)],
    ),
]


@pytest.fixture(scope="module")
def graph() -> Graph:
    return build_graph(PRODUCTS, INDEX, SUBSTANCES, LABELS)


def rows(graph: Graph, name: str) -> list[dict[str, object]]:
    return run_query(graph, QUERIES[name]).rows


def test_every_query_has_a_question_and_runs(graph: Graph) -> None:
    assert len(QUERIES) == 8
    for q in QUERIES.values():
        assert q.question, f"{q.name} has no '# Question:' line"
        run_query(graph, q)


def test_substance_labels_use_display_name_not_brand(graph: Graph) -> None:
    names = {r["substance"] for r in rows(graph, "01_products_by_substance")}
    assert names == {"Apixaban", "Sitagliptin"}  # not ELIQUIS


def test_products_by_substance_counts_salts_under_parent(graph: Graph) -> None:
    got = {
        (r["substance"], r["region"]): r["products"]
        for r in rows(graph, "01_products_by_substance")
    }
    assert got == {
        ("Apixaban", "EU"): 1,
        ("Apixaban", "US"): 2,
        ("Sitagliptin", "US"): 1,
    }


def test_overlap_leaves_out_single_region_substances(graph: Graph) -> None:
    # sitagliptin is only on the US side of the test data
    names = {r["substance"] for r in rows(graph, "02_eu_us_overlap")}
    assert names == {"Apixaban"}


def test_combination_gets_a_pharmaceutical_product_in_any_order() -> None:
    janumet = PRODUCTS[2]
    flipped = janumet.model_copy(
        update={"product_id": "US:4", "ingredients": janumet.ingredients[::-1]}
    )
    php = pharmaceutical_product_iri(janumet)
    assert php is not None and php == pharmaceutical_product_iri(flipped)
    assert str(php).endswith(
        "metformin-hydrochloride-500mg-per-1-sitagliptin-50mg-per-1-film-coated-tablet"
    )


def test_combination_needs_a_partner() -> None:
    two_actives = product(
        "US:9",
        "NOT A COMBO",
        "X",
        FCT,
        [
            ing("APIXABAN", "active", "3Z9Y7UWC1J", 5),
            ing("SITAGLIPTIN", "active", "QFP0P1DV7Z", 50),
        ],
    )
    g = build_graph([two_actives, PRODUCTS[2]], INDEX, SUBSTANCES, LABELS)
    names = [
        r["product_name"] for r in run_query(g, QUERIES["08_combination_products"]).rows
    ]
    assert names == ["JANUMET"]


def test_eu_us_overlap(graph: Graph) -> None:
    apixaban = next(
        r for r in rows(graph, "02_eu_us_overlap") if r["substance"] == "Apixaban"
    )
    assert (apixaban["eu_products"], apixaban["us_products"], apixaban["holders"]) == (
        1,
        2,
        3,
    )


def test_shared_pharmaceutical_product(graph: Graph) -> None:
    [row] = rows(graph, "03_shared_pharmaceutical_products")
    assert row["pharmaceutical_product"] == "apixaban-5mg-per-1-film-coated-tablet"
    assert (row["products"], row["holders"]) == (2, 2)


def test_salt_forms(graph: Graph) -> None:
    [row] = rows(graph, "04_salt_forms")
    assert (row["parent_substance"], row["unii"], row["products"]) == (
        "Sitagliptin",
        "TS63EW8X6F",
        1,
    )


def test_unverified_ingredients(graph: Graph) -> None:
    [row] = rows(graph, "05_unverified_ingredients")
    assert (row["region"], row["record"]) == ("EU", "EMEA/H/C/005741")


def test_pms_readiness(graph: Graph) -> None:
    ready = readiness(rows(graph, "06_pms_readiness"))
    assert ready["EU"]["with_dose_form"] == 0.0
    assert ready["EU"]["with_verified_substance"] == 50.0
    assert ready["US"]["with_strength"] == 100.0
    assert ready["US"]["with_pharmaceutical_product"] == 100.0


def test_top_holders_and_combinations(graph: Graph) -> None:
    holders = {r["holder"]: r["substances"] for r in rows(graph, "07_top_holders")}
    assert holders["MSD"] == "Sitagliptin"
    assert holders["Sun"] == "(not linked)"
    [combo] = rows(graph, "08_combination_products")
    assert combo["ingredient_count"] == 2
    assert "(partner)" in str(combo["ingredients"])


def test_report_and_csv(graph: Graph, tmp_path: Path) -> None:
    results = {name: run_query(graph, q) for name, q in QUERIES.items()}
    report = build_report(graph, list(QUERIES.values()), results, [], True, Counter())

    assert report["graph"]["medicinal_products"] == 5
    assert report["risks"][0]["severity"] == "high"
    assert any("no UNII" in r["finding"] for r in report["risks"])

    write_csv(tmp_path / "x.csv", QueryResult(columns=["a"], rows=[]))
    assert (tmp_path / "x.csv").read_text(encoding="utf-8").strip() == "a"


def test_html_report_is_self_contained_and_escaped(graph: Graph) -> None:
    results = {name: run_query(graph, q) for name, q in QUERIES.items()}
    report = build_report(graph, list(QUERIES.values()), results, [], True, Counter())
    report["risks"].append(
        {
            "severity": "high",
            "region": "EU",
            "finding": "<script>x</script>",
            "evidence": "",
        }
    )

    page = render_html(report, results)

    assert page.startswith("<!DOCTYPE html>")
    assert "EMA PMS readiness" in page and "Sitagliptin SUN" in page
    assert "<script>" not in page and "&lt;script&gt;" in page
