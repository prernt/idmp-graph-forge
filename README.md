# IDMP Graph Forge

A small, tested data pipeline that turns public medicinal product data from the EU (EMA) and the
US (openFDA) into an RDF knowledge graph aligned with the ISO IDMP Ontology (IDMP-O), and measures
how much harmonisation the raw data needed.

> Status: milestones 1 to 3 done (ingestion, harmonisation, knowledge graph).
> Next: SPARQL queries and quality report, then the dashboard.

## Findings so far

- **344 products** (316 US, 28 EU) for 5 substances, built into **9,411 triples with 0 SHACL violations**.
- **271 US and EU records quarantined with a reason**, never dropped silently. Most are bulk
  ingredients (200) and material for further processing (65).
- **The EMA table has no strength or dose form.** All 28 EU products lack both, which is
  why the next step extracts them from the product information (SmPC) documents.
- **One substance, several identifiers.** Sitagliptin appears as 3 UNII codes in US data, and EU
  generics use 3 further salts (hydrochloride, hydrochloride monohydrate, fumarate) with no US UNII.
- **18 US apixaban products share 4 pharmaceutical products** (substance + strength + dose form).

Details: [docs/idmp-primer.md](docs/idmp-primer.md) and [docs/graph-model.md](docs/graph-model.md).

## What it does

1. **Ingest** EMA medicine data (Excel), openFDA NDC records (JSON) and FDA substance records
   (UNII codes and names). Every raw download is saved with a timestamp and checksum.
2. **Harmonise** products into one model: strengths are parsed, dose forms mapped to EU terms,
   ingredients matched to UNII codes and labelled active, salt, partner or unverified.
   Records that fail a rule go to a quarantine file with a reason.
3. **Build** an IDMP-O knowledge graph with stable IRIs and provenance on every product,
   validated with SHACL.

## Quick start

    uv sync
    uv run forge ingest ema
    uv run forge ingest fda
    uv run forge ingest substances
    uv run forge harmonise
    uv run forge build-graph
    uv run pytest

## Stack

Python, uv, pandas, Pydantic, rapidfuzz, rdflib, pySHACL, Typer, pytest, ruff, mypy, GitHub Actions.

## Data sources and licences

- EMA medicine data: https://www.ema.europa.eu/en/medicines/download-medicine-data
- openFDA Drug NDC and Substance APIs: https://open.fda.gov (see https://open.fda.gov/terms/)
- IDMP Ontology (Pistoia Alliance): https://spec.pistoiaalliance.org/idmp/ontology/

This project uses public data only, for learning and demonstration.
It is not affiliated with EMA, FDA, the Pistoia Alliance or any company.
