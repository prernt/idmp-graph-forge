# IDMP Graph Forge

A small, tested data pipeline that turns public medicinal product data from the EU (EMA) and the US (openFDA) into an RDF knowledge graph aligned with the ISO IDMP Ontology (IDMP-O), then measures how much harmonisation the raw data needed.

> Status: work in progress. Milestone 1 (ingestion) is under way.

## What it does
1. **Ingest** EMA medicine data (Excel), openFDA NDC records (JSON) and FDA GSRS substance data, saving each raw download with a timestamp and checksum.
2. **Harmonise** products into one model: units, dose forms and substance names are normalised; records that fail a rule go to a quarantine table with a reason, never dropped silently.
3. **Build** an IDMP-O knowledge graph with stable URIs and provenance on every record, validated with SHACL.
4. **Query** it with documented SPARQL queries, and show the data quality results in a Streamlit dashboard.

Scope: five active substances, chosen so each appears in both EU and US data.

## Quick start
    uv sync
    uv run forge --help

## Stack
Python, uv, pandas, DuckDB, Pydantic, rdflib, pySHACL, pytest, ruff,
mypy, GitHub Actions.

## Data sources and licences
- EMA medicine data: https://www.ema.europa.eu/en/medicines/download-medicine-data
- openFDA Drug NDC: https://open.fda.gov/apis/drug/ndc
- IDMP Ontology: https://github.com/edmcouncil/idmp

This project uses public data only, for learning and demonstration.
It is not affiliated with EMA, FDA or any company.