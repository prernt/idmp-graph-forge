"""Command-line entry point: forge ingest ema | fda | substances."""

import json
from collections import Counter
from pathlib import Path

import typer

from forge.config import (
    EMA_MEDICINES_URL,
    OPENFDA_NDC_URL,
    OPENFDA_SUBSTANCE_URL,
    SUBSTANCES,
)
from forge.harmonise import (
    ema_to_products,
    fda_to_products,
    load_substance_index,
    read_ema,
    write_jsonl,
)
from forge.ingest import latest_snapshot, snapshot, uniis_from_ndc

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
        path = snapshot(f"openfda/{substance}", OPENFDA_NDC_URL, "ndc.json", params=params)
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
                f"substances/{substance}", OPENFDA_SUBSTANCE_URL, f"{unii}.json", params=params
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
