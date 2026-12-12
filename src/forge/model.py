"""Canonical model: a small, IDMP-shaped view of a medicinal product.

Both sources (EMA and openFDA) are mapped into these classes, so every later
step (RDF graph, SPARQL, dashboard) only has to understand one shape.
"""

from typing import Literal

from pydantic import BaseModel, Field

Region = Literal["EU", "US"]
Role = Literal["active", "salt", "partner", "unverified"]
MatchMethod = Literal["registry", "fuzzy", "none"]


class Provenance(BaseModel):
    """Where a record came from: needed to trace every fact back to a raw file."""

    source: str
    file: str
    snapshot: str
    record_id: str


class Strength(BaseModel):
    """Amount of substance, e.g. 5 mg per 1 tablet (ISO 11240 units)."""

    value: float
    unit: str
    per: str
    raw: str


class Ingredient(BaseModel):
    """One active ingredient as written in the source, plus what it was matched to."""

    name: str
    substance: str | None
    role: Role
    unii: str | None
    match_method: MatchMethod
    strength: Strength | None = None


class MedicinalProduct(BaseModel):
    """An authorised product (ISO 11615 level) with its ingredients."""

    product_id: str
    region: Region
    name: str
    holder: str | None
    status: str | None
    dose_form: str | None
    dose_form_raw: str | None
    route: str | None
    ingredients: list[Ingredient] = Field(min_length=1)
    provenance: Provenance

    @property
    def is_combination(self) -> bool:
        return len(self.ingredients) > 1


class QuarantineRecord(BaseModel):
    """A record that was not turned into a product, with the reason why."""

    region: Region
    record_id: str
    kind: Literal["out_of_scope", "invalid"]
    reason: str
    provenance: Provenance
