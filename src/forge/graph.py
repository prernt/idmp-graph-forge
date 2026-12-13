"""Build an RDF knowledge graph aligned with the IDMP Ontology (IDMP-O).

Classes come from IDMP-O (Pistoia Alliance). Where IDMP-O's own properties are
more detailed than this small project needs, a tiny project vocabulary (FORGE)
is used instead, and each one is documented in docs/graph-model.md.
"""

import re
from pathlib import Path

from rdflib import RDF, RDFS, XSD, Graph, Literal, Namespace, URIRef

from forge.harmonise import SubstanceIndex
from forge.model import Ingredient, MedicinalProduct

MPRD = Namespace(
    "https://spec.pistoiaalliance.org/idmp/ontology/ISO/ISO11615-MedicinalProducts/"
)
SUB = Namespace(
    "https://spec.pistoiaalliance.org/idmp/ontology/ISO/ISO11238-Substances/"
)
FORGE = Namespace("https://github.com/prernt/idmp-graph-forge/vocab#")
ID = Namespace("https://github.com/prernt/idmp-graph-forge/id/")


def slug(text: str) -> str:
    """Stable, URL-safe piece of an IRI: 'EMEA/H/C/002148' -> 'EMEA-H-C-002148'."""
    return re.sub(r"[^A-Za-z0-9.]+", "-", text).strip("-")


def product_iri(p: MedicinalProduct) -> URIRef:
    return ID[f"product/{p.region}/{slug(p.product_id.split(':', 1)[1])}"]


def substance_iri(unii: str) -> URIRef:
    return ID[f"substance/{unii}"]


def pharmaceutical_product_iri(p: MedicinalProduct) -> URIRef | None:
    """Same substances + strengths + dose form -> same IRI, whatever the brand or region.

    A combination gets one part per ingredient, sorted, so the order on the label
    doesn't matter: 'metformin...-500mg-per-1-sitagliptin-50mg-per-1-film-coated-tablet'.
    Returns None when the dose form, a strength or a substance is unknown.
    """
    if p.dose_form is None:
        return None
    parts = []
    for ing in p.ingredients:
        name = ing.substance or (ing.name if ing.unii else None)
        if name is None or ing.strength is None:
            return None
        s = ing.strength
        parts.append(f"{name}-{s.value:g}{s.unit}-per-{s.per}")
    key = "-".join(sorted(parts)) + f"-{p.dose_form}"
    return ID[f"pharmaceutical-product/{slug(key).lower()}"]


def add_ingredient(g: Graph, product: URIRef, n: int, ing: Ingredient) -> None:
    node = URIRef(f"{product}/ingredient/{n}")
    g.add((product, FORGE.hasIngredient, node))
    g.add((node, RDF.type, SUB.ActiveIngredientRole))
    g.add((node, RDFS.label, Literal(ing.name)))
    g.add((node, FORGE.role, Literal(ing.role)))
    g.add((node, FORGE.matchMethod, Literal(ing.match_method)))
    if ing.unii:
        g.add((node, FORGE.substance, substance_iri(ing.unii)))
    if ing.strength:
        st = URIRef(f"{node}/strength")
        g.add((node, MPRD.hasStrength, st))
        g.add((st, RDF.type, MPRD.Strength))
        g.add((st, FORGE.value, Literal(str(ing.strength.value), datatype=XSD.decimal)))
        g.add((st, FORGE.unit, Literal(ing.strength.unit)))
        g.add((st, FORGE.per, Literal(ing.strength.per)))
        g.add((st, RDFS.label, Literal(ing.strength.raw)))


def add_substances(
    g: Graph,
    index: SubstanceIndex,
    substances: list[str],
    labels: dict[str, str] | None = None,
) -> None:
    """One node per UNII. A salt points to its parent (base) substance.

    The label is the registry's display name when known. Without it, the shortest
    name is used, which can be a brand (ELIQUIS) rather than the substance.
    """
    labels = labels or {}
    names_by_unii: dict[str, list[str]] = {}
    for name, unii in index.items():
        names_by_unii.setdefault(unii, []).append(name)
    base = {s: index[s.upper()] for s in substances if s.upper() in index}

    for unii, names in names_by_unii.items():
        node = substance_iri(unii)
        g.add((node, RDF.type, SUB.Substance))
        g.add((node, FORGE.unii, Literal(unii)))
        g.add((node, RDFS.label, Literal(labels.get(unii) or min(names, key=len))))
        for name in names:
            g.add((node, FORGE.synonym, Literal(name)))
        for substance, base_unii in base.items():
            if unii != base_unii and any(substance.upper() in n for n in names):
                g.add((node, SUB.hasParentSubstance, substance_iri(base_unii)))


def build_graph(
    products: list[MedicinalProduct],
    index: SubstanceIndex,
    substances: list[str],
    labels: dict[str, str] | None = None,
) -> Graph:
    g = Graph()
    for prefix, ns in [("mprd", MPRD), ("sub", SUB), ("forge", FORGE), ("id", ID)]:
        g.bind(prefix, ns)

    add_substances(g, index, substances, labels)
    for p in products:
        node = product_iri(p)
        g.add((node, RDF.type, MPRD.MedicinalProduct))
        g.add((node, RDFS.label, Literal(p.name)))
        g.add((node, FORGE.region, Literal(p.region)))
        g.add((node, FORGE.sourceFile, Literal(p.provenance.file)))
        g.add((node, FORGE.sourceRecord, Literal(p.provenance.record_id)))
        g.add((node, FORGE.snapshot, Literal(p.provenance.snapshot)))
        if p.status:
            g.add((node, FORGE.status, Literal(p.status)))
        if p.dose_form:
            g.add((node, FORGE.doseForm, Literal(p.dose_form)))
        if p.route:
            g.add((node, FORGE.route, Literal(p.route)))
        if p.holder:
            holder = ID[f"organisation/{slug(p.holder).lower()}"]
            g.add((node, FORGE.holder, holder))
            g.add((holder, RDF.type, MPRD.MarketingAuthorizationHolder))
            g.add((holder, RDFS.label, Literal(p.holder)))
        for n, ing in enumerate(p.ingredients, start=1):
            add_ingredient(g, node, n, ing)
        php = pharmaceutical_product_iri(p)
        if php is not None:
            g.add((node, FORGE.hasPharmaceuticalProduct, php))
            g.add((php, RDF.type, MPRD.PharmaceuticalProduct))
    return g


def load_shapes() -> Graph:
    return Graph().parse(Path(__file__).parent / "shapes" / "shapes.ttl")
