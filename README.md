# IDMP Graph Forge

![CI](https://github.com/prernt/idmp-graph-forge/actions/workflows/ci.yml/badge.svg)

A small, tested data pipeline that turns public medicinal product data from the EU (EMA) and the
US (openFDA) into an RDF knowledge graph aligned with the ISO IDMP Ontology (IDMP-O), then runs a
mini **data quality risk assessment**: how ready is this data for EMA's Product Management Service
(PMS)?

**Live dashboard:** https://idmp-graph-forge.streamlit.app · **One-page report:** [quality_report.html](https://htmlpreview.github.io/?https://github.com/prernt/idmp-graph-forge/blob/main/data/reports/quality_report.html)

![Dashboard](docs/dashboard.png)

## Findings

- **PMS readiness: EU 19.6%, US 100%.** Readiness is the share of products with a dose form, a
  strength on every ingredient, a UNII on every ingredient and a pharmaceutical product (ISO 11616).
- **344 products** (316 US, 28 EU) for 5 substances, built into **9,552 triples with 0 SHACL violations**.
- **271 US and EU records quarantined with a reason**, never dropped silently. Most are bulk
  ingredients (200) and material for further processing (65).
- **The EMA table has no strength or dose form.** All 28 EU products lack both, which is
  why the next step extracts them from the product information (SmPC) documents.
- **One substance, several identifiers.** Sitagliptin appears as 3 UNII codes in US data, and EU
  generics use 3 further salts (hydrochloride, hydrochloride monohydrate, fumarate) with no US UNII.
- **18 US apixaban products share 4 pharmaceutical products** (substance + strength + dose form),
  and **29 pharmaceutical products are sold under more than one name**.
- **121 combination products.** Fixed-dose combinations are a large part of this market, not an
  edge case.
- **6 EU ingredients have no UNII**, so their substance can't be confirmed. That list is the data
  steward's work queue.

Details: [docs/idmp-primer.md](docs/idmp-primer.md), [docs/graph-model.md](docs/graph-model.md)
and [docs/queries.md](docs/queries.md). The full report is in
[data/reports/quality_report.json](data/reports/quality_report.json).

## What it does

1. **Ingest** EMA medicine data (Excel), openFDA NDC records (JSON) and FDA substance records
   (UNII codes and names). Every raw download is saved with a timestamp and checksum.
2. **Harmonise** products into one model: strengths are parsed, dose forms mapped to EU terms,
   ingredients matched to UNII codes and labelled active, salt, partner or unverified.
   Records that fail a rule go to a quarantine file with a reason.
3. **Build** an IDMP-O knowledge graph with stable IRIs and provenance on every product,
   validated with SHACL.
4. **Ask** 8 business questions in SPARQL (overlap between regions, shared pharmaceutical
   products, salt forms, missing identifiers, PMS readiness, ...). Answers are saved as CSV and
   summed up in `quality_report.json` with a readiness score and ranked risks.
5. **Show** it all in a Streamlit dashboard, including a tab to run your own SPARQL on the graph.

## Quick start

    uv sync
    uv run forge ingest ema
    uv run forge ingest fda
    uv run forge ingest substances
    uv run forge harmonise
    uv run forge build-graph
    uv run forge report
    uv run streamlit run app/dashboard.py
    uv run pytest

## Stack

Python, uv, pandas, Pydantic, rapidfuzz, rdflib, SPARQL, pySHACL, Typer, Streamlit, Altair,
pytest, ruff, mypy, GitHub Actions.

## Data sources and licences

- EMA medicine data: https://www.ema.europa.eu/en/medicines/download-medicine-data
- openFDA Drug NDC and Substance APIs: https://open.fda.gov (see https://open.fda.gov/terms/)
- IDMP Ontology (Pistoia Alliance): https://spec.pistoiaalliance.org/idmp/ontology/

This project uses public data only, for learning and demonstration.
It is not affiliated with EMA, FDA, the Pistoia Alliance or any company.
