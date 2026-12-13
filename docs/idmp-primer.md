# IDMP primer

Notes from mapping public EMA and openFDA data to the ISO IDMP model.
Numbers come from `notebooks/01_explore_raw_data.ipynb` and the pipeline commands
(`harmonise`, `build-graph`, `report`), run on snapshots taken 10 to 12 December 2026.

## Medicinal product vs pharmaceutical product

- **Medicinal product** (ISO 11615): what is authorised and sold. It has a name, a marketing
  authorisation holder and a region. Example: Eliquis (EU and US), Apixaban Accord (EU).
- **Pharmaceutical product** (ISO 11616): substance + strength + dose form, for example
  apixaban 5 mg film-coated tablet. The same pharmaceutical product sits behind many
  medicinal products, brand and generics, EU and US. This is the key for EU vs US matching.
- **Packaged medicinal product**: one product can have many packs. Apixaban has
  44 US packages for 19 prescription products.

## The five ISO IDMP standards

| Standard | Covers |
| --- | --- |
| ISO 11615 | Medicinal products |
| ISO 11616 | Pharmaceutical products |
| ISO 11238 | Substances |
| ISO 11239 | Dose forms, routes, packaging |
| ISO 11240 | Units of measurement |

## Substances in scope

| Substance | EU products (EMA, all statuses) | US records (openFDA NDC) | US prescription products | US dose forms (prescription) | US records with UNII |
| --- | --- | --- | --- | --- | --- |
| apixaban | 2 | 68 | 19 | 4 | 19 |
| rivaroxaban | 4 | 89 | 47 | 6 | 44 |
| sitagliptin | 14 | 205 | 131 | 4 | 131 |
| empagliflozin | 3 | 70 | 25 | 3 | 25 |
| dapagliflozin | 7 | 153 | 98 | 4 | 98 |

EU products by substance (all statuses):
- apixaban: Eliquis, Apixaban Accord
- rivaroxaban: Xarelto, Rivaroxaban Accord, Rivaroxaban Viatris, Svariya
- empagliflozin: Jardiance, Synjardy, Glyxambi
- dapagliflozin: Forxiga, Edistride, Ebymect, Xigduo, Qtern, Dapagliflozin Viatris and others
- sitagliptin: Januvia, Janumet, Efficib, Ristaben, Ristfor and others (14 in total)

## Substance identifiers (UNII)

The pipeline collects every UNII that openFDA attaches to the NDC records, then downloads
each one from the FDA substance registry. The 5 substances lead to 15 UNII codes and 219 names:

| Searched for | The substance itself | Salt or solvate of it | Combination partner |
| --- | --- | --- | --- |
| apixaban | Apixaban (3Z9Y7UWC1J) | | |
| rivaroxaban | Rivaroxaban (9NDF7JZ4M3) | | |
| empagliflozin | Empagliflozin (HDC1R2M35U) | | Linagliptin (3X29ZEJ4R2), Metformin hydrochloride (786Z46389E) |
| sitagliptin | Sitagliptin (QFP0P1DV7Z) | Sitagliptin phosphate (TS63EW8X6F), Sitagliptin phosphate anhydrous (494P4635I6) | Metformin hydrochloride (786Z46389E), Ertugliflozin pidolate (MLU731K321) |
| dapagliflozin | Dapagliflozin (1ULL0QJ8UC) | Dapagliflozin propanediol (887K2391VH), Dapagliflozin 2,3-butanediol monohydrate (U289305BKG) | Saxagliptin hydrochloride dihydrate (4N19ON48ZN), Metformin hydrochloride (786Z46389E) |

What this shows:
- One active substance can have up to 3 UNII codes (the base plus salts or solvates).
  ISO 11238 treats each as its own substance, linked to a shared active part (the moiety).
- Metformin hydrochloride appears under three substances, because it is the partner in
  several combination products. Matching on names alone would get both of these wrong.
- The apixaban registry record alone lists 16 names for the same substance.

### Ingredients without a UNII

6 EU ingredients have no UNII, because the reference list is built from US data only:

| EU product | Ingredient as written by EMA | Why there is no UNII |
| --- | --- | --- |
| Sitagliptin Accord | sitagliptin hydrochloride | salt not used by any US product |
| Sitagliptin / Metformin hydrochloride Mylan | sitagliptin hydrochloride monohydrate | salt not used by any US product |
| Sitagliptin SUN | sitagliptin fumarate | salt not used by any US product |
| Sitagliptin / Metformin hydrochloride Sun | sitagliptin fumarate | salt not used by any US product |
| Synjardy | metformin | EMA names the base, US products name the salt (hydrochloride) |
| Qtern | saxagliptin | EMA names the base, US products name the salt (hydrochloride dihydrate) |

The pipeline labels these ingredients **unverified** instead of guessing a role. Closing the gap
needs an EU substance reference such as EMA SPOR, which IDMP data platforms use alongside FDA GSRS.

## What the raw data shows

### openFDA (US)
- Most records are not medicines a patient takes. For apixaban, only 19 of 68 records are
  human prescription drugs; 43 are bulk ingredients and 6 are for further processing.
- Strength is a free-text string. Apixaban alone has 13 distinct strings: doses like `5 mg/1`
  (5 mg per tablet), bulk amounts like `1 kg/kg` and `25 kg/25kg`, and `.5 mg/1` with no
  leading zero.
- Strengths use different denominators: per tablet (`5 mg/1`), per volume (Brynovin,
  `25 mg/mL`) and per bottle (Lupin rivaroxaban granules, `155 mg/1`). Only strengths with the
  same denominator can be compared.
- Brynovin's generic name says "sitagliptin hydrochloride", but its ingredient is listed as
  "SITAGLIPTIN": the strength is expressed as the base substance. This is why IDMP separates
  the substance from the moiety.
- UNII codes are attached almost only to finished prescription products. Bulk records
  have to be matched by name.
- Brand names vary in case: `Apixaban` and `apixaban` are the same value.
- Dose forms use FDA wording, for example `TABLET, FILM COATED` and `TABLET, FOR SUSPENSION`.
- The first download used `limit=100` and silently cut sitagliptin and dapagliflozin at 100 records.
  The ingest step now uses `limit=1000` and fails loudly if the total is larger.

### EMA (EU)
- 2,767 rows: 2,365 human and 402 veterinary. Only 1,885 are authorised. The rest are withdrawn,
  refused, lapsed, expired, revoked or suspended.
- Some rows have an empty "Active substance" cell, which the pipeline has to handle.
- The active substance is often a salt: `sitagliptin fumarate`, `dapagliflozin propanediol
  monohydrate`.
- Combination products list several substances separated by `;`, for example
  `empagliflozin;metformin` (Synjardy) and `saxagliptin;dapagliflozin propanediol monohydrate` (Qtern).
- **There is no strength, dose form or route column.** The EMA table describes the authorisation,
  not the product composition. Those fields are in the product information (SmPC) documents,
  linked from the `Medicine URL` column.

## Harmonisation results (`forge harmonise`)

| Result | Count |
| --- | --- |
| US products | 316 |
| EU products (authorised, human) | 28 |
| Quarantined: bulk ingredient | 200 |
| Quarantined: drug for further processing | 65 |
| Quarantined: kit (multi-part pack) | 4 |
| Quarantined: EU status lapsed or withdrawn | 2 |

Nothing is dropped silently: every record that does not become a product is in
`data/staging/quarantine.jsonl` with a reason.

### Decisions

| Decision | Reason |
| --- | --- |
| Keep only US `HUMAN PRESCRIPTION DRUG` records | Bulk ingredients and material for further processing are not medicines given to patients |
| Exclude kits | Starter packs (Eliquis 30-Day Starter Pack, Xarelto, two Alembic rivaroxaban packs) list ingredients per part, not at kit level |
| FDA `FOR SUSPENSION` -> "Granules for oral suspension" | Only product is 70748-355, Lupin rivaroxaban granule, route oral |
| FDA `SOLUTION` -> "Oral solution" | Only product is 24338-017, Brynovin sitagliptin, route oral |
| Ingredient role comes from UNII codes, not text | A name that contains the substance is not always a salt (raised in code review) |
| Keep only authorised human EU medicines | PMS applies to authorised products |

## Knowledge graph results (`forge build-graph`)

- 9,552 triples from 344 products, **0 SHACL violations**.
- 54 pharmaceutical products, including combinations (one strength per ingredient in the key).
- Warnings, which are data gaps rather than errors:
  - 28 products without a dose form (all EU)
  - 40 ingredients without a strength (all EU; combination products have 2 ingredients)
  - 6 ingredients without a UNII (see above)
- The 18 US apixaban products in the graph share only 4 pharmaceutical products.
  9 of them are "apixaban 5 mg film-coated tablet".

## Quality report results (`forge report`)

- **PMS readiness: EU 19.6%, US 100%.** EU products have no dose form, strength or
  pharmaceutical product yet; 78.6% have a UNII on every ingredient.
- **29 pharmaceutical products are sold under more than one name.** The largest is
  dapagliflozin 10 mg film-coated tablet: 20 products from 17 companies.
  Sitagliptin 50 mg + metformin 1,000 mg is behind 15 products (Janumet, Zituvimet and generics).
- **Salt forms are the norm, not the exception:** sitagliptin phosphate is in 82 products and
  dapagliflozin propanediol in 24.
- **121 combination products.**
- **Company names are not consistent.** "Zydus Pharmaceuticals (USA) Inc." and
  "Zydus Pharmaceuticals USA Inc." are the same company with 21 products each.

## Open questions
- Extract EU strength and dose form from the SmPC documents (AI extraction milestone).
- Add an EU substance reference so the 6 unverified ingredients get a UNII.
- Replace the project's own `forge:` properties with IDMP-O properties where they fit.
- Match company name variants to one organisation (EMA SPOR OMS).
