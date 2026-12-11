"""Command line interface: `priceradar --help`."""

from __future__ import annotations

import logging
import time

import typer

from priceradar.config import get_settings
from priceradar.container import get_service
from priceradar.models import ProductIn

app = typer.Typer(help="PriceRadar: track prices, forecast them and get alerts.", no_args_is_help=True)


@app.callback()
def _setup(verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format="%(levelname)s %(message)s")
    # httpx logs every request URL at INFO, and Telegram URLs carry the bot token.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


@app.command()
def demo(days: int = typer.Option(180, help="Days of simulated history")) -> None:
    """Load demo products with simulated price history (works offline)."""
    created = get_service().seed_demo(days)
    typer.echo(f"Demo products created: {created}")


@app.command()
def add(
    external_id: str = typer.Argument(..., help="Product id (demo) or page URL (html)"),
    source: str = typer.Option("html", help="demo | html"),
    target: float | None = typer.Option(None, help="Alert when the price drops to this value"),
) -> None:
    """Start tracking a product."""
    product = get_service().add_product(
        ProductIn(source=source, external_id=external_id, target_price=target)
    )
    typer.echo(f"#{product.id} {product.title}: {product.last_price}")


@app.command("list")
def list_products() -> None:
    """Show tracked products with their verdicts."""
    service = get_service()
    for p in service.list_products():
        verdict = service.advice(p.id).verdict.value
        typer.echo(f"#{p.id:<3} {p.title[:40]:<40} {p.last_price or 0:>10,.0f}  {verdict}")


@app.command()
def collect(
    every: int = typer.Option(0, help="Repeat every N minutes (0 = run once)"),
) -> None:
    """Fetch fresh prices for every product and send alerts."""
    service = get_service()
    while True:
        ok, failed, events = service.collect()
        typer.echo(f"Collected {ok}, failed {failed}, alerts sent {len(events)}")
        if not every:
            break
        time.sleep(every * 60)


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Run the REST API."""
    import uvicorn

    uvicorn.run("priceradar.api.main:app", host=host, port=port)


@app.command()
def bot() -> None:
    """Run the Telegram bot (needs PRICERADAR_TELEGRAM_BOT_TOKEN)."""
    from priceradar.alerts.bot import run_bot

    settings = get_settings()
    if not settings.telegram_bot_token:
        raise typer.BadParameter("Set PRICERADAR_TELEGRAM_BOT_TOKEN first")
    run_bot(get_service(), settings.telegram_bot_token, prefix=settings.telegram_command)


if __name__ == "__main__":
    app()
