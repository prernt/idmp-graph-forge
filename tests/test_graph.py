from rdflib import RDF, Graph

from forge.graph import (
    MPRD,
    SUB,
    build_graph,
    load_shapes,
    pharmaceutical_product_iri,
    product_iri,
)
from forge.model import Ingredient, MedicinalProduct, Provenance, Strength
from forge.validate import check

INDEX = {
    "APIXABAN": "3Z9Y7UWC1J",
    "SITAGLIPTIN": "QFP0P1DV7Z",
    "SITAGLIPTIN PHOSPHATE": "TS63EW8X6F",
}
SUBSTANCES = ["apixaban", "sitagliptin"]


def product(
    region: str, record_id: str, name: str, dose_form: str | None
) -> MedicinalProduct:
    strength = (
        Strength(value=5.0, unit="mg", per="1", raw="5 mg/1") if dose_form else None
    )
    return MedicinalProduct(
        product_id=f"{region}:{record_id}",
        region="US" if region == "US" else "EU",
        name=name,
        holder="E.R. Squibb",
        status="NDA",
        dose_form=dose_form,
        dose_form_raw=None,
        route="ORAL",
        ingredients=[
            Ingredient(
                name="APIXABAN",
                substance="apixaban",
                role="active",
                unii="3Z9Y7UWC1J",
                match_method="registry",
                strength=strength,
            )
        ],
        provenance=Provenance(
            source="test", file="f.json", snapshot="s", record_id=record_id
        ),
    )


def test_iris_are_stable_and_readable() -> None:
    p = product("EU", "EMEA/H/C/002148", "Eliquis", None)
    assert str(product_iri(p)).endswith("/id/product/EU/EMEA-H-C-002148")
    assert product_iri(p) == product_iri(p.model_copy())


def test_same_substance_strength_form_share_a_pharmaceutical_product() -> None:
    a = product("US", "0003-0894", "ELIQUIS", "Film-coated tablet")
    b = product("US", "60505-4706", "APIXABAN", "Film-coated tablet")
    assert pharmaceutical_product_iri(a) == pharmaceutical_product_iri(b)
    assert pharmaceutical_product_iri(product("EU", "X", "Eliquis", None)) is None


def test_graph_types_and_salt_parent() -> None:
    g = build_graph(
        [product("US", "0003-0894", "ELIQUIS", "Film-coated tablet")], INDEX, SUBSTANCES
    )

    assert len(list(g.subjects(RDF.type, MPRD.MedicinalProduct))) == 1
    assert len(list(g.subjects(RDF.type, MPRD.PharmaceuticalProduct))) == 1
    assert len(list(g.subjects(RDF.type, SUB.Substance))) == 3
    parents = list(g.subject_objects(SUB.hasParentSubstance))
    assert [(str(s).split("/")[-1], str(o).split("/")[-1]) for s, o in parents] == [
        ("TS63EW8X6F", "QFP0P1DV7Z")
    ]


def test_shacl_eu_gap_is_a_warning_not_a_violation() -> None:
    g = build_graph(
        [product("EU", "EMEA/H/C/002148", "Eliquis", None)], INDEX, SUBSTANCES
    )
    conforms, _, counts = check(g, load_shapes())

    assert conforms
    assert (
        counts[("Warning", "dose form missing (EU: to be extracted from the SmPC)")]
        == 1
    )
    assert (
        counts[("Warning", "strength missing (EU: to be extracted from the SmPC)")] == 1
    )


def test_shacl_catches_a_broken_product() -> None:
    g = build_graph(
        [product("US", "0003-0894", "ELIQUIS", "Film-coated tablet")], INDEX, SUBSTANCES
    )
    broken = Graph()
    for t in g:
        if t[1] != MPRD.hasStrength and "label" not in str(t[1]):
            broken.add(t)
    conforms, _, counts = check(broken, load_shapes())

    assert not conforms
    assert counts[("Violation", "product must have exactly one name")] == 1
