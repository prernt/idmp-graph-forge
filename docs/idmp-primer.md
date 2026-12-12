# IDMP primer

Notes from mapping public EMA and openFDA data toward the ISO IDMP model.
Numbers come from `notebooks/01_explore_raw_data.ipynb`, run on snapshots taken 10 to 12 December 2026.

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
each one from the FDA substance registry. The 5 substances lead to 15 UNII codes:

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

## What the raw data shows

### openFDA (US)
- Most records are not medicines a patient takes. For apixaban, only 19 of 68 records are
  human prescription drugs; 43 are bulk ingredients and 6 are for further processing.
- Strength is a free-text string. Apixaban alone has 13 distinct strings: doses like `5 mg/1`
  (5 mg per tablet), bulk amounts like `1 kg/kg` and `25 kg/25kg`, and `.5 mg/1` with no
  leading zero. One prescription kit has no strength at all.
- UNII codes are attached almost only to finished prescription products. Bulk records
  have to be matched by name.
- Brand names vary in case: `Apixaban` and `apixaban` are the same value.
- Dose forms use FDA wording, for example `TABLET, FILM COATED` and `TABLET, FOR SUSPENSION`.
- The first download used `limit=100` and silently cut sitagliptin and dapagliflozin at 100 records.
  The ingest step now uses `limit=1000` and fails loudly if the total is larger.

### EMA (EU)
- 2,767 rows: 2,365 human and 402 veterinary. Only 1,885 are authorised. The rest are withdrawn,
  refused, lapsed, expired, revoked or suspended.
- The active substance is often a salt: `sitagliptin fumarate`, `dapagliflozin propanediol
  monohydrate`.
- Combination products list several substances separated by `;`, for example
  `empagliflozin;metformin` (Synjardy) and `saxagliptin;dapagliflozin propanediol monohydrate` (Qtern).
- **There is no strength, dose form or route column.** The EMA table describes the authorisation,
  not the product composition. Those fields are in the product information (SmPC) documents,
  linked from the `Medicine URL` column.

## Open questions for the next milestone
- Count only authorised human medicines in the EU numbers.
- Give each UNII one role: the substance itself, a salt or solvate of it, or a combination partner.
- Handle combination products by storing every ingredient, but match single-ingredient products first.
- Map FDA dose-form wording to EU wording.
- Choose the IDMP-O classes and properties for product, ingredient, strength and dose form.
