# SPARQL queries and the data quality report

`forge report` runs every query in `src/forge/queries/` against `data/graph/graph.ttl`,
saves each answer as a CSV in `data/reports/queries/`, and sums them up in
`data/reports/quality_report.json`. Each `.rq` file starts with the business question
it answers, so the question and the SPARQL stay together.

| # | Question | IDMP angle |
|---|----------|------------|
| 01 | How many authorised products contain each substance, in the EU and in the US? | Salts are counted under their parent via `sub:hasParentSubstance` (ISO 11238) |
| 02 | Which substances are on the market in both regions, and how many companies hold them? | One global substance record has to reconcile both regions |
| 03 | Which pharmaceutical products are sold under more than one brand or company? | ISO 11616: same substance, strength and dose form = one pharmaceutical product |
| 04 | Which salt forms are registered, and how many products use each one? | Salt vs active moiety, a classic substance error |
| 05 | Which ingredients have no registered substance (no UNII)? | The data steward's work list |
| 06 | Per region, how many products have what EMA PMS needs? | Headline of the risk assessment |
| 07 | Which companies hold the most products, for which substances? | Organisation data (SPOR OMS) and name variants |
| 08 | Which products combine an in-scope substance with a partner? | Fixed-dose combinations need one ingredient per substance |

## The report

`quality_report.json` has six parts:

- **graph**: triples, medicinal products, pharmaceutical products, substances
- **quarantine**: records not loaded, by kind and reason
- **shacl**: violations and warnings, by message
- **pms_readiness**: per region, the % of products with a dose form, a strength on
  every ingredient, a UNII on every ingredient and a pharmaceutical product. The
  score is the average of the four.
- **risks**: findings ranked high or medium, each pointing to the CSV that proves it
- **queries**: each query's question, row count and CSV file

This mirrors the first step of a data quality risk assessment: measure how complete
and consistent the product data is before it goes to a regulator.

## Known limits

- Pharmaceutical products are only built for single-ingredient products, so
  combinations count as "missing" in 06. A combination needs one strength per
  ingredient in the key. That's a good next step.
- EU dose form and strength are empty until they are extracted from the SmPC.
- Query 07 groups holders by exact name. "Merck Sharp & Dohme B.V." and
  "Merck Sharp & Dohme LLC" are separate rows.

## Run a query yourself

```python
from rdflib import Graph
g = Graph().parse("data/graph/graph.ttl")
for row in g.query(open("src/forge/queries/03_shared_pharmaceutical_products.rq").read()):
    print(row)
```
