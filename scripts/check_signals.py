#!/usr/bin/env python3
"""
check_signals.py – Terminal-Benachrichtigung für Kauf-Signale

Verwendung:
  python scripts/check_signals.py
  python scripts/check_signals.py --verbose
  python scripts/check_signals.py --output reports/signals.json
  python scripts/check_signals.py --tickers AAPL MSFT NVDA

Cronjob-Beispiel (werktags 09:00–18:00, stündlich):
  0 9-18 * * 1-5 /usr/bin/python3 /PFAD/scripts/check_signals.py >> /PFAD/logs/signals.log 2>&1

Exit-Codes:
  0 – Erfolgreich
  1 – Fehler beim Ausführen
  2 – Keine Watchlist-Ticker gefunden
"""
import argparse
import json
import logging
import sys
import time
from pathlib import Path

# Projekt-Root zum Python-Pfad
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import yaml
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

console = Console()
logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(PROJECT_ROOT / "logs" / "signals.log", encoding="utf-8"),
        logging.StreamHandler(sys.stderr),
    ],
)
logger = logging.getLogger(__name__)


# ─── Hilfsfunktionen ─────────────────────────────────────────────────────────

def _load_watchlist(tickers_override=None):
    if tickers_override:
        return tickers_override
    wl_file = PROJECT_ROOT / "config" / "watchlist.yaml"
    cfg = yaml.safe_load(wl_file.read_text(encoding="utf-8"))
    return [e["ticker"] for e in cfg.get("tickers", [])]


def _load_settings():
    s_file = PROJECT_ROOT / "config" / "settings.yaml"
    return yaml.safe_load(s_file.read_text(encoding="utf-8"))


def _signal_color(label: str) -> str:
    return {
        "Strong Buy": "bold green",
        "Buy": "bold cyan",
        "Watch": "bold yellow",
        "Avoid": "bold red",
        "Error": "dim red",
        "Insufficient Data": "dim",
    }.get(label, "white")


def _signal_icon(label: str) -> str:
    return {
        "Strong Buy": "⬆⬆",
        "Buy": "↑",
        "Watch": "◎",
        "Avoid": "↓",
        "Error": "✗",
        "Insufficient Data": "?",
    }.get(label, "·")


def _score_bar(score: int, width: int = 20) -> str:
    filled = int(score / 100 * width)
    return "█" * filled + "░" * (width - filled)


def _fmt_pct(val):
    if val is None: return "–"
    sign = "+" if val >= 0 else ""
    return f"{sign}{val:.1f}%"


# ─── Haupt-Logik ──────────────────────────────────────────────────────────────

def run_check(tickers, verbose=False, output_file=None, alert_delta=8):
    from pipeline.processor import process_stock
    from signals.engine import (
        compute_signal, detect_changes,
        load_previous_signals, save_signals,
    )

    # Sicherstellen dass Verzeichnisse existieren
    for d in ["data/cache", "data/signals", "logs"]:
        (PROJECT_ROOT / d).mkdir(parents=True, exist_ok=True)

    settings = _load_settings()
    alert_on = settings.get("signals", {}).get("alert_on_signals", ["Strong Buy", "Buy"])

    console.print(Panel(
        f"[bold white]Aktien Signal-Check[/bold white]\n"
        f"[dim]{time.strftime('%d.%m.%Y %H:%M:%S')} · {len(tickers)} Ticker[/dim]",
        border_style="blue", expand=False
    ))

    previous = load_previous_signals()
    current_signals = []
    results_for_export = []

    # ─── Signale berechnen ────────────────────────────────────────────────────
    console.print(f"\n[dim]Lade Daten und berechne Signale …[/dim]")

    for ticker in tickers:
        try:
            data = process_stock(ticker)
            sig = compute_signal(ticker, data)
            current_signals.append(sig)

            price = data.get("current_price")
            chg = data.get("change_pct")
            chg_str = _fmt_pct(chg) if chg is not None else "–"

            if verbose:
                console.print(
                    f"  [{_signal_color(sig.label)}]{_signal_icon(sig.label)} {ticker}[/] "
                    f"[dim]{price:.2f}$[/] {chg_str}  "
                    f"Score: {sig.total_score}/100  [{_signal_color(sig.label)}]{sig.label_de}[/]"
                )

            results_for_export.append({
                "ticker": ticker, "name": sig.name,
                "price": price, "change_pct": chg,
                "signal": sig.to_dict(),
            })

        except Exception as exc:
            logger.error("Fehler bei %s: %s", ticker, exc)
            console.print(f"  [red]✗ {ticker}: {exc}[/red]")

    # ─── Veränderungen erkennen ───────────────────────────────────────────────
    changes = detect_changes(current_signals, previous, delta_threshold=alert_delta)
    alert_changes = [c for c in changes if c.get("new_label") in alert_on]

    # ─── Haupt-Tabelle ────────────────────────────────────────────────────────
    table = Table(
        title="\n[bold white]Signal-Übersicht[/bold white]",
        box=box.SIMPLE_HEAVY, show_header=True,
        header_style="bold blue", min_width=80,
    )
    table.add_column("Ticker", style="bold white", width=8)
    table.add_column("Signal", width=22)
    table.add_column("Score", width=30)
    table.add_column("Pkt", width=5, justify="right")
    table.add_column("Kurs", width=10, justify="right")
    table.add_column("Δ Tag", width=8, justify="right")

    for sig in sorted(current_signals, key=lambda s: s.total_score, reverse=True):
        prev = previous.get(sig.ticker, {})
        prev_score = prev.get("total_score")
        delta_str = ""
        if prev_score is not None:
            d = sig.total_score - prev_score
            delta_str = f"[green]+{d}[/]" if d > 0 else (f"[red]{d}[/]" if d < 0 else "–")

        # Preis aus Cache
        price_str = "–"
        chg_str = "–"
        try:
            from pipeline.cache import cache_get
            pdata = cache_get(f"price_{sig.ticker}", ttl=999999) or {}
            p = pdata.get("current_price")
            pc = pdata.get("previous_close")
            if p:
                price_str = f"{p:.2f}"
                if pc and pc > 0:
                    chg_pct = (p - pc) / pc * 100
                    chg_str = (f"[green]+{chg_pct:.1f}%[/]" if chg_pct >= 0
                               else f"[red]{chg_pct:.1f}%[/]")
        except Exception:
            pass

        bar = _score_bar(sig.total_score, 18)
        color = _signal_color(sig.label)

        table.add_row(
            sig.ticker,
            f"[{color}]{_signal_icon(sig.label)} {sig.label_de}[/]",
            f"[{color}]{bar}[/] {delta_str}",
            str(sig.total_score),
            price_str,
            chg_str,
        )

    console.print(table)

    # ─── Alert-Sektion ────────────────────────────────────────────────────────
    if alert_changes:
        console.print(
            Panel(
                f"[bold yellow]⚡ {len(alert_changes)} neue(s) Kauf-Signal(e)![/bold yellow]",
                border_style="yellow", expand=False,
            )
        )
        for c in alert_changes:
            delta_info = (f"  Score: {c['prev_score']} → {c['new_score']} "
                          f"(Δ {c['delta']:+d})" if c.get("delta") else
                          f"  Neues Signal · Score: {c['new_score']}")
            console.print(f"\n[bold cyan]{c['ticker']}[/bold cyan] – "
                          f"[{_signal_color(c['new_label'])}]{c['new_label_de']}[/]")
            console.print(f"[dim]{delta_info}[/dim]")
            for r in c.get("top_reasons", [])[:3]:
                console.print(f"  [dim]→[/dim] {r}")
    else:
        console.print("\n[dim]Keine neuen Alert-Signale seit letztem Lauf.[/dim]")

    # ─── Zusammenfassung ─────────────────────────────────────────────────────
    counts = {}
    for s in current_signals:
        counts[s.label] = counts.get(s.label, 0) + 1

    parts = []
    for label, cnt in sorted(counts.items(), key=lambda x: x[0]):
        parts.append(f"[{_signal_color(label)}]{_signal_icon(label)} {label}: {cnt}[/]")

    console.print("\n" + "  ".join(parts) if parts else "")
    console.print(f"\n[dim]Stand: {time.strftime('%d.%m.%Y %H:%M:%S')}[/dim]")

    # ─── Speichern ────────────────────────────────────────────────────────────
    save_signals(current_signals)

    if output_file:
        out = Path(output_file)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(results_for_export, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        console.print(f"[dim]Ergebnisse gespeichert: {out}[/dim]")

    return 0


# ─── Entry Point ──────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Aktien Signal-Check – Terminal-Benachrichtigung",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--tickers", nargs="+", help="Ticker-Liste (überschreibt Watchlist)")
    parser.add_argument("--verbose", "-v", action="store_true", help="Detaillierte Ausgabe")
    parser.add_argument("--output", help="JSON-Ausgabedatei")
    parser.add_argument("--delta", type=int, default=8,
                        help="Mindest-Punkteänderung für Alert (Standard: 8)")
    args = parser.parse_args()

    try:
        tickers = _load_watchlist(args.tickers)
        if not tickers:
            console.print("[red]Keine Ticker in der Watchlist gefunden.[/red]")
            return 2

        return run_check(
            tickers,
            verbose=args.verbose,
            output_file=args.output,
            alert_delta=args.delta,
        )

    except KeyboardInterrupt:
        console.print("\n[dim]Abgebrochen.[/dim]")
        return 0
    except Exception as exc:
        logger.exception("Unerwarteter Fehler")
        console.print(f"[red]Fehler: {exc}[/red]")
        return 1


if __name__ == "__main__":
    sys.exit(main())
