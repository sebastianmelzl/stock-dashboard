#!/usr/bin/env python3
"""
update_data.py – Cache für alle Watchlist-Ticker aktualisieren.

Verwendung:
  python scripts/update_data.py
  python scripts/update_data.py --clear-cache
  python scripts/update_data.py --tickers AAPL NVDA

Cronjob-Beispiel (werktags alle 30 Minuten, 08:30–19:00):
  */30 8-19 * * 1-5 /usr/bin/python3 /PFAD/scripts/update_data.py >> /PFAD/logs/update.log 2>&1
"""
import argparse
import logging
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import yaml
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn

console = Console()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(PROJECT_ROOT / "logs" / "update.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)


def _load_watchlist(override=None):
    if override:
        return override
    cfg = yaml.safe_load((PROJECT_ROOT / "config" / "watchlist.yaml").read_text())
    return [e["ticker"] for e in cfg.get("tickers", [])]


def run_update(tickers, clear_cache=False):
    from pipeline.cache import cache_clear_all, cache_invalidate
    from pipeline.processor import process_stock

    # Verzeichnisse
    for d in ["data/cache", "data/signals", "logs"]:
        (PROJECT_ROOT / d).mkdir(parents=True, exist_ok=True)

    if clear_cache:
        n = cache_clear_all()
        console.print(f"[yellow]Cache geleert: {n} Dateien[/yellow]")
    else:
        # Nur Preis-Cache der Ticker invalidieren (nicht Fundamentaldaten)
        for t in tickers:
            cache_invalidate(f"price_{t}")
            cache_invalidate(f"market_overview")

    console.print(f"\n[bold]Aktualisiere Daten für {len(tickers)} Ticker …[/bold]\n")

    ok, failed = [], []
    start = time.time()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Lade Kursdaten …", total=len(tickers))

        for ticker in tickers:
            progress.update(task, description=f"[cyan]{ticker}[/cyan] wird geladen …")
            try:
                data = process_stock(ticker)
                price = data.get("current_price")
                chg = data.get("change_pct")
                quality = data.get("data_quality", 0) or 0

                chg_str = ""
                if chg is not None:
                    chg_str = f"[green]+{chg:.1f}%[/]" if chg >= 0 else f"[red]{chg:.1f}%[/]"

                price_str = f"${price:.2f}" if price else "–"
                q_str = f"{quality:.0%}"
                q_color = "green" if quality > 0.6 else "yellow" if quality > 0.35 else "red"

                console.print(
                    f"  ✓ [bold]{ticker}[/bold]  {price_str} {chg_str}"
                    f"  Qualität: [{q_color}]{q_str}[/]"
                )
                ok.append(ticker)

            except Exception as exc:
                logger.error("Fehler %s: %s", ticker, exc)
                console.print(f"  [red]✗ {ticker}: {exc}[/red]")
                failed.append(ticker)

            progress.advance(task)
            time.sleep(0.15)  # Kurze Pause um yfinance Rate-Limits zu respektieren

    elapsed = time.time() - start
    console.print(f"\n[bold]Fertig in {elapsed:.1f}s[/bold]")
    console.print(f"  Erfolgreich: [green]{len(ok)}[/green]")
    if failed:
        console.print(f"  Fehlgeschlagen: [red]{len(failed)}: {', '.join(failed)}[/red]")

    return 0 if not failed else 1


def main():
    parser = argparse.ArgumentParser(description="Watchlist-Daten aktualisieren")
    parser.add_argument("--tickers", nargs="+", help="Ticker-Liste (überschreibt Watchlist)")
    parser.add_argument("--clear-cache", action="store_true",
                        help="Kompletten Cache vor Update löschen")
    args = parser.parse_args()

    try:
        tickers = _load_watchlist(args.tickers)
        if not tickers:
            console.print("[red]Keine Ticker gefunden.[/red]")
            return 2
        return run_update(tickers, clear_cache=args.clear_cache)
    except KeyboardInterrupt:
        console.print("\n[dim]Abgebrochen.[/dim]")
        return 0
    except Exception as exc:
        logger.exception("Fehler")
        console.print(f"[red]{exc}[/red]")
        return 1


if __name__ == "__main__":
    sys.exit(main())
