"""Command-line entry point: forge ingest ema, forge ingest fda."""

import typer

from forge.config import EMA_MEDICINES_URL, OPENFDA_NDC_URL, SUBSTANCES
from forge.ingest import snapshot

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
            "limit": 100,
        }
        path = snapshot(f"openfda/{substance}", OPENFDA_NDC_URL, "ndc.json", params=params)
        typer.echo(f"Saved {path}")