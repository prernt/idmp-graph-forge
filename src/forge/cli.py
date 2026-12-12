"""Command-line entry point: forge ingest ema | fda | substances."""

import json

import typer

from forge.config import (
    EMA_MEDICINES_URL,
    OPENFDA_NDC_URL,
    OPENFDA_SUBSTANCE_URL,
    SUBSTANCES,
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