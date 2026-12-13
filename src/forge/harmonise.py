"""Turn raw EMA and openFDA records into canonical products, or quarantine them."""

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import BaseModel
from rapidfuzz import fuzz, process

from forge.model import (
    Ingredient,
    MatchMethod,
    MedicinalProduct,
    Provenance,
    QuarantineRecord,
    Region,
    Role,
    Strength,
)

# FDA dose-form wording -> EU-style term (close to EDQM Standard Terms).
# Anything missing here is quarantined, so the table grows as you meet new values.
FDA_DOSE_FORMS = {
    "TABLET": "Tablet",
    "TABLET, FILM COATED": "Film-coated tablet",
    "TABLET, COATED": "Coated tablet",
    "TABLET, FOR SUSPENSION": "Tablet for oral suspension",
    "TABLET, EXTENDED RELEASE": "Prolonged-release tablet",
    "TABLET, FILM COATED, EXTENDED RELEASE": "Prolonged-release tablet",
    "CAPSULE": "Capsule",
    "GRANULE, FOR SUSPENSION": "Granules for oral suspension",
    "FOR SUSPENSION": "Granules for oral suspension",  # 70748-355, Lupin rivaroxaban granule, oral
    "SOLUTION": "Oral solution",  # 24338-017, Brynovin sitagliptin, oral
}

STRENGTH = re.compile(
    r"^\s*(?P<value>\d*\.?\d+)\s*(?P<unit>[a-zA-Z]+)\s*/\s*(?P<per>.+?)\s*$"
)

SubstanceIndex = dict[str, str]  # normalised name -> UNII


def normalise_name(name: str) -> str:
    """Upper case, single spaces: 'Sitagliptin  phosphate' -> 'SITAGLIPTIN PHOSPHATE'."""
    return " ".join(name.upper().split())


def parse_strength(raw: str | None) -> Strength | None:
    """'5 mg/1' -> 5.0 mg per 1. Returns None when the text can't be read."""
    if not raw:
        return None
    m = STRENGTH.match(raw)
    if not m:
        return None
    return Strength(
        value=float(m["value"]), unit=m["unit"].lower(), per=m["per"].lower(), raw=raw
    )


def load_substance_index(root: Path) -> SubstanceIndex:
    """Every name and synonym in the substance registry files, mapped to its UNII."""
    index: SubstanceIndex = {}
    for path in sorted(root.glob("*/*/*.json")):
        if path.name == "manifest.json":
            continue
        for rec in json.loads(path.read_text(encoding="utf-8")).get("results", []):
            for n in rec.get("names", []):
                index[normalise_name(n["name"])] = rec["unii"]
    return index


def load_display_names(root: Path) -> dict[str, str]:
    """UNII -> the registry's official display name (e.g. 3Z9Y7UWC1J -> Apixaban)."""
    names: dict[str, str] = {}
    for path in sorted(root.glob("*/*/*.json")):
        if path.name == "manifest.json":
            continue
        for rec in json.loads(path.read_text(encoding="utf-8")).get("results", []):
            for n in rec.get("names", []):
                if n.get("display_name"):
                    names[rec["unii"]] = n["name"]
    return names


def match_ingredient(
    name: str, index: SubstanceIndex, substances: list[str]
) -> Ingredient:
    """Find the UNII (registry name, then fuzzy) and the ingredient's role.

    The role is decided from UNII codes, not from the text alone:
    - active: same UNII as the in-scope substance itself
    - salt: a different registered substance whose name contains ours
      (e.g. SITAGLIPTIN PHOSPHATE), i.e. a salt or solvate
    - partner: a registered substance that is not ours (e.g. METFORMIN HYDROCHLORIDE)
    - unverified: no UNII found, so the role can't be confirmed and needs review
    """
    norm = normalise_name(name)
    unii = index.get(norm)
    method: MatchMethod = "registry" if unii else "none"
    if unii is None and index:
        best = process.extractOne(norm, list(index), scorer=fuzz.ratio, score_cutoff=90)
        if best is not None:
            unii, method = index[best[0]], "fuzzy"

    substance = next((s for s in substances if s.upper() in norm), None)
    role: Role
    if unii is None:
        role = "unverified"
    elif substance is None:
        role = "partner"
    elif unii == index.get(substance.upper()):
        role = "active"
    else:
        role = "salt"
    return Ingredient(
        name=name, substance=substance, role=role, unii=unii, match_method=method
    )


def quarantine_record(
    region: Region, kind: str, reason: str, prov: Provenance
) -> QuarantineRecord:
    """Build a quarantine entry; kind is 'out_of_scope' or 'invalid'."""
    return QuarantineRecord.model_validate(
        {
            "region": region,
            "record_id": prov.record_id,
            "kind": kind,
            "reason": reason,
            "provenance": prov,
        }
    )


def fda_to_products(
    records: list[dict[str, Any]],
    index: SubstanceIndex,
    substances: list[str],
    file: str,
    snapshot: str,
) -> tuple[list[MedicinalProduct], list[QuarantineRecord]]:
    """openFDA NDC records -> products; bulk, unreadable or unmapped records -> quarantine."""
    products: list[MedicinalProduct] = []
    quarantine: list[QuarantineRecord] = []
    for rec in records:
        record_id = rec.get("product_ndc", "unknown")
        prov = Provenance(
            source="openfda_ndc", file=file, snapshot=snapshot, record_id=record_id
        )

        if rec.get("dosage_form") == "KIT":
            quarantine.append(
                quarantine_record("US", "out_of_scope", "kit (multi-part pack)", prov)
            )
            continue
        if rec.get("product_type") != "HUMAN PRESCRIPTION DRUG":
            quarantine.append(
                quarantine_record(
                    "US",
                    "out_of_scope",
                    f"product type {rec.get('product_type')}",
                    prov,
                )
            )
            continue
        raw_ingredients = rec.get("active_ingredients") or []
        if not raw_ingredients:
            quarantine.append(
                quarantine_record("US", "invalid", "no active ingredients", prov)
            )
            continue

        ingredients = []
        for ai in raw_ingredients:
            ing = match_ingredient(ai.get("name", ""), index, substances)
            ing.strength = parse_strength(ai.get("strength"))
            ingredients.append(ing)
        if any(i.strength is None for i in ingredients):
            quarantine.append(
                quarantine_record("US", "invalid", "unreadable strength", prov)
            )
            continue

        form_raw = rec.get("dosage_form")
        form = FDA_DOSE_FORMS.get(form_raw or "")
        if form is None:
            quarantine.append(
                quarantine_record(
                    "US", "invalid", f"unmapped dose form {form_raw}", prov
                )
            )
            continue

        products.append(
            MedicinalProduct(
                product_id=f"US:{record_id}",
                region="US",
                name=rec.get("brand_name") or rec.get("generic_name") or record_id,
                holder=rec.get("labeler_name"),
                status=rec.get("marketing_category"),
                dose_form=form,
                dose_form_raw=form_raw,
                route=", ".join(rec.get("route", [])) or None,
                ingredients=ingredients,
                provenance=prov,
            )
        )
    return products, quarantine


def read_ema(path: Path) -> pd.DataFrame:
    """Read the EMA table, skipping the title rows above the real header."""
    preview = pd.read_excel(path, header=None, nrows=30)
    for i, row in enumerate(preview.itertuples(index=False)):
        if any("active substance" in str(c).lower() for c in row if pd.notna(c)):
            return pd.read_excel(path, header=i)
    raise ValueError("Could not find a header row containing 'Active substance'")


def ema_to_products(
    df: pd.DataFrame,
    index: SubstanceIndex,
    substances: list[str],
    file: str,
    snapshot: str,
) -> tuple[list[MedicinalProduct], list[QuarantineRecord]]:
    """EMA rows mentioning an in-scope substance -> products. Only authorised human medicines."""
    products: list[MedicinalProduct] = []
    quarantine: list[QuarantineRecord] = []
    # fillna first: rows with an empty substance cell (e.g. some veterinary entries) are NaN
    active = df["Active substance"].fillna("").astype(str).str.lower()
    pattern = "|".join(re.escape(s) for s in substances)
    in_scope = df[active.str.contains(pattern, regex=True)]

    for _, row in in_scope.iterrows():
        record_id = str(row["EMA product number"])
        prov = Provenance(
            source="ema_medicines", file=file, snapshot=snapshot, record_id=record_id
        )
        if row["Category"] != "Human":
            quarantine.append(
                quarantine_record("EU", "out_of_scope", "veterinary medicine", prov)
            )
            continue
        if row["Medicine status"] != "Authorised":
            status = row["Medicine status"]
            quarantine.append(
                quarantine_record("EU", "out_of_scope", f"status {status}", prov)
            )
            continue

        names = [
            n.strip() for n in str(row["Active substance"]).split(";") if n.strip()
        ]
        products.append(
            MedicinalProduct(
                product_id=f"EU:{record_id}",
                region="EU",
                name=str(row["Name of medicine"]),
                holder=str(
                    row["Marketing authorisation developer / applicant / holder"]
                ),
                status=str(row["Medicine status"]),
                dose_form=None,  # not in the EMA table: comes from the SmPC later
                dose_form_raw=None,
                route=None,
                ingredients=[match_ingredient(n, index, substances) for n in names],
                provenance=prov,
            )
        )
    return products, quarantine


def write_jsonl(
    path: Path, items: list[MedicinalProduct] | list[QuarantineRecord]
) -> None:
    """One JSON object per line: easy to diff, and DuckDB can query it directly."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[BaseModel] = list(items)
    path.write_text("".join(r.model_dump_json() + "\n" for r in rows), encoding="utf-8")
