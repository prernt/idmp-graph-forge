"""Command-line entry point: forge ingest | harmonise | build-graph | report."""

import json
from collections import Counter
from pathlib import Path

import typer
from rdflib import Graph

from forge.config import (
    EMA_MEDICINES_URL,
    OPENFDA_NDC_URL,
    OPENFDA_SUBSTANCE_URL,
    SUBSTANCES,
)
from forge.graph import build_graph, load_shapes
from forge.harmonise import (
    ema_to_products,
    fda_to_products,
    load_display_names,
    load_substance_index,
    read_ema,
    write_jsonl,
)
from forge.html_report import render_html
from forge.ingest import latest_snapshot, snapshot, uniis_from_ndc
from forge.model import MedicinalProduct, QuarantineRecord
from forge.report import build_report, load_queries, run_query, write_csv, write_report
from forge.validate import check

app = typer.Typer(help="IDMP Graph Forge pipeline")
ingest_app = typer.Typer(help="Download raw source data")
app.add_typer(ingest_app, name="ingest")


@ingest_app.command("ema")
def ingest_ema() -> None:
    """Download the EMA medicines table."""
    path = snapshot("ema", EMA_MEDICINES_URL, "medicines.xlsx")
    typer.echo(f"Saved {path}")


@ingest_app.command("fda")
def ingest_fda() -> None:
    """Download openFDA NDC records for each substance in scope."""
    for substance in SUBSTANCES:
        params: dict[str, str | int] = {
            "search": f'generic_name:"{substance}"',
            "limit": 1000,
        }
        path = snapshot(
            f"openfda/{substance}", OPENFDA_NDC_URL, "ndc.json", params=params
        )
        results = json.loads(path.read_text(encoding="utf-8"))["meta"]["results"]
        if results["total"] > results["limit"]:
            raise RuntimeError(
                f"{substance}: {results['total']} records exist, only {results['limit']} downloaded"
            )
        typer.echo(f"Saved {path} ({results['total']} records)")


@ingest_app.command("substances")
def ingest_substances() -> None:
    """Download the FDA substance record for every UNII found in the NDC files."""
    for substance in SUBSTANCES:
        ndc_path = latest_snapshot(f"openfda/{substance}", "ndc.json")
        uniis = uniis_from_ndc(ndc_path)
        if not uniis:
            typer.echo(f"{substance}: no UNII in {ndc_path}, skipped")
            continue
        for unii in uniis:
            params: dict[str, str | int] = {"search": f'unii:"{unii}"', "limit": 1}
            path = snapshot(
                f"substances/{substance}",
                OPENFDA_SUBSTANCE_URL,
                f"{unii}.json",
                params=params,
            )
            typer.echo(f"Saved {path}")


@app.command()
def harmonise() -> None:
    """Map the newest EMA and openFDA snapshots into canonical products."""
    index = load_substance_index(Path("data/raw/substances"))
    typer.echo(f"Substance registry: {len(index)} names")

    ema_path = latest_snapshot("ema", "medicines.xlsx")
    products, quarantine = ema_to_products(
        read_ema(ema_path), index, SUBSTANCES, str(ema_path), ema_path.parent.name
    )
    for substance in SUBSTANCES:
        path = latest_snapshot(f"openfda/{substance}", "ndc.json")
        records = json.loads(path.read_text(encoding="utf-8"))["results"]
        p, q = fda_to_products(records, index, SUBSTANCES, str(path), path.parent.name)
        products += p
        quarantine += q

    # the same NDC can appear in several substance files (combination products)
    unique = {p.product_id: p for p in products}
    write_jsonl(Path("data/staging/products.jsonl"), list(unique.values()))
    quarantine = list({(q.record_id, q.reason): q for q in quarantine}.values())
    write_jsonl(Path("data/staging/quarantine.jsonl"), quarantine)

    typer.echo(f"Products: {Counter(p.region for p in unique.values())}")
    typer.echo(f"Quarantined: {len(quarantine)}")
    for reason, n in Counter(q.reason for q in quarantine).most_common():
        typer.echo(f"  {n:4d}  {reason}")


@app.command("build-graph")
def build_graph_command() -> None:
    """Turn data/staging/products.jsonl into an IDMP-O graph and validate it with SHACL."""
    lines = Path("data/staging/products.jsonl").read_text(encoding="utf-8").splitlines()
    products = [MedicinalProduct.model_validate_json(line) for line in lines if line]
    registry = Path("data/raw/substances")
    index = load_substance_index(registry)

    graph = build_graph(products, index, SUBSTANCES, load_display_names(registry))
    out = Path("data/graph")
    out.mkdir(parents=True, exist_ok=True)
    graph.serialize(out / "graph.ttl", format="turtle")
    typer.echo(
        f"Graph: {len(graph)} triples from {len(products)} products -> {out / 'graph.ttl'}"
    )

    conforms, report, counts = check(graph, load_shapes())
    report.serialize(out / "shacl_report.ttl", format="turtle")
    typer.echo(f"SHACL: {'no violations' if conforms else 'VIOLATIONS FOUND'}")
    for (severity, message), n in counts.most_common():
        typer.echo(f"  {n:4d}  {severity:9s} {message}")
    if not conforms:
        raise typer.Exit(code=1)


@app.command()
def report() -> None:
    """Run the SPARQL queries on the graph and write the data quality report."""
    graph = Graph().parse(Path("data/graph/graph.ttl"))
    lines = Path("data/staging/quarantine.jsonl").read_text(encoding="utf-8").splitlines()
    quarantine = [QuarantineRecord.model_validate_json(line) for line in lines if line]
    out = Path("data/reports")

    queries = load_queries()
    results = {}
    for q in queries:
        results[q.name] = run_query(graph, q)
        write_csv(out / "queries" / f"{q.name}.csv", results[q.name])
        typer.echo(f"{len(results[q.name].rows):5d} rows  {q.name}")

    conforms, _, counts = check(graph, load_shapes())
    summary = build_report(graph, queries, results, quarantine, conforms, counts)
    write_report(out / "quality_report.json", summary)
    html = out / "quality_report.html"
    html.write_text(render_html(summary, results), encoding="utf-8")

    typer.echo(f"\nPMS readiness -> {out / 'quality_report.json'} and {html}")
    for region, values in summary["pms_readiness"].items():
        typer.echo(f"  {region}: score {values['score']}% over {values['products']} products")
    typer.echo("Top risks:")
    for r in summary["risks"][:5]:
        typer.echo(f"  [{r['severity']}] {r['region']}: {r['finding']}")
